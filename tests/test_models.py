"""Roboflow client (mocked transport - the real host is blocked in this environment)
and custom YOLO detector (real trained weights)."""
import json
import time

import cv2
import numpy as np
import pytest
import requests

from models.roboflow_client import RoboflowClient
from models.yolo_detector import YoloDetector
from tests.conftest import META, ROOT, WEIGHTS, requires_trained, sample_image


class FakeResp:
    def __init__(self, status=200, payload=None, text=None, headers=None):
        self.status_code = status
        self._payload = payload
        self._text = text
        self.headers = headers or {}

    def json(self):
        if self._text is not None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def client(responses, **kw):
    return RoboflowClient("k" * 20, "fabric-defect-test", "3", "https://detect.roboflow.com", timeout_s=1,
                          max_retries=kw.pop("max_retries", 2), session=FakeSession(responses), **kw)


OK_PAYLOAD = {"time": 0.1, "image": {"width": 640, "height": 640},
              "predictions": [{"x": 100, "y": 100, "width": 40, "height": 20, "confidence": 0.87, "class": "Hole", "class_id": 0},
                              {"x": 300, "y": 200, "width": 10, "height": 80, "confidence": 0.55, "class": "oil spot", "class_id": 1},
                              {"x": 50, "y": 50, "width": 5, "height": 5, "confidence": 0.4, "class": "weird-thing", "class_id": 7}]}


def test_success_normalises_center_boxes_and_maps_classes():
    c = client([FakeResp(200, OK_PAYLOAD)])
    r = c.predict(b"jpegbytes", "img1")
    assert r.status == "ok" and len(r.detections) == 3
    d = r.detections[0]
    assert (d.x1, d.y1, d.x2, d.y2) == (80, 90, 120, 110)
    assert d.class_name == "hole" and d.original_class == "Hole" and d.model_source == "roboflow"
    assert r.detections[1].class_name == "stain"
    assert r.detections[2].class_id is None and r.detections[2].class_name == "unmapped:weird-thing"
    assert r.raw_response == OK_PAYLOAD  # original predictions preserved
    url, kw = c.session.calls[0]
    assert url.endswith("/fabric-defect-test/3") and kw["params"]["api_key"] == "k" * 20


def test_not_configured_reports_missing_vars_without_network():
    c = RoboflowClient("", "", "", "https://x", session=FakeSession([]))
    r = c.predict(b"x", "i")
    assert r.status == "not_configured" and "ROBOFLOW_API_KEY" in r.error and not c.session.calls


def test_invalid_credentials():
    r = client([FakeResp(401, {"message": "Unauthorized"})]).predict(b"x", "i")
    assert r.status == "error" and "authentication failed" in r.error


def test_timeout_retries_then_unavailable():
    c = client([requests.Timeout(), requests.Timeout(), requests.Timeout()])
    r = c.predict(b"x", "i")
    assert r.status == "unavailable" and "timeout" in r.error and len(c.session.calls) == 3


def test_network_failure():
    r = client([requests.ConnectionError("dns")] * 3).predict(b"x", "i")
    assert r.status == "unavailable" and "connection error" in r.error


def test_recovers_after_transient_5xx():
    r = client([FakeResp(503, {}), FakeResp(200, OK_PAYLOAD)]).predict(b"x", "i")
    assert r.status == "ok"


def test_rate_limit_retry_after():
    c = client([FakeResp(429, {}, headers={"Retry-After": "0"}), FakeResp(200, OK_PAYLOAD)])
    r = c.predict(b"x", "i")
    assert r.status == "ok" and len(c.session.calls) == 2


def test_rate_limit_exhausted():
    r = client([FakeResp(429, {}, headers={"Retry-After": "0"})] * 3).predict(b"x", "i")
    assert r.status == "unavailable" and "rate limited" in r.error


def test_malformed_json():
    r = client([FakeResp(200, text="<html>")]).predict(b"x", "i")
    assert r.status == "error" and "not JSON" in r.error


def test_missing_predictions_list():
    r = client([FakeResp(200, {"foo": 1})]).predict(b"x", "i")
    assert r.status == "error" and "predictions" in r.error


def test_missing_prediction_fields_are_skipped_and_reported():
    payload = {"predictions": [{"x": 1, "y": 1, "class": "hole"}, OK_PAYLOAD["predictions"][0],
                               {"x": 1, "y": 1, "width": -5, "height": 3, "confidence": 0.5, "class": "hole"}]}
    r = client([FakeResp(200, payload)]).predict(b"x", "i")
    assert r.status == "ok" and len(r.detections) == 1 and "2 prediction(s) skipped" in r.error


def test_404_model_not_found():
    r = client([FakeResp(404, {})]).predict(b"x", "i")
    assert r.status == "error" and "not found" in r.error


def test_class_map_file_overrides(tmp_path):
    p = tmp_path / "map.json"; p.write_text(json.dumps({"weird-thing": "foreign_body", "Hole": None}))
    c = client([FakeResp(200, OK_PAYLOAD)], class_map_path=p)
    r = c.predict(b"x", "i")
    assert r.detections[2].class_name == "foreign_body" and r.detections[0].class_id is None


# ---------------- YOLO
def test_yolo_refuses_untrained_or_unknown_weights(tmp_path):
    fake = tmp_path / "best.pt"; fake.write_bytes(b"not a model")
    y = YoloDetector(fake, META, None)
    assert not y.trained
    r = y.predict(np.zeros((64, 64, 3), np.uint8), "i")
    assert r.status == "unavailable" and "refusing to run an untrained model" in r.error


def test_yolo_refuses_pretrained_coco_weights():
    y = YoloDetector(ROOT / "models" / "weights" / "yolo11n_pretrained_coco.pt", META, None)
    assert not y.trained  # checksum differs from the FabricEye-trained weights


@requires_trained
def test_trained_weights_load_independently_with_correct_classes():
    from ultralytics import YOLO
    from training.class_mapping import UNIFIED_CLASSES
    m = YOLO(str(WEIGHTS))
    assert [m.names[i] for i in sorted(m.names)] == UNIFIED_CLASSES
    assert (ROOT / "models" / "weights" / "last.pt").exists()


@pytest.fixture(scope="module")
def yolo():
    from config import Config
    return YoloDetector.from_config(Config)


@requires_trained
def test_yolo_inference_on_unseen_test_image(yolo):
    p, lbl = sample_image("test", True, 0)
    img = cv2.imread(str(p))
    r = yolo.predict(img, "t1", conf=0.05)
    assert r.status == "ok"
    h, w = img.shape[:2]
    for d in r.detections:
        assert 0 <= d.x1 <= d.x2 <= w + 1 and 0 <= d.y1 <= d.y2 <= h + 1
        assert 0 <= d.confidence <= 1 and d.class_name in yolo.load().names.values()


@requires_trained
@pytest.mark.parametrize("size", [(320, 240), (640, 640), (1600, 1200), (3000, 2000)])
def test_yolo_different_resolutions(yolo, size):
    p, _ = sample_image("test", True, 1)
    img = cv2.resize(cv2.imread(str(p)), size)
    r = yolo.predict(img, "t")
    assert r.status == "ok"
    for d in r.detections:
        assert d.x2 <= size[0] + 1 and d.y2 <= size[1] + 1


@requires_trained
def test_yolo_multiple_defects_image(yolo):
    labels = sorted((ROOT / "datasets/test/labels").glob("*.txt"))
    multi = max(labels, key=lambda l: len(l.read_text().splitlines()))
    img = cv2.imread(str(ROOT / "datasets/test/images" / (multi.stem + ".jpg")))
    r = yolo.predict(img, "m", conf=0.05)
    assert r.status == "ok" and len(multi.read_text().splitlines()) >= 2


@requires_trained
def test_yolo_blank_image_has_few_or_no_detections(yolo):
    img = np.full((640, 640, 3), 128, np.uint8)
    r = yolo.predict(img, "blank")
    assert r.status == "ok" and len(r.detections) <= 1


@requires_trained
def test_yolo_latency_cpu(yolo):
    p, _ = sample_image("test", True, 2)
    img = cv2.imread(str(p))
    yolo.predict(img, "warm")
    t = time.perf_counter()
    for _ in range(3):
        yolo.predict(img, "x")
    assert (time.perf_counter() - t) / 3 < 5.0  # seconds per image on 2-core CPU


@requires_trained
def test_yolo_uses_validation_chosen_agnostic_nms(yolo):
    assert yolo.agnostic_nms is True
    for i in range(20):
        p, _ = sample_image("test", True, i)
        dets = yolo.predict(cv2.imread(str(p)), "a").detections
        from models.schema import iou
        for a in range(len(dets)):
            for b in range(a + 1, len(dets)):
                assert iou(dets[a], dets[b]) < 0.7  # no duplicate boxes for one defect across classes
