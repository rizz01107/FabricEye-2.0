"""Texture-feature anomaly detector (Isolation Forest).

Trained on *normal-fabric* patches: tiles from training-split images that do
not overlap any annotated defect box (plus fully unannotated background
images). Evaluated on test-split tiles: defect-overlapping vs normal.

    python -m ai_engine.anomaly_detection --train
"""
import argparse
import json
import random
from pathlib import Path

import cv2
import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from ai_engine.texture_analysis import FEATURE_NAMES, features

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "datasets"
TILE = 96


def _boxes(label_path, w, h):
    out = []
    for line in label_path.read_text().splitlines():
        if line.strip():
            _, cx, cy, bw, bh = map(float, line.split())
            out.append(((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h))
    return out


def _overlap(tile, boxes):
    x1, y1, x2, y2 = tile
    best = 0.0
    for b in boxes:
        ix = max(0, min(x2, b[2]) - max(x1, b[0])); iy = max(0, min(y2, b[3]) - max(y1, b[1]))
        best = max(best, ix * iy / ((x2 - x1) * (y2 - y1)))
    return best


def tiles(split, max_images=None, seed=0):
    """Yield (features, is_defect) for tiles. Normal: no overlap; defect: >=30% tile covered."""
    rng = random.Random(seed)
    labels = sorted((DS / split / "labels").glob("*.txt"))
    rng.shuffle(labels)
    for lp in labels[:max_images]:
        img = cv2.imread(str(DS / split / "images" / (lp.stem + ".jpg")), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        h, w = img.shape
        boxes = _boxes(lp, w, h)
        for y in range(0, h - TILE + 1, TILE):
            for x in range(0, w - TILE + 1, TILE):
                ov = _overlap((x, y, x + TILE, y + TILE), boxes)
                if ov == 0.0:
                    yield features(img[y:y + TILE, x:x + TILE]), 0
                elif ov >= 0.3:
                    yield features(img[y:y + TILE, x:x + TILE]), 1


def train(out_path: Path, max_train_images=900, max_test_images=400):
    Xn = [f for f, y in tiles("train", max_train_images) if y == 0]
    Xn = np.array(Xn)
    scaler = StandardScaler().fit(Xn)
    model = IsolationForest(n_estimators=300, contamination="auto", random_state=42, n_jobs=1).fit(scaler.transform(Xn))
    test = list(tiles("test", max_test_images, seed=1))
    Xt = np.array([f for f, _ in test]); yt = np.array([y for _, y in test])
    scores = -model.score_samples(scaler.transform(Xt))  # higher = more anomalous
    auc = float(roc_auc_score(yt, scores))
    # threshold: 95th percentile of normal training-tile scores (5% false-alarm target)
    train_scores = -model.score_samples(scaler.transform(Xn))
    thr = float(np.percentile(train_scores, 95))
    tpr = float((scores[yt == 1] > thr).mean()); fpr = float((scores[yt == 0] > thr).mean())
    report = {"model": "IsolationForest(n_estimators=300) on texture features", "tile_px": TILE,
              "train_normal_tiles": int(len(Xn)), "test_tiles": int(len(yt)), "test_defect_tiles": int(yt.sum()),
              "test_auroc": round(auc, 4), "threshold": round(thr, 5),
              "threshold_rule": "95th percentile of normal training-tile anomaly scores",
              "test_tpr_at_threshold": round(tpr, 4), "test_fpr_at_threshold": round(fpr, 4),
              "features": FEATURE_NAMES}
    joblib.dump({"scaler": scaler, "model": model, "threshold": thr, "report": report}, out_path)
    (out_path.parent / "anomaly_report.json").write_text(json.dumps(report, indent=2))
    return report


class AnomalyDetector:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.bundle = joblib.load(self.path) if self.path.exists() else None

    @property
    def available(self):
        return self.bundle is not None

    def analyse(self, image_bgr, max_side=640):
        if not self.available:
            return {"status": "unavailable", "reason": f"anomaly model not trained ({self.path.name} missing)"}
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        h0, w0 = gray.shape
        s = min(1.0, max_side / max(h0, w0))
        if s < 1:
            gray = cv2.resize(gray, (int(w0 * s), int(h0 * s)), interpolation=cv2.INTER_AREA)
        h, w = gray.shape
        feats, pos = [], []
        for y in range(0, max(1, h - TILE + 1), TILE):
            for x in range(0, max(1, w - TILE + 1), TILE):
                t = gray[y:y + TILE, x:x + TILE]
                if t.shape[0] < 16 or t.shape[1] < 16:
                    continue
                feats.append(features(t)); pos.append((x / s, y / s, min(w0, (x + TILE) / s), min(h0, (y + TILE) / s)))
        if not feats:
            return {"status": "skipped", "reason": "image too small for tiling"}
        sc = -self.bundle["model"].score_samples(self.bundle["scaler"].transform(np.array(feats)))
        thr = self.bundle["threshold"]
        flagged = [{"bbox": [round(v, 1) for v in p], "score": round(float(v), 4)} for p, v in zip(pos, sc) if v > thr]
        return {"status": "ok", "tiles": len(sc), "anomalous_tiles": len(flagged),
                "anomalous_fraction": round(len(flagged) / len(sc), 4), "max_score": round(float(sc.max()), 4),
                "threshold": round(thr, 4), "flagged_tiles": flagged[:50],
                "test_auroc": self.bundle["report"]["test_auroc"],
                "note": "Unsupervised texture anomaly score; complements, does not replace, the detectors."}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--train", action="store_true"); a = ap.parse_args()
    if a.train:
        print(json.dumps(train(ROOT / "models" / "weights" / "anomaly_iforest.joblib"), indent=2))
