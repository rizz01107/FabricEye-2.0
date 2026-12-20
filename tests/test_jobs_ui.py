"""Background inspection jobs (truthful progress), visual assets and UI integrity."""
import io
import json
import re
import time
from pathlib import Path

import pytest

from tests.conftest import ROOT, add_user, inspection_form, login, make_app, requires_trained, sample_image

STATIC = ROOT / "frontend" / "static"


@pytest.fixture
def client(app_env):
    a = make_app(app_env)
    add_user(a)
    c = a.test_client()
    login(c)
    return c


def start(client, img_bytes, name="f.jpg", **form):
    data = inspection_form(**form)
    data["fabric_image"] = (io.BytesIO(img_bytes), name)
    return client.post("/api/inspections", data=data, content_type="multipart/form-data")


def wait(client, url, timeout=60):
    seen, t0 = [], time.time()
    while time.time() - t0 < timeout:
        j = client.get(url).json
        seen.append(j)
        if j["status"] in ("completed", "failed"):
            return j, seen
        time.sleep(0.2)
    raise AssertionError("job did not finish")


def test_api_validation_errors_are_json(client):
    r = client.post("/api/inspections", data=inspection_form(lot_number=""), content_type="multipart/form-data")
    assert r.status_code == 400 and "lot_number" in r.json["errors"] and "fabric_image" in r.json["errors"]


@requires_trained
def test_job_reports_real_stage_states_and_completes(client):
    p, _ = sample_image("test", True, 0)
    r = start(client, p.read_bytes(), p.name)
    assert r.status_code == 202 and re.fullmatch(r"[0-9a-f]{32}", r.json["job_id"])
    j, seen = wait(client, r.json["status_url"])
    assert j["status"] == "completed" and j["inspection_id"] and j["results_url"].endswith(f"/inspections/{j['inspection_id']}")
    st = {s["key"]: s for s in j["stages"]}
    assert list(st) == ["validation", "preprocessing", "roboflow", "yolo", "comparison", "analytics", "quality"]
    assert st["roboflow"]["state"] == "skipped" and "not_configured" in st["roboflow"]["detail"]  # honest: not run
    assert st["yolo"]["state"] == "done" and "detection" in st["yolo"]["detail"]
    for k in ("validation", "preprocessing", "comparison", "analytics", "quality"):
        assert st[k]["state"] == "done" and st[k]["started_at"] <= st[k]["ended_at"]
    assert j["completed_stages"] == j["total_stages"] == 7
    # progress never decreases across polls
    counts = [s["completed_stages"] for s in seen]
    assert counts == sorted(counts)
    # quality stage detail matches the stored decision
    d = client.get(f"/api/inspections/{j['inspection_id']}").json
    assert d["decision"] in st["quality"]["detail"]


def test_invalid_image_fails_at_validation_stage(client):
    r = start(client, b"<?php echo 1; ?>", "evil.jpg")
    assert r.status_code == 202
    j, _ = wait(client, r.json["status_url"])
    st = {s["key"]: s for s in j["stages"]}
    assert j["status"] == "failed" and "not a readable image" in j["error"]
    assert st["validation"]["state"] == "failed"
    assert all(st[k]["state"] == "pending" for k in ("preprocessing", "roboflow", "yolo", "quality"))
    assert j["completed_stages"] == 1


@requires_trained
def test_duplicate_job_points_to_existing(client):
    p, _ = sample_image("test", True, 2)
    j1, _ = wait(client, start(client, p.read_bytes(), p.name).json["status_url"])
    j2, _ = wait(client, start(client, p.read_bytes(), p.name).json["status_url"])
    assert j2["duplicate"] and j2["inspection_id"] == j1["inspection_id"]


def test_job_access_control(app_env, synthetic_png):
    a = make_app(app_env)
    add_user(a, "owner", "OwnerPassword1", role="inspector")
    add_user(a, "other", "OtherPassword1", role="inspector")
    c1 = a.test_client(); login(c1, "owner", "OwnerPassword1")
    url = start(c1, synthetic_png, "s.png").json["status_url"]
    c2 = a.test_client(); login(c2, "other", "OtherPassword1")
    assert c2.get(url).status_code == 404
    assert a.test_client().get(url).status_code == 401
    assert c1.get("/api/jobs/not-a-valid-id").status_code == 404


def test_job_requires_csrf(app_env, synthetic_png):
    a = make_app(app_env, csrf=True)
    add_user(a)
    c = a.test_client()
    from tests.conftest import csrf_token
    tok = csrf_token(c)
    c.post("/login", data={"username": "inspector1", "password": "CorrectHorse42!", "csrf_token": tok})
    data = inspection_form(); data["fabric_image"] = (io.BytesIO(synthetic_png), "s.png")
    assert c.post("/api/inspections", data=data, content_type="multipart/form-data").status_code == 400
    tok = re.search(r'name="csrf_token" value="([^"]+)"', c.get("/inspection/new").get_data(as_text=True)).group(1)
    data = inspection_form(); data["fabric_image"] = (io.BytesIO(synthetic_png), "s.png")
    r = c.post("/api/inspections", data=data, content_type="multipart/form-data", headers={"X-CSRFToken": tok})
    assert r.status_code == 202


# ---------------- assets and UI integrity
def test_asset_inventory_files_exist_and_are_licensed():
    inv = json.loads((STATIC / "assets" / "inventory.json").read_text())
    assert len(inv) >= 10
    for a in inv:
        f = STATIC / a["file"]
        assert f.exists() and f.stat().st_size == a["bytes"] and f.suffix == ".webp"
        assert a["license"].startswith("CC BY") and a["source_url"].startswith("https://universe.roboflow.com/")
        assert "stock" not in a["original_file"].lower()
        assert f.stat().st_size < 400_000  # web-optimised


def test_assets_document_lists_every_file():
    doc = (ROOT / "ASSETS.md").read_text()
    for f in (STATIC / "assets").rglob("*"):
        if f.is_file() and f.suffix in (".webp", ".svg", ".woff2"):
            assert f.name in doc, f"{f.name} missing from ASSETS.md"


def test_all_static_references_in_css_resolve():
    for css in (STATIC / "css").glob("*.css"):
        for ref in re.findall(r'url\("?([^")]+)"?\)', css.read_text()):
            if ref.startswith("data:"):
                continue
            assert (css.parent / ref).resolve().exists(), f"{css.name}: {ref}"


@pytest.mark.parametrize("path", ["/", "/inspection/new", "/history", "/analytics", "/model-performance", "/settings"])
def test_pages_have_no_inline_styles_or_scripts_and_assets_resolve(client, path):
    html = client.get(path).get_data(as_text=True)
    assert ' style="' not in html, "inline style attribute would be blocked by CSP"
    for m in re.finditer(r"<script(?![^>]*\bsrc=)([^>]*)>", html):
        assert 'type="application/json"' in m.group(1)
    for ref in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
        assert client.get(ref).status_code == 200, ref


def test_login_page_assets_and_hero(app_env):
    a = make_app(app_env)
    c = a.test_client()
    html = c.get("/login").get_data(as_text=True)
    assert ' style="' not in html and "Sign in" in html
    for ref in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
        assert c.get(ref).status_code == 200, ref


def test_reduced_motion_supported():
    css = (STATIC / "css" / "animations.css").read_text()
    assert "@media (prefers-reduced-motion: reduce)" in css
    js = (STATIC / "js" / "animations.js").read_text()
    assert "prefers-reduced-motion" in js


def test_inspection_js_never_fabricates_progress():
    js = (STATIC / "js" / "inspection.js").read_text()
    # progress width is computed only from the server's completed_stages/total_stages
    assert "j.completed_stages / j.total_stages" in js
    assert "Math.random" not in js and "setInterval" not in js


@requires_trained
def test_progress_write_failure_does_not_stall_job(client, monkeypatch):
    """A locked database during progress reporting must not stop the inspection."""
    import sqlite3
    from services import job_service
    real = job_service.JobRepository.update_stage
    calls = {"n": 0}

    def flaky(self, jid, key, state, detail):
        calls["n"] += 1
        if key == "analytics" and state == "running":
            raise sqlite3.OperationalError("database is locked")
        return real(self, jid, key, state, detail)
    monkeypatch.setattr(job_service.JobRepository, "update_stage", flaky)
    p, _ = sample_image("test", True, 9)
    j, _ = wait(client, start(client, p.read_bytes(), p.name).json["status_url"])
    assert j["status"] == "completed" and j["inspection_id"]
    assert {s["key"]: s for s in j["stages"]}["analytics"]["state"] == "done"


def test_stalled_job_reported_as_failed(app_env):
    from database.db import connect
    from services.job_service import JobRepository
    a = make_app(app_env); add_user(a)
    c = connect(app_env["DATABASE_PATH"])
    jid = JobRepository(c).create(1)
    c.execute("UPDATE inspection_jobs SET status='running', updated_at=datetime('now', '-10 minutes') WHERE id=?", (jid,))
    cl = a.test_client(); login(cl)
    j = cl.get(f"/api/jobs/{jid}").json
    assert j["status"] == "failed" and j["error"].startswith("stalled")
