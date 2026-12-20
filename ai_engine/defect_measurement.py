"""Defect geometry from bounding boxes.

Bounding-box area is an approximation of the defect extent, not its true area:
there is no segmentation. Physical units (mm) are reported only when a scale
calibration (pixels per mm) is supplied; otherwise everything is in pixels and
fractions of the image.
"""
import math

import numpy as np


def measure(detections, img_w, img_h, px_per_mm=None):
    img_area = float(img_w * img_h)
    diag = math.hypot(img_w, img_h)
    out = []
    centres = []
    for i, d in enumerate(detections):
        cx, cy = (d.x1 + d.x2) / 2, (d.y1 + d.y2) / 2
        centres.append((cx, cy))
        m = {
            "index": i,
            "class_name": d.class_name,
            "bbox": [round(d.x1, 1), round(d.y1, 1), round(d.x2, 1), round(d.y2, 1)],
            "width_px": round(d.width, 1),
            "height_px": round(d.height, 1),
            "bbox_area_px": round(d.area, 1),
            "bbox_area_fraction": round(d.area / img_area, 6) if img_area else 0.0,
            "aspect_ratio": round(max(d.width, d.height) / max(1e-6, min(d.width, d.height)), 3),
            "elongation": "elongated" if max(d.width, d.height) / max(1e-6, min(d.width, d.height)) >= 4 else "compact",
            "centre_px": [round(cx, 1), round(cy, 1)],
            "centre_norm": [round(cx / img_w, 4), round(cy / img_h, 4)],
            "region": region_name(cx / img_w, cy / img_h),
            "edge_distance_norm": round(min(cx / img_w, 1 - cx / img_w, cy / img_h, 1 - cy / img_h), 4),
            "measurement_basis": "bounding box (approximate extent)",
        }
        if px_per_mm:
            m.update(width_mm=round(d.width / px_per_mm, 2), height_mm=round(d.height / px_per_mm, 2),
                     bbox_area_mm2=round(d.area / px_per_mm ** 2, 2))
        out.append(m)
    nn = nearest_neighbour(centres)
    for m, v in zip(out, nn):
        m["nearest_defect_px"] = None if v is None else round(v, 1)
        m["nearest_defect_norm"] = None if v is None else round(v / diag, 4)
    summary = {
        "count": len(out),
        "total_bbox_area_fraction": round(float(sum(m["bbox_area_fraction"] for m in out)), 6),
        "largest_bbox_area_fraction": round(max((m["bbox_area_fraction"] for m in out), default=0.0), 6),
        "mean_nearest_defect_norm": round(float(np.mean([m["nearest_defect_norm"] for m in out if m["nearest_defect_norm"] is not None])), 4)
        if sum(m["nearest_defect_norm"] is not None for m in out) else None,
        "units": "mm (calibrated)" if px_per_mm else "pixels / image fraction (no scale calibration)",
        "px_per_mm": px_per_mm,
    }
    return out, summary


def nearest_neighbour(centres):
    if len(centres) < 2:
        return [None] * len(centres)
    c = np.array(centres)
    d = np.hypot(c[:, None, 0] - c[None, :, 0], c[:, None, 1] - c[None, :, 1])
    np.fill_diagonal(d, np.inf)
    return d.min(1).tolist()


def region_name(x, y):
    col = "left" if x < 1 / 3 else "centre" if x < 2 / 3 else "right"
    row = "top" if y < 1 / 3 else "middle" if y < 2 / 3 else "bottom"
    return f"{row}-{col}"
