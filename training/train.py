"""Checkpointed custom YOLO training for FabricEye.

Starts a new run, or resumes the last checkpoint of an interrupted run.
On completion copies best.pt/last.pt to models/weights and writes
models/weights/model_metadata.json.

    python -m training.train            # start or resume
    python -m training.train --fresh    # ignore existing checkpoints
"""
import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "training" / "runs"
RUN_NAME = "fabriceye_yolo11n"
WEIGHTS = ROOT / "models" / "weights"

# Chosen from the measured CPU benchmark (2 cores, no GPU): 0.53 s/img at 416px,
# 0.74 s/img at 512px. 416px keeps small defects visible; 15 epochs fits the
# session budget with a full cosine schedule.
CONFIG = dict(
    data=str(ROOT / "datasets" / "fabriceye.yaml"),
    model=str(WEIGHTS / "yolo11n_pretrained_coco.pt"),  # COCO init, then fabric-specific training
    epochs=15,
    imgsz=416,
    batch=16,
    device="cpu",
    workers=2,
    cache="ram",
    optimizer="AdamW",
    lr0=0.002,
    lrf=0.05,
    cos_lr=True,
    weight_decay=0.0005,
    warmup_epochs=1.0,
    patience=6,
    seed=42,
    deterministic=True,
    save_period=1,
    close_mosaic=3,
    # augmentation: fabric has no canonical orientation, so both flips are valid;
    # hue kept small so colour-variation defects keep their meaning.
    fliplr=0.5, flipud=0.5, degrees=10.0, scale=0.4, translate=0.1,
    hsv_h=0.01, hsv_s=0.4, hsv_v=0.35, mosaic=1.0, mixup=0.0,
    plots=True,
)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(fresh=False):
    from ultralytics import YOLO
    run_dir = RUNS / RUN_NAME
    last = run_dir / "weights" / "last.pt"
    t0 = time.time()
    if last.exists() and not fresh:
        print(f"Resuming from {last}")
        YOLO(str(last)).train(resume=True)
    else:
        if run_dir.exists():
            shutil.rmtree(run_dir)
        YOLO(CONFIG["model"]).train(project=str(RUNS), name=RUN_NAME, exist_ok=True, **CONFIG)
    finalize(run_dir, time.time() - t0)


def finalize(run_dir: Path, seconds: float):
    import csv
    best, last = run_dir / "weights" / "best.pt", run_dir / "weights" / "last.pt"
    if not best.exists():
        raise RuntimeError("Training produced no best.pt")
    WEIGHTS.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, WEIGHTS / "best.pt")
    shutil.copy2(last, WEIGHTS / "last.pt")
    rows = list(csv.DictReader(open(run_dir / "results.csv")))
    rows = [{k.strip(): v for k, v in r.items()} for r in rows]
    best_row = max(rows, key=lambda r: float(r["metrics/mAP50-95(B)"]))
    ds = yaml.safe_load(open(CONFIG["data"]))
    split = json.loads((ROOT / "datasets" / "metadata" / "split_report.json").read_text())
    meta = {
        "architecture": "YOLO11n (Ultralytics)",
        "initialisation": "COCO-pretrained yolo11n.pt (Ultralytics assets v8.3.0)",
        "model_version": f"fabriceye-yolo11n-{time.strftime('%Y%m%d')}",
        "training_dataset": "FabricEye unified dataset (3 CC BY 4.0 Roboflow Universe sources, see datasets/metadata)",
        "dataset_version": hashlib.sha1((ROOT / "datasets" / "metadata" / "split_assignment.json").read_bytes()).hexdigest()[:12],
        "split_images": split["images"],
        "class_mapping": ds["names"],
        "training_date": time.strftime("%Y-%m-%d"),
        "image_size": CONFIG["imgsz"],
        "epochs_completed": len(rows),
        "epochs_planned": CONFIG["epochs"],
        "best_epoch": int(float(best_row["epoch"])),
        "validation_metrics_best_epoch": {
            "precision": float(best_row["metrics/precision(B)"]),
            "recall": float(best_row["metrics/recall(B)"]),
            "mAP50": float(best_row["metrics/mAP50(B)"]),
            "mAP50_95": float(best_row["metrics/mAP50-95(B)"]),
        },
        "hardware": "CPU only (2 cores), no GPU",
        "wall_time_this_session_s": round(seconds),
        "weights_sha256": sha256(WEIGHTS / "best.pt"),
        "config": CONFIG,
        "note": "Validation metrics only. Independent test-set metrics are in models/weights/evaluation.json.",
    }
    (WEIGHTS / "model_metadata.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta["validation_metrics_best_epoch"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--finalize-only", action="store_true")
    a = ap.parse_args()
    if a.finalize_only:
        finalize(RUNS / RUN_NAME, 0)
    else:
        main(a.fresh)
