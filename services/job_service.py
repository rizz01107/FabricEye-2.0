"""Background inspection jobs. Stage states are written to SQLite as the
pipeline actually reaches each boundary, so any worker can report progress."""
import json
import logging
import sqlite3
import threading
import time
import uuid

from database.db import connect, transaction

log = logging.getLogger(__name__)

STAGES = [
    ("validation", "Image validation"),
    ("preprocessing", "Image preprocessing"),
    ("roboflow", "Roboflow inference"),
    ("yolo", "Custom YOLO inference"),
    ("comparison", "Prediction comparison"),
    ("analytics", "Defect analytics"),
    ("quality", "Quality assessment"),
]
TERMINAL = {"done", "skipped", "failed"}
STALL_SECONDS = 120  # a running job with no progress for this long is reported as failed


def initial_stages():
    return [{"key": k, "label": l, "state": "pending", "detail": "", "started_at": None, "ended_at": None}
            for k, l in STAGES]


class JobRepository:
    def __init__(self, conn):
        self.c = conn

    def create(self, user_id):
        jid = uuid.uuid4().hex
        self.c.execute("INSERT INTO inspection_jobs (id, user_id, stages_json) VALUES (?,?,?)",
                       (jid, user_id, json.dumps(initial_stages())))
        return jid

    def get(self, jid):
        r = self.c.execute("SELECT *, (julianday('now') - julianday(updated_at)) * 86400 AS idle_s "
                           "FROM inspection_jobs WHERE id=?", (jid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        if d["status"] in ("queued", "running") and d["idle_s"] > STALL_SECONDS:
            # watchdog: never leave a client polling a job that stopped making progress
            self.finish(jid, "failed", error=f"stalled: no progress for {int(d['idle_s'])} s; the inspection was not completed")
            return self.get(jid)
        d["stages"] = json.loads(d.pop("stages_json"))
        return d

    def update_stage(self, jid, key, state, detail):
        with transaction(self.c):
            row = self.c.execute("SELECT stages_json FROM inspection_jobs WHERE id=?", (jid,)).fetchone()
            stages = json.loads(row[0])
            now = time.time()
            for s in stages:
                if s["key"] == key:
                    if state == "running" and s["started_at"] is None:
                        s["started_at"] = now
                    if state in TERMINAL:
                        s["started_at"] = s["started_at"] or now
                        s["ended_at"] = now
                    s["state"] = state
                    if detail:
                        s["detail"] = detail[:300]
            self.c.execute("UPDATE inspection_jobs SET stages_json=?, status='running', updated_at=datetime('now') WHERE id=?",
                           (json.dumps(stages), jid))

    def finish(self, jid, status, inspection_id=None, error=None, duplicate=False):
        with transaction(self.c):
            if status == "failed":
                stages = json.loads(self.c.execute("SELECT stages_json FROM inspection_jobs WHERE id=?", (jid,)).fetchone()[0])
                for s in stages:
                    if s["state"] == "running":
                        s["state"], s["ended_at"], s["detail"] = "failed", time.time(), (error or "")[:300]
                self.c.execute("UPDATE inspection_jobs SET stages_json=? WHERE id=?", (json.dumps(stages), jid))
            self.c.execute("UPDATE inspection_jobs SET status=?, inspection_id=?, error=?, duplicate=?, updated_at=datetime('now') WHERE id=?",
                           (status, inspection_id, error, int(duplicate), jid))


def start_job(db_path, make_service, form, filename, data, user, px_per_mm, fusion_method):
    """Create a job row and run the inspection in a daemon thread."""
    c = connect(db_path)
    with transaction(c):
        jid = JobRepository(c).create(user["id"])
    c.close()

    def worker():
        conn = connect(db_path)            # inspection work
        pconn = connect(db_path)           # progress writes: separate connection, short lock wait
        pconn.execute("PRAGMA busy_timeout = 5000")
        prepo = JobRepository(pconn)
        from ai_engine.preprocessing import ImageValidationError
        from services.inspection_service import DuplicateInspection

        def progress(key, state, detail=""):
            try:
                prepo.update_stage(jid, key, state, detail)
            except sqlite3.Error:
                # progress reporting must never stall or kill the inspection
                log.warning("progress write failed for job %s stage %s", jid, key, exc_info=True)

        def finish(*a, **k):
            for attempt in range(5):
                try:
                    return prepo.finish(jid, *a, **k)
                except sqlite3.Error:
                    log.warning("job %s: finish attempt %d failed", jid, attempt + 1, exc_info=True)
                    time.sleep(0.5 * (attempt + 1))
            log.error("job %s: could not record final status", jid)

        try:
            svc = make_service(conn)
            iid = svc.run(form, filename, data, user, px_per_mm, fusion_method, progress=progress)
            finish("completed", iid)
        except DuplicateInspection as e:
            finish("completed", e.existing_id, duplicate=True)
        except (ImageValidationError, ValueError) as e:
            finish("failed", error=str(e))
        except Exception as e:
            log.exception("job %s failed", jid)
            finish("failed", error=f"internal error ({type(e).__name__})")
        finally:
            conn.close()
            pconn.close()

    threading.Thread(target=worker, name=f"inspection-{jid[:8]}", daemon=True).start()
    return jid
