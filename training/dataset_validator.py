"""Image and annotation validation helpers used by the preprocessing pipeline."""
from dataclasses import dataclass, field

import cv2
import numpy as np

MIN_BOX_PX = 2.0  # boxes narrower/shorter than this (in pixels) are degenerate


@dataclass
class ValidationLog:
    corrupt_images: list = field(default_factory=list)
    invalid_annotations: list = field(default_factory=list)   # (file, line_no, reason)
    clipped_boxes: int = 0
    degenerate_boxes: int = 0
    empty_label_images: int = 0
    polygon_converted: int = 0


def load_image(path):
    """Return a decoded BGR image or None if the file is corrupt/unreadable."""
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None or img.ndim != 3 or min(img.shape[:2]) < 16:
        return None
    return img


def yolo_line_to_box(parts, w, h, log: ValidationLog, where):
    """Parse one YOLO line (bbox: 5 values, polygon: 1 + 2n values).

    Returns (class_index, x1, y1, x2, y2) in pixels, or None if invalid.
    """
    try:
        cls = int(float(parts[0]))
        vals = [float(v) for v in parts[1:]]
    except ValueError:
        log.invalid_annotations.append((*where, "non-numeric"))
        return None
    if not all(np.isfinite(vals)):
        log.invalid_annotations.append((*where, "non-finite"))
        return None
    if len(vals) == 4:
        cx, cy, bw, bh = vals
        x1, y1, x2, y2 = (cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h
    elif len(vals) >= 6 and len(vals) % 2 == 0:
        xs, ys = np.array(vals[0::2]) * w, np.array(vals[1::2]) * h
        x1, y1, x2, y2 = xs.min(), ys.min(), xs.max(), ys.max()
        log.polygon_converted += 1
    else:
        log.invalid_annotations.append((*where, f"bad value count {len(vals)}"))
        return None
    return clip_box(cls, x1, y1, x2, y2, w, h, log, where)


def clip_box(cls, x1, y1, x2, y2, w, h, log: ValidationLog, where):
    tolerance = 0.02  # allow 2% overshoot (annotation tool rounding), clip it
    if x2 < -tolerance * w or y2 < -tolerance * h or x1 > w * (1 + tolerance) or y1 > h * (1 + tolerance):
        log.invalid_annotations.append((*where, "box outside image"))
        return None
    cx1, cy1, cx2, cy2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if (cx1, cy1, cx2, cy2) != (x1, y1, x2, y2):
        log.clipped_boxes += 1
    if cx2 - cx1 < MIN_BOX_PX or cy2 - cy1 < MIN_BOX_PX:
        log.degenerate_boxes += 1
        return None
    return cls, cx1, cy1, cx2, cy2


def box_to_yolo(cls, x1, y1, x2, y2, w, h):
    return f"{cls} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}"
