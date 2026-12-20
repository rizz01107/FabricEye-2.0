# FabricEye 2.0

AI fabric quality inspection: two independent detectors (a Roboflow-hosted model and a
custom-trained YOLO11n), prediction comparison and fusion, computer-vision analytics,
explainable severity and PASS / REJECT / REVIEW decisions, and PDF inspection reports.

> Status and measured results: see `COMPLETION_REPORT.md`, `models/weights/evaluation_report.md`,
> `datasets/reports/dataset_report.md` and `reports/QA_REPORT.md`. Numbers are never hard-coded in the docs.

## Architecture

```
upload ─► validation (content-checked, EXIF, size) ─┬─► Model A: Roboflow hosted API ─┐
                                                    └─► Model B: custom YOLO11n ──────┤ (run concurrently)
                                                                                     ▼
            normalisation ─► IoU matching ─► comparison / disagreement ─► fusion (WBF | NMS | confidence)
                                                                                     ▼
   geometry · texture (LBP, GLCM, Gabor, edges) · texture anomaly (Isolation Forest) · spatial (heatmap, grid, DBSCAN)
                                                                                     ▼
                  severity engine (minor … critical) ─► quality engine (QI, density, agreement, confidence)
                                                                                     ▼
                     PASS / REJECT / REVIEW + explanation ─► SQLite ─► web UI ─► PDF report
```

| Path | Purpose |
|---|---|
| `training/` | dataset acquisition, validation, class mapping, preprocessing, leakage-safe split, report, training, evaluation, fusion experiment, ONNX export |
| `models/` | Roboflow client, YOLO detector, fusion, model registry, trained weights + metadata |
| `ai_engine/` | preprocessing, pipeline, measurements, texture, anomaly, spatial, severity, quality, confidence; `quality_profiles.json` |
| `services/` | inspection workflow, image storage, analytics, reports |
| `database/` | schema/migrations, connection + transactions, repositories |
| `reports/pdf_generator.py` | FPDF2 report |
| `frontend/` | 8 Jinja pages + error page, vendored Bootstrap/Chart.js (no CDN), strict CSP |
| `tests/` | pytest suites; `scripts/` live E2E, performance, environment and QA report |

## User interface

Dark industrial theme (light theme toggle), collapsible sidebar, animated but restrained motion (respects
`prefers-reduced-motion`), strict CSP with no inline scripts or styles. The new-inspection page runs a
background job and shows **real** stage-by-stage progress polled from `/api/jobs/<id>`; boxes are drawn only
from saved model predictions. The detection viewer offers Fused / Original / Roboflow / Custom YOLO / Heatmap /
Compare views with zoom, pan and a comparison slider. Visual assets and their licences: `ASSETS.md`.
Browser QA: `python scripts/visual_qa.py --db <db> --storage <dir>`.

## Install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # CPU torch: pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
cp .env.example .env                     # set FABRICEYE_SECRET_KEY; optionally the ROBOFLOW_* variables
flask --app app init-db
flask --app app create-user --admin      # prompts for username and password (min 10 characters)
```

## Run

```bash
flask --app app run                                   # development, http://127.0.0.1:5000
gunicorn -c gunicorn.conf.py "app:create_app()"       # production, port 8000
```

Model A is enabled only when `ROBOFLOW_API_KEY`, `ROBOFLOW_MODEL_ID` and `ROBOFLOW_MODEL_VERSION`
are set. Without it, inspections run on the custom model and are flagged **REVIEW** with the reason.
If the Roboflow model uses class names outside the FabricEye taxonomy, map them in
`models/roboflow_class_map.json` (`{"<roboflow class>": "<hole|stain|knot|line|thread_defect|broken_yarn|foreign_body>" or null}`).

## Reproduce the data and model

```bash
python -m training.dataset_downloader      # clones licensed Roboflow-export mirrors from GitHub (pinned commits)
python -m training.dataset_preprocessor    # validation, polygon->box, taxonomy, pHash near-duplicate groups
python -m training.dataset_splitter        # leakage-safe 70/15/15 split, writes datasets/fabriceye.yaml
python -m training.dataset_report          # charts + dataset_report.md
python -m training.train                   # checkpointed; rerun to resume after interruption
python -m training.evaluate                # val-calibrated threshold, independent test metrics
python -m ai_engine.calibrate_severity     # severity size bands from training data
python -m ai_engine.anomaly_detection --train
python -m training.fusion_experiment       # rerun with Roboflow configured
```

## Test

```bash
python -m pytest tests -q                  # unit + integration + security + in-process E2E
python scripts/e2e_workflow.py             # live gunicorn workflow incl. restart persistence
python scripts/perf_benchmark.py
python scripts/env_check.py
python scripts/qa_report.py                # -> reports/QA_REPORT.md
```

## Important limitations

- Bounding boxes approximate defect extent; there is no segmentation. Physical units appear only with a px/mm scale calibration.
- Detection confidence is model certainty and is never used as severity.
- Decision limits (pass/reject Quality Index, area limits) are documented defaults, **not** calibrated against production outcomes;
  calibrate them on your own inspected rolls (Settings page). Severity size bands and the YOLO confidence threshold are calibrated from data.
- A no-detection result is not proof of defect-free fabric.
- Dataset attribution (CC BY 4.0): Roboflow Universe datasets by *hammad-mehdi* (Textile; fabric defect) and
  *TILDA Fabric Defect Detection and Classification* (Patterned Fabric TILDA). See `datasets/reports/dataset_report.md`.
