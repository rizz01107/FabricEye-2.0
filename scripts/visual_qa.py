"""Browser-based visual QA (headless Chrome via Playwright) against a live gunicorn server.

Checks every page at four viewport sizes for: console errors, failed requests,
broken images, horizontal overflow. Drives the real upload -> live progress ->
result flow and the interactive components. Writes reports/visual_qa.json and
screenshots to reports/screenshots/.

    python scripts/visual_qa.py --db /tmp/fabriceye_e2e/fe.db --storage /tmp/fabriceye_e2e/storage
"""
import argparse
import json
import os
import secrets
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SHOTS = ROOT / "reports" / "screenshots"
PORT = 8833
B = f"http://127.0.0.1:{PORT}"
VIEWPORTS = {"desktop": (1440, 900), "laptop": (1280, 800), "tablet": (820, 1180), "mobile": (390, 844)}
RESULTS = []


def rec(check, ok, detail=""):
    RESULTS.append({"check": check, "status": "PASS" if ok else "FAIL", "detail": str(detail)[:300]})
    print(("PASS " if ok else "FAIL ") + check + (f" - {detail}" if detail and not ok else ""))


def main(db, storage):
    from database.db import connect
    from database.repositories.repos import UserRepository
    c = connect(db)
    pw = secrets.token_urlsafe(14)
    from werkzeug.security import generate_password_hash
    if UserRepository(c).by_username("visualqa"):
        c.execute("UPDATE users SET password_hash=? WHERE username='visualqa'", (generate_password_hash(pw, method="scrypt"),))
    else:
        UserRepository(c).create("visualqa", pw, "Visual QA", "admin")
    c.close()
    env = {**os.environ, "FABRICEYE_DB": db, "FABRICEYE_STORAGE": storage, "FABRICEYE_SECRET_KEY": secrets.token_hex(16),
           "FABRICEYE_BIND": f"127.0.0.1:{PORT}", "FABRICEYE_WORKERS": "2", "ROBOFLOW_API_KEY": "", "PYTHONFAULTHANDLER": "1"}
    srv = subprocess.Popen(["gunicorn", "-c", "gunicorn.conf.py", "app:create_app()"], cwd=ROOT, env=env,
                           stdout=open("/tmp/visualqa_gunicorn.log", "w"), stderr=subprocess.STDOUT, preexec_fn=os.setsid)
    for _ in range(120):
        try:
            requests.get(B + "/api/health", timeout=2); break
        except requests.RequestException:
            time.sleep(0.5)
    SHOTS.mkdir(parents=True, exist_ok=True)
    for f in SHOTS.glob("*.png"):
        f.unlink()
    con = sqlite3.connect(db)
    iid = con.execute("SELECT id FROM inspections WHERE status='completed' AND id IN (SELECT inspection_id FROM detection_results WHERE kind='fused') ORDER BY id LIMIT 1").fetchone()[0]
    dis = con.execute("SELECT i.id FROM inspections i JOIN rolls r ON r.id=i.roll_id WHERE r.roll_number='R-005'").fetchone()[0]
    pages = {"login": "/login", "dashboard": "/", "new_inspection": "/inspection/new", "results": f"/inspections/{iid}",
             "compare_models": f"/inspections/{dis}/inspect", "history": "/history", "analytics": "/analytics",
             "model_performance": "/model-performance", "settings": "/settings", "not_found": "/inspections/999999"}
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            for vp, (w, h) in VIEWPORTS.items():
                ctx = br.new_context(viewport={"width": w, "height": h})
                pg = ctx.new_page()
                errors, failed = [], []
                pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 and "/inspections/999999" not in r.url else None)
                pg.goto(B + "/login"); pg.wait_for_timeout(500)
                pg.screenshot(path=str(SHOTS / f"{vp}_login.png"), full_page=vp != "desktop")
                pg.fill("#username", "visualqa"); pg.fill("#password", pw); pg.click("button[type=submit]")
                pg.wait_for_url(B + "/")
                for name, path in pages.items():
                    if name == "login":
                        continue
                    errors.clear(); failed.clear()
                    pg.goto(B + path); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(2000)
                    broken = pg.evaluate("[...document.images].filter(i => i.complete && i.naturalWidth === 0 && i.getAttribute('src')).map(i => i.src)")
                    overflow = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    # the 404 page's own document status is logged by the browser; that is the expected response
                    errs = [e for e in errors if not (name == "not_found" and "404" in e)]
                    rec(f"{vp} {name}: no console errors", not errs, errs)
                    rec(f"{vp} {name}: no failed requests", not failed, failed)
                    rec(f"{vp} {name}: no broken images", not broken, broken)
                    rec(f"{vp} {name}: no horizontal overflow", overflow <= 1, f"{overflow}px")
                    if vp in ("desktop", "mobile") or name in ("dashboard", "results"):
                        pg.screenshot(path=str(SHOTS / f"{vp}_{name}.png"), full_page=True)
                ctx.close()

            # ---------- interactive flow at desktop size ----------
            ctx = br.new_context(viewport={"width": 1440, "height": 900})
            pg = ctx.new_page()
            errors = []
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.goto(B + "/login"); pg.fill("#username", "visualqa"); pg.fill("#password", pw); pg.click("button[type=submit]"); pg.wait_for_url(B + "/")
            # counters reach the real value
            pg.wait_for_timeout(1600)
            total_db = con.execute("SELECT COUNT(*) FROM inspections WHERE status='completed'").fetchone()[0]
            shown = pg.inner_text(".fe-stat-value[data-count]").strip()
            rec("dashboard counter animates to the database value", shown == str(total_db), f"shown {shown}, db {total_db}")
            # theme toggle
            pg.click("#themeToggle"); pg.wait_for_timeout(400)
            rec("theme toggle switches to light", pg.get_attribute("html", "data-bs-theme") == "light")
            pg.screenshot(path=str(SHOTS / "desktop_dashboard_light.png"), full_page=True)
            pg.reload(); rec("theme persists after reload", pg.get_attribute("html", "data-bs-theme") == "light")
            pg.click("#themeToggle"); pg.wait_for_timeout(300)
            # sidebar collapse
            pg.click("[data-fe-sidebar]"); pg.wait_for_timeout(400)
            rec("sidebar collapses", pg.evaluate("document.body.classList.contains('fe-collapsed')"))
            pg.click("[data-fe-sidebar]"); pg.wait_for_timeout(300)
            # user dropdown
            pg.click(".fe-topbar .dropdown > button"); pg.wait_for_timeout(300)
            rec("user dropdown opens", pg.is_visible(".fe-topbar .dropdown-menu"))
            pg.keyboard.press("Escape")
            # live inspection with a real test image
            labels = sorted((ROOT / "datasets/test/labels").glob("*.txt"))
            img = next(ROOT / "datasets/test/images" / (l.stem + ".jpg") for l in labels[40:] if l.read_text().strip())
            pg.goto(B + "/inspection/new")
            pg.fill("#lot_number", "VQA-LOT"); pg.fill("#roll_number", f"VQA-{secrets.token_hex(2)}")
            pg.set_input_files("#fabric_image", str(img))
            pg.wait_for_timeout(300)
            rec("upload preview shows the selected image", pg.is_visible("#dropThumb"))
            pg.click("#submitBtn")
            pg.wait_for_selector("#livePanel:not(.d-none)", timeout=10000)
            scanning_seen = pg.evaluate("document.getElementById('scanWrap').classList.contains('scanning')")
            pg.wait_for_timeout(250)
            pg.screenshot(path=str(SHOTS / "desktop_live_inspection_running.png"), full_page=False)
            try:
                pg.wait_for_selector("#liveResult:not(.d-none)", timeout=60000)
            except Exception:
                try:
                    lk = sqlite3.connect(db, timeout=1); lk.execute("BEGIN IMMEDIATE"); lk.execute("ROLLBACK"); print("DB NOT LOCKED")
                except sqlite3.OperationalError as e:
                    print("DB LOCKED:", e)
                for pid in subprocess.check_output(["pgrep", "-P", str(srv.pid)]).split():
                    os.kill(int(pid), signal.SIGUSR2)
                time.sleep(2)
                raise
            pg.wait_for_timeout(1500)
            pg.screenshot(path=str(SHOTS / "desktop_live_inspection_done.png"), full_page=True)
            rec("scan animation runs while job is running", scanning_seen)
            rec("scan animation stops when job completes", not pg.evaluate("document.getElementById('scanWrap').classList.contains('scanning')"))
            states = pg.eval_on_selector_all("#stageList .fe-stage", "els => els.map(e => e.className.replace('fe-stage ', ''))")
            rec("all 7 stages reach a terminal state", len(states) == 7 and all(s in ("done", "skipped", "failed") for s in states), states)
            rec("Roboflow stage honestly shown as skipped (not configured)", states[2] == "skipped", states)
            rec("progress shows 7 of 7", "7 of 7" in pg.inner_text("#livePct"), pg.inner_text("#livePct"))
            link = pg.get_attribute("[data-r=link]", "href")
            new_id = int(link.rsplit("/", 1)[1])
            n_fused = con.execute("SELECT COUNT(*) FROM detection_results WHERE inspection_id=? AND kind='fused'", (new_id,)).fetchone()[0]
            n_drawn = pg.eval_on_selector_all("#scanBoxes rect", "e => e.length")
            rec("boxes drawn on the live image equal saved fused detections", n_drawn == n_fused, f"drawn {n_drawn}, saved {n_fused}")
            dec_db = con.execute("SELECT decision FROM inspections WHERE id=?", (new_id,)).fetchone()[0]
            rec("live verdict equals stored decision", pg.inner_text("[data-r=decision]").strip() == dec_db, dec_db)
            # viewer interactions on the results page
            pg.goto(B + link); pg.wait_for_timeout(900)
            for v in ("original", "roboflow", "yolo", "heatmap", "compare", "fused"):
                pg.click(f'[data-viewer="resViewer"] [data-view="{v}"]'); pg.wait_for_timeout(450)
                if v == "yolo":
                    n = pg.eval_on_selector_all("#resViewer [data-layer=base] svg rect", "e => e.length")
                    raw = con.execute("SELECT COUNT(*) FROM detection_results WHERE inspection_id=? AND kind='raw' AND model_source='yolo'", (new_id,)).fetchone()[0]
                    rec("viewer YOLO tab shows exactly the saved YOLO boxes", n == raw, f"{n} vs {raw}")
                if v == "compare":
                    rec("compare slider visible in compare mode", pg.is_visible("#resViewer .fe-compare-range"))
                    pg.fill("#resViewer .fe-compare-range", "25"); pg.wait_for_timeout(200)
                    pg.screenshot(path=str(SHOTS / "desktop_viewer_compare.png"))
            pg.click('#resViewer [data-zoom="in"]'); pg.click('#resViewer [data-zoom="in"]'); pg.wait_for_timeout(300)
            rec("viewer zoom in works", pg.inner_text("#resViewer .fe-zoom-label") == "196%", pg.inner_text("#resViewer .fe-zoom-label"))
            pg.click('#resViewer [data-zoom="reset"]')
            rec("viewer zoom reset works", pg.inner_text("#resViewer .fe-zoom-label") == "100%")
            # report download controls
            pg.click("text=PDF report"); pg.wait_for_timeout(300)
            with pg.expect_download() as dl:
                pg.click("text=Generate and download new report")
            d = dl.value
            pdfp = Path("/tmp/vqa_report.pdf"); d.save_as(pdfp)
            rec("report download produces a PDF", pdfp.read_bytes()[:5] == b"%PDF-", d.suggested_filename)
            # review modal
            if dec_db == "REVIEW":
                pg.click("text=Record review"); pg.wait_for_timeout(500)
                rec("review confirmation modal opens", pg.is_visible("#confirmModal"))
                pg.click("#confirmModal [data-confirm-ok]"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
                rec("review recorded via modal + toast shown", pg.locator(".toast").count() > 0 or "reviewed by a person" in pg.content())
            # history toggle + live search
            pg.goto(B + "/history")
            pg.click('[data-view-mode="cards"]'); pg.wait_for_timeout(300)
            rec("history cards view toggle", pg.is_visible("#historyCards") and not pg.is_visible("#historyTable"))
            pg.click('[data-view-mode="table"]')
            pg.fill("#liveSearch", "vqa-lot"); pg.wait_for_timeout(200)
            vis = pg.eval_on_selector_all("#historyTable tbody tr", "rs => rs.filter(r => !r.classList.contains('d-none')).length")
            rec("history live search filters rows", vis >= 1 and vis < pg.eval_on_selector_all("#historyTable tbody tr", "rs => rs.length"), vis)
            # settings modal
            pg.goto(B + "/settings"); pg.click("text=Add user"); pg.wait_for_timeout(400)
            rec("settings add-user modal opens", pg.is_visible("#userModal"))
            pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            # keyboard focus visibility
            pg.goto(B + "/"); pg.keyboard.press("Tab"); pg.keyboard.press("Tab")
            outline = pg.evaluate("getComputedStyle(document.activeElement).outlineStyle")
            rec("keyboard focus is visible", outline not in ("none", ""), outline)
            rec("no console errors during interactions", not errors, errors)
            ctx.close()
            # reduced motion
            ctx = br.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
            pg = ctx.new_page()
            pg.goto(B + "/login"); pg.fill("#username", "visualqa"); pg.fill("#password", pw); pg.click("button[type=submit]"); pg.wait_for_url(B + "/")
            pg.wait_for_timeout(200)
            dur = pg.evaluate("getComputedStyle(document.querySelector('.fe-hero-art')).animationDuration")
            shown = pg.inner_text(".fe-stat-value[data-count]").strip()
            total_db = con.execute("SELECT COUNT(*) FROM inspections WHERE status='completed'").fetchone()[0]
            rec("reduced motion disables decorative animation", dur in ("1e-06s", "0s", "0.001ms", "1e-6s") or float(dur.rstrip("ms")) < 0.01, dur)
            rec("reduced motion shows final counter value immediately", shown == str(total_db), shown)
            ctx.close()
            br.close()
    finally:
        os.killpg(os.getpgid(srv.pid), signal.SIGTERM)
    out = {"results": RESULTS, "summary": {"PASS": sum(r["status"] == "PASS" for r in RESULTS), "FAIL": sum(r["status"] == "FAIL" for r in RESULTS)},
           "viewports": VIEWPORTS, "browser": "Google Chrome (headless) via Playwright"}
    (ROOT / "reports" / "visual_qa.json").write_text(json.dumps(out, indent=2))
    print(out["summary"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); ap.add_argument("--storage", required=True)
    a = ap.parse_args(); main(a.db, a.storage)
