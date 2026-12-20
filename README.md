# FabricEye 2.0 — AI Fabric Quality Inspector

**FabricEye 2.0** is a hackathon project by **DreamForge Hackers** that inspects a fabric image with **two independent defect detectors** — a Roboflow-hosted model and a custom-trained **YOLO11n** model — compares and fuses their predictions, and turns the result into an explainable **PASS / REVIEW / REJECT** decision with annotated images, analytics, history, and a downloadable PDF report.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue) ![Flask](https://img.shields.io/badge/Flask-3.1-black) ![YOLO11](https://img.shields.io/badge/YOLO11-Ultralytics-purple) ![Roboflow](https://img.shields.io/badge/Roboflow-Hosted%20API-orange) ![SQLite](https://img.shields.io/badge/SQLite-Database-lightgrey)

> This is a locally run hackathon application. There is no public live deployment claimed for this repository; run it with the setup steps below.

## Project Links

| Resource | Link |
| --- | --- |
| Product Requirements Document (PRD) | [Open PRD on Google Drive](https://drive.google.com/file/d/13Ig02jBOO0pteGV9lWUid0VfZm0xtNs4/view?usp=sharing) |
| Presentation Slides | [Open Slides on Google Drive](https://drive.google.com/file/d/1Aka9PqDnj4UGdV-9tjNdS-qE82MNk6kx/view?usp=sharing) |
| Demo Video | [Watch Demo Video on Google Drive](https://drive.google.com/file/d/1OpQt529gfwc_5TrvuoD9vrBKcdSM6YcG/view?usp=sharing) |
| Source Code | [github.com/rizz01107/FabricEye-2.0](https://github.com/rizz01107/FabricEye-2.0) |

## Problem

Manual fabric inspection is slow and inconsistent: inspectors can miss small defects, and different inspectors can judge the same fabric differently. FabricEye 2.0 supports the inspector by running two detectors on the same image, showing where they agree or disagree, and recording every inspection so quality can be reviewed over time instead of relying on memory or paper notes.

## Screenshots

| Dashboard | Fused Results |
| --- | --- |
| ![Dashboard](reports/screenshots/desktop_dashboard.png) | ![Fused results](reports/screenshots/desktop_results.png) |
| **History** | **Analytics** |
| ![History](reports/screenshots/desktop_history.png) | ![Analytics](reports/screenshots/desktop_analytics.png) |

## Features

### Inspection

- Login-protected Flask web app with Dashboard, New Inspection, History, Analytics, Model Performance, and Settings pages.
- Upload a single fabric image (JPG/JPEG/PNG/BMP/WEBP, content-validated with size and dimension checks) with inspector name, fabric/batch details, optional scale calibration, and notes.
- Two detectors run on the same image: **Model A** — Roboflow hosted API, and **Model B** — custom-trained YOLO11n (`models/weights/best.pt`).
- If the Roboflow key is missing or the API is unreachable, the inspection still completes with the local model and clearly labels the result as single-model.

### Defect Classes

The canonical defect classes used across both models are:

`hole` · `stain` · `tear` · `thread_error` · `color_variation` · `contamination` · `wrinkle`

### Results and Decision

- Prediction normalisation, IoU matching, model comparison, and disagreement detection between the two detectors.
- Configurable fusion strategies: Weighted Box Fusion (WBF), NMS, or confidence-based selection.
- Annotated result views: fused, original, Roboflow, custom YOLO, heatmap, and side-by-side compare.
- Computer-vision analytics per defect, including severity, affected area, location, and density, plus an overall quality score.
- Explainable **PASS / REVIEW / REJECT** decision with a decision trace, so a human reviewer can see why the verdict was given and can record a review/override.

### Dashboard, History, and Analytics

- Dashboard with total inspections, passed, rejected, and pending-review counts, a quality trend chart, and defect distribution.
- Searchable, filterable inspection history (by decision, fabric type, and date range) stored in SQLite.
- Analytics page with defect, decision, and quality trends over time.
- Model Performance page that reads the recorded evaluation data from the repository instead of hard-coding numbers in the UI.
- Settings page for thresholds, fusion strategy, and model configuration (persisted in the database, with environment-variable overrides).

### Reports and API

- Downloadable PDF inspection report per inspection (generated with ReportLab), including annotated images and the decision.
- JSON API endpoints for health, inspection, history, analytics, and settings (`/api/health`, `/api/inspect`, `/api/history`, `/api/analytics`, `/api/settings`).

## How It Works

```text
Upload image
  -> validation (content check, EXIF handling, size/dimension limits)
  -> Model A: Roboflow hosted API  ----\
  -> Model B: custom YOLO11n       -----+--> normalisation -> IoU matching
                                         -> comparison / disagreement
                                         -> fusion (WBF | NMS | confidence)
                                         -> CV analytics + severity + quality score
                                         -> PASS / REVIEW / REJECT decision + trace
                                         -> SQLite history + PDF report
```

## Tech Stack

| Area | Technology |
| --- | --- |
| Language | Python 3.11+ |
| Web framework | Flask 3.1, Jinja2 templates, Gunicorn (production) |
| Frontend | HTML, CSS, JavaScript, Bootstrap 5, Chart.js |
| Object detection | Ultralytics YOLO11n (custom-trained, `best.pt`), Roboflow hosted API |
| Computer vision | OpenCV, Pillow, NumPy |
| Database | SQLite (via Python `sqlite3`, WAL mode) |
| Reports | ReportLab (PDF generation) |
| Configuration | python-dotenv (`.env` file) |
| Deployment files | Dockerfile, `render.yaml`, `Procfile` (see `DEPLOYMENT.md`) |

**Keywords:** fabric defect detection, textile quality inspection, computer vision, object detection, YOLO11, Roboflow, prediction fusion, Weighted Box Fusion, Flask, SQLite, PDF reporting, quality control, hackathon project.

## Getting Started

### Prerequisites

- Python 3.11 or newer
- A Roboflow API key and model ID for the hosted model (optional — without it, the app runs in local single-model mode)

### Setup and Run (local)

```bash
git clone https://github.com/rizz01107/FabricEye-2.0.git
cd FabricEye-2.0

python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env   # Windows: copy .env.example .env
# Edit .env and set SECRET_KEY, ROBOFLOW_API_KEY, and ROBOFLOW_MODEL_ID

python scripts/create_admin.py   # create the first admin/login user
python app.py
```

Then open <http://127.0.0.1:5000> in your browser and log in with the user you created.

Optional demo data:

```bash
python scripts/seed_demo_data.py
```

### Configuration

Configuration is read from environment variables (see `.env.example` for the full list), including `SECRET_KEY`, `ROBOFLOW_API_KEY`, `ROBOFLOW_MODEL_ID`, `YOLO_MODEL_PATH`, `DATABASE_PATH`, `UPLOAD_FOLDER`, `FUSION_STRATEGY`, and the PASS/REVIEW decision thresholds. Never commit a real `.env` file or API key.

### Tests

```bash
pip install pytest
python -m pytest tests -q
```

### Docker / Deployment

A `Dockerfile`, `render.yaml`, and `Procfile` are included. See [`DEPLOYMENT.md`](DEPLOYMENT.md) for the commands and for honest notes on what has and has not been verified in a deployment environment.

## Project Structure

```text
FabricEye-2.0/
|-- app.py                  # Flask application entry point and routes
|-- config.py               # Environment-based configuration
|-- ai_engine/              # CV analytics, severity, decision, explainability
|-- models/                 # Roboflow client, YOLO detector, prediction fusion, weights
|-- database/               # SQLite schema and data access
|-- services/               # Inspection, analytics, auth, settings services
|-- frontend/               # Jinja2 templates and static CSS/JS
|-- reports/                # PDF report generator, screenshots, QA report
|-- datasets/               # Dataset metadata and reports
|-- training/               # Training and evaluation scripts
|-- scripts/                # Admin creation, demo seed, maintenance scripts
|-- tests/                  # Automated tests
|-- requirements.txt
|-- Dockerfile / render.yaml / Procfile
`-- DEPLOYMENT.md
```

## Documentation in This Repository

- [`DEPLOYMENT.md`](DEPLOYMENT.md) — deployment options and verification status
- [`COMPLETION_REPORT.md`](COMPLETION_REPORT.md) — project status report
- [`models/weights/evaluation_report.md`](models/weights/evaluation_report.md) — recorded model evaluation
- [`datasets/reports/dataset_report.md`](datasets/reports/dataset_report.md) — dataset report
- [`reports/QA_REPORT.md`](reports/QA_REPORT.md) — QA report

Performance figures, where they exist, live in those evaluation/QA documents and are intentionally not repeated as marketing claims here.

## Limitations

- The app inspects one uploaded image at a time; it is not a live camera or production-line system.
- The Roboflow model needs internet access and a valid API key; without it, results are single-model and labelled as such.
- Decision thresholds are configurable defaults and should be calibrated against a factory's own quality standards before any real production use.
- SQLite storage is intended for local/hackathon use, not multi-user production scale.

## Team — DreamForge Hackers

| Member | Role |
| --- | --- |
| Muhammad Rizwan ([@rizz01107](https://github.com/rizz01107)) | Team Leader |
| Amina Abdul Ghaffar ([@Aminaghaffar-hashtag12345678](https://github.com/Aminaghaffar-hashtag12345678)) | Team Member |
| Ayesha Batool ([@ayeshabatool567](https://github.com/ayeshabatool567)) | Team Member |
| Afaq Akram ([@afaq-akram26](https://github.com/afaq-akram26)) | Team Member |
| Salman Khan ([@SalmanHabib5618](https://github.com/SalmanHabib5618)) | Team Member |
| Ikhtiar Zeb ([@ikhtarzab-eng](https://github.com/ikhtarzab-eng)) | Team Member |

## Acknowledgements

Built for a hackathon by DreamForge Hackers. Thanks to the open-source communities behind Flask, Ultralytics YOLO, OpenCV, and Roboflow.
