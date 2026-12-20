"""End-to-end inspection pipeline for one validated image.

Both detectors run independently on the same image (concurrently). Results
are normalised, compared, fused and then analysed. Every stage's output is
returned so the caller can persist raw, matched, unmatched and fused data.
"""
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import cv2

from ai_engine import confidence_analysis, defect_measurement, spatial_analysis, texture_analysis
from ai_engine.anomaly_detection import AnomalyDetector
from ai_engine.preprocessing import encode_jpeg
from ai_engine.quality_engine import QualityEngine
from ai_engine.severity_engine import SeverityEngine
from models import prediction_fusion as pf

log = logging.getLogger(__name__)
COLORS = {"roboflow": (255, 128, 0), "yolo": (0, 200, 255), "fused": (60, 220, 60)}
SEV_COLORS = {"minor": (80, 200, 80), "moderate": (0, 200, 255), "major": (0, 120, 255), "critical": (40, 40, 230)}


class DetectionPipeline:
    def __init__(self, roboflow, yolo, profiles_path, anomaly_path, fusion_method="wbf", fusion_iou=0.5):
        self.roboflow = roboflow
        self.yolo = yolo
        self.severity = SeverityEngine(profiles_path)
        self.quality = QualityEngine(profiles_path)
        self.anomaly = AnomalyDetector(anomaly_path)
        self.fusion_method = fusion_method
        self.fusion_iou = fusion_iou

    def run(self, image_bgr, image_info, image_id, fabric_type="general", px_per_mm=None, progress=None):
        """progress(stage, state, detail) is called at real stage boundaries."""
        emit = progress or (lambda *a, **k: None)
        timings = {}
        h, w = image_bgr.shape[:2]
        emit("preprocessing", "running", "normalising image for both detectors")
        jpeg = encode_jpeg(image_bgr)
        emit("preprocessing", "done", f"{w}x{h} px, {len(jpeg) // 1024} KB JPEG for the hosted model")
        t0 = time.perf_counter()
        emit("roboflow", "running", "")
        emit("yolo", "running", "")
        results = {}
        with ThreadPoolExecutor(max_workers=2) as ex:
            futs = {ex.submit(self.roboflow.predict, jpeg, image_id): "roboflow",
                    ex.submit(self.yolo.predict, image_bgr, image_id): "yolo"}
            for f in as_completed(futs):
                name = futs[f]
                r = f.result()
                results[name] = r
                state = "done" if r.ok else ("skipped" if r.status == "not_configured" else "failed")
                detail = (f"{len(r.detections)} detection(s) in {r.latency_ms:.0f} ms" if r.ok
                          else f"{r.status}: {r.error}")
                emit(name, state, detail)
        rf, yo = results["roboflow"], results["yolo"]
        timings["inference_parallel_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        timings["roboflow_ms"] = rf.latency_ms
        timings["yolo_ms"] = yo.latency_ms
        emit("comparison", "running", "")

        rf_dets = rf.detections if rf.ok else []
        y_dets = yo.detections if yo.ok else []
        cmp = pf.compare([d for d in rf_dets if d.class_id is not None], y_dets, w, h, self.fusion_iou)
        pairs, rf_un, y_un = pf.match([d for d in rf_dets if d.class_id is not None], y_dets, self.fusion_iou)
        dis = pf.disagreement(cmp, rf.status, yo.status)
        t1 = time.perf_counter()
        fused = pf.fuse(rf_dets, y_dets, self.fusion_method, self.fusion_iou, rf_available=rf.ok, yolo_available=yo.ok)
        timings["fusion_ms"] = round((time.perf_counter() - t1) * 1000, 2)
        emit("comparison", "done", f"{cmp['matched']} matched, {len(fused)} fused ({self.fusion_method.upper()})")
        emit("analytics", "running", "")
        t2 = time.perf_counter()
        meas, meas_sum = defect_measurement.measure(fused, w, h, px_per_mm)
        spatial = spatial_analysis.analyse(fused, w, h)
        texture = texture_analysis.analyse(image_bgr, fused)
        anomaly = self.anomaly.analyse(image_bgr)
        severity = self.severity.assess(fused, meas, spatial, fabric_type, px_per_mm)
        emit("analytics", "done", f"geometry, texture, anomaly, spatial and severity for {len(fused)} defect(s)")
        emit("quality", "running", "")
        conf = confidence_analysis.inspection_confidence(fused, cmp, rf.status, yo.status, image_info, anomaly)
        quality = self.quality.assess(severity, meas_sum, spatial, cmp, dis, conf, anomaly, rf.status, yo.status,
                                      w, h, fabric_type, px_per_mm, fused)
        timings["analytics_ms"] = round((time.perf_counter() - t2) * 1000, 1)
        hm = spatial_analysis.heatmap(fused, w, h)
        return {
            "image_id": image_id, "width": w, "height": h,
            "roboflow": rf, "yolo": yo, "fused": fused,
            "matched": [{"roboflow": a.to_dict(), "yolo": b.to_dict(), "iou": round(v, 4)} for a, b, v in pairs],
            "unmatched": {"roboflow": [d.to_dict() for d in rf_un] + [d.to_dict() for d in rf_dets if d.class_id is None],
                          "yolo": [d.to_dict() for d in y_un]},
            "comparison": cmp, "disagreement": dis,
            "measurements": meas, "measurement_summary": meas_sum,
            "spatial": spatial, "texture": texture, "anomaly": anomaly,
            "severity": severity, "inspection_confidence": conf, "quality": quality,
            "heatmap": hm, "timings": timings,
            "fusion": {"method": self.fusion_method, "iou": self.fusion_iou},
        }


def draw(image_bgr, detections, severity_items=None, color_by="model"):
    out = image_bgr.copy()
    sev = {s["index"]: s for s in (severity_items or [])}
    th = max(2, int(round(max(out.shape[:2]) / 400)))
    fs = max(0.45, max(out.shape[:2]) / 1400)
    for i, d in enumerate(detections):
        if color_by == "severity" and i in sev:
            c = SEV_COLORS[sev[i]["severity"]]
            label = f"{d.class_name} {d.confidence:.2f} [{sev[i]['severity']}]"
        else:
            c = COLORS.get(d.model_source, (200, 200, 200))
            label = f"{d.class_name} {d.confidence:.2f}"
        p1, p2 = (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2))
        cv2.rectangle(out, p1, p2, c, th, cv2.LINE_AA)
        (tw, tht), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
        y = max(tht + 4, p1[1])
        cv2.rectangle(out, (p1[0], y - tht - 4), (p1[0] + tw + 4, y), c, -1)
        cv2.putText(out, label, (p1[0] + 2, y - 3), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 0, 0), 1, cv2.LINE_AA)
    return out
