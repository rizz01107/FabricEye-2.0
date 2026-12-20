"""Builds and caches the two detectors and the pipeline; reports model status."""
import json
import threading

from ai_engine.detection_pipeline import DetectionPipeline
from models.roboflow_client import RoboflowClient
from models.yolo_detector import YoloDetector

_lock = threading.Lock()


class ModelRegistry:
    def __init__(self, cfg, roboflow=None, yolo=None):
        self.cfg = cfg
        self.roboflow = roboflow or RoboflowClient.from_config(cfg)
        self.yolo = yolo or YoloDetector.from_config(cfg)
        self._pipeline = None
        self._yolo_trained = None

    def yolo_trained(self):
        if self._yolo_trained is None:
            self._yolo_trained = self.yolo.trained
        return self._yolo_trained

    def pipeline(self, fusion_method=None):
        with _lock:
            if self._pipeline is None:
                self._pipeline = DetectionPipeline(self.roboflow, self.yolo, self.cfg.QUALITY_PROFILES,
                                                   self.cfg.ANOMALY_MODEL, self.cfg.FUSION_METHOD, self.cfg.FUSION_IOU)
        if fusion_method:
            self._pipeline.fusion_method = fusion_method
        return self._pipeline

    def status(self):
        ev_path = self.cfg.YOLO_WEIGHTS.parent / "evaluation.json"
        an_path = self.cfg.YOLO_WEIGHTS.parent / "anomaly_report.json"
        return {
            "roboflow": {"configured": self.roboflow.configured, "model_version": self.roboflow.model_version,
                         "api_url": self.roboflow.api_url},
            "yolo": {"weights": str(self.cfg.YOLO_WEIGHTS), "exists": self.cfg.YOLO_WEIGHTS.exists(),
                     "trained": self.yolo_trained(), "model_version": self.yolo.model_version,
                     "conf_threshold": self.yolo.conf_threshold, "metadata": self.yolo.metadata,
                     "load_error": self.yolo.load_error},
            "evaluation": json.loads(ev_path.read_text()) if ev_path.exists() else None,
            "anomaly": json.loads(an_path.read_text()) if an_path.exists() else None,
        }
