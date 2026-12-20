"""Leakage-safe, class-aware train/val/test split.

Splitting unit is the duplicate group from the preprocessor (same Roboflow
source sample or pHash near-duplicate). Groups are assigned greedily so
that each split approaches its target share of every class.

    python -m training.dataset_splitter
"""
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from training.class_mapping import UNIFIED_CLASSES

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "datasets" / "processed"
DS = ROOT / "datasets"
META = DS / "metadata"
RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}
SEED = 42


def split(records=None, seed=SEED):
    records = records or json.loads((META / "records.json").read_text())
    groups = defaultdict(list)
    for r in records:
        groups[r["group"]].append(r)
    totals = Counter(c for r in records for c in r["classes"])
    target = {s: {c: totals[c] * f for c in totals} for s, f in RATIOS.items()}
    have = {s: Counter() for s in RATIOS}
    size = Counter()
    rng = random.Random(seed)
    order = list(groups.values())
    rng.shuffle(order)
    # rarest classes first so minority classes are spread over all splits
    rarity = lambda g: min((totals[c] for r in g for c in r["classes"]), default=10**9)
    order.sort(key=rarity)
    assignment = {}
    n_total = len(records)
    for g in order:
        cls = Counter(c for r in g for c in r["classes"])

        def deficit(s):
            d = sum(max(0, target[s][c] - have[s][c]) * n for c, n in cls.items()) / max(1, sum(cls.values()))
            fill = size[s] / (RATIOS[s] * n_total)
            return d - 5 * fill if cls else -fill
        best = max(RATIOS, key=deficit)
        for r in g:
            assignment[r["uid"]] = best
        have[best].update(cls)
        size[best] += len(g)

    for s in RATIOS:
        for sub in ("images", "labels"):
            d = DS / s / sub
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
    for r in records:
        s = assignment[r["uid"]]
        for sub, ext in (("images", ".jpg"), ("labels", ".txt")):
            src = PROCESSED / sub / f"{r['uid']}{ext}"
            dst = DS / s / sub / src.name
            try:
                dst.hardlink_to(src)
            except OSError:
                shutil.copy2(src, dst)

    # leakage verification: no group and no source sample may span splits
    group_splits, stem_splits = defaultdict(set), defaultdict(set)
    for r in records:
        group_splits[r["group"]].add(assignment[r["uid"]])
        stem_splits[r["sample_stem"]].add(assignment[r["uid"]])
    leaks = [g for g, s in group_splits.items() if len(s) > 1] + [g for g, s in stem_splits.items() if len(s) > 1]

    box_counts = {s: Counter() for s in RATIOS}
    for r in records:
        for line in (PROCESSED / "labels" / f"{r['uid']}.txt").read_text().splitlines():
            if line.strip():
                box_counts[assignment[r["uid"]]][UNIFIED_CLASSES[int(line.split()[0])]] += 1
    report = {
        "seed": seed, "ratios": RATIOS,
        "images": {s: sum(1 for v in assignment.values() if v == s) for s in RATIOS},
        "groups": {s: len({r["group"] for r in records if assignment[r["uid"]] == s}) for s in RATIOS},
        "boxes_per_class": {s: dict(box_counts[s]) for s in RATIOS},
        "images_per_source": {s: dict(Counter(r["source"] for r in records if assignment[r["uid"]] == s)) for s in RATIOS},
        "background_images": {s: sum(1 for r in records if assignment[r["uid"]] == s and r["n_boxes"] == 0) for s in RATIOS},
        "leaking_groups": len(leaks),
    }
    (META / "split_assignment.json").write_text(json.dumps(assignment))
    (META / "split_report.json").write_text(json.dumps(report, indent=2))
    write_yaml()
    if leaks:
        raise RuntimeError(f"{len(leaks)} groups leak across splits")
    return report


def write_yaml():
    names = "\n".join(f"  {i}: {n}" for i, n in enumerate(UNIFIED_CLASSES))
    (DS / "fabriceye.yaml").write_text(
        f"path: {DS}\ntrain: train/images\nval: val/images\ntest: test/images\nnames:\n{names}\n")


if __name__ == "__main__":
    print(json.dumps(split(), indent=2))
