"""Severity and quality decision engine."""
import copy
import json

import pytest

from ai_engine import confidence_analysis, defect_measurement, spatial_analysis
from ai_engine.quality_engine import QualityEngine
from ai_engine.severity_engine import SeverityEngine
from models import prediction_fusion as pf
from tests.conftest import ROOT, det

PROF = ROOT / "ai_engine" / "quality_profiles.json"
W = H = 640


def run(dets, fabric="general", rf="ok", yo="ok", px_per_mm=None, anomaly=None, rf_dets=None, img_info=None,
        profiles=PROF):
    sev = SeverityEngine(profiles)
    q = QualityEngine(profiles)
    meas, msum = defect_measurement.measure(dets, W, H, px_per_mm)
    sp = spatial_analysis.analyse(dets, W, H)
    s = sev.assess(dets, meas, sp, fabric, px_per_mm)
    rfd = rf_dets if rf_dets is not None else [d for d in dets]
    cmp = pf.compare(rfd if rf == "ok" else [], dets if yo == "ok" else [], W, H)
    dis = pf.disagreement(cmp, rf, yo)
    anomaly = anomaly or {"status": "ok", "anomalous_fraction": 0.0}
    conf = confidence_analysis.inspection_confidence(dets, cmp, rf, yo, img_info or {}, anomaly)
    return s, q.assess(s, msum, sp, cmp, dis, conf, anomaly, rf, yo, W, H, fabric, px_per_mm, dets)


def box_for_fraction(cls, frac, conf=0.9, x=10, y=10):
    side = (frac * W * H) ** 0.5
    return det(cls, x, y, x + side, y + side, conf)


cfg = json.loads(PROF.read_text())


def test_all_four_severity_categories_reachable():
    q = cfg["size_quantiles"]
    cases = {
        "minor": box_for_fraction(2, q["knot"]["p50"] * 0.5),            # small knot
        "moderate": box_for_fraction(1, q["stain"]["p80"] * 0.9),        # stain above median
        "major": box_for_fraction(0, q["hole"]["p80"] * 0.9),            # above-median hole (base 4)
        "critical": box_for_fraction(0, q["hole"]["p95"] * 1.05),        # very large hole
    }
    for expected, d in cases.items():
        s, _ = run([d])
        assert s["items"][0]["severity"] == expected, (expected, s["items"][0])


def test_confidence_does_not_change_severity_score():
    hi, _ = run([box_for_fraction(0, 0.05, conf=0.95)])
    lo, _ = run([box_for_fraction(0, 0.05, conf=0.30)])
    assert hi["items"][0]["severity_score"] == lo["items"][0]["severity_score"]
    assert lo["items"][0]["provisional"] and not hi["items"][0]["provisional"]


def test_larger_defect_more_severe():
    small, _ = run([box_for_fraction(1, 0.001)])
    large, _ = run([box_for_fraction(1, 0.3)])
    assert large["items"][0]["severity_score"] > small["items"][0]["severity_score"]


def test_fabric_profile_changes_severity():
    d = box_for_fraction(2, 0.002)  # knot
    gen, _ = run([d], "general")
    prem, _ = run([d], "premium")
    assert prem["items"][0]["severity_score"] > gen["items"][0]["severity_score"]


def test_cluster_raises_severity():
    one, _ = run([box_for_fraction(1, 0.001, x=100, y=100)])
    many, _ = run([box_for_fraction(1, 0.001, x=100 + i * 12, y=100) for i in range(4)])
    assert many["items"][0]["severity_score"] > one["items"][0]["severity_score"]


def test_pass_when_clean_and_both_models_agree():
    s, q = run([box_for_fraction(2, 0.0005)])
    assert q["decision"] == "PASS" and q["quality_index"] >= cfg["profiles"]["general"]["pass_qi"]


def test_no_detection_pass_includes_caveat():
    _, q = run([])
    assert q["decision"] == "PASS"
    assert any("not proof" in e for e in q["explanation"])


def test_reject_on_confirmed_critical():
    _, q = run([box_for_fraction(0, 0.6)])
    assert q["decision"] == "REJECT" and any("critical" in r for r in q["reject_reasons"])


def test_small_hole_is_moderate_like_four_point_short_defect():
    s, _ = run([box_for_fraction(0, cfg["size_quantiles"]["hole"]["p50"] * 0.5)])
    assert s["items"][0]["severity"] == "moderate"


def test_low_confidence_critical_goes_to_review_not_reject():
    _, q = run([box_for_fraction(0, 0.6, conf=0.3)])
    assert q["decision"] == "REVIEW"


def test_reject_on_low_quality_index():
    dets = [box_for_fraction(1, 0.03, x=10 + (i % 5) * 120, y=10 + (i // 5) * 120) for i in range(12)]
    _, q = run(dets)
    assert q["decision"] == "REJECT" and any("Quality Index" in r for r in q["reject_reasons"])


def test_borderline_band_goes_to_review():
    p = cfg["profiles"]["general"]
    # find a defect count whose QI lands in [reject_qi, pass_qi)
    for n in range(1, 15):
        dets = [box_for_fraction(1, 0.03, x=10 + (i % 5) * 120, y=10 + (i // 5) * 120) for i in range(n)]
        _, q = run(dets)
        if p["reject_qi"] <= q["quality_index"] < p["pass_qi"]:
            assert q["decision"] == "REVIEW"
            assert any("borderline" in r for r in q["review_reasons"])
            return
    pytest.fail("no borderline configuration found")


def test_boundary_exactly_pass_qi_passes(tmp_path):
    doc = copy.deepcopy(cfg)
    pts = doc["penalty_points"]["moderate"]
    doc["profiles"]["general"]["pass_qi"] = 100 - pts * doc["qi_points_scale"]  # QI equals pass limit exactly
    p = tmp_path / "p.json"; p.write_text(json.dumps(doc))
    s, q = run([box_for_fraction(1, cfg["size_quantiles"]["stain"]["p80"] * 0.9)], profiles=p)
    assert s["items"][0]["severity"] == "moderate"
    assert q["quality_index"] == doc["profiles"]["general"]["pass_qi"] and q["decision"] == "PASS"


def test_model_disagreement_triggers_review():
    yolo = [box_for_fraction(2, 0.0005)]
    rf = [det(1, 10, 10, 10 + (0.0005 * W * H) ** 0.5, 10 + (0.0005 * W * H) ** 0.5, 0.9, "roboflow")]
    _, q = run(yolo, rf_dets=rf)
    assert q["decision"] == "REVIEW" and any("conflicting classes" in r for r in q["review_reasons"])


def test_one_model_unavailable_triggers_review():
    _, q = run([box_for_fraction(2, 0.0005)], rf="unavailable")
    assert q["decision"] == "REVIEW" and q["model_agreement_score"] is None


def test_both_models_failed_is_review_with_reason():
    _, q = run([], rf="error", yo="unavailable")
    assert q["decision"] == "REVIEW" and "no detection model" in q["review_reasons"][0]


def test_anomaly_without_detections_triggers_review():
    _, q = run([], anomaly={"status": "ok", "anomalous_fraction": 0.4})
    assert q["decision"] == "REVIEW"


def test_missing_image_info_handled():
    _, q = run([box_for_fraction(2, 0.0005)], img_info={})
    assert q["decision"] in ("PASS", "REVIEW", "REJECT") and 0 <= q["inspection_confidence"] <= 1


def test_calibrated_scale_uses_four_point_and_points_per_area():
    s, q = run([det(0, 0, 0, 400, 20)], px_per_mm=4.0)  # 100 mm = 3.9 in long hole
    assert "4-point" in s["items"][0]["explanation"][1]
    assert q["points_per_100_sq_yd"] is not None


def test_explanations_present_for_every_decision():
    for dets in ([], [box_for_fraction(0, 0.6)], [box_for_fraction(0, 0.6, conf=0.3)]):
        _, q = run(dets)
        assert q["explanation"] and isinstance(q["explanation"][0], str)
        assert "NOT calibrated" in q["calibration_note"]


def test_reject_downgraded_to_review_when_models_disagree():
    big = box_for_fraction(0, 0.6)
    rf = [det(1, big.x1, big.y1, big.x2, big.y2, 0.9, "roboflow")]  # same place, other class
    _, q = run([big], rf_dets=rf)
    assert q["decision"] == "REVIEW" and "models disagree" in q["review_reasons"][0]
