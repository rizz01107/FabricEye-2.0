import io
import json
import re
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.schema import Detection  # noqa: E402

WEIGHTS = ROOT / "models" / "weights" / "best.pt"
META = ROOT / "models" / "weights" / "model_metadata.json"


def trained_available():
    if not (WEIGHTS.exists() and META.exists()):
        return False
    import hashlib
    return hashlib.sha256(WEIGHTS.read_bytes()).hexdigest() == json.loads(META.read_text()).get("weights_sha256")


requires_trained = pytest.mark.skipif(not trained_available(), reason="BLOCKED: trained weights not available yet")


def det(cls_id, x1, y1, x2, y2, conf=0.8, src="yolo", name=None):
    from training.class_mapping import UNIFIED_CLASSES
    return Detection(cls_id, name or (UNIFIED_CLASSES[cls_id] if cls_id is not None else "unmapped:x"), conf,
                     x1, y1, x2, y2, src, f"{src}-v", "img1", original_class=name or "")


def sample_image(split="test", with_defect=True, idx=0):
    labels = sorted((ROOT / "datasets" / split / "labels").glob("*.txt"))
    pick = [l for l in labels if bool(l.read_text().strip()) == with_defect]
    lp = pick[idx % len(pick)]
    return ROOT / "datasets" / split / "images" / (lp.stem + ".jpg"), lp


@pytest.fixture
def fabric_jpeg_bytes():
    p, _ = sample_image("test", True, 0)
    return p.read_bytes()


@pytest.fixture
def synthetic_png():
    rng = np.random.default_rng(0)
    img = (rng.normal(128, 20, (300, 400, 3))).clip(0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".png", img)
    return buf.tobytes()


@pytest.fixture
def app_env(tmp_path):
    """Isolated app: temp DB, temp storage, temp copy of quality profiles."""
    prof = tmp_path / "quality_profiles.json"
    shutil.copy2(ROOT / "ai_engine" / "quality_profiles.json", prof)
    return {"DATABASE_PATH": tmp_path / "test.db", "STORAGE_DIR": tmp_path / "storage", "TESTING": True,
            "SECRET_KEY": "test-secret-key-not-for-production", "SECRET_KEY_FROM_ENV": True,
            "QUALITY_PROFILES": prof, "ROBOFLOW_API_KEY": "", "ROBOFLOW_MODEL_ID": "", "ROBOFLOW_MODEL_VERSION": ""}


def make_app(env, csrf=False, registry=None):
    from app import create_app
    over = dict(env)
    over["WTF_CSRF_ENABLED"] = csrf
    return create_app(over, registry=registry)


def add_user(app, username="inspector1", password="CorrectHorse42!", role="admin"):
    from database.db import connect
    from database.repositories.repos import UserRepository
    c = connect(app.config["DATABASE_PATH"])
    UserRepository(c).create(username, password, "Test Inspector", role)
    c.close()
    return username, password


def login(client, username="inspector1", password="CorrectHorse42!"):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def csrf_token(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else None


def inspection_form(**over):
    from datetime import date
    f = {"lot_number": "LOT-001", "roll_number": "R-01", "fabric_type": "general", "fabric_composition": "100% cotton",
         "fabric_color": "indigo", "production_batch": "B7", "inspector_name": "QA Tester",
         "inspection_date": date.today().isoformat(), "notes": "automated test"}
    f.update(over)
    return f
