"""Live end-to-end workflow test against a real gunicorn server over HTTP.

Covers the 20-step workflow and the scenario matrix (defect image, no-defect
image, invalid image, multi-defect image, model disagreement, one model
unavailable) plus restart persistence. Writes reports/e2e_results.json.

    python scripts/e2e_workflow.py
"""
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORK = Path("/tmp/fabriceye_e2e")
APP_PORT, STUB_PORT, DEAD_PORT = 8811, 8765, 8799
RESULTS = []


def free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def wait_http(url, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        try:
            requests.get(url, timeout=2)
            return time.time() - t
        except requests.RequestException:
            time.sleep(0.5)
    raise RuntimeError(f"{url} did not come up")


def start_app(env_extra):
    env = {**os.environ, "FABRICEYE_DB": str(WORK / "fe.db"), "FABRICEYE_STORAGE": str(WORK / "storage"),
           "FABRICEYE_SECRET_KEY": "e2e-" + secrets.token_hex(16), "FABRICEYE_BIND": f"127.0.0.1:{APP_PORT}",
           "FABRICEYE_WORKERS": "1", "FABRICEYE_THREADS": "4", "ROBOFLOW_API_KEY": "", "ROBOFLOW_MODEL_ID": "",
           "ROBOFLOW_MODEL_VERSION": "", **env_extra}
    t0 = time.time()
    p = subprocess.Popen(["gunicorn", "-c", "gunicorn.conf.py", "app:create_app()"], cwd=ROOT, env=env,
                         stdout=open(WORK / "gunicorn.log", "a"), stderr=subprocess.STDOUT, preexec_fn=os.setsid)
    wait_http(f"http://127.0.0.1:{APP_PORT}/api/health")
    return p, round(time.time() - t0, 2)


def stop(p):
    if p and p.poll() is None:
        os.killpg(os.getpgid(p.pid), signal.SIGTERM)
        p.wait(30)


def record(step, desc, expected, ok, actual, scenario="workflow"):
    RESULTS.append({"scenario": scenario, "step": step, "description": desc, "expected": expected,
                    "actual": actual, "status": "PASS" if ok else "FAIL"})
    print(f"[{'PASS' if ok else 'FAIL'}] {scenario} {step}: {desc} -> {actual}")


class Browser:
    def __init__(self):
        self.s = requests.Session()
        self.base = f"http://127.0.0.1:{APP_PORT}"

    def token(self, path):
        html = self.s.get(self.base + path, timeout=30).text
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def login(self, u, p):
        return self.s.post(self.base + "/login", data={"username": u, "password": p, "csrf_token": self.token("/login")},
                           allow_redirects=False, timeout=30)

    def inspect(self, img_path, **form):
        from datetime import date
        data = {"lot_number": "E2E-LOT-1", "roll_number": "R-001", "fabric_type": "denim", "fabric_composition": "98% cotton 2% elastane",
                "fabric_color": "indigo", "production_batch": "PB-2026-12", "inspector_name": "E2E Inspector",
                "inspection_date": date.today().isoformat(), "notes": "end-to-end test", "csrf_token": self.token("/inspection/new")}
        data.update(form)
        t0 = time.time()
        with open(img_path, "rb") as f:
            r = self.s.post(self.base + "/inspection/new", data=data, files={"fabric_image": (Path(img_path).name, f)},
                            allow_redirects=False, timeout=300)
        return r, time.time() - t0

    def get(self, path):
        return self.s.get(self.base + path, timeout=60)

    def api(self, iid):
        return self.get(f"/api/inspections/{iid}").json()

    def report(self, iid):
        tok = self.token(f"/inspections/{iid}")
        r = self.s.post(self.base + f"/inspections/{iid}/report", data={"csrf_token": tok}, allow_redirects=True, timeout=120)
        return r


def pick_images():
    labels = sorted((ROOT / "datasets/test/labels").glob("*.txt"))
    with_def = [l for l in labels if l.read_text().strip()]
    clean = [l for l in labels if not l.read_text().strip()]
    multi = [l for l in with_def if len({ln.split()[0] for ln in l.read_text().splitlines()}) >= 2]
    img = lambda l: ROOT / "datasets/test/images" / (l.stem + ".jpg")
    return img(with_def[0]), img(clean[0]), img(multi[0]) if multi else img(with_def[1]), [img(l) for l in with_def[10:14]]


def main():
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    from database.db import connect, migrate
    from database.repositories.repos import UserRepository
    c = connect(WORK / "fe.db"); migrate(c)
    user, pw = "e2e_admin", secrets.token_urlsafe(16)
    UserRepository(c).create(user, pw, "E2E Admin", "admin"); c.close()
    defect_img, clean_img, multi_img, extra = pick_images()
    stub = subprocess.Popen([sys.executable, "scripts/roboflow_stub_server.py", "--port", str(STUB_PORT), "--mode", "agree"],
                            cwd=ROOT, stdout=open(WORK / "stub.log", "w"), stderr=subprocess.STDOUT, preexec_fn=os.setsid)
    stub_env = {"ROBOFLOW_API_KEY": "stub-test-key-1234567890", "ROBOFLOW_MODEL_ID": "fabric-stub", "ROBOFLOW_MODEL_VERSION": "1",
                "ROBOFLOW_API_URL": f"http://127.0.0.1:{STUB_PORT}", "ROBOFLOW_MAX_RETRIES": "0"}
    perf = {}
    app = None
    try:
        wait_http(f"http://127.0.0.1:{STUB_PORT}/x", 120)
        # ---------- main workflow, both models available (Roboflow via HTTP stand-in)
        app, perf["startup_s"] = start_app(stub_env)
        b = Browser()
        r = b.get("/login"); record(1, "Open the application", "login page 200", r.status_code == 200, r.status_code)
        r = b.login(user, pw); record(2, "Log in", "302 to dashboard", r.status_code == 302, r.status_code)
        r = b.get("/inspection/new"); record(3, "Create a new inspection (open form)", "form 200", r.status_code == 200 and "Lot number" in r.text, r.status_code)
        record(4, "Enter lot and roll information", "fields accepted", True, "E2E-LOT-1 / R-001 (validated server-side in step 5)")
        r, dt = b.inspect(defect_img)
        ok = r.status_code == 302 and "/inspections/" in r.headers.get("Location", "")
        iid = int(r.headers["Location"].rsplit("/", 1)[1]) if ok else None
        perf["inspection_request_s"] = round(dt, 2)
        record(5, "Upload a real fabric image", "302 to results", ok, f"{r.status_code} in {dt:.1f}s")
        d = b.api(iid)
        a = d["quality"]["analysis"]
        record(6, "Validate and preprocess", "image decoded, metadata stored", d["image_width"] > 0 and a["image_info"]["sha256"] == d["image_sha256"], f"{d['image_width']}x{d['image_height']}")
        record(7, "Execute Roboflow inference", "status ok via HTTP", d["roboflow_status"] == "ok", d["roboflow_status"])
        record(8, "Execute custom YOLO inference", "status ok", d["yolo_status"] == "ok", d["yolo_status"])
        record(9, "Compare predictions", "comparison stored", "agreement_score" in a["comparison"], a["comparison"])
        fused = [x for x in d["detections"] if x["kind"] == "fused"]
        record(10, "Fuse predictions", "fused detections stored with provenance", all(x["sources"] for x in fused), f"{len(fused)} fused")
        record(11, "Calculate defect measurements", "measurement per fused box", all(x["width_px"] is not None for x in fused), a["measurement_summary"])
        hm = b.get(f"/media/{d['heatmap_path']}")
        record(12, "Generate heatmaps", "heatmap image served", hm.status_code == 200 and hm.headers["Content-Type"].startswith("image/"), hm.status_code)
        record(13, "Calculate defect severity", "severity for every fused box", all(x["severity"] for x in fused), a["severity"]["distribution"])
        record(14, "Generate quality assessment", "decision with explanation", d["decision"] in ("PASS", "REJECT", "REVIEW") and d["quality"]["explanation"], f"{d['decision']} QI={d['quality']['quality_index']}")
        r = b.get(f"/inspections/{iid}")
        record(15, "Display inspection results", "results page 200", r.status_code == 200 and d["decision"] in r.text, r.status_code)
        record(16, "Save inspection to the database", "completed record", d["status"] == "completed", d["status"])
        r = b.get("/history")
        record(17, "Open inspection history", "inspection listed", d["inspection_code"] in r.text, r.status_code)
        t0 = time.time(); r = b.report(iid); perf["pdf_generation_s"] = round(time.time() - t0, 2)
        pdf_path = WORK / "report.pdf"; pdf_path.write_bytes(r.content)
        record(18, "Generate PDF report", "application/pdf", r.headers.get("Content-Type") == "application/pdf", f"{len(r.content)} bytes in {perf['pdf_generation_s']}s")
        txt = "\n".join(pg.extract_text() for pg in PdfReader(str(pdf_path)).pages)
        ok = all(s in txt for s in (d["inspection_code"], d["decision"], "E2E-LOT-1", "Quality Index"))
        record(19, "Download and verify the PDF", "opens; contains code, decision, lot, QI", ok, f"{len(PdfReader(str(pdf_path)).pages)} pages")
        stop(app)
        app, _ = start_app(stub_env)
        b2 = Browser(); b2.login(user, pw)
        d2 = b2.api(iid)
        record(20, "Restart and verify stored data", "same record after restart", d2["inspection_code"] == d["inspection_code"] and d2["decision"] == d["decision"], d2["inspection_code"])
        # ---------- scenarios
        record("S1", "Image containing defects", "completed, defects found", len(fused) > 0, f"{len(fused)} fused, {d['decision']}", "defect image")
        r, _ = b2.inspect(clean_img, roll_number="R-002")
        dc = b2.api(int(r.headers["Location"].rsplit("/", 1)[1]))
        nfc = len([x for x in dc["detections"] if x["kind"] == "fused"])
        html = b2.get(f"/inspections/{dc['id']}").text
        record("S2", "Image with no ground-truth defects", "completed; no-detection caveat shown if no detections",
               dc["status"] == "completed" and (nfc > 0 or "not proof" in html), f"{nfc} detections, {dc['decision']}", "no-defect image")
        bad = WORK / "corrupt.jpg"; bad.write_bytes(defect_img.read_bytes()[:3000])
        r, _ = b2.inspect(bad, roll_number="R-003")
        record("S3", "Invalid (truncated) image", "400 with validation message", r.status_code == 400 and "not a readable image" in r.text, r.status_code, "invalid image")
        r, _ = b2.inspect(multi_img, roll_number="R-004")
        dm = b2.api(int(r.headers["Location"].rsplit("/", 1)[1]))
        classes = {x["class_name"] for x in dm["detections"] if x["kind"] == "fused"}
        record("S4", "Image with multiple defect types (ground truth)", "completed; detected classes listed", dm["status"] == "completed", f"detected classes {sorted(classes)}", "multi-defect image")
        requests.post(f"http://127.0.0.1:{STUB_PORT}/_mode/disagree", timeout=5)
        r, _ = b2.inspect(defect_img, roll_number="R-005")  # image with known YOLO detections (step 10)
        dd = b2.api(int(r.headers["Location"].rsplit("/", 1)[1]))
        dis = dd["quality"]["analysis"]["disagreement"]
        nraw = len([x for x in dd["detections"] if x["kind"] == "raw" and x["model_source"] == "yolo"])
        record("S5", "Models disagree (stand-in returns other classes)", "REVIEW, disagreement recorded, individual predictions kept",
               dd["decision"] == "REVIEW" and dis["significant"] and nraw > 0, f"{dd['decision']}; {dis['reasons']}", "model disagreement")
        requests.post(f"http://127.0.0.1:{STUB_PORT}/_mode/agree", timeout=5)
        stop(app)
        app, _ = start_app({**stub_env, "ROBOFLOW_API_URL": f"http://127.0.0.1:{DEAD_PORT}"})
        b3 = Browser(); b3.login(user, pw)
        r, _ = b3.inspect(extra[1], roll_number="R-006")
        du = b3.api(int(r.headers["Location"].rsplit("/", 1)[1]))
        record("S6", "Roboflow unavailable (connection refused)", "completes with YOLO, REVIEW, failure reported",
               du["roboflow_status"] == "unavailable" and du["yolo_status"] == "ok" and du["decision"] == "REVIEW",
               f"rf={du['roboflow_status']} yolo={du['yolo_status']} {du['decision']}", "one model unavailable")
        # ---------- concurrency
        import concurrent.futures as cf
        t0 = time.time()

        def one(i):
            bb = Browser(); bb.login(user, pw)
            r, dt = bb.inspect(extra[i % len(extra)], roll_number=f"C-{i}", lot_number="E2E-CONC")
            return r.status_code, dt
        with cf.ThreadPoolExecutor(4) as ex:
            res = list(ex.map(one, range(4)))
        perf["concurrent_4_total_s"] = round(time.time() - t0, 2)
        perf["concurrent_4_each_s"] = [round(x[1], 2) for x in res]
        record("S7", "4 concurrent inspections", "all 302", all(x[0] == 302 for x in res), res, "concurrency")
    finally:
        stop(app)
        stop(stub)
    out = {"results": RESULTS, "performance": perf, "hardware": "2 CPU cores, 7 GB RAM, no GPU",
           "server": "gunicorn 1 worker x 4 threads",
           "roboflow_note": "Roboflow calls went over real HTTP to a local stand-in server implementing the Roboflow API contract, "
                            "because detect.roboflow.com is blocked by this environment's network policy. Live Roboflow inference is untested."}
    (ROOT / "reports" / "e2e_results.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps({"passed": sum(r["status"] == "PASS" for r in RESULTS), "total": len(RESULTS), "perf": perf}, indent=2))


if __name__ == "__main__":
    main()
