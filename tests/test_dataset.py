"""Dataset integrity, annotations, class mapping, splits and leakage (on the real data)."""
import json
from collections import defaultdict

import cv2
import pytest

from training import class_mapping as cm
from training.dataset_preprocessor import source_sample_stem
from training.dataset_validator import ValidationLog, yolo_line_to_box
from tests.conftest import ROOT

DS = ROOT / "datasets"
META = DS / "metadata"


def test_acquisition_record_real_images_only():
    acq = json.loads((META / "acquisition.json").read_text())
    used = [s for s in acq["sources"] if s["include"]]
    assert len(used) == 3 and all(s["status"] == "ok" for s in used)
    assert all(s["lfs_pointers_or_invalid"] == 0 and s["real_images"] > 0 for s in used)
    excluded = {s["id"] for s in acq["sources"] if not s["include"]}
    assert "rf_fabric_lbvbi_zaighum" in excluded and "jaffar_unlicensed" in excluded


def test_sources_have_license_and_url():
    for s in json.loads((ROOT / "training" / "sources.json").read_text())["sources"]:
        if s.get("include"):
            assert s["license"].startswith("CC BY") and s["original_url"].startswith("https://universe.roboflow.com/")


@pytest.mark.parametrize("split", ["train", "val", "test"])
def test_splits_readable_and_paired(split):
    imgs = sorted((DS / split / "images").glob("*.jpg"))
    lbls = {p.stem for p in (DS / split / "labels").glob("*.txt")}
    assert imgs and {p.stem for p in imgs} == lbls
    for p in imgs[::25]:
        assert cv2.imread(str(p)) is not None


@pytest.mark.parametrize("split", ["train", "val", "test"])
def test_all_boxes_valid(split):
    n = 0
    for lp in (DS / split / "labels").glob("*.txt"):
        for line in lp.read_text().splitlines():
            c, cx, cy, w, h = line.split()
            c, cx, cy, w, h = int(c), float(cx), float(cy), float(w), float(h)
            assert 0 <= c < len(cm.UNIFIED_CLASSES)
            assert 0 < w <= 1 and 0 < h <= 1
            assert -1e-6 <= cx - w / 2 and cx + w / 2 <= 1 + 1e-6
            assert -1e-6 <= cy - h / 2 and cy + h / 2 <= 1 + 1e-6
            n += 1
    assert n > 0


def test_no_leakage_between_splits():
    records = json.loads((META / "records.json").read_text())
    assign = json.loads((META / "split_assignment.json").read_text())
    by_group, by_stem, by_hash = defaultdict(set), defaultdict(set), defaultdict(set)
    for r in records:
        s = assign[r["uid"]]
        by_group[r["group"]].add(s); by_stem[r["sample_stem"]].add(s); by_hash[r["phash"]].add(s)
    assert all(len(v) == 1 for v in by_group.values())
    assert all(len(v) == 1 for v in by_stem.values())
    assert all(len(v) == 1 for v in by_hash.values()), "identical perceptual hashes across splits"


def test_every_class_in_every_split():
    rep = json.loads((META / "split_report.json").read_text())
    for s in ("train", "val", "test"):
        assert set(rep["boxes_per_class"][s]) == set(cm.UNIFIED_CLASSES)
    assert rep["leaking_groups"] == 0


def test_class_mapping_complete_and_documented():
    for sid, mapping in cm.SOURCE_MAPPINGS.items():
        for orig, uni in mapping.items():
            assert uni is None or uni in cm.UNIFIED_CLASSES
    with pytest.raises(KeyError):
        cm.map_class("rf_textile_hammad", "NotAClass")
    assert cm.map_class("rf_fabric_fvlhp_hammad", "defaut") is None
    assert len(cm.MERGE_NOTES) >= 3


def test_yolo_line_parsing_bbox_polygon_and_invalid():
    log = ValidationLog()
    assert yolo_line_to_box("0 0.5 0.5 0.2 0.2".split(), 100, 100, log, ("f", 0))[1:] == pytest.approx((40, 40, 60, 60))
    poly = yolo_line_to_box("1 0.1 0.1 0.3 0.1 0.3 0.4 0.1 0.4".split(), 100, 100, log, ("f", 1))
    assert poly[1:] == pytest.approx((10, 10, 30, 40)) and log.polygon_converted == 1
    assert yolo_line_to_box("0 0.5 0.5 0.2".split(), 100, 100, log, ("f", 2)) is None
    assert yolo_line_to_box("0 a b c d".split(), 100, 100, log, ("f", 3)) is None
    assert yolo_line_to_box("0 5 5 0.1 0.1".split(), 100, 100, log, ("f", 4)) is None  # outside image
    assert yolo_line_to_box("0 0.5 0.5 0.001 0.001".split(), 100, 100, log, ("f", 5)) is None  # degenerate
    assert len(log.invalid_annotations) == 3 and log.degenerate_boxes == 1


def test_roboflow_sample_stem():
    assert source_sample_stem("img-773-_jpg.rf.0785.jpg") == "img-773-"
    assert source_sample_stem("plain_name.png") == "plain_name"


def test_preprocess_summary_consistent():
    s = json.loads((META / "preprocess_summary.json").read_text())
    rep = json.loads((META / "split_report.json").read_text())
    assert s["corrupt_images"] == 0 and s["images_written"] == sum(rep["images"].values())
    assert len(list((DS / "processed" / "images").glob("*.jpg"))) == s["images_written"]


def test_dataset_report_generated():
    assert (DS / "reports" / "dataset_report.md").stat().st_size > 1000
    for f in ("class_distribution.png", "box_sizes.png", "sample_annotations.jpg"):
        assert (DS / "reports" / f).exists()
