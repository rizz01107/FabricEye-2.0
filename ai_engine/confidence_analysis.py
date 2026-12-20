"""Inspection confidence: how much the overall result can be trusted.

Distinct from per-detection confidence and from severity.
"""
import numpy as np


def inspection_confidence(fused, comparison, rf_status, yolo_status, image_info, anomaly):
    factors = {}
    both = rf_status == "ok" and yolo_status == "ok"
    factors["model_availability"] = 1.0 if both else 0.6 if (rf_status == "ok" or yolo_status == "ok") else 0.0
    if fused:
        factors["detection_confidence"] = float(np.mean([d.confidence for d in fused]))
    else:
        # No detections: certainty that nothing is there cannot exceed the detectors' recall,
        # and is reduced if the texture anomaly detector flags regions.
        af = anomaly.get("anomalous_fraction", 0.0) if anomaly.get("status") == "ok" else 0.0
        factors["detection_confidence"] = max(0.0, 0.7 - af)
    factors["model_agreement"] = comparison["agreement_score"] if both and comparison.get("agreement_score") is not None else 0.5
    warns = len(image_info.get("quality_warnings", []))
    factors["image_quality"] = max(0.3, 1.0 - 0.25 * warns)
    weights = {"model_availability": 0.2, "detection_confidence": 0.35, "model_agreement": 0.3, "image_quality": 0.15}
    score = sum(weights[k] * factors[k] for k in weights)
    return {"score": round(float(score), 4), "factors": {k: round(float(v), 4) for k, v in factors.items()}, "weights": weights}
