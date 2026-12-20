"""Independent evaluation of the trained YOLO model.

1. Confidence threshold calibration on the VALIDATION split (F1-optimal).
2. Test-split metrics (never used for training or model selection):
   precision, recall, F1, mAP50, mAP50-95, per-class P/R/F1/AP, FNR,
   confusion matrix, image-level detection rates, latency, size, memory.

    python -m training.evaluate
"""
import json
import resource
import shutil
import statistics
import time
from pathlib import Path

import numpy as np

from training.class_mapping import UNIFIED_CLASSES

ROOT = Path(__file__).resolve().parents[1]
W = ROOT / "models" / "weights"
DATA = ROOT / "datasets" / "fabriceye.yaml"
IMGSZ = 416


def calibrate(model):
    v = model.val(data=str(DATA), split="val", imgsz=IMGSZ, batch=16, device="cpu", conf=0.001, iou=0.6,
                  plots=False, verbose=False, project=str(ROOT / "training" / "runs"), name="calib_val", exist_ok=True)
    f1 = v.box.f1_curve.mean(0)  # mean over classes, on the 1000-point confidence grid
    grid = np.linspace(0, 1, f1.shape[0])
    i = int(np.argmax(f1))
    cal = {"conf_threshold": round(float(grid[i]), 3), "val_mean_f1_at_threshold": round(float(f1[i]), 4),
           "method": "argmax of class-mean F1 curve on validation split", "split": "val",
           "val_mAP50": round(float(v.box.map50), 4), "val_mAP50_95": round(float(v.box.map), 4)}
    (W / "calibration.json").write_text(json.dumps(cal, indent=2))
    return cal


def image_level(model, conf):
    """Image-level: does the model fire on images with / without ground-truth defects."""
    tp = fp = fn = tn = 0
    lat = []
    imgs = sorted((ROOT / "datasets" / "test" / "images").glob("*.jpg"))
    for p in imgs:
        lbl = ROOT / "datasets" / "test" / "labels" / (p.stem + ".txt")
        has_gt = bool(lbl.read_text().strip())
        t0 = time.perf_counter()
        r = model.predict(str(p), imgsz=IMGSZ, conf=conf, device="cpu", verbose=False)[0]
        lat.append((time.perf_counter() - t0) * 1000)
        fired = len(r.boxes) > 0
        tp += has_gt and fired; fn += has_gt and not fired; fp += (not has_gt) and fired; tn += (not has_gt) and not fired
    return {"defective_images": tp + fn, "clean_images": fp + tn, "tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "image_recall": round(tp / max(1, tp + fn), 4),
            "image_false_positive_rate": round(fp / max(1, fp + tn), 4) if (fp + tn) else None,
            "note": f"only {fp + tn} defect-free test images; image-level FPR estimate is very uncertain"}, lat


def main():
    from ultralytics import YOLO
    meta = json.loads((W / "model_metadata.json").read_text())
    model = YOLO(str(W / "best.pt"))
    cal = calibrate(model)
    conf = cal["conf_threshold"]
    # mAP is threshold-free (conf=0.001); P/R/F1 reported at the calibrated threshold
    out_dir = ROOT / "training" / "runs" / "test_eval"
    v = model.val(data=str(DATA), split="test", imgsz=IMGSZ, batch=16, device="cpu", conf=0.001, iou=0.6,
                  plots=True, project=str(out_dir.parent), name=out_dir.name, exist_ok=True, verbose=False)
    grid = np.linspace(0, 1, v.box.p_curve.shape[1])
    gi = int(np.argmin(np.abs(grid - conf)))
    p_c, r_c = v.box.p_curve[:, gi], v.box.r_curve[:, gi]
    f1_c = 2 * p_c * r_c / np.maximum(1e-9, p_c + r_c)
    nt = v.nt_per_class if hasattr(v, "nt_per_class") else np.bincount(np.array([], int), minlength=len(UNIFIED_CLASSES))
    ap50 = v.box.all_ap[:, 0]
    ap = v.box.all_ap.mean(1)
    idx = list(v.box.ap_class_index)
    per_class = []
    for k, name in enumerate(UNIFIED_CLASSES):
        if k not in idx:
            per_class.append({"name": name, "instances": int(nt[k]) if k < len(nt) else 0, "precision": 0.0, "recall": 0.0,
                              "f1": 0.0, "ap50": 0.0, "ap50-95": 0.0, "fnr": 1.0}); continue
        j = idx.index(k)
        per_class.append({"name": name, "instances": int(nt[k]), "precision": round(float(p_c[j]), 4),
                          "recall": round(float(r_c[j]), 4), "f1": round(float(f1_c[j]), 4),
                          "ap50": round(float(ap50[j]), 4), "ap50-95": round(float(ap[j]), 4),
                          "fnr": round(float(1 - r_c[j]), 4)})
    P, R = float(p_c.mean()), float(r_c.mean())
    overall = {"precision": round(P, 4), "recall": round(R, 4), "f1": round(2 * P * R / max(1e-9, P + R), 4),
               "mAP50": round(float(v.box.map50), 4), "mAP50-95": round(float(v.box.map), 4),
               "false_negative_rate": round(1 - R, 4), "false_discovery_rate": round(1 - P, 4)}
    img, lat = image_level(model, conf)
    lat = lat[3:]  # drop warm-up
    cm = v.confusion_matrix.matrix
    weak = [c["name"] for c in per_class if c["ap50"] < 0.5 * overall["mAP50"] or c["recall"] < 0.3]
    results_csv = (ROOT / "training" / "runs" / "fabriceye_yolo11n" / "results.csv").read_text().splitlines()
    hdr = [h.strip() for h in results_csv[0].split(",")]
    rows = [dict(zip(hdr, map(float, l.split(",")))) for l in results_csv[1:]]
    last = rows[-1]
    gap = (last["val/box_loss"] + last["val/cls_loss"]) - (last["train/box_loss"] + last["train/cls_loss"])
    findings = [
        f"Test mAP50 {overall['mAP50']:.3f}, mAP50-95 {overall['mAP50-95']:.3f} on {int(nt.sum())} boxes in {len(list((ROOT / 'datasets/test/images').glob('*.jpg')))} images.",
        f"Weak classes (AP50 < half of overall mAP50 or recall < 0.3): {', '.join(weak) or 'none'}.",
        f"Train/val loss gap at final epoch (box+cls): {gap:.3f}. "
        + ("Validation loss exceeds training loss noticeably: some overfitting or distribution shift." if gap > 0.5 else "No strong overfitting signal from losses."),
        f"Training ran {meta['epochs_completed']} epochs on CPU; metrics were still "
        + ("improving at the last epoch, so more epochs (or GPU training) would likely help." if rows[-1]["metrics/mAP50(B)"] >= max(r["metrics/mAP50(B)"] for r in rows[:-1]) else "not improving at the last epoch."),
        "Image-level FPR rests on very few defect-free test images and should not be relied on.",
    ]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    ev = {"evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "split": "test", "test_images": len(list((ROOT / 'datasets/test/images').glob('*.jpg'))),
          "test_instances": int(nt.sum()), "conf_threshold": conf, "iou_nms": 0.6, "calibration": cal,
          "overall": overall, "per_class": per_class, "weak_classes": weak, "image_level": img,
          "confusion_matrix": {"labels": UNIFIED_CLASSES + ["background"], "matrix": cm.astype(int).tolist(),
                               "note": "rows: predicted, columns: true (Ultralytics convention)"},
          "latency": {"device": "cpu (2 cores)", "imgsz": IMGSZ, "mean_ms": round(statistics.mean(lat), 1),
                      "p50_ms": round(statistics.median(lat), 1), "p95_ms": round(float(np.percentile(lat, 95)), 1), "n": len(lat)},
          "model_size_mb": round((W / "best.pt").stat().st_size / 1e6, 2),
          "memory": {"peak_rss_mb": round(rss, 1), "gpu": "not available"},
          "weights_sha256": meta["weights_sha256"], "findings": findings}
    (W / "evaluation.json").write_text(json.dumps(ev, indent=2))
    static = ROOT / "frontend" / "static" / "images" / "eval"
    static.mkdir(parents=True, exist_ok=True)
    # Ultralytics writes .svg (8.4+) or .png (older); copy whichever exists, always as .svg/.png pairs
    copied = []
    for src_dir, stems in ((out_dir, ("confusion_matrix_normalized", "confusion_matrix", "BoxPR_curve", "BoxF1_curve")),
                           (ROOT / "training" / "runs" / "fabriceye_yolo11n", ("results",))):
        for stem in stems:
            for ext in (".svg", ".png"):
                if (src_dir / (stem + ext)).exists():
                    shutil.copy2(src_dir / (stem + ext), static / (stem + ext)); copied.append(stem + ext); break
    ev["figures"] = copied
    (W / "evaluation.json").write_text(json.dumps(ev, indent=2))
    write_markdown(ev, meta)
    print(json.dumps({"overall": overall, "weak": weak, "conf": conf, "image_level": img}, indent=2))


def write_markdown(ev, meta):
    L = ["# FabricEye custom YOLO - evaluation report", "",
         f"Model: {meta['architecture']} `{meta['model_version']}` (SHA-256 `{meta['weights_sha256'][:16]}...`), "
         f"{meta['epochs_completed']} epochs, imgsz {meta['image_size']}, {meta['hardware']}.", "",
         f"Confidence threshold {ev['conf_threshold']} chosen on the validation split ({ev['calibration']['method']}).", "",
         "## Test set (independent)", "", "| Metric | Value |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in ev["overall"].items()]
    L += ["", "| Class | Boxes | P | R | F1 | AP50 | AP50-95 | FNR |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {c['name']} | {c['instances']} | {c['precision']} | {c['recall']} | {c['f1']} | {c['ap50']} | {c['ap50-95']} | {c['fnr']} |" for c in ev["per_class"]]
    L += ["", f"Image level: {ev['image_level']}", "", f"Latency: {ev['latency']}", f"Model size: {ev['model_size_mb']} MB; peak RSS {ev['memory']['peak_rss_mb']} MB", "",
          "## Findings", ""] + [f"- {f}" for f in ev["findings"]]
    L += ["", "Figures: `training/runs/test_eval/` (confusion matrix, PR/F1 curves), `training/runs/fabriceye_yolo11n/results.png` (training curves)."]
    (W / "evaluation_report.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
