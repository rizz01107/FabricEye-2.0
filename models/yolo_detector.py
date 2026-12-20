"""Model B: FabricEye custom-trained YOLO detector."""
import json
import logging
import threading
import time
from pathlib import Path

import numpy as np

from models.schema import Detection, ModelResult
from training.class_mapping import UNIFIED_CLASSES

log = logging.getLogger(__name__)


class YoloDetector:
    source = "yolo"

    def __init__(self, weights: Path, metadata: Path = None, calibration: Path = None, imgsz=416, device="cpu"):
        self.weights = Path(weights)
        self.imgsz = imgsz
        self.device = device
        self.metadata = json.loads(Path(metadata).read_text()) if metadata and Path(metadata).exists() else {}
        cal = json.loads(Path(calibration).read_text()) if calibration and Path(calibration).exists() else {}
        # Confidence threshold chosen on the validation split (F1-optimal); see training/evaluate.py
        self.conf_threshold = float(cal.get("conf_threshold", 0.25))
        # class-agnostic NMS chosen on validation (see calibration.json: agnostic_nms_evidence)
        self.agnostic_nms = bool(cal.get("agnostic_nms", False))
        self.calibration = cal
        self._model = None
        self._lock = threading.Lock()
        self.load_error = ""

    @classmethod
    def from_config(cls, cfg):
        return cls(cfg.YOLO_WEIGHTS, cfg.YOLO_METADATA, cfg.YOLO_CALIBRATION, cfg.YOLO_IMGSZ, cfg.YOLO_DEVICE)

    @property
    def model_version(self):
        return self.metadata.get("model_version", "yolo:untrained")

    @property
    def trained(self):
        """True only for weights produced by FabricEye training (metadata + checksum match)."""
        if not self.weights.exists() or not self.metadata:
            return False
        import hashlib
        h = hashlib.sha256(self.weights.read_bytes()).hexdigest()
        return h == self.metadata.get("weights_sha256")

    def load(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                if not self.trained:
                    self.load_error = ("Custom weights missing or not produced by FabricEye training "
                                       f"({self.weights}); refusing to run an untrained model")
                    raise RuntimeError(self.load_error)
                from ultralytics import YOLO
                m = YOLO(str(self.weights))
                names = [m.names[i] for i in sorted(m.names)]
                if names != UNIFIED_CLASSES:
                    self.load_error = f"Weight class names {names} do not match taxonomy {UNIFIED_CLASSES}"
                    raise RuntimeError(self.load_error)
                self._model = m
        return self._model

    def predict(self, image_bgr: np.ndarray, image_id: str, conf: float = None) -> ModelResult:
        try:
            model = self.load()
        except Exception as e:
            return ModelResult(self.source, "unavailable", self.model_version, error=str(e))
        t0 = time.perf_counter()
        try:
            r = model.predict(image_bgr, imgsz=self.imgsz, conf=conf if conf is not None else self.conf_threshold,
                              device=self.device, agnostic_nms=self.agnostic_nms, verbose=False)[0]
        except Exception as e:
            log.exception("YOLO inference failed")
            return ModelResult(self.source, "error", self.model_version, error=f"inference failed: {e}")
        dets = []
        boxes = r.boxes
        for xyxy, c, k in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist()):
            k = int(k)
            dets.append(Detection(k, UNIFIED_CLASSES[k], float(c), *map(float, xyxy), self.source,
                                  self.model_version, image_id, original_class=UNIFIED_CLASSES[k]))
        raw = {"boxes_xyxy": boxes.xyxy.tolist(), "conf": boxes.conf.tolist(), "cls": boxes.cls.tolist(),
               "orig_shape": list(r.orig_shape), "speed_ms": r.speed}
        return ModelResult(self.source, "ok", self.model_version, dets, raw, (time.perf_counter() - t0) * 1000)
