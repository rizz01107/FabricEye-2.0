"""PDF report generation and content verification."""
import json

import pytest
from pypdf import PdfReader

from reports.pdf_generator import build_report
from tests.conftest import ROOT


def fake_inspection(tmp_path, n_det=3, decision="REJECT"):
    import cv2
    import numpy as np
    img = np.full((400, 600, 3), 150, np.uint8)
    (tmp_path / "originals").mkdir(); (tmp_path / "annotated").mkdir()
    cv2.imwrite(str(tmp_path / "originals" / "o.jpg"), img)
    cv2.imwrite(str(tmp_path / "annotated" / "a.jpg"), img)
    dets = []
    for i in range(n_det):
        base = dict(class_name="hole", original_class="Hole", confidence=0.8, x1=10 + i, y1=10, x2=50 + i, y2=60,
                    match_status="matched", width_px=40, height_px=50, bbox_area_fraction=0.0083, region="top-left",
                    severity="critical", width_mm=None, height_mm=None)
        dets += [dict(base, kind="raw", model_source="yolo"), dict(base, kind="raw", model_source="roboflow"),
                 dict(base, kind="fused", model_source="fused")]
    sev_items = [{"index": i, "class_name": "hole", "severity": "critical", "severity_score": 80, "provisional": False,
                  "explanation": ["defect type 'hole' base severity 4/4", "very large"]} for i in range(n_det)]
    return {
        "inspection_code": "FE-TEST-001", "decision": decision, "lot_number": "LOT-Ü-9", "roll_number": "R-1",
        "fabric_type": "denim", "fabric_composition": "cotton", "fabric_color": "indigo", "production_batch": "B1",
        "inspector_name": "Ayşe Inspector", "inspection_date": "2026-12-20", "image_width": 600, "image_height": 400,
        "image_sha256": "f" * 64, "px_per_mm": None, "notes": "Line\nbreak", "original_path": "originals/o.jpg",
        "annotated_path": "annotated/a.jpg", "detections": dets,
        "model_predictions": [{"model_source": "yolo", "status": "ok", "version": "fabriceye-yolo11n", "latency_ms": 120.5, "error": ""},
                              {"model_source": "roboflow", "status": "ok", "version": "roboflow:m/1", "latency_ms": 300.0, "error": ""}],
        "quality": {"quality_index": 52.0, "model_agreement_score": 1.0, "inspection_confidence": 0.81,
                    "defect_density_score": 70.0, "severity_distribution": {"minor": 0, "moderate": 0, "major": 0, "critical": n_det},
                    "explanation": ["3 critical defect(s) detected with adequate confidence"],
                    "recommendations": ["Hold the roll", "Inspect needles"],
                    "analysis": {"severity": {"items": sev_items, "basis": "relative", "distribution": {}},
                                 "comparison": {"matched": n_det, "roboflow_only": 0, "yolo_only": 0, "class_conflicts": []},
                                 "fusion": {"method": "wbf", "iou": 0.5},
                                 "quality_full": {"profile_label": "Denim", "penalty_points": 12, "thresholds": {"pass_qi": 75},
                                                  "calibration_note": "NOT calibrated"}}},
    }


def text_of(path):
    return "\n".join(p.extract_text() for p in PdfReader(str(path)).pages)


def test_pdf_created_opens_and_contains_fields(tmp_path):
    insp = fake_inspection(tmp_path)
    out = build_report(insp, tmp_path, tmp_path / "reports" / "r.pdf", {"yolo": {"metadata": {}}, "roboflow": {}})
    assert out.read_bytes()[:5] == b"%PDF-"
    t = text_of(out)
    for s in ("FabricEye 2.0", "FE-TEST-001", "REJECT", "LOT-", "Quality Index", "Model A - Roboflow", "Model B - custom YOLO",
              "Fused predictions", "Severity analysis", "Recommendations", "Inspector signature", "52.0", "CRITICAL", "Page 1/"):
        assert s in t, s


def test_pdf_many_detections_paginate(tmp_path):
    insp = fake_inspection(tmp_path, n_det=60)
    out = build_report(insp, tmp_path, tmp_path / "r.pdf", {})
    assert len(PdfReader(str(out)).pages) >= 3


def test_pdf_no_detections_and_missing_images(tmp_path):
    insp = fake_inspection(tmp_path, n_det=0, decision="PASS")
    insp["annotated_path"] = "annotated/missing.jpg"
    out = build_report(insp, tmp_path, tmp_path / "r.pdf", {})
    t = text_of(out)
    assert "PASS" in t and "No detections" in t


def test_pdf_images_embedded(tmp_path):
    out = build_report(fake_inspection(tmp_path), tmp_path, tmp_path / "r.pdf", {})
    assert sum(len(p.images) for p in PdfReader(str(out)).pages) >= 2
