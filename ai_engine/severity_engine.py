"""Defect severity assessment (Minor / Moderate / Major / Critical).

Severity is about the physical defect, not the model. Detection confidence is
kept separate: it never raises or lowers the severity score; low confidence
marks the severity as *provisional*, which the quality engine routes to
human review.
"""
import json
from pathlib import Path

CATEGORIES = ["minor", "moderate", "major", "critical"]


class SeverityEngine:
    def __init__(self, profiles_path: Path):
        self.cfg = json.loads(Path(profiles_path).read_text())

    def profile(self, fabric_type):
        p = self.cfg["profiles"].get(fabric_type)
        return (fabric_type, p) if p else ("general", self.cfg["profiles"]["general"])

    def assess(self, detections, measurements, spatial, fabric_type="general", px_per_mm=None):
        pname, prof = self.profile(fabric_type)
        sc = self.cfg["severity_score"]
        bands = sc["bands"]
        clustered = {m for c in spatial.get("clusters", []) if c["size"] >= 3 for m in c["members"]}
        results = []
        for i, (d, m) in enumerate(zip(detections, measurements)):
            reasons = []
            base = prof["class_base_override"].get(d.class_name, self.cfg["class_base_severity"].get(d.class_name, 2))
            reasons.append(f"defect type '{d.class_name}' base severity {base}/4 ({pname} profile)")
            if px_per_mm:
                length_in = max(m["width_px"], m["height_px"]) / px_per_mm / 25.4
                b = self.cfg["four_point_inches"]
                size_level = 0 if length_in <= b[0] else 1 if length_in <= b[1] else 2 if length_in <= b[2] else 3
                reasons.append(f"defect length {length_in:.1f} in (calibrated) -> 4-point band {size_level + 1}")
            else:
                q = self.cfg["size_quantiles"].get(d.class_name)
                frac = m["bbox_area_fraction"]
                size_level = 0 if frac <= q["p50"] else 1 if frac <= q["p80"] else 2 if frac <= q["p95"] else 3
                label = ["at or below typical (p50)", "above median", "large (above p80)", "very large (above p95)"][size_level]
                reasons.append(f"box covers {frac * 100:.2f}% of image: {label} for {d.class_name} in training data")
            score = base * sc["class_weight"] + size_level * sc["size_weight"]
            if i in clustered:
                score += sc["cluster_bonus"]
                reasons.append("part of a cluster of 3+ defects")
            if m["elongation"] == "elongated":
                score += sc["elongation_bonus"]
                reasons.append(f"elongated defect (aspect ratio {m['aspect_ratio']})")
            score = min(100, score)
            cat = "critical" if score >= bands["critical"] else "major" if score >= bands["major"] else \
                "moderate" if score >= bands["moderate"] else "minor"
            provisional = d.confidence < self.cfg["provisional_confidence"]
            if provisional:
                reasons.append(f"detection confidence {d.confidence:.2f} below {self.cfg['provisional_confidence']}: severity provisional")
            results.append({"index": i, "class_name": d.class_name, "severity": cat, "severity_score": score,
                            "bbox_area_fraction": m["bbox_area_fraction"],
                            "confidence": round(d.confidence, 4), "provisional": provisional,
                            "size_level": size_level, "explanation": reasons})
        dist = {c: sum(r["severity"] == c for r in results) for c in CATEGORIES}
        return {"profile": pname, "items": results, "distribution": dist,
                "basis": "calibrated physical length (4-point)" if px_per_mm else "relative box size vs training distribution"}
