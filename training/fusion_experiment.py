"""Validation experiment to choose the fusion method (WBF / NMS / confidence).

Second detector:
  * Roboflow, when ROBOFLOW_* environment variables are set and the API is reachable;
  * otherwise a PROXY: the custom YOLO model run on the horizontally flipped
    image (boxes flipped back). This is a self-ensemble, not two independent
    models, and is reported as such.

Metric: class-mean AP@0.5 of fused boxes vs ground truth on the validation split.

    python -m training.fusion_experiment [--max-images 200]
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from config import Config
from models import prediction_fusion as pf
from models.roboflow_client import RoboflowClient
from models.schema import Detection, iou
from models.yolo_detector import YoloDetector
from training.class_mapping import UNIFIED_CLASSES

ROOT = Path(__file__).resolve().parents[1]


def gt_boxes(lp, w, h):
    out = []
    for line in lp.read_text().splitlines():
        if line.strip():
            c, cx, cy, bw, bh = map(float, line.split())
            out.append(Detection(int(c), UNIFIED_CLASSES[int(c)], 1.0, (cx - bw / 2) * w, (cy - bh / 2) * h,
                                 (cx + bw / 2) * w, (cy + bh / 2) * h, "gt", "gt", lp.stem))
    return out


def ap50(preds_by_img, gts_by_img):
    aps = []
    for k in range(len(UNIFIED_CLASSES)):
        recs = []
        npos = 0
        for img, gts in gts_by_img.items():
            g = [x for x in gts if x.class_id == k]
            npos += len(g)
            used = [False] * len(g)
            for p in sorted([x for x in preds_by_img.get(img, []) if x.class_id == k], key=lambda d: -d.confidence):
                best, bj = 0.0, -1
                for j, gg in enumerate(g):
                    v = iou(p, gg)
                    if v > best:
                        best, bj = v, j
                hit = best >= 0.5 and not used[bj]
                if hit:
                    used[bj] = True
                recs.append((p.confidence, hit))
        if npos == 0:
            continue
        recs.sort(key=lambda r: -r[0])
        tp = np.cumsum([r[1] for r in recs]); fp = np.cumsum([not r[1] for r in recs])
        rec = tp / npos if len(recs) else np.array([0.0]); prec = tp / np.maximum(1, tp + fp) if len(recs) else np.array([0.0])
        mrec = np.concatenate([[0], rec, [1]]); mpre = np.concatenate([[1], prec, [0]])
        mpre = np.flip(np.maximum.accumulate(np.flip(mpre)))
        x = np.linspace(0, 1, 101)
        aps.append(float(np.trapezoid(np.interp(x, mrec, mpre), x)))
    return float(np.mean(aps)) if aps else 0.0


def main(max_images=200):
    yolo = YoloDetector.from_config(Config)
    rf = RoboflowClient.from_config(Config)
    labels = sorted((ROOT / "datasets/val/labels").glob("*.txt"))[:max_images]
    second_name = "roboflow" if rf.configured else "yolo_hflip_proxy"
    A, B, G = {}, {}, {}
    rf_failures = 0
    for lp in labels:
        img = cv2.imread(str(ROOT / "datasets/val/images" / (lp.stem + ".jpg")))
        h, w = img.shape[:2]
        G[lp.stem] = gt_boxes(lp, w, h)
        A[lp.stem] = yolo.predict(img, lp.stem, conf=0.01).detections
        if rf.configured:
            ok, buf = cv2.imencode(".jpg", img)
            r = rf.predict(buf.tobytes(), lp.stem)
            if not r.ok:
                rf_failures += 1
            B[lp.stem] = [d for d in r.detections if d.class_id is not None]
        else:
            fl = yolo.predict(cv2.flip(img, 1), lp.stem, conf=0.01).detections
            B[lp.stem] = [Detection(d.class_id, d.class_name, d.confidence, w - d.x2, d.y1, w - d.x1, d.y2,
                                    "roboflow", "proxy", lp.stem) for d in fl]
    res = {"yolo_only": ap50(A, G), f"{second_name}_only": ap50(B, G)}
    for m in ("wbf", "nms", "confidence"):
        F = {k: pf.fuse(B[k], A[k], m, 0.5) for k in G}
        res[f"fused_{m}"] = ap50(F, G)
    best = max(("wbf", "nms", "confidence"), key=lambda m: res[f"fused_{m}"])
    out = {"split": "val", "images": len(G), "second_detector": second_name, "metric": "class-mean AP@0.5",
           "results": {k: round(v, 4) for k, v in res.items()}, "selected_method": best,
           "roboflow_failures": rf_failures,
           "caveat": None if rf.configured else ("Roboflow was not reachable/configured: the second detector is a horizontal-flip "
                                                 "self-ensemble of the custom model. Rerun this script with Roboflow configured "
                                                 "before relying on the selection.")}
    (ROOT / "models" / "weights" / "fusion_experiment.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--max-images", type=int, default=200)
    main(ap.parse_args().max_images)
