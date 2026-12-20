# FabricEye 2.0 - Completion Report

All figures below are read from files produced by executed runs.

## 1. What was implemented

- Reproducible dataset acquisition (`training/dataset_downloader.py`, pinned commits), validation, polygon/COCO conversion, unified 7-class taxonomy, pHash near-duplicate grouping, leakage-safe split, dataset report.
- Custom YOLO11n training (checkpointed, CPU), validation-calibrated confidence threshold, independent test evaluation, ONNX export script.
- Roboflow hosted-inference client with secure env configuration, retries, timeout/429/auth/malformed-response handling and class mapping.
- Concurrent dual-model inference, normalisation, IoU matching, comparison, WBF/NMS/confidence fusion, disagreement handling, raw/matched/unmatched/fused persistence.
- Analytics: bounding-box geometry, LBP/GLCM/Gabor/edge texture features, Isolation-Forest texture anomaly detector, heatmaps, density grid, DBSCAN clustering.
- Severity engine (confidence kept separate; data-calibrated size bands; 4-point mode with scale calibration) and explainable quality engine (QI, density, agreement, inspection confidence, PASS/REJECT/REVIEW).
- Flask app: auth (scrypt hashes, sessions, throttling, CSRF, CSP), 8 pages, history/analytics/model performance/settings, SQLite schema with 11+ tables and migrations, FPDF2 reports, JSON API, structured logs.
- Tests: pytest suites, live gunicorn E2E workflow with restart, performance benchmark, environment check, generated QA report.

## 2. Dataset sources and verified counts

| Source | Licence | Images obtained | Status |
|---|---|---|---|
| Textile (textile-cjszl-ehmyw) (https://universe.roboflow.com/hammad-mehdi/textile-cjszl-ehmyw) | CC BY 4.0 | 2130 | ok |
| fabric defect (fabric-defect-fvlhp-rlhkv) (https://universe.roboflow.com/hammad-mehdi/fabric-defect-fvlhp-rlhkv) | CC BY 4.0 | 1151 | ok |
| Patterned Fabric TILDA v2 (https://universe.roboflow.com/tilda-fabric-defect-detection-and-classification/patterned-fabric-tilda/dataset/2) | CC BY 4.0 | 500 | ok |
| fabric-defect-detection-lbvbi v5 (https://universe.roboflow.com/zaighum-ua10k/fabric-defect-detection-lbvbi/dataset/5) | Public Domain | 0 | excluded: Images stored as Git LFS objects; LFS downloads are refused by this session's network proxy (only pointer files were obtained). Labels alone are unusable. |
| fabric-defect-nttpo v1 (https://universe.roboflow.com/-0fwbz/fabric-defect-nttpo/dataset/1) | CC BY 4.0 | 0 | excluded: Class names are '1', '2', '3', 'defect' with no documented meaning; cannot be mapped to a defect taxonomy without guessing. |
| jaffarsaadiq-dev dataset (hole/stain/tear/thread, 3983 images) (https://github.com/jaffarsaadiq-dev/Fabric-Defect-Detection-System.git) | Unknown (repo README declares MIT for code; image origin undocumented) | 0 | excluded: No verifiable licence or provenance for the images. |
| Kaggle (AITEX, fabric stain), Zenodo (LUSITANOv2), Hugging Face, MVTec AD, Roboflow Universe direct download (-) | - | 0 | excluded: Hosts refused by this session's network policy (HTTP 403 connect_rejected) on 2026-12-20. |

After validation: 3530 images ({'rf_fabric_fvlhp_hammad: contains dropped class': 251} dropped), 0 corrupt, 3554 polygons converted. Split {'train': 2470, 'val': 530, 'test': 530} in {'train': 1511, 'val': 373, 'test': 368} groups; leaking groups: 0.
Unified box counts: {'stain': 1219, 'knot': 767, 'line': 554, 'hole': 1070, 'thread_defect': 697, 'broken_yarn': 306, 'foreign_body': 149}.

## 3. Training status

- Trained: **yes** - YOLO11n (Ultralytics), init COCO-pretrained yolo11n.pt (Ultralytics assets v8.3.0).
- Epochs completed 15 of 15 (best epoch 15), imgsz 416, CPU only (2 cores), no GPU.
- Weights: `models/weights/best.pt` (SHA-256 `ad6676f24cf6653120a9aa2aa46cd3243cae17866d90cdcd86033f0d1c0eeca0`), `models/weights/last.pt`; metadata `models/weights/model_metadata.json`; logs `training/train_log.txt`, `training/runs/fabriceye_yolo11n/results.csv`.
- Validation (best epoch): {'precision': 0.52407, 'recall': 0.40571, 'mAP50': 0.41596, 'mAP50_95': 0.2045}.

## 4. Actual evaluation metrics (independent test split)

Confidence threshold 0.149 (argmax of class-mean F1 curve on validation split).

| Metric | Value |
|---|---|
| precision | 0.4649 |
| recall | 0.5074 |
| f1 | 0.4852 |
| mAP50 | 0.495 |
| mAP50-95 | 0.2138 |
| false_negative_rate | 0.4926 |
| false_discovery_rate | 0.5351 |

| Class | Boxes | P | R | F1 | AP50 | AP50-95 |
|---|---|---|---|---|---|---|
| hole | 148 | 0.6716 | 0.8108 | 0.7347 | 0.8095 | 0.428 |
| stain | 165 | 0.6036 | 0.646 | 0.6241 | 0.6688 | 0.2982 |
| knot | 107 | 0.4918 | 0.8411 | 0.6207 | 0.7744 | 0.3093 |
| line | 71 | 0.3121 | 0.4648 | 0.3734 | 0.3967 | 0.1232 |
| thread_defect | 106 | 0.4655 | 0.3396 | 0.3927 | 0.3438 | 0.1475 |
| broken_yarn | 34 | 0.4315 | 0.1765 | 0.2505 | 0.2074 | 0.0773 |
| foreign_body | 17 | 0.2783 | 0.2731 | 0.2757 | 0.2643 | 0.1131 |

Weak classes: broken_yarn, foreign_body. Image level: {'defective_images': 514, 'clean_images': 16, 'tp': 432, 'fn': 82, 'fp': 0, 'tn': 16, 'image_recall': 0.8405, 'image_false_positive_rate': 0.0, 'note': 'only 16 defect-free test images; image-level FPR estimate is very uncertain'}.
CPU latency 46.1 ms/img (p95 63.3); model 5.47 MB.

- Test mAP50 0.495, mAP50-95 0.214 on 648 boxes in 530 images.
- Weak classes (AP50 < half of overall mAP50 or recall < 0.3): broken_yarn, foreign_body.
- Train/val loss gap at final epoch (box+cls): 0.556. Validation loss exceeds training loss noticeably: some overfitting or distribution shift.
- Training ran 15 epochs on CPU; metrics were still improving at the last epoch, so more epochs (or GPU training) would likely help.
- Image-level FPR rests on very few defect-free test images and should not be relied on.

Fusion experiment (val, yolo_hflip_proxy): {'yolo_only': 0.4946, 'yolo_hflip_proxy_only': 0.4714, 'fused_wbf': 0.5041, 'fused_nms': 0.4761, 'fused_confidence': 0.4799} -> selected **wbf**. Roboflow was not reachable/configured: the second detector is a horizontal-flip self-ensemble of the custom model. Rerun this script with Roboflow configured before relying on the selection.

Texture anomaly detector: test AUROC 0.6163 (13220 tiles). Weak; used only to route no-detection results to REVIEW.

## 5. Model weight location

`models/weights/best.pt` (verified by SHA-256 against `model_metadata.json` at load time)

## 6. Running the application

See README.md (install, `flask --app app init-db`, `create-user --admin`, `gunicorn -c gunicorn.conf.py "app:create_app()"`).

## 7. Test results

| | Count |
|---|---|
| Total checks executed | 429 |
| Passed | 426 |
| Failed | 0 |
| Blocked / skipped | 0 |
| Environment warnings | 3 |
| Automated pytest cases | 188 |
| Live E2E steps/scenarios | 27 |
| Environment checks | 43 |
| Browser visual QA checks (4 viewports + interactions) | 171 |
| Line coverage (application packages) | 90.9% of 2044 statements |

Critical bugs remaining: **none known**

Full table: `reports/QA_REPORT.md`.

Live E2E: 27/27 steps passed; performance {'startup_s': 1.69, 'inspection_request_s': 1.61, 'pdf_generation_s': 0.04, 'concurrent_4_total_s': 1.22, 'concurrent_4_each_s': [0.99, 0.9, 1.03, 0.5]}.

## 8. Deployment URL

None. No externally reachable host was available from the build environment. The production server (gunicorn) was run and exercised locally by the E2E script; Docker and systemd instructions are in DEPLOYMENT.md.

## 9. Remaining limitations

- Model A (Roboflow) was never called live: the Roboflow hosts are blocked by the build environment's network policy, and no Roboflow model ID was provided. Its client is tested with mocked transports and a local HTTP stand-in. Configure `ROBOFLOW_*` and rerun `python -m training.fusion_experiment`.
- CPU-only training: few epochs; the model was still improving (see findings). GPU training with more epochs is the main lever for accuracy.
- Public-domain fabric-defect-detection-lbvbi (7,276 images) could not be used (Git LFS blocked); Kaggle/Zenodo/HF/MVTec blocked.
- Training images are 640x640 Roboflow exports (close-ups); performance on full-width roll imagery is untested.
- Decision limits are uncalibrated defaults; no production accept/reject records exist to calibrate them.
- No segmentation: sizes are bounding-box approximations; physical units only with scale calibration.
- Anomaly detector is weak (see AUROC).