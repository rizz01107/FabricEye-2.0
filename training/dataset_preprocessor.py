"""Convert every included source into one unified, validated YOLO dataset.

Steps: decode check -> annotation parsing (YOLO bbox/polygon, COCO) ->
class normalisation -> box validation/clipping -> perceptual-hash grouping
for duplicate and near-duplicate detection -> write datasets/processed.

    python -m training.dataset_preprocessor
"""
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import imagehash
from PIL import Image

from training import class_mapping as cm
from training.dataset_validator import (ValidationLog, box_to_yolo, clip_box,
                                        load_image, yolo_line_to_box)

ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "datasets" / "extracted"
PROCESSED = ROOT / "datasets" / "processed"
META = ROOT / "datasets" / "metadata"
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
NEAR_DUP_HAMMING = 6  # pHash distance (64-bit) at or below which images are near-duplicates


def source_sample_stem(filename: str) -> str:
    """Roboflow names files '<original>_<ext>.rf.<hash>.<ext>'; augmented copies
    of one capture share '<original>'. Return that original sample id."""
    name = Path(filename).name
    m = re.match(r"(.+?)_(jpe?g|png|bmp)\.rf\.", name, re.I)
    return (m.group(1) if m else Path(name).stem).lower()


def iter_yolo_source(src_id, root: Path, class_names, log):
    for img_path in sorted(p for p in root.rglob("*") if p.suffix.lower() in IMG_EXT and "/images" in p.as_posix()):
        lbl = Path(str(img_path.parent).replace("/images", "/labels")) / (img_path.stem + ".txt")
        lines = lbl.read_text().splitlines() if lbl.exists() else None
        yield img_path, ("yolo", lines)


def parse_yolo(src_id, img_path, lines, class_names, w, h, log):
    boxes, originals = [], []
    for i, line in enumerate(lines or []):
        parts = line.split()
        if not parts:
            continue
        b = yolo_line_to_box(parts, w, h, log, (str(img_path), i))
        if b is None:
            continue
        idx = b[0]
        if not 0 <= idx < len(class_names):
            log.invalid_annotations.append((str(img_path), i, f"class index {idx} out of range"))
            continue
        originals.append(class_names[idx])
        boxes.append((class_names[idx], *b[1:]))
    return boxes, originals


def iter_coco_source(root: Path):
    for ann_file in root.rglob("_annotations.coco.json"):
        d = json.loads(ann_file.read_text())
        cats = {c["id"]: c["name"] for c in d["categories"]}
        per = defaultdict(list)
        for a in d["annotations"]:
            per[a["image_id"]].append(a)
        for im in d["images"]:
            yield ann_file.parent / im["file_name"], ("coco", (per.get(im["id"], []), cats))


def parse_coco(img_path, anns, cats, w, h, log):
    boxes, originals = [], []
    for i, a in enumerate(anns):
        x, y, bw, bh = a["bbox"]
        b = clip_box(0, x, y, x + bw, y + bh, w, h, log, (str(img_path), i))
        if b is None:
            continue
        name = cats[a["category_id"]]
        originals.append(name)
        boxes.append((name, *b[1:]))
    return boxes, originals


def preprocess():
    manifest = json.loads((ROOT / "training" / "sources.json").read_text())
    (PROCESSED / "images").mkdir(parents=True, exist_ok=True)
    (PROCESSED / "labels").mkdir(parents=True, exist_ok=True)
    log = ValidationLog()
    records, dropped_images = [], Counter()
    orig_class_counts, unified_counts = defaultdict(Counter), Counter()
    resolutions = Counter()
    seen_uids = set()
    for sub in ("images", "labels"):
        for old in (PROCESSED / sub).glob("*"):
            old.unlink()

    for src in (s for s in manifest["sources"] if s.get("include")):
        sid, root = src["id"], EXTRACTED / src["id"]
        it = iter_coco_source(root) if src["format"] == "coco" else iter_yolo_source(sid, root, src["class_names"], log)
        for img_path, (kind, payload) in it:
            img = load_image(img_path)
            if img is None:
                log.corrupt_images.append(str(img_path))
                continue
            h, w = img.shape[:2]
            resolutions[f"{w}x{h}"] += 1
            if kind == "coco":
                boxes, originals = parse_coco(img_path, *payload, w, h, log)
            else:
                if payload is None:
                    log.invalid_annotations.append((str(img_path), -1, "missing label file"))
                    continue
                boxes, originals = parse_yolo(sid, img_path, payload, src["class_names"], w, h, log)
            for o in originals:
                orig_class_counts[sid][o] += 1
            if set(originals) & cm.DROP_IMAGE_IF_CLASS.get(sid, set()):
                dropped_images[f"{sid}: contains dropped class"] += 1
                continue
            unified = []
            for name, x1, y1, x2, y2 in boxes:
                cid = cm.map_class(sid, name)
                if cid is not None:
                    unified.append((cid, x1, y1, x2, y2))
            if not unified:
                # Images with no valid defect boxes: kept as background only if the
                # source genuinely labelled them empty (no boxes at all).
                if boxes or originals:
                    dropped_images[f"{sid}: all boxes invalid/unmapped"] += 1
                    continue
                log.empty_label_images += 1
            digest = hashlib.sha1(str(img_path.relative_to(EXTRACTED)).encode()).hexdigest()[:10]
            uid = f"{sid}__{re.sub(r'[^A-Za-z0-9_-]+', '_', img_path.stem)[:60]}_{digest}"
            if uid in seen_uids:
                raise RuntimeError(f"uid collision: {uid}")
            seen_uids.add(uid)
            out_img = PROCESSED / "images" / f"{uid}.jpg"
            cv2.imwrite(str(out_img), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            (PROCESSED / "labels" / f"{uid}.txt").write_text(
                "\n".join(box_to_yolo(c, x1, y1, x2, y2, w, h) for c, x1, y1, x2, y2 in unified))
            ph = str(imagehash.phash(Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))))
            for c, *_ in unified:
                unified_counts[cm.UNIFIED_CLASSES[c]] += 1
            records.append({"uid": uid, "source": sid, "original_file": str(img_path.relative_to(ROOT)),
                            "sample_stem": f"{sid}:{source_sample_stem(img_path.name)}", "phash": ph,
                            "width": w, "height": h, "n_boxes": len(unified),
                            "classes": sorted({cm.UNIFIED_CLASSES[c] for c, *_ in unified})})

    groups = group_duplicates(records)
    for r in records:
        r["group"] = groups[r["uid"]]
    exact = Counter(r["phash"] for r in records)
    summary = {
        "images_written": len(records),
        "corrupt_images": len(log.corrupt_images),
        "invalid_annotations": len(log.invalid_annotations),
        "invalid_annotation_examples": log.invalid_annotations[:20],
        "clipped_boxes": log.clipped_boxes,
        "degenerate_boxes_removed": log.degenerate_boxes,
        "polygons_converted_to_boxes": log.polygon_converted,
        "empty_label_images_kept_as_background": log.empty_label_images,
        "dropped_images": dict(dropped_images),
        "identical_phash_images": sum(v for v in exact.values() if v > 1),
        "near_duplicate_groups": sum(1 for g, n in Counter(groups.values()).items() if n > 1),
        "images_in_multi_member_groups": sum(n for g, n in Counter(groups.values()).items() if n > 1),
        "leakage_groups_total": len(set(groups.values())),
        "resolutions": dict(resolutions.most_common()),
        "original_class_counts": {k: dict(v) for k, v in orig_class_counts.items()},
        "unified_box_counts": dict(unified_counts),
        "unified_classes": cm.UNIFIED_CLASSES,
        "merge_notes": cm.MERGE_NOTES,
        "near_dup_hamming_threshold": NEAR_DUP_HAMMING,
    }
    META.mkdir(parents=True, exist_ok=True)
    (META / "records.json").write_text(json.dumps(records, indent=1))
    (META / "preprocess_summary.json").write_text(json.dumps(summary, indent=2))
    return records, summary


def group_duplicates(records):
    """Union-find over (a) shared Roboflow source-sample stem and (b) pHash
    distance <= NEAR_DUP_HAMMING. Every group is kept inside a single split."""
    parent = {r["uid"]: r["uid"] for r in records}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    by_stem = defaultdict(list)
    for r in records:
        by_stem[r["sample_stem"]].append(r["uid"])
    for uids in by_stem.values():
        for u in uids[1:]:
            union(uids[0], u)
    hashes = [(r["uid"], imagehash.hex_to_hash(r["phash"])) for r in records]
    # Split each 64-bit hash into 8 bands of 8 bits. Two hashes within distance 6
    # differ in at most 6 bands, so they share at least 2 identical bands
    # (pigeonhole) and always meet in some bucket; compare exactly inside buckets.
    buckets = defaultdict(list)
    for uid, h in hashes:
        bits = "".join("1" if b else "0" for b in h.hash.flatten())
        for band in range(8):
            buckets[(band, bits[band * 8:(band + 1) * 8])].append((uid, h))
    for members in buckets.values():
        if len(members) > 400:   # very common band (e.g. flat texture) - skip to stay O(n)
            continue
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                if members[i][1] - members[j][1] <= NEAR_DUP_HAMMING:
                    union(members[i][0], members[j][0])
    return {r["uid"]: find(r["uid"]) for r in records}


if __name__ == "__main__":
    _, s = preprocess()
    print(json.dumps({k: v for k, v in s.items() if k not in ("invalid_annotation_examples",)}, indent=2))
