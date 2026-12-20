"""Environment and dependency verification (QA section A). -> reports/env_check.json"""
import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PKGS = ["flask", "flask_wtf", "werkzeug", "requests", "numpy", "cv2", "PIL", "skimage", "sklearn", "joblib", "imagehash",
        "torch", "torchvision", "ultralytics", "fpdf", "yaml", "matplotlib", "pypdf", "gunicorn", "dotenv"]
FILES = ["app.py", "config.py", "requirements.txt", ".env.example", "models/weights/best.pt", "models/weights/last.pt",
         "models/weights/model_metadata.json", "models/weights/calibration.json", "models/weights/evaluation.json",
         "models/weights/anomaly_iforest.joblib", "ai_engine/quality_profiles.json", "datasets/fabriceye.yaml",
         "frontend/static/vendor/bootstrap.min.css", "frontend/static/vendor/chart.umd.min.js"]


def main():
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "status": "PASS" if ok else ("WARN" if ok is None else "FAIL"), "detail": detail})

    add("Python version", sys.version_info >= (3, 10), sys.version.split()[0])
    for p in PKGS:
        try:
            m = importlib.import_module(p)
            add(f"package {p}", True, getattr(m, "__version__", "installed"))
        except Exception as e:
            add(f"package {p}", False, str(e))
    r = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    add("pip check (dependency conflicts)", r.returncode == 0, (r.stdout or r.stderr).strip()[:500])
    import torch
    add("GPU / CUDA available", None if not torch.cuda.is_available() else True,
        f"cuda={torch.cuda.is_available()} (torch {torch.__version__}); CPU-only environment")
    t = torch.randn(64, 64) @ torch.randn(64, 64)
    add("CPU fallback (torch matmul on CPU)", bool(torch.isfinite(t).all()), "ok")
    du = shutil.disk_usage(ROOT)
    add("Disk space", du.free > 5e9, f"{du.free / 1e9:.1f} GB free")
    mem = dict(l.split(":") for l in open("/proc/meminfo").read().splitlines() if ":" in l)
    avail = int(mem["MemAvailable"].split()[0]) / 1e6
    add("Available memory", avail > 2, f"{avail:.1f} GB available")
    from config import Config
    add("Environment: FABRICEYE_SECRET_KEY", None if not os.getenv("FABRICEYE_SECRET_KEY") else True,
        "set" if os.getenv("FABRICEYE_SECRET_KEY") else "not set (random key per start; set in production)")
    add("Environment: Roboflow variables", None if not (Config.ROBOFLOW_API_KEY and Config.ROBOFLOW_MODEL_ID) else True,
        "configured" if Config.ROBOFLOW_API_KEY else "not configured (Model A disabled; app flags REVIEW)")
    for f in FILES:
        add(f"file {f}", (ROOT / f).exists(), "present" if (ROOT / f).exists() else "missing")
    from app import create_app
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        a = create_app({"DATABASE_PATH": Path(d) / "x.db", "STORAGE_DIR": Path(d) / "s", "TESTING": True})
        r = a.test_client().get("/api/health")
        add("Application startup (factory + /api/health)", r.status_code == 200, r.json)
    out = {"checks": checks, "summary": {s: sum(c["status"] == s for c in checks) for s in ("PASS", "WARN", "FAIL")}}
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "env_check.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps(out["summary"]))


if __name__ == "__main__":
    main()
