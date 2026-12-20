"""Write COMPLETION_REPORT.md from artefacts on disk (no hand-entered numbers)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((ROOT / p).read_text()) if (ROOT / p).exists() else None


def main():
    acq, pre, split = J("datasets/metadata/acquisition.json"), J("datasets/metadata/preprocess_summary.json"), J("datasets/metadata/split_report.json")
    meta, ev, cal = J("models/weights/model_metadata.json"), J("models/weights/evaluation.json"), J("models/weights/calibration.json")
    fx, an, e2e, perf = J("models/weights/fusion_experiment.json"), J("models/weights/anomaly_report.json"), J("reports/e2e_results.json"), J("reports/performance.json")
    qa = (ROOT / "reports/QA_REPORT.md").read_text() if (ROOT / "reports/QA_REPORT.md").exists() else ""
    summ = qa.split("## Summary", 1)[1].split("## Externally", 1)[0].strip() if "## Summary" in qa else "QA report not generated"
    L = ["# FabricEye 2.0 - Completion Report", "", "All figures below are read from files produced by executed runs.", "",
         "## 1. What was implemented", "",
         "- Reproducible dataset acquisition (`training/dataset_downloader.py`, pinned commits), validation, polygon/COCO conversion, unified 7-class taxonomy, pHash near-duplicate grouping, leakage-safe split, dataset report.",
         "- Custom YOLO11n training (checkpointed, CPU), validation-calibrated confidence threshold, independent test evaluation, ONNX export script.",
         "- Roboflow hosted-inference client with secure env configuration, retries, timeout/429/auth/malformed-response handling and class mapping.",
         "- Concurrent dual-model inference, normalisation, IoU matching, comparison, WBF/NMS/confidence fusion, disagreement handling, raw/matched/unmatched/fused persistence.",
         "- Analytics: bounding-box geometry, LBP/GLCM/Gabor/edge texture features, Isolation-Forest texture anomaly detector, heatmaps, density grid, DBSCAN clustering.",
         "- Severity engine (confidence kept separate; data-calibrated size bands; 4-point mode with scale calibration) and explainable quality engine (QI, density, agreement, inspection confidence, PASS/REJECT/REVIEW).",
         "- Flask app: auth (scrypt hashes, sessions, throttling, CSRF, CSP), 8 pages, history/analytics/model performance/settings, SQLite schema with 11+ tables and migrations, FPDF2 reports, JSON API, structured logs.",
         "- Tests: pytest suites, live gunicorn E2E workflow with restart, performance benchmark, environment check, generated QA report.", "",
         "## 2. Dataset sources and verified counts", "", "| Source | Licence | Images obtained | Status |", "|---|---|---|---|"]
    for s in acq["sources"]:
        L.append(f"| {s['name']} ({s.get('original_url') or s.get('mirror_repo') or '-'}) | {s.get('license') or '-'} | "
                 f"{s.get('real_images', 0) if s['status'] == 'ok' else 0} | {s['status']}{': ' + s['reason'] if s.get('reason') else ''} |")
    L += ["", f"After validation: {pre['images_written']} images ({pre['dropped_images']} dropped), {pre['corrupt_images']} corrupt, "
          f"{pre['polygons_converted_to_boxes']} polygons converted. Split {split['images']} in {split['groups']} groups; leaking groups: {split['leaking_groups']}.",
          f"Unified box counts: {pre['unified_box_counts']}.", "",
          "## 3. Training status", ""]
    if meta:
        L += [f"- Trained: **yes** - {meta['architecture']}, init {meta['initialisation']}.",
              f"- Epochs completed {meta['epochs_completed']} of {meta['epochs_planned']} (best epoch {meta['best_epoch']}), imgsz {meta['image_size']}, {meta['hardware']}.",
              f"- Weights: `models/weights/best.pt` (SHA-256 `{meta['weights_sha256']}`), `models/weights/last.pt`; metadata `models/weights/model_metadata.json`; logs `training/train_log.txt`, `training/runs/fabriceye_yolo11n/results.csv`.",
              f"- Validation (best epoch): {meta['validation_metrics_best_epoch']}."]
    else:
        L.append("- Training not finished.")
    L += ["", "## 4. Actual evaluation metrics (independent test split)", ""]
    if ev:
        L += [f"Confidence threshold {ev['conf_threshold']} ({cal['method']}).", "", "| Metric | Value |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in ev["overall"].items()]
        L += ["", "| Class | Boxes | P | R | F1 | AP50 | AP50-95 |", "|---|---|---|---|---|---|---|"]
        L += [f"| {c['name']} | {c['instances']} | {c['precision']} | {c['recall']} | {c['f1']} | {c['ap50']} | {c['ap50-95']} |" for c in ev["per_class"]]
        L += ["", f"Weak classes: {', '.join(ev['weak_classes']) or 'none'}. Image level: {ev['image_level']}.",
              f"CPU latency {ev['latency']['mean_ms']} ms/img (p95 {ev['latency']['p95_ms']}); model {ev['model_size_mb']} MB.", ""]
        L += [f"- {f}" for f in ev["findings"]]
    if fx:
        L += ["", f"Fusion experiment (val, {fx['second_detector']}): {fx['results']} -> selected **{fx['selected_method']}**. {fx['caveat'] or ''}"]
    if an:
        L += ["", f"Texture anomaly detector: test AUROC {an['test_auroc']} ({an['test_tiles']} tiles). Weak; used only to route no-detection results to REVIEW."]
    L += ["", "## 5. Model weight location", "", "`models/weights/best.pt` (verified by SHA-256 against `model_metadata.json` at load time)", "",
          "## 6. Running the application", "", "See README.md (install, `flask --app app init-db`, `create-user --admin`, `gunicorn -c gunicorn.conf.py \"app:create_app()\"`).", "",
          "## 7. Test results", "", summ, "", "Full table: `reports/QA_REPORT.md`.", ""]
    if e2e:
        L += [f"Live E2E: {sum(r['status'] == 'PASS' for r in e2e['results'])}/{len(e2e['results'])} steps passed; performance {e2e['performance']}.", ""]
    L += ["## 8. Deployment URL", "", "None. No externally reachable host was available from the build environment. The production server (gunicorn) "
          "was run and exercised locally by the E2E script; Docker and systemd instructions are in DEPLOYMENT.md.", "",
          "## 9. Remaining limitations", "",
          "- Model A (Roboflow) was never called live: the Roboflow hosts are blocked by the build environment's network policy, and no Roboflow model ID was provided. "
          "Its client is tested with mocked transports and a local HTTP stand-in. Configure `ROBOFLOW_*` and rerun `python -m training.fusion_experiment`.",
          "- CPU-only training: few epochs; the model was still improving (see findings). GPU training with more epochs is the main lever for accuracy.",
          "- Public-domain fabric-defect-detection-lbvbi (7,276 images) could not be used (Git LFS blocked); Kaggle/Zenodo/HF/MVTec blocked.",
          "- Training images are 640x640 Roboflow exports (close-ups); performance on full-width roll imagery is untested.",
          "- Decision limits are uncalibrated defaults; no production accept/reject records exist to calibrate them.",
          "- No segmentation: sizes are bounding-box approximations; physical units only with scale calibration.",
          "- Anomaly detector is weak (see AUROC)."]
    (ROOT / "COMPLETION_REPORT.md").write_text("\n".join(L))
    print("written")


if __name__ == "__main__":
    main()
