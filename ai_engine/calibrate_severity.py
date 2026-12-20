"""Build ai_engine/quality_profiles.json.

Size bands for the severity engine are calibrated from the training split:
for every class, the 50th/80th/95th percentile of bounding-box area as a
fraction of image area. Decision limits are engineering defaults (see the
'calibration' block written into the file) because the datasets contain no
production accept/reject decisions to calibrate against.

    python -m ai_engine.calibrate_severity
"""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from training.class_mapping import UNIFIED_CLASSES

ROOT = Path(__file__).resolve().parents[1]

# max_defect_area_fraction is relative to the inspected image. Training images are close-ups
# (median hole box = 2.8% of frame), so limits are set for close-up imagery.

# Relative seriousness of each defect type (1 = cosmetic .. 4 = structural).
# Holes, breaks and tears compromise fabric integrity; knots and foreign fibres
# are usually local and cosmetic. Profiles may override.
CLASS_BASE = {"hole": 4, "broken_yarn": 3, "line": 3, "stain": 2, "thread_defect": 2, "knot": 1, "foreign_body": 1}

PROFILES = {
    "general": {"label": "General woven/knit (default)", "class_base_override": {},
                "pass_qi": 80, "reject_qi": 55, "reject_on_critical": True, "max_defect_area_fraction": 0.30,
                "points_per_100sqyd_limit": 40},
    "denim": {"label": "Denim / heavy cotton", "class_base_override": {"knot": 1, "line": 2},
              "pass_qi": 75, "reject_qi": 50, "reject_on_critical": True, "max_defect_area_fraction": 0.40,
              "points_per_100sqyd_limit": 50},
    "knit": {"label": "Knitted fabric", "class_base_override": {"thread_defect": 3},
             "pass_qi": 80, "reject_qi": 55, "reject_on_critical": True, "max_defect_area_fraction": 0.30,
             "points_per_100sqyd_limit": 40},
    "premium": {"label": "Premium / silk / patterned apparel", "class_base_override": {"stain": 3, "knot": 2, "foreign_body": 2},
                "pass_qi": 90, "reject_qi": 70, "reject_on_critical": True, "max_defect_area_fraction": 0.15,
                "points_per_100sqyd_limit": 20},
}


def size_quantiles():
    areas = defaultdict(list)
    for lp in (ROOT / "datasets" / "train" / "labels").glob("*.txt"):
        for line in lp.read_text().splitlines():
            if line.strip():
                c, _, _, w, h = line.split()
                areas[UNIFIED_CLASSES[int(c)]].append(float(w) * float(h))
    q = {}
    for c in UNIFIED_CLASSES:
        a = np.array(areas[c])
        q[c] = {"p50": round(float(np.percentile(a, 50)), 6), "p80": round(float(np.percentile(a, 80)), 6),
                "p95": round(float(np.percentile(a, 95)), 6), "n": int(len(a))}
    return q


def build():
    doc = {
        "version": 1,
        "classes": UNIFIED_CLASSES,
        "class_base_severity": CLASS_BASE,
        "size_quantiles": size_quantiles(),
        "severity_score": {"class_weight": 12, "size_weight": 12, "cluster_bonus": 10, "elongation_bonus": 4,
                           "bands": {"minor": 0, "moderate": 30, "major": 50, "critical": 70}},
        "provisional_confidence": 0.40,
        "penalty_points": {"minor": 1, "moderate": 2, "major": 3, "critical": 4},
        "qi_points_scale": 6.0,
        "review": {"agreement_min": 0.5, "class_conflicts_max": 0, "inspection_confidence_min": 0.45,
                   "anomaly_fraction_without_detections": 0.15},
        "four_point_inches": [3, 6, 9],
        "profiles": PROFILES,
        "calibration": {
            "size_quantiles": "Calibrated: per-class percentiles of training-split box area (fraction of image area).",
            "yolo_confidence_threshold": "Calibrated on validation split (F1-optimal), stored in models/weights/calibration.json.",
            "decision_limits": ("NOT calibrated against production outcomes: pass_qi, reject_qi, max_defect_area_fraction and "
                                "review thresholds are documented engineering defaults. The datasets contain no accept/reject "
                                "labels. Calibrate with your own inspected rolls before production use (Settings page)."),
            "four_point": "ASTM D5430-style 4-point length bands (3/6/9 inch). Used only when a px/mm scale calibration is set.",
        },
    }
    out = ROOT / "ai_engine" / "quality_profiles.json"
    out.write_text(json.dumps(doc, indent=2))
    return doc


if __name__ == "__main__":
    print(json.dumps(build()["size_quantiles"], indent=1))
