"""Repositories: all SQL lives here."""
import json
import sqlite3
from datetime import datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash


def _row(r):
    return dict(r) if r else None


class UserRepository:
    def __init__(self, conn):
        self.c = conn

    def create(self, username, password, full_name="", role="inspector"):
        if len(password) < 10:
            raise ValueError("Password must be at least 10 characters")
        cur = self.c.execute("INSERT INTO users (username, password_hash, full_name, role) VALUES (?,?,?,?)",
                             (username.strip(), generate_password_hash(password, method="scrypt"), full_name, role))
        return cur.lastrowid

    def get(self, user_id):
        return _row(self.c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())

    def by_username(self, username):
        return _row(self.c.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone())

    def authenticate(self, username, password):
        u = self.by_username(username or "")
        if not u or not u["is_active"]:
            # constant-ish time: still run a hash check
            check_password_hash(generate_password_hash("dummy-password", method="scrypt"), password or "")
            return None
        if not check_password_hash(u["password_hash"], password or ""):
            return None
        self.c.execute("UPDATE users SET last_login_at=datetime('now') WHERE id=?", (u["id"],))
        return u

    def count(self):
        return self.c.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    def list(self):
        return [dict(r) for r in self.c.execute("SELECT id, username, full_name, role, is_active, created_at, last_login_at FROM users ORDER BY id")]


class LotRollRepository:
    def __init__(self, conn):
        self.c = conn

    def get_or_create_lot(self, lot_number):
        self.c.execute("INSERT OR IGNORE INTO lots (lot_number) VALUES (?)", (lot_number,))
        return self.c.execute("SELECT id FROM lots WHERE lot_number=?", (lot_number,)).fetchone()[0]

    def get_or_create_roll(self, lot_id, roll_number, fabric_type, composition, color, batch):
        row = self.c.execute("SELECT * FROM rolls WHERE lot_id=? AND roll_number=?", (lot_id, roll_number)).fetchone()
        if row:
            if row["fabric_type"] != fabric_type:
                raise ValueError(f"Roll {roll_number} in this lot is already registered as fabric type "
                                 f"'{row['fabric_type']}', not '{fabric_type}'")
            return row["id"]
        return self.c.execute(
            "INSERT INTO rolls (lot_id, roll_number, fabric_type, fabric_composition, fabric_color, production_batch) VALUES (?,?,?,?,?,?)",
            (lot_id, roll_number, fabric_type, composition, color, batch)).lastrowid


class ModelVersionRepository:
    def __init__(self, conn):
        self.c = conn

    def register(self, source, version, details=None, sha=None):
        self.c.execute("INSERT OR IGNORE INTO model_versions (source, version, details_json, weights_sha256) VALUES (?,?,?,?)",
                       (source, version, json.dumps(details or {}), sha))
        return self.c.execute("SELECT id FROM model_versions WHERE source=? AND version=?", (source, version)).fetchone()[0]

    def list(self):
        return [dict(r) for r in self.c.execute("SELECT * FROM model_versions ORDER BY id DESC")]


class DatasetMetadataRepository:
    def __init__(self, conn):
        self.c = conn

    def upsert(self, version, summary):
        self.c.execute("INSERT OR REPLACE INTO dataset_metadata (dataset_version, summary_json) VALUES (?,?)",
                       (version, json.dumps(summary)))

    def latest(self):
        r = self.c.execute("SELECT * FROM dataset_metadata ORDER BY id DESC LIMIT 1").fetchone()
        return {**dict(r), "summary": json.loads(r["summary_json"])} if r else None


class InspectionRepository:
    def __init__(self, conn):
        self.c = conn

    def create(self, **f):
        cols = ", ".join(f)
        return self.c.execute(f"INSERT INTO inspections ({cols}) VALUES ({', '.join('?' * len(f))})", tuple(f.values())).lastrowid

    def find_duplicate(self, roll_id, sha):
        return _row(self.c.execute("SELECT * FROM inspections WHERE roll_id=? AND image_sha256=?", (roll_id, sha)).fetchone())

    def update(self, inspection_id, **f):
        sets = ", ".join(f"{k}=?" for k in f)
        self.c.execute(f"UPDATE inspections SET {sets} WHERE id=?", (*f.values(), inspection_id))

    def add_model_prediction(self, inspection_id, model_version_id, res):
        self.c.execute("INSERT INTO model_predictions (inspection_id, model_version_id, model_source, status, error, latency_ms, raw_response_json) VALUES (?,?,?,?,?,?,?)",
                       (inspection_id, model_version_id, res.model_source, res.status, res.error, res.latency_ms,
                        json.dumps(res.raw_response) if res.raw_response is not None else None))

    def add_detection(self, inspection_id, kind, d, severity=None, score=None):
        return self.c.execute(
            "INSERT INTO detection_results (inspection_id, kind, model_source, class_id, class_name, original_class, confidence, x1, y1, x2, y2, match_status, sources, severity, severity_score) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (inspection_id, kind, d.model_source, d.class_id, d.class_name, d.original_class, d.confidence,
             d.x1, d.y1, d.x2, d.y2, d.match_status, ",".join(d.sources), severity, score)).lastrowid

    def add_measurement(self, detection_id, m):
        self.c.execute("INSERT INTO defect_measurements (detection_id, width_px, height_px, bbox_area_px, bbox_area_fraction, aspect_ratio, region, nearest_defect_px, width_mm, height_mm, details_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (detection_id, m["width_px"], m["height_px"], m["bbox_area_px"], m["bbox_area_fraction"], m["aspect_ratio"],
                        m["region"], m["nearest_defect_px"], m.get("width_mm"), m.get("height_mm"), json.dumps(m)))

    def add_quality(self, inspection_id, q, analysis):
        self.c.execute("INSERT INTO quality_assessments (inspection_id, decision, quality_index, defect_density_score, model_agreement_score, inspection_confidence, severity_distribution_json, explanation_json, recommendations_json, analysis_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (inspection_id, q["decision"], q["quality_index"], q["defect_density_score"], q["model_agreement_score"],
                        q["inspection_confidence"], json.dumps(q["severity_distribution"]), json.dumps(q["explanation"]),
                        json.dumps(q["recommendations"]), json.dumps(analysis)))

    def get(self, inspection_id):
        r = self.c.execute("""SELECT i.*, r.roll_number, r.fabric_type, r.fabric_composition, r.fabric_color, r.production_batch,
                                     l.lot_number, u.username
                              FROM inspections i JOIN rolls r ON r.id=i.roll_id JOIN lots l ON l.id=r.lot_id
                              JOIN users u ON u.id=i.user_id WHERE i.id=?""", (inspection_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        q = self.c.execute("SELECT * FROM quality_assessments WHERE inspection_id=?", (inspection_id,)).fetchone()
        d["quality"] = None
        if q:
            d["quality"] = dict(q)
            for k in ("severity_distribution_json", "explanation_json", "recommendations_json", "analysis_json"):
                d["quality"][k.removesuffix("_json")] = json.loads(q[k]) if q[k] else None
        d["detections"] = [dict(x) for x in self.c.execute(
            "SELECT d.*, m.width_px, m.height_px, m.bbox_area_fraction, m.aspect_ratio, m.region, m.nearest_defect_px, m.width_mm, m.height_mm "
            "FROM detection_results d LEFT JOIN defect_measurements m ON m.detection_id=d.id WHERE d.inspection_id=? ORDER BY d.kind, d.id",
            (inspection_id,))]
        d["model_predictions"] = [dict(x) for x in self.c.execute(
            "SELECT p.*, v.version FROM model_predictions p LEFT JOIN model_versions v ON v.id=p.model_version_id WHERE inspection_id=?", (inspection_id,))]
        d["reports"] = [dict(x) for x in self.c.execute("SELECT * FROM reports WHERE inspection_id=? ORDER BY id DESC", (inspection_id,))]
        return d

    def history(self, q="", decision="", fabric_type="", date_from="", date_to="", limit=50, offset=0):
        where, args = ["i.status='completed'"], []
        if q:
            where.append("(l.lot_number LIKE ? OR r.roll_number LIKE ? OR i.inspection_code LIKE ? OR i.inspector_name LIKE ?)")
            args += [f"%{q}%"] * 4
        if decision in ("PASS", "REJECT", "REVIEW"):
            where.append("i.decision=?"); args.append(decision)
        if fabric_type:
            where.append("r.fabric_type=?"); args.append(fabric_type)
        if date_from:
            where.append("i.inspection_date>=?"); args.append(date_from)
        if date_to:
            where.append("i.inspection_date<=?"); args.append(date_to)
        w = " AND ".join(where)
        base = f"FROM inspections i JOIN rolls r ON r.id=i.roll_id JOIN lots l ON l.id=r.lot_id LEFT JOIN quality_assessments qa ON qa.inspection_id=i.id WHERE {w}"
        total = self.c.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
        rows = self.c.execute(f"SELECT i.id, i.inspection_code, i.inspection_date, i.inspector_name, i.decision, i.review_resolved, "
                              f"l.lot_number, r.roll_number, r.fabric_type, qa.quality_index, qa.inspection_confidence, "
                              f"(SELECT COUNT(*) FROM detection_results d WHERE d.inspection_id=i.id AND d.kind='fused') AS defects "
                              f"{base} ORDER BY i.created_at DESC, i.id DESC LIMIT ? OFFSET ?", (*args, limit, offset)).fetchall()
        return [dict(r) for r in rows], total

    def add_report(self, inspection_id, path, sha, user_id):
        return self.c.execute("INSERT INTO reports (inspection_id, path, sha256, generated_by) VALUES (?,?,?,?)",
                              (inspection_id, path, sha, user_id)).lastrowid

    def delete(self, inspection_id):
        self.c.execute("DELETE FROM inspections WHERE id=?", (inspection_id,))


class AnalyticsRepository:
    def __init__(self, conn):
        self.c = conn

    def summary(self):
        r = self.c.execute("""SELECT COUNT(*) total,
                 SUM(decision='PASS') passed, SUM(decision='REJECT') rejected,
                 SUM(decision='REVIEW' AND review_resolved=0) pending_review, SUM(decision='REVIEW') review_total
                 FROM inspections WHERE status='completed'""").fetchone()
        return {k: (r[k] or 0) for k in r.keys()}

    def defect_distribution(self):
        return {r[0]: r[1] for r in self.c.execute(
            "SELECT class_name, COUNT(*) FROM detection_results WHERE kind='fused' GROUP BY class_name ORDER BY 2 DESC")}

    def severity_distribution(self):
        return {r[0]: r[1] for r in self.c.execute(
            "SELECT severity, COUNT(*) FROM detection_results WHERE kind='fused' AND severity IS NOT NULL GROUP BY severity")}

    def trends(self, days=30):
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        return [dict(r) for r in self.c.execute(
            """SELECT i.inspection_date AS day, COUNT(*) n, SUM(i.decision='PASS') pass, SUM(i.decision='REJECT') reject,
                      SUM(i.decision='REVIEW') review, ROUND(AVG(q.quality_index),2) avg_qi
               FROM inspections i LEFT JOIN quality_assessments q ON q.inspection_id=i.id
               WHERE i.status='completed' AND i.inspection_date>=? GROUP BY i.inspection_date ORDER BY i.inspection_date""", (since,))]

    def by_fabric(self):
        return [dict(r) for r in self.c.execute(
            """SELECT r.fabric_type, COUNT(*) n, SUM(i.decision='PASS') pass, SUM(i.decision='REJECT') reject,
                      SUM(i.decision='REVIEW') review, ROUND(AVG(q.quality_index),2) avg_qi
               FROM inspections i JOIN rolls r ON r.id=i.roll_id LEFT JOIN quality_assessments q ON q.inspection_id=i.id
               WHERE i.status='completed' GROUP BY r.fabric_type""")]

    def model_runtime(self):
        return [dict(r) for r in self.c.execute(
            """SELECT model_source, COUNT(*) runs, SUM(status='ok') ok, ROUND(AVG(CASE WHEN status='ok' THEN latency_ms END),1) avg_latency_ms
               FROM model_predictions GROUP BY model_source""")]

    def agreement(self):
        r = self.c.execute("SELECT ROUND(AVG(model_agreement_score),4), COUNT(model_agreement_score) FROM quality_assessments").fetchone()
        return {"mean_agreement": r[0], "n": r[1]}

    def recent(self, n=8):
        return [dict(r) for r in self.c.execute(
            """SELECT i.id, i.inspection_code, i.inspection_date, i.decision, i.review_resolved, i.annotated_path, l.lot_number,
                      r.roll_number, r.fabric_type, q.quality_index,
                      (SELECT COUNT(*) FROM detection_results d WHERE d.inspection_id=i.id AND d.kind='fused') AS defects
               FROM inspections i JOIN rolls r ON r.id=i.roll_id JOIN lots l ON l.id=r.lot_id
               LEFT JOIN quality_assessments q ON q.inspection_id=i.id WHERE i.status='completed'
               ORDER BY i.created_at DESC, i.id DESC LIMIT ?""", (n,))]


def _density(c, n=8):
    grid = [[0] * n for _ in range(n)]
    total = 0
    for x1, y1, x2, y2, w, h in c.execute(
            """SELECT d.x1, d.y1, d.x2, d.y2, i.image_width, i.image_height FROM detection_results d
               JOIN inspections i ON i.id=d.inspection_id WHERE d.kind='fused' AND i.status='completed'"""):
        cx, cy = (x1 + x2) / 2 / w, (y1 + y2) / 2 / h
        grid[min(n - 1, max(0, int(cy * n)))][min(n - 1, max(0, int(cx * n)))] += 1
        total += 1
    return {"n": n, "grid": grid, "total": total}


def _model_classes(c):
    rows = c.execute("""SELECT class_name, model_source, kind, COUNT(*) FROM detection_results
                        WHERE class_name NOT LIKE 'unmapped:%' GROUP BY class_name, model_source, kind""").fetchall()
    labels = sorted({r[0] for r in rows})
    get = lambda src, kind: [sum(r[3] for r in rows if r[0] == l and r[1] == src and r[2] == kind) for l in labels]
    return {"labels": labels, "roboflow": get("roboflow", "raw"), "yolo": get("yolo", "raw"), "fused": get("fused", "fused")}


AnalyticsRepository.density = lambda self, n=8: _density(self.c, n)
AnalyticsRepository.model_classes = lambda self: _model_classes(self.c)


class SettingsRepository:
    def __init__(self, conn):
        self.c = conn

    def get(self, key, default=None):
        r = self.c.execute("SELECT value_json FROM app_settings WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else default

    def set(self, key, value):
        self.c.execute("INSERT INTO app_settings (key, value_json, updated_at) VALUES (?,?,datetime('now')) "
                       "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                       (key, json.dumps(value)))
