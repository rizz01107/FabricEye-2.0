# FabricEye 2.0 — AI Fabric Quality Inspector

> A hackathon project by Muhammad Rizwan, Amina, Ayesha, Afaq, Salman and Ikhtiar — built together as a team.

FabricEye 2.0 is an AI-powered fabric quality inspection system. It checks fabric images for visible defects, analyses the findings with an LLM, and returns a clear quality verdict — **PASS**, **REVIEW**, or **REJECT** — with the inspection history saved and exportable as a PDF report.

## Team

All team members are equal contributors to FabricEye 2.0.

| Name | GitHub | Contribution |
| --- | --- | --- |
| Muhammad Rizwan | [@rizz01107](https://github.com/rizz01107) | Lead — Model |
| Amina | [@Aminaghaffar-hashtag12345678](https://github.com/Aminaghaffar-hashtag12345678) | Frontend |
| Ayesha | [@ayeshabatool567](https://github.com/ayeshabatool567) | RAG |
| Afaq | [@afaq-akram26](https://github.com/afaq-akram26) | Gemini + PDF |
| Salman | [@SalmanHabib5618](https://github.com/SalmanHabib5618) | Testing |
| Ikhtiar | [@ikhtarzab-eng](https://github.com/ikhtarzab-eng) | Slides |



## The Problem

Manual fabric inspection is slow, inconsistent, and easy to get wrong when defects are small. FabricEye 2.0 automates the first pass: detect the defect, explain what it means, and decide what should happen to the fabric next.

## How It Works

```text
Login
  |
  v
Dashboard  --->  Upload / capture fabric image
  |
  v
Image validation
  |
  v
Roboflow defect detection  (hole | stain | tear)
  |
  v
Groq AI analysis  (severity, explanation, recommendation)
  |
  v
Verdict:  PASS  /  REVIEW  /  REJECT
  |
  +--->  Saved to SQLite inspection history
  |
  +--->  Exportable PDF report (FPDF2)
```

1. **Login** — The inspector signs in before accessing the system.
2. **Dashboard** — A central workspace for starting inspections and reviewing past results.
3. **Validation** — The submitted fabric image is validated before it is processed, so unusable inputs are caught early.
4. **Defect detection (Roboflow)** — A Roboflow computer-vision model detects fabric defects, including:
   - **Hole**
   - **Stain**
   - **Tear**
5. **AI analysis (Groq)** — Groq-powered analysis interprets the detections and explains the likely impact on fabric quality.
6. **Verdict** — Every inspection ends in one of three decisions:

   | Verdict | Meaning |
   | --- | --- |
   | **PASS** | No significant defect found — the fabric can move forward. |
   | **REVIEW** | A possible or borderline defect needs a human check. |
   | **REJECT** | A serious defect was found — the fabric should not pass quality control. |

7. **History (SQLite)** — Inspection results are stored in an SQLite database so previous checks can be reviewed from the dashboard.
8. **PDF report (FPDF2)** — A PDF quality report can be generated for an inspection using FPDF2.

## Architecture

| Layer | Responsibility |
| --- | --- |
| **Frontend** | Login, dashboard, image submission, results and verdict display (HTML, CSS, JavaScript) |
| **Backend / App** | Application logic and inspection workflow (Python, Streamlit / Flask) |
| **Validation** | Checks the submitted image before detection runs |
| **Detection** | Roboflow model that locates and classifies hole, stain and tear defects |
| **Analysis** | Groq LLM analysis that interprets detections and supports the verdict |
| **Decision** | PASS / REVIEW / REJECT quality verdict |
| **Storage** | SQLite database for inspection history |
| **Reporting** | PDF report generation with FPDF2 |

## Tech Stack

- **Frontend:** HTML, CSS, JavaScript
- **Backend:** Python, Streamlit / Flask
- **Computer vision:** Roboflow
- **AI analysis:** Groq
- **Database:** SQLite
- **PDF generation:** FPDF2

## Roles & Tasks Plan

| Team Member | GitHub | Role / Task | Focus |
| --- | --- | --- | --- |
| Muhammad Rizwan | [@rizz01107](https://github.com/rizz01107) | Lead — Model | Roboflow defect-detection model for hole, stain and tear; integration |
| Amina | [@Aminaghaffar-hashtag12345678](https://github.com/Aminaghaffar-hashtag12345678) | Frontend | Login, dashboard, image upload and result screens (HTML/CSS/JavaScript) |
| Ayesha | [@ayeshabatool567](https://github.com/ayeshabatool567) | RAG | Retrieval-augmented generation for fabric-quality knowledge and defect guidance |
| Afaq | [@afaq-akram26](https://github.com/afaq-akram26) | Gemini + PDF | Gemini-based analysis and PDF quality report generation |
| Salman | [@SalmanHabib5618](https://github.com/SalmanHabib5618) | Testing | Testing the inspection flow, defect cases and PASS/REVIEW/REJECT verdicts |
| Ikhtiar | [@ikhtarzab-eng](https://github.com/ikhtarzab-eng) | Slides | Hackathon presentation slides and demo story |

## Today's Target — Saturday, 19 December 2026

Get the core inspection flow working end to end:

```text
Upload fabric image  --->  Defect detection with bounding box  --->  Result
```

- [ ] Upload a fabric image from the dashboard
- [ ] Run defect detection on the uploaded image
- [ ] Show a bounding box around each detected defect (hole / stain / tear)
- [ ] Display the inspection result with the PASS / REVIEW / REJECT verdict

## Presentation

The hackathon presentation for this project is included in this repository:

- [`FabricEye_2.0_PPT_0_knj3.pptx`](FabricEye_2.0_PPT_0_knj3.pptx)

Built together by Muhammad Rizwan, Amina, Ayesha, Afaq, Salman and Ikhtiar as a hackathon project to make fabric quality inspection faster, more consistent, and easier to act on.
