"""Common prediction structure shared by both detectors and the fusion stage."""
from dataclasses import asdict, dataclass, field
from typing import Optional

from training.class_mapping import UNIFIED_CLASSES


@dataclass
class Detection:
    class_id: Optional[int]        # unified class id, None if the source class is unmapped
    class_name: str                # unified class name, or 'unmapped:<original>'
    confidence: float              # model prediction certainty in [0, 1]
    x1: float
    y1: float
    x2: float
    y2: float
    model_source: str              # 'roboflow' | 'yolo' | 'fused'
    model_version: str
    image_id: str
    original_class: str = ""
    sources: list = field(default_factory=list)   # for fused boxes: contributing models
    match_status: str = ""                         # matched | roboflow_only | yolo_only

    @property
    def width(self):
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self):
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self):
        return self.width * self.height

    def to_dict(self):
        d = asdict(self)
        d.update(width=self.width, height=self.height, area=self.area)
        return d

    @staticmethod
    def from_dict(d):
        keys = Detection.__dataclass_fields__.keys()
        return Detection(**{k: v for k, v in d.items() if k in keys})


@dataclass
class ModelResult:
    model_source: str
    status: str                    # ok | unavailable | error | not_configured
    model_version: str = ""
    detections: list = field(default_factory=list)
    raw_response: Optional[dict] = None
    latency_ms: Optional[float] = None
    error: str = ""

    @property
    def ok(self):
        return self.status == "ok"

    def to_dict(self):
        return {"model_source": self.model_source, "status": self.status, "model_version": self.model_version,
                "detections": [d.to_dict() for d in self.detections], "latency_ms": self.latency_ms,
                "error": self.error}


def iou(a: Detection, b: Detection) -> float:
    ix1, iy1, ix2, iy2 = max(a.x1, b.x1), max(a.y1, b.y1), min(a.x2, b.x2), min(a.y2, b.y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = a.area + b.area - inter
    return inter / union if union > 0 else 0.0


__all__ = ["Detection", "ModelResult", "iou", "UNIFIED_CLASSES"]
