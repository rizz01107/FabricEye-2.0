"""Flask routes, authentication, validation, security, persistence and the
end-to-end inspection workflow (real custom YOLO weights)."""
import io
import json
import re
from datetime import date, timedelta

import pytest

from config import Config
from models.model_registry import ModelRegistry
from models.roboflow_client import RoboflowClient
from tests.conftest import (ROOT, add_user, csrf_token, inspection_form, login, make_app, requires_trained,
                            sample_image)
from tests.test_models import FakeResp, FakeSession

PROTECTED = ["/", "/inspection/new", "/history", "/analytics", "/model-performance", "/settings", "/inspections/1",
             "/inspections/1/inspect", "/reports/1", "/media/originals/" + "0" * 32 + ".jpg"]


@pytest.fixture
def app(app_env):
    a = make_app(app_env)
    add_user(a)
    return a


@pytest.fixture
def client(app):
    c = app.test_client()
    assert login(c).status_code == 302
    return c


def upload(client, img_bytes, name="fabric.jpg", **form):
    data = inspection_form(**form)
    data["fabric_image"] = (io.BytesIO(img_bytes), name)
    return client.post("/inspection/new", data=data, content_type="multipart/form-data", follow_redirects=False)


# ---------------- auth
def test_login_page_renders(app):
    r = app.test_client().get("/login")
    assert r.status_code == 200 and b"Sign in" in r.data


@pytest.mark.parametrize("path", PROTECTED)
def test_protected_routes_redirect_to_login(app, path):
    r = app.test_client().get(path)
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_api_requires_auth_json(app):
    r = app.test_client().get("/api/inspections/1")
    assert r.status_code == 401 and r.json["error"] == "authentication required"


def test_login_wrong_password(app):
    r = login(app.test_client(), password="nope")
    assert r.status_code == 401 and b"Invalid username or password" in r.data


def test_sql_injection_in_login_fails(app):
    r = app.test_client().post("/login", data={"username": "' OR '1'='1' --", "password": "' OR '1'='1"})
    assert r.status_code == 401


def test_login_throttle(app):
    c = app.test_client()
    for _ in range(5):
        login(c, password="bad")
    r = login(c)  # correct password but locked
    assert b"Too many failed attempts" in r.data


def test_logout_requires_post_and_clears_session(client):
    assert client.get("/logout").status_code == 405
    r = client.post("/logout")
    assert r.status_code == 302
    assert client.get("/").status_code == 302


def test_open_redirect_blocked(app):
    c = app.test_client()
    r = c.post("/login?next=//evil.example.com", data={"username": "inspector1", "password": "CorrectHorse42!"})
    assert r.headers["Location"] == "/"


def test_session_cookie_flags_and_expiry(app):
    c = app.test_client()
    r = login(c)
    ck = r.headers.get("Set-Cookie", "")
    assert "HttpOnly" in ck and "SameSite=Lax" in ck and "Expires=" in ck
    assert app.permanent_session_lifetime.total_seconds() == Config.PERMANENT_SESSION_LIFETIME


def test_expired_or_tampered_session_rejected(app):
    c = app.test_client()
    c.set_cookie("session", "tampered.value.signature")
    assert c.get("/").status_code == 302


# ---------------- CSRF
def test_csrf_enforced(app_env):
    a = make_app(app_env, csrf=True)
    add_user(a)
    c = a.test_client()
    r = c.post("/login", data={"username": "inspector1", "password": "CorrectHorse42!"})
    assert r.status_code == 400  # no token
    tok = csrf_token(c)
    r = c.post("/login", data={"username": "inspector1", "password": "CorrectHorse42!", "csrf_token": tok})
    assert r.status_code == 302
    r = c.post("/settings", data={"action": "inspection", "fusion_method": "nms"})
    assert r.status_code == 400


# ---------------- pages
@pytest.mark.parametrize("path", ["/", "/inspection/new", "/history", "/analytics", "/analytics?days=7",
                                  "/model-performance", "/settings"])
def test_pages_render(client, path):
    r = client.get(path)
    assert r.status_code == 200 and b"FabricEye" in r.data


def test_empty_states(client):
    assert b"No inspections yet" in client.get("/").data
    assert b"No inspections match" in client.get("/history").data


def test_security_headers(client):
    r = client.get("/")
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp and "frame-ancestors 'none'" in csp
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"


def test_no_inline_scripts_in_pages(client):
    for path in ["/", "/inspection/new", "/history", "/analytics", "/model-performance", "/settings"]:
        html = client.get(path).get_data(as_text=True)
        for m in re.finditer(r"<script(?![^>]*\bsrc=)([^>]*)>", html):
            assert 'type="application/json"' in m.group(1), f"inline executable script on {path}"


def test_debug_off_and_no_traceback(app, client):
    assert not app.debug
    r = client.get("/inspections/999999")
    assert r.status_code == 404 and b"Traceback" not in r.data


def test_api_key_never_exposed(app_env):
    env = dict(app_env, ROBOFLOW_API_KEY="SECRET-KEY-123456", ROBOFLOW_MODEL_ID="m", ROBOFLOW_MODEL_VERSION="1")
    a = make_app(env); add_user(a)
    c = a.test_client(); login(c)
    for path in ["/", "/settings", "/model-performance", "/inspection/new", "/api/health"]:
        assert b"SECRET-KEY-123456" not in c.get(path).data


def test_health(app):
    r = app.test_client().get("/api/health")
    assert r.status_code == 200 and r.json["database"] is True and "roboflow_configured" in r.json


# ---------------- input validation
def test_form_validation_errors(client, fabric_jpeg_bytes):
    future = (date.today() + timedelta(days=3)).isoformat()
    r = upload(client, fabric_jpeg_bytes, lot_number="", inspection_date=future, fabric_type="velvet",
               roll_number="R1;DROP", px_per_mm="-5")
    html = r.get_data(as_text=True)
    assert r.status_code == 400
    for msg in ("Lot number is required", "cannot be in the future", "Select a fabric type", "may contain letters",
                "Scale must be"):
        assert msg in html


def test_missing_file(client):
    r = client.post("/inspection/new", data=inspection_form(), content_type="multipart/form-data")
    assert r.status_code == 400 and b"Choose a fabric image" in r.data


@pytest.mark.parametrize("payload,name,msg", [
    (b"<?php echo 1; ?>", "evil.php", b"Unsupported file type"),
    (b"<?php echo 1; ?>", "evil.jpg", b"not a readable image"),
    (b"GIF89a", "x.gif", b"Unsupported file type"),
])
def test_insecure_uploads_rejected(client, payload, name, msg):
    r = upload(client, payload, name)
    assert r.status_code == 400 and msg in r.data


def test_upload_too_large(app_env):
    a = make_app(dict(app_env, MAX_CONTENT_LENGTH=1024)); add_user(a)
    c = a.test_client(); login(c)
    r = upload(c, b"\xff" * 5000)
    assert r.status_code == 413


def test_path_traversal_blocked(client):
    for p in ["/media/../config.py", "/media/originals/../../app.py", "/media/originals/..%2f..%2fapp.py",
              "/media/reports/x.pdf", "/media/originals/abc.jpg"]:
        assert client.get(p).status_code == 404


def test_filename_not_used_for_storage(client, app, fabric_jpeg_bytes):
    r = upload(client, fabric_jpeg_bytes, "../../../../etc/passwd.jpg")
    assert r.status_code in (302, 400)
    stored = list((app.config["STORAGE_DIR"] / "originals").glob("*"))
    assert all(re.fullmatch(r"[0-9a-f]{32}\.jpg", p.name) for p in stored)
    assert not (ROOT / "etc").exists()


def test_settings_admin_only(app):
    from tests.conftest import add_user as au
    au(app, "viewer", "ViewerPass123", role="inspector")
    c = app.test_client(); login(c, "viewer", "ViewerPass123")
    assert c.get("/settings").status_code == 200
    assert c.post("/settings", data={"action": "inspection", "fusion_method": "nms"}).status_code == 403


def test_settings_update_and_validation(client, app):
    r = client.post("/settings", data={"action": "inspection", "default_px_per_mm": "4.5", "fusion_method": "nms"}, follow_redirects=True)
    assert b"Inspection settings saved" in r.data
    r = client.post("/settings", data={"action": "profile", "profile": "general", "pass_qi": "50", "reject_qi": "60",
                                       "max_defect_area_fraction": "0.3"}, follow_redirects=True)
    assert b"Invalid thresholds" in r.data
    r = client.post("/settings", data={"action": "profile", "profile": "general", "pass_qi": "85", "reject_qi": "60",
                                       "max_defect_area_fraction": "0.3", "reject_on_critical": "on"}, follow_redirects=True)
    assert b"updated" in r.data
    assert json.loads(app.config["QUALITY_PROFILES"].read_text())["profiles"]["general"]["pass_qi"] == 85
    r = client.post("/settings", data={"action": "user", "new_username": "newbie", "new_password": "short"}, follow_redirects=True)
    assert b"at least 10" in r.data


# ---------------- inspection workflow (real model)
def roboflow_stub(payload_fn):
    """Stub of the Roboflow HTTP API (the real host is unreachable here): returns
    predictions computed by payload_fn(image_bytes)."""
    class S(FakeSession):
        def post(self, url, **kw):
            import base64
            self.calls.append((url, kw))
            return FakeResp(200, payload_fn(base64.b64decode(kw["data"])))
    return RoboflowClient("stub-key-0000000000", "stub-model", "1", "https://detect.roboflow.com", session=S([]))


@requires_trained
def test_e2e_inspection_with_defects_real_yolo(client, app):
    p, _ = sample_image("test", True, 0)
    r = upload(client, p.read_bytes(), p.name)
    assert r.status_code == 302, r.data[:500]
    iid = int(r.headers["Location"].rsplit("/", 1)[1])
    res = client.get(f"/inspections/{iid}")
    assert res.status_code == 200
    data = client.get(f"/api/inspections/{iid}").json
    assert data["status"] == "completed" and data["yolo_status"] == "ok"
    assert data["roboflow_status"] == "not_configured"
    assert data["decision"] == "REVIEW"  # one model missing -> human review
    assert any(p["model_source"] == "yolo" and p["status"] == "ok" for p in data["model_predictions"])
    for sub in ("annotated_path", "heatmap_path", "original_path"):
        assert client.get(f"/media/{data[sub]}").status_code == 200
    assert client.get(f"/inspections/{iid}/inspect").status_code == 200
    # PDF
    r = client.post(f"/inspections/{iid}/report")
    assert r.status_code == 302
    pdf = client.get(r.headers["Location"])
    assert pdf.status_code == 200 and pdf.data[:5] == b"%PDF-" and pdf.mimetype == "application/pdf"
    # history and dashboard reflect it
    assert data["inspection_code"].encode() in client.get("/history").data
    assert b"Pending reviews" in client.get("/").data


@requires_trained
def test_duplicate_upload_returns_existing(client):
    p, _ = sample_image("test", True, 3)
    r1 = upload(client, p.read_bytes(), p.name)
    r2 = upload(client, p.read_bytes(), p.name)
    assert r1.headers["Location"] == r2.headers["Location"]


@requires_trained
def test_xss_in_notes_escaped(client):
    p, _ = sample_image("test", True, 4)
    r = upload(client, p.read_bytes(), p.name, notes="<script>alert(1)</script>", inspector_name="<img src=x onerror=alert(1)>")
    iid = int(r.headers["Location"].rsplit("/", 1)[1])
    html = client.get(f"/inspections/{iid}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "<img src=x onerror" not in html


@requires_trained
def test_review_resolution(client):
    p, _ = sample_image("test", True, 5)
    iid = int(upload(client, p.read_bytes(), p.name).headers["Location"].rsplit("/", 1)[1])
    r = client.post(f"/inspections/{iid}/review", data={"outcome": "PASS", "review_note": "checked"}, follow_redirects=True)
    assert b"Review recorded" in r.data
    assert client.post(f"/inspections/{iid}/review", data={"outcome": "MAYBE"}).status_code == 400


@requires_trained
def test_e2e_dual_model_agreement_via_stub(app_env):
    """Both models run; stub Roboflow returns the custom model's own boxes -> full agreement."""
    from models.yolo_detector import YoloDetector
    import cv2, numpy as np
    y = YoloDetector.from_config(Config)

    def payload(jpeg):
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        r = y.predict(img, "stub")
        return {"predictions": [{"x": (d.x1 + d.x2) / 2, "y": (d.y1 + d.y2) / 2, "width": d.width, "height": d.height,
                                 "confidence": d.confidence, "class": d.class_name} for d in r.detections]}
    reg = ModelRegistry(Config, roboflow=roboflow_stub(payload), yolo=y)
    a = make_app(app_env, registry=reg); add_user(a)
    c = a.test_client(); login(c)
    p, _ = sample_image("test", True, 6)
    iid = int(upload(c, p.read_bytes(), p.name).headers["Location"].rsplit("/", 1)[1])
    d = c.get(f"/api/inspections/{iid}").json
    assert d["roboflow_status"] == "ok" and d["yolo_status"] == "ok"
    a_ = d["quality"]["analysis"]
    assert a_["comparison"]["agreement_score"] == 1.0
    assert not a_["disagreement"]["significant"]


@requires_trained
def test_e2e_dual_model_disagreement_via_stub(app_env):
    """Stub Roboflow reports a different class at the custom model's locations -> REVIEW with conflicts."""
    from models.yolo_detector import YoloDetector
    import cv2, numpy as np
    y = YoloDetector.from_config(Config)

    def payload(jpeg):
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        r = y.predict(img, "stub")
        other = lambda n: "knot" if n != "knot" else "hole"
        preds = [{"x": (d.x1 + d.x2) / 2, "y": (d.y1 + d.y2) / 2, "width": d.width, "height": d.height,
                  "confidence": 0.9, "class": other(d.class_name)} for d in r.detections]
        return {"predictions": preds or [{"x": 50, "y": 50, "width": 30, "height": 30, "confidence": 0.9, "class": "hole"}]}
    reg = ModelRegistry(Config, roboflow=roboflow_stub(payload), yolo=y)
    a = make_app(app_env, registry=reg); add_user(a)
    c = a.test_client(); login(c)
    # pick a test image on which the custom model actually detects something
    for i in range(7, 60):
        p, _ = sample_image("test", True, i)
        if y.predict(cv2.imread(str(p)), "probe").detections:
            break
    iid = int(upload(c, p.read_bytes(), p.name).headers["Location"].rsplit("/", 1)[1])
    d = c.get(f"/api/inspections/{iid}").json
    assert d["decision"] == "REVIEW"
    assert d["quality"]["analysis"]["disagreement"]["significant"]
    raw = [x for x in d["detections"] if x["kind"] == "raw"]
    assert {x["model_source"] for x in raw} == {"roboflow", "yolo"}  # provenance preserved


@requires_trained
def test_e2e_no_defect_image(client):
    import cv2, numpy as np
    p, _ = sample_image("test", False, 0)
    r = upload(client, p.read_bytes(), p.name)
    iid = int(r.headers["Location"].rsplit("/", 1)[1])
    html = client.get(f"/inspections/{iid}").get_data(as_text=True)
    d = client.get(f"/api/inspections/{iid}").json
    assert d["status"] == "completed"
    if not [x for x in d["detections"] if x["kind"] == "fused"]:
        assert "not proof" in html


def test_both_models_fail_is_review(app_env, fabric_jpeg_bytes, tmp_path):
    """Custom model missing and Roboflow unreachable: inspection still completes as REVIEW."""
    import requests
    from models.yolo_detector import YoloDetector
    rf = RoboflowClient("k" * 20, "m", "1", "https://detect.roboflow.com", max_retries=0,
                        session=FakeSession([requests.ConnectionError("down")]))
    y = YoloDetector(tmp_path / "missing.pt", None, None)
    a = make_app(app_env, registry=ModelRegistry(Config, roboflow=rf, yolo=y)); add_user(a)
    c = a.test_client(); login(c)
    r = upload(c, fabric_jpeg_bytes)
    iid = int(r.headers["Location"].rsplit("/", 1)[1])
    d = c.get(f"/api/inspections/{iid}").json
    assert d["decision"] == "REVIEW" and d["roboflow_status"] == "unavailable" and d["yolo_status"] == "unavailable"
    assert "no detection model" in d["quality"]["explanation"][0]


@requires_trained
def test_persistence_after_restart(app_env):
    a = make_app(app_env); add_user(a)
    c = a.test_client(); login(c)
    p, _ = sample_image("test", True, 8)
    iid = int(upload(c, p.read_bytes(), p.name).headers["Location"].rsplit("/", 1)[1])
    code = c.get(f"/api/inspections/{iid}").json["inspection_code"]
    a2 = make_app(app_env)  # new app instance, same database file
    c2 = a2.test_client(); login(c2)
    d = c2.get(f"/api/inspections/{iid}").json
    assert d["inspection_code"] == code and d["status"] == "completed"
