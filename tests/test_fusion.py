"""Prediction matching, comparison, fusion and disagreement handling."""
import pytest

from models import prediction_fusion as pf
from models.schema import iou
from tests.conftest import det


def test_iou_basic():
    a = det(0, 0, 0, 10, 10); b = det(0, 5, 0, 15, 10)
    assert iou(a, b) == pytest.approx(50 / 150)
    assert iou(a, det(0, 20, 20, 30, 30)) == 0.0
    assert iou(a, a) == pytest.approx(1.0)


def test_iou_degenerate_box_no_nan():
    assert iou(det(0, 5, 5, 5, 5), det(0, 5, 5, 5, 5)) == 0.0


def test_match_one_to_one_greedy_by_iou():
    rf = [det(0, 0, 0, 10, 10, src="roboflow"), det(1, 50, 50, 60, 60, src="roboflow")]
    yo = [det(0, 1, 1, 11, 11), det(0, 0, 0, 9, 10), det(2, 100, 100, 110, 110)]
    pairs, ru, yu = pf.match(rf, yo, 0.5)
    assert len(pairs) == 1 and pairs[0][1].x1 == 0  # the higher-IoU candidate wins
    assert len(ru) == 1 and len(yu) == 2


def test_compare_counts_and_class_conflict():
    rf = [det(0, 0, 0, 10, 10, src="roboflow"), det(1, 40, 40, 50, 50, src="roboflow")]
    yo = [det(0, 0, 0, 10, 10), det(2, 40, 40, 50, 50), det(3, 80, 80, 90, 90)]
    c = pf.compare(rf, yo, 100, 100)
    assert c["matched"] == 2 and c["matched_same_class"] == 1
    assert len(c["class_conflicts"]) == 1 and c["class_conflicts"][0]["roboflow"] == "stain"
    assert c["yolo_only"] == 1 and c["roboflow_only"] == 0
    assert c["agreement_score"] == pytest.approx(1 / 3, abs=1e-4)


def test_compare_both_empty_is_full_agreement():
    assert pf.compare([], [], 100, 100)["agreement_score"] == 1.0


def test_wbf_merges_matching_boxes_and_keeps_provenance():
    rf = [det(0, 0, 0, 10, 10, 0.9, "roboflow")]
    yo = [det(0, 2, 0, 12, 10, 0.6)]
    out = pf.fuse(rf, yo, "wbf")
    assert len(out) == 1
    f = out[0]
    assert f.sources == ["roboflow", "yolo"] and f.match_status == "matched" and f.model_source == "fused"
    assert 0 < f.x1 < 2 and f.confidence == pytest.approx(0.75)


def test_wbf_does_not_merge_different_classes_from_same_model():
    out = pf.fuse([], [det(0, 0, 0, 10, 10), det(1, 0, 0, 10, 10)], "wbf")
    assert len(out) == 2 and {o.class_name for o in out} == {"hole", "stain"}


def test_wbf_single_model_box_is_downweighted_when_both_available():
    out = pf.fuse([], [det(0, 0, 0, 10, 10, 0.8)], "wbf")
    assert out[0].confidence == pytest.approx(0.4) and out[0].match_status == "yolo_only"


def test_wbf_keeps_two_boxes_from_same_model_separate():
    out = pf.fuse([], [det(0, 0, 0, 10, 10, 0.8), det(0, 1, 1, 11, 11, 0.7)], "wbf")
    assert len(out) == 2


def test_nms_removes_duplicates():
    rf = [det(0, 0, 0, 10, 10, 0.9, "roboflow")]
    yo = [det(0, 1, 1, 10, 10, 0.6), det(0, 50, 50, 60, 60, 0.7)]
    out = pf.fuse(rf, yo, "nms")
    assert len(out) == 2
    top = max(out, key=lambda d: d.confidence)
    assert top.confidence == 0.9 and set(top.sources) == {"roboflow", "yolo"}


def test_confidence_selection():
    out = pf.fuse([det(0, 0, 0, 10, 10, 0.4, "roboflow")], [det(0, 0, 0, 10, 10, 0.7)], "confidence")
    assert len(out) == 1 and out[0].confidence == 0.7


def test_only_one_model_available_passes_through_unchanged():
    yo = [det(0, 0, 0, 10, 10, 0.8)]
    out = pf.fuse([], yo, "wbf", rf_available=False, yolo_available=True)
    assert out[0].confidence == 0.8 and out[0].sources == ["yolo"]


def test_both_models_unavailable_gives_nothing():
    assert pf.fuse([], [], rf_available=False, yolo_available=False) == []


def test_unmapped_roboflow_classes_not_fused():
    rf = [det(None, 0, 0, 10, 10, 0.9, "roboflow", name="unmapped:weird")]
    out = pf.fuse(rf, [], "wbf")
    assert out == []


def test_disagreement_flags():
    c = pf.compare([det(0, 0, 0, 10, 10, src="roboflow")], [det(1, 0, 0, 10, 10)], 100, 100)
    d = pf.disagreement(c, "ok", "ok")
    assert d["significant"] and any("conflicting classes" in r for r in d["reasons"])
    d2 = pf.disagreement(pf.compare([], [det(0, 0, 0, 1, 1)], 10, 10), "unavailable", "ok")
    assert not d2["significant"] and "Roboflow model unavailable" in d2["reasons"][0]


@pytest.mark.parametrize("conf", [0.05, 0.5, 0.99])
def test_fusion_confidence_in_range(conf):
    out = pf.fuse([det(0, 0, 0, 10, 10, conf, "roboflow")], [det(0, 0, 0, 10, 10, conf)], "wbf")
    assert 0 <= out[0].confidence <= 1


def test_class_conflict_fused_once_not_double_counted():
    rf = [det(0, 0, 0, 10, 10, 0.8, "roboflow")]
    yo = [det(1, 0, 0, 10, 10, 0.6)]
    for m in ("wbf", "nms", "confidence"):
        out = pf.fuse(rf, yo, m)
        assert len(out) == 1, m
        assert out[0].match_status == "class_conflict" and out[0].class_name == "hole"
        assert out[0].confidence == pytest.approx(0.35) and out[0].sources == ["roboflow", "yolo"]
