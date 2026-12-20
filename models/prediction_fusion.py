"""Dual-model comparison and fusion.

match()    : IoU-based one-to-one matching between Roboflow and YOLO detections
compare()  : agreement statistics (class agreement, IoU, confidence delta, counts, spatial)
fuse()     : WBF (default), NMS or confidence-based selection, class-aware
"""
from dataclasses import replace

import numpy as np

from models.schema import Detection, iou


def match(a: list, b: list, iou_thr=0.5, class_aware=False):
    """Greedy maximum-IoU one-to-one matching. Returns (pairs, unmatched_a, unmatched_b).

    With class_aware=False, pairs may have different classes - this is how class
    disagreement is detected. Unmapped classes still match spatially.
    """
    cand = []
    for i, da in enumerate(a):
        for j, db in enumerate(b):
            if class_aware and da.class_id != db.class_id:
                continue
            v = iou(da, db)
            if v >= iou_thr:
                cand.append((v, i, j))
    cand.sort(reverse=True)
    used_a, used_b, pairs = set(), set(), []
    for v, i, j in cand:
        if i in used_a or j in used_b:
            continue
        used_a.add(i); used_b.add(j)
        pairs.append((a[i], b[j], v))
    return pairs, [d for i, d in enumerate(a) if i not in used_a], [d for j, d in enumerate(b) if j not in used_b]


def compare(rf: list, yolo: list, img_w: int, img_h: int, iou_thr=0.5) -> dict:
    pairs, rf_only, yolo_only = match(rf, yolo, iou_thr)
    same_class = [p for p in pairs if p[0].class_id is not None and p[0].class_id == p[1].class_id]
    n_union = len(pairs) + len(rf_only) + len(yolo_only)

    def centroid(ds):
        if not ds:
            return None
        return [float(np.mean([(d.x1 + d.x2) / 2 / img_w for d in ds])), float(np.mean([(d.y1 + d.y2) / 2 / img_h for d in ds]))]

    c_rf, c_y = centroid(rf), centroid(yolo)
    return {
        "roboflow_count": len(rf),
        "yolo_count": len(yolo),
        "matched": len(pairs),
        "matched_same_class": len(same_class),
        "class_conflicts": [{"roboflow": p[0].class_name, "yolo": p[1].class_name, "iou": round(p[2], 3)}
                            for p in pairs if p not in same_class],
        "roboflow_only": len(rf_only),
        "yolo_only": len(yolo_only),
        "mean_iou_matched": round(float(np.mean([p[2] for p in pairs])), 4) if pairs else None,
        "mean_confidence_delta": round(float(np.mean([abs(p[0].confidence - p[1].confidence) for p in pairs])), 4) if pairs else None,
        "centroid_shift": round(float(np.hypot(c_rf[0] - c_y[0], c_rf[1] - c_y[1])), 4) if c_rf and c_y else None,
        # Agreement = matched same-class detections over all distinct detections.
        # Defined as 1.0 when both models report nothing (they agree), None if not computable.
        "agreement_score": round(len(same_class) / n_union, 4) if n_union else 1.0,
        "iou_threshold": iou_thr,
    }


def _wbf_cluster(boxes: list, weights: dict, n_models: int) -> Detection:
    w = np.array([b.confidence * weights.get(b.model_source, 1.0) for b in boxes])
    coords = np.array([[b.x1, b.y1, b.x2, b.y2] for b in boxes])
    fused = (coords * w[:, None]).sum(0) / w.sum()
    srcs = sorted({b.model_source for b in boxes})
    # Confidence: mean over models; a box seen by only one of two models is down-weighted.
    conf = float(np.mean([b.confidence for b in boxes])) * min(len(srcs), n_models) / n_models
    base = max(boxes, key=lambda b: b.confidence)
    return replace(base, x1=float(fused[0]), y1=float(fused[1]), x2=float(fused[2]), y2=float(fused[3]),
                   confidence=conf, model_source="fused", model_version="fusion", sources=srcs,
                   match_status="matched" if len(srcs) > 1 else f"{srcs[0]}_only")


def fuse(rf: list, yolo: list, method="wbf", iou_thr=0.5, weights=None, rf_available=True, yolo_available=True):
    """Class-aware fusion. Unmapped Roboflow classes are not fused (kept raw only).

    When one model is unavailable the other model's detections pass through
    unchanged (no down-weighting): absence of evidence from a failed model is
    not disagreement.
    """
    weights = weights or {"roboflow": 1.0, "yolo": 1.0}
    rf = [d for d in rf if d.class_id is not None]
    n_models = int(rf_available) + int(yolo_available)
    if n_models == 0:
        return []
    if n_models == 1:
        only = rf if rf_available else yolo
        return [replace(d, model_source="fused", model_version="fusion", sources=[d.model_source],
                        match_status=f"{d.model_source}_only") for d in only]
    # Same location, different class: one physical defect, disputed identity.
    # Fuse into a single box (class of the more confident model) flagged
    # 'class_conflict' so the defect is not counted twice downstream.
    conflicts = []
    pairs, _, _ = match(rf, yolo, iou_thr, class_aware=False)
    used = set()
    for a, b, _v in pairs:
        if a.class_id != b.class_id:
            conflicts.append(_conflict_box(a, b))
            used.update((id(a), id(b)))
    rf = [d for d in rf if id(d) not in used]
    yolo = [d for d in yolo if id(d) not in used]
    return conflicts + _fuse_same_class(rf, yolo, method, iou_thr, weights, n_models)


def _conflict_box(a: Detection, b: Detection) -> Detection:
    best = a if a.confidence >= b.confidence else b
    other = b if best is a else a
    return replace(best, x1=(a.x1 + b.x1) / 2, y1=(a.y1 + b.y1) / 2, x2=(a.x2 + b.x2) / 2, y2=(a.y2 + b.y2) / 2,
                   confidence=(a.confidence + b.confidence) / 4,  # identity disputed: halve the mean confidence
                   model_source="fused", model_version="fusion", sources=["roboflow", "yolo"],
                   match_status="class_conflict", original_class=f"{best.model_source}:{best.class_name} vs {other.model_source}:{other.class_name}")


def _fuse_same_class(rf, yolo, method, iou_thr, weights, n_models):
    if method == "nms":
        allb = sorted(rf + yolo, key=lambda d: -d.confidence)
        kept = []
        for d in allb:
            if all(not (k.class_id == d.class_id and iou(k, d) >= iou_thr) for k in kept):
                kept.append(d)
        out = []
        for k in kept:
            partners = {d.model_source for d in rf + yolo if d.class_id == k.class_id and iou(k, d) >= iou_thr}
            out.append(replace(k, model_source="fused", model_version="fusion", sources=sorted(partners),
                               match_status="matched" if len(partners) > 1 else f"{k.model_source}_only"))
        return out
    if method == "confidence":
        pairs, ra, yb = match(rf, yolo, iou_thr, class_aware=True)
        out = []
        for a, b, _ in pairs:
            best = a if a.confidence >= b.confidence else b
            out.append(replace(best, model_source="fused", model_version="fusion", sources=["roboflow", "yolo"], match_status="matched"))
        for d in ra + yb:
            out.append(replace(d, model_source="fused", model_version="fusion", sources=[d.model_source],
                               confidence=d.confidence / 2, match_status=f"{d.model_source}_only"))
        return out
    # Weighted Box Fusion
    clusters = []
    for d in sorted(rf + yolo, key=lambda d: -d.confidence):
        best, best_iou = None, iou_thr
        for c in clusters:
            if c["cls"] != d.class_id:
                continue
            ref = _wbf_cluster(c["boxes"], weights, n_models)
            v = iou(ref, d)
            # one box per model per cluster: a model's own overlapping boxes stay separate
            if v >= best_iou and d.model_source not in {b.model_source for b in c["boxes"]}:
                best, best_iou = c, v
        if best is None:
            clusters.append({"cls": d.class_id, "boxes": [d]})
        else:
            best["boxes"].append(d)
    return [_wbf_cluster(c["boxes"], weights, n_models) for c in clusters]


def disagreement(cmp: dict, rf_status: str, yolo_status: str, thresholds=None) -> dict:
    t = thresholds or {"agreement_min": 0.5, "class_conflicts_max": 0}
    reasons = []
    if rf_status != "ok":
        reasons.append(f"Roboflow model {rf_status}; result based on custom YOLO only")
    if yolo_status != "ok":
        reasons.append(f"Custom YOLO model {yolo_status}; result based on Roboflow only")
    significant = False
    if rf_status == "ok" and yolo_status == "ok":
        if cmp["agreement_score"] is not None and cmp["agreement_score"] < t["agreement_min"]:
            significant = True
            reasons.append(f"Model agreement {cmp['agreement_score']:.2f} below {t['agreement_min']}")
        if len(cmp["class_conflicts"]) > t["class_conflicts_max"]:
            significant = True
            reasons.append(f"{len(cmp['class_conflicts'])} overlapping detection(s) with conflicting classes")
    return {"significant": significant, "reasons": reasons, "thresholds": t}
