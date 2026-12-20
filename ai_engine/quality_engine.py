"""Explainable quality decision: PASS / REJECT / REVIEW."""
import json
from pathlib import Path

RECOMMENDATIONS = {
    "hole": "Inspect loom/knitting needles and take-up tension; holes usually indicate mechanical damage or needle faults.",
    "stain": "Check lubrication points, handling and storage; isolate oil sources near the fabric path.",
    "knot": "Review yarn splicing/knotting settings and yarn quality from the supplier.",
    "line": "Check reed, heald and warp tension for the affected direction; lines indicate systematic weaving faults.",
    "thread_defect": "Inspect thread tension and guides; pulled or thick threads point to tension or yarn count variation.",
    "broken_yarn": "Inspect warp/weft stop motions and yarn strength; repair or mark broken ends.",
    "foreign_body": "Improve cleaning of the production area and fibre contamination control.",
}


class QualityEngine:
    def __init__(self, profiles_path: Path):
        self.cfg = json.loads(Path(profiles_path).read_text())

    def assess(self, severity, measurements_summary, spatial, comparison, disagreement, inspection_conf,
               anomaly, rf_status, yolo_status, img_w, img_h, fabric_type="general", px_per_mm=None,
               fused=None):
        pname = severity["profile"]
        prof = self.cfg["profiles"][pname]
        pen = self.cfg["penalty_points"]
        items = severity["items"]
        points = sum(pen[i["severity"]] for i in items)
        qi = max(0.0, 100.0 - points * self.cfg["qi_points_scale"])
        area_frac = measurements_summary.get("total_bbox_area_fraction", 0.0)
        density_score = 100.0 * (1 - min(1.0, area_frac / prof["max_defect_area_fraction"]))
        mp = img_w * img_h / 1e6
        result = {
            "profile": pname, "profile_label": prof["label"],
            "quality_index": round(qi, 2),
            "penalty_points": points,
            "defect_count": len(items),
            "defects_per_megapixel": round(len(items) / mp, 3) if mp else None,
            "defect_density_score": round(density_score, 2),
            "severity_distribution": severity["distribution"],
            "model_agreement_score": comparison.get("agreement_score") if rf_status == "ok" and yolo_status == "ok" else None,
            "inspection_confidence": inspection_conf["score"],
            "thresholds": {"pass_qi": prof["pass_qi"], "reject_qi": prof["reject_qi"],
                           "max_defect_area_fraction": prof["max_defect_area_fraction"], **self.cfg["review"]},
            "calibration_note": self.cfg["calibration"]["decision_limits"],
        }
        if px_per_mm:
            area_in2 = (img_w / px_per_mm / 25.4) * (img_h / px_per_mm / 25.4)
            p100 = points * 100 * 1296 / area_in2 if area_in2 else None
            result["points_per_100_sq_yd"] = round(p100, 2) if p100 is not None else None
        reject, review = [], []
        crit = severity["distribution"]["critical"]
        if crit and prof["reject_on_critical"]:
            confirmed = [i for i in items if i["severity"] == "critical" and not i["provisional"]]
            if confirmed:
                reject.append(f"{len(confirmed)} critical defect(s) detected with adequate confidence")
            else:
                review.append("critical defect(s) detected but only with low confidence")
        # Automatic rejection rests only on confidently detected defects; if the
        # limits are crossed only when low-confidence detections are counted, the
        # result is routed to human review instead.
        confident = [i for i in items if not i["provisional"]]
        qi_conf = max(0.0, 100.0 - sum(pen[i["severity"]] for i in confident) * self.cfg["qi_points_scale"])
        area_conf = sum(i.get("bbox_area_fraction", 0.0) for i in confident)
        limit = prof["max_defect_area_fraction"]
        if qi_conf < prof["reject_qi"]:
            reject.append(f"Quality Index {qi_conf:.1f} (confident detections) below reject limit {prof['reject_qi']}")
        elif qi < prof["reject_qi"]:
            review.append(f"Quality Index {qi:.1f} below reject limit only when low-confidence detections are counted")
        if area_conf > limit:
            reject.append(f"defect boxes cover {area_conf * 100:.1f}% of image, above limit {limit * 100:.1f}%")
        elif area_frac > limit:
            review.append(f"defect area {area_frac * 100:.1f}% exceeds limit only when low-confidence detections are counted")
        if px_per_mm and result.get("points_per_100_sq_yd") is not None and result["points_per_100_sq_yd"] > prof["points_per_100sqyd_limit"]:
            reject.append(f"{result['points_per_100_sq_yd']:.1f} points/100 sq yd above {prof['points_per_100sqyd_limit']}")
        if prof["reject_qi"] <= qi < prof["pass_qi"]:
            review.append(f"Quality Index {qi:.1f} in borderline band [{prof['reject_qi']}, {prof['pass_qi']})")
        if disagreement["significant"]:
            review.extend(disagreement["reasons"])
        if rf_status != "ok" or yolo_status != "ok":
            review.append("one or both detection models unavailable: " +
                          ", ".join(f"{n}={s}" for n, s in (("roboflow", rf_status), ("yolo", yolo_status)) if s != "ok"))
        if inspection_conf["score"] < self.cfg["review"]["inspection_confidence_min"]:
            review.append(f"inspection confidence {inspection_conf['score']:.2f} below {self.cfg['review']['inspection_confidence_min']}")
        prov = [i for i in items if i["provisional"] and i["severity"] in ("major", "critical")]
        if prov:
            review.append(f"{len(prov)} major/critical defect(s) with low detection confidence")
        if not items and anomaly.get("status") == "ok" and \
                anomaly["anomalous_fraction"] >= self.cfg["review"]["anomaly_fraction_without_detections"]:
            review.append(f"no detections, but texture anomaly detector flags {anomaly['anomalous_fraction'] * 100:.0f}% of tiles")
        if rf_status != "ok" and yolo_status != "ok":
            decision = "REVIEW"
            reject = []
            review.insert(0, "no detection model produced a result; automatic decision impossible")
        elif reject and disagreement["significant"]:
            # Automatic rejection requires model consensus when both models ran.
            decision = "REVIEW"
            review.insert(0, "rejection criteria met (" + "; ".join(reject) + ") but the models disagree significantly: "
                             "human confirmation required")
            reject = []
        elif reject:
            decision = "REJECT"
        elif review:
            decision = "REVIEW"
        else:
            decision = "PASS"
        explanation = reject + review
        if decision == "PASS":
            explanation = [f"Quality Index {qi:.1f} at or above pass limit {prof['pass_qi']}",
                           f"no critical defects; {len(items)} defect(s) found"]
            if not items:
                explanation.append("No defects detected. A no-detection result is not proof the fabric is defect-free "
                                   "(detector recall is below 100%; see model evaluation).")
        result.update(decision=decision, reject_reasons=reject, review_reasons=review, explanation=explanation,
                      recommendations=self.recommend(items, decision))
        return result

    @staticmethod
    def recommend(items, decision):
        recs = []
        for cls in sorted({i["class_name"] for i in items}):
            if cls in RECOMMENDATIONS:
                recs.append(RECOMMENDATIONS[cls])
        if decision == "REVIEW":
            recs.insert(0, "Route this roll to a human inspector to confirm the flagged regions before release.")
        if decision == "REJECT":
            recs.insert(0, "Hold the roll; mark defect positions and decide on cut-out, downgrade or return.")
        return recs
