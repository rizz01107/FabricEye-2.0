"""Central configuration. Every secret comes from the environment (.env)."""
import os
import secrets
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).with_name(".env"))
except ImportError:  # dotenv is optional at runtime
    pass

BASE_DIR = Path(__file__).resolve().parent


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


class Config:
    # --- Flask / security
    SECRET_KEY = os.getenv("FABRICEYE_SECRET_KEY") or secrets.token_hex(32)
    SECRET_KEY_FROM_ENV = bool(os.getenv("FABRICEYE_SECRET_KEY"))
    DEBUG = _bool("FABRICEYE_DEBUG", False)
    TESTING = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("FABRICEYE_SECURE_COOKIES", False)  # set true behind HTTPS
    PERMANENT_SESSION_LIFETIME = int(os.getenv("FABRICEYE_SESSION_MINUTES", "120")) * 60
    WTF_CSRF_TIME_LIMIT = None
    MAX_CONTENT_LENGTH = int(os.getenv("FABRICEYE_MAX_UPLOAD_MB", "15")) * 1024 * 1024
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "bmp", "tif", "tiff"}
    MIN_IMAGE_SIDE = 64
    MAX_IMAGE_SIDE = 12000

    # --- storage
    DATABASE_PATH = Path(os.getenv("FABRICEYE_DB", BASE_DIR / "database" / "fabriceye.db"))
    STORAGE_DIR = Path(os.getenv("FABRICEYE_STORAGE", BASE_DIR / "storage"))

    # --- Model B: custom YOLO
    YOLO_WEIGHTS = Path(os.getenv("FABRICEYE_YOLO_WEIGHTS", BASE_DIR / "models" / "weights" / "best.pt"))
    YOLO_METADATA = BASE_DIR / "models" / "weights" / "model_metadata.json"
    YOLO_CALIBRATION = BASE_DIR / "models" / "weights" / "calibration.json"
    YOLO_IMGSZ = int(os.getenv("FABRICEYE_YOLO_IMGSZ", "416"))
    YOLO_DEVICE = os.getenv("FABRICEYE_YOLO_DEVICE", "cpu")

    # --- Model A: Roboflow hosted inference
    ROBOFLOW_API_KEY = os.getenv("ROBOFLOW_API_KEY", "")
    ROBOFLOW_MODEL_ID = os.getenv("ROBOFLOW_MODEL_ID", "")          # e.g. "fabric-defect-abc12"
    ROBOFLOW_MODEL_VERSION = os.getenv("ROBOFLOW_MODEL_VERSION", "")  # e.g. "3"
    ROBOFLOW_API_URL = os.getenv("ROBOFLOW_API_URL", "https://detect.roboflow.com")
    ROBOFLOW_TIMEOUT_S = float(os.getenv("ROBOFLOW_TIMEOUT_S", "20"))
    ROBOFLOW_MAX_RETRIES = int(os.getenv("ROBOFLOW_MAX_RETRIES", "2"))
    ROBOFLOW_CONFIDENCE = float(os.getenv("ROBOFLOW_CONFIDENCE", "0.25"))
    ROBOFLOW_CLASS_MAP = BASE_DIR / "models" / "roboflow_class_map.json"

    # --- fusion / quality
    FUSION_METHOD = os.getenv("FABRICEYE_FUSION", "wbf")  # wbf | nms | confidence
    FUSION_IOU = float(os.getenv("FABRICEYE_FUSION_IOU", "0.5"))
    QUALITY_PROFILES = BASE_DIR / "ai_engine" / "quality_profiles.json"
    ANOMALY_MODEL = BASE_DIR / "models" / "weights" / "anomaly_iforest.joblib"

    LOG_LEVEL = os.getenv("FABRICEYE_LOG_LEVEL", "INFO")
