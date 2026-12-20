"""Model A: Roboflow-hosted object detection model.

Uses Roboflow's hosted inference HTTP API:
    POST {ROBOFLOW_API_URL}/{model_id}/{version}?api_key=...&confidence=..&format=json
    body: base64 image, Content-Type: application/x-www-form-urlencoded
Response predictions are centre-based (x, y, width, height) in pixels.

Failures never raise into the pipeline: they come back as a ModelResult with
status 'not_configured' | 'unavailable' | 'error' and a reason.
"""
import base64
import json
import logging
import time
from pathlib import Path

import requests

from models.schema import Detection, ModelResult
from training.class_mapping import CLASS_TO_ID

log = logging.getLogger(__name__)

# Default name normalisation for Roboflow class names to the FabricEye taxonomy.
# Overridable with models/roboflow_class_map.json ({"<roboflow name>": "<unified>|null"}).
KEYWORD_MAP = [
    ("hole", "hole"), ("tear", "hole"), ("cut", "hole"),
    ("stain", "stain"), ("oil", "stain"), ("spot", "stain"), ("tache", "stain"),
    ("knot", "knot"), ("slub", "knot"),
    ("line", "line"), ("bar", "line"),
    ("thread", "thread_defect"), ("yarn", "broken_yarn"), ("broken", "broken_yarn"),
    ("foreign", "foreign_body"), ("contamin", "foreign_body"), ("fly", "foreign_body"),
]


class RoboflowClient:
    source = "roboflow"

    def __init__(self, api_key, model_id, version, api_url, timeout_s=20.0, max_retries=2,
                 confidence=0.25, class_map_path: Path = None, session=None):
        self.api_key = api_key
        self.model_id = model_id
        self.version = str(version or "")
        self.api_url = api_url.rstrip("/")
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.confidence = confidence
        self.session = session or requests.Session()
        self.class_map = {}
        if class_map_path and Path(class_map_path).exists():
            self.class_map = json.loads(Path(class_map_path).read_text())

    @classmethod
    def from_config(cls, cfg):
        return cls(cfg.ROBOFLOW_API_KEY, cfg.ROBOFLOW_MODEL_ID, cfg.ROBOFLOW_MODEL_VERSION, cfg.ROBOFLOW_API_URL,
                   cfg.ROBOFLOW_TIMEOUT_S, cfg.ROBOFLOW_MAX_RETRIES, cfg.ROBOFLOW_CONFIDENCE, cfg.ROBOFLOW_CLASS_MAP)

    @property
    def configured(self):
        return bool(self.api_key and self.model_id and self.version)

    @property
    def model_version(self):
        return f"roboflow:{self.model_id}/{self.version}" if self.configured else "roboflow:not-configured"

    def map_class(self, name: str):
        if name in self.class_map:
            u = self.class_map[name]
            return (CLASS_TO_ID[u], u) if u else (None, f"unmapped:{name}")
        low = name.lower()
        for kw, unified in KEYWORD_MAP:
            if kw in low:
                return CLASS_TO_ID[unified], unified
        return None, f"unmapped:{name}"

    def predict(self, image_bytes: bytes, image_id: str) -> ModelResult:
        if not self.configured:
            missing = [n for n, v in (("ROBOFLOW_API_KEY", self.api_key), ("ROBOFLOW_MODEL_ID", self.model_id),
                                       ("ROBOFLOW_MODEL_VERSION", self.version)) if not v]
            return ModelResult(self.source, "not_configured", self.model_version,
                               error=f"Missing environment variables: {', '.join(missing)}")
        url = f"{self.api_url}/{self.model_id}/{self.version}"
        params = {"api_key": self.api_key, "confidence": int(self.confidence * 100), "format": "json"}
        body = base64.b64encode(image_bytes)
        last_err = ""
        t0 = time.perf_counter()
        for attempt in range(self.max_retries + 1):
            try:
                r = self.session.post(url, params=params, data=body, timeout=self.timeout_s,
                                      headers={"Content-Type": "application/x-www-form-urlencoded"})
            except requests.Timeout:
                last_err = f"timeout after {self.timeout_s}s"
            except requests.ConnectionError as e:
                last_err = f"connection error: {type(e).__name__}"
            else:
                if r.status_code == 200:
                    try:
                        payload = r.json()
                    except ValueError:
                        return ModelResult(self.source, "error", self.model_version,
                                           error="malformed response: body is not JSON",
                                           latency_ms=(time.perf_counter() - t0) * 1000)
                    return self._parse(payload, image_id, (time.perf_counter() - t0) * 1000)
                if r.status_code in (401, 403):
                    return ModelResult(self.source, "error", self.model_version,
                                       error=f"authentication failed (HTTP {r.status_code}); check ROBOFLOW_API_KEY",
                                       latency_ms=(time.perf_counter() - t0) * 1000)
                if r.status_code == 404:
                    return ModelResult(self.source, "error", self.model_version,
                                       error="model or version not found (HTTP 404)",
                                       latency_ms=(time.perf_counter() - t0) * 1000)
                last_err = f"HTTP {r.status_code}"
                if r.status_code == 429:
                    retry_after = r.headers.get("Retry-After", "")
                    wait = float(retry_after) if retry_after.replace(".", "", 1).isdigit() else 2 ** attempt
                    last_err = "rate limited (HTTP 429)"
                    if attempt < self.max_retries:
                        time.sleep(min(wait, 10))
                    continue
                if r.status_code < 500:
                    return ModelResult(self.source, "error", self.model_version, error=last_err,
                                       latency_ms=(time.perf_counter() - t0) * 1000)
            if attempt < self.max_retries:
                time.sleep(min(2 ** attempt * 0.5, 4))
        log.warning("Roboflow unavailable: %s", last_err)
        return ModelResult(self.source, "unavailable", self.model_version, error=last_err,
                           latency_ms=(time.perf_counter() - t0) * 1000)

    def _parse(self, payload, image_id, latency_ms) -> ModelResult:
        preds = payload.get("predictions") if isinstance(payload, dict) else None
        if not isinstance(preds, list):
            return ModelResult(self.source, "error", self.model_version, raw_response=payload,
                               error="malformed response: 'predictions' list missing", latency_ms=latency_ms)
        dets, skipped = [], 0
        for p in preds:
            try:
                x, y, w, h = float(p["x"]), float(p["y"]), float(p["width"]), float(p["height"])
                conf, name = float(p["confidence"]), str(p["class"])
            except (KeyError, TypeError, ValueError):
                skipped += 1
                continue
            if w <= 0 or h <= 0 or not 0 <= conf <= 1:
                skipped += 1
                continue
            cid, cname = self.map_class(name)
            dets.append(Detection(cid, cname, conf, x - w / 2, y - h / 2, x + w / 2, y + h / 2,
                                  self.source, self.model_version, image_id, original_class=name))
        res = ModelResult(self.source, "ok", self.model_version, dets, payload, latency_ms)
        if skipped:
            res.error = f"{skipped} prediction(s) skipped: missing/invalid fields"
        return res
