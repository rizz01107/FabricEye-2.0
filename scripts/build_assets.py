"""Build the UI photo assets from the project's CC BY 4.0 fabric datasets.

Stock-photo/stock-vector files that third parties scraped into the source
datasets are excluded (their CC BY dataset licence cannot cover a stock
agency's image). Every output is web-optimised WebP with a recorded source.

Defect examples get the dataset's own human ground-truth boxes drawn on them,
captioned as such - never presented as model predictions.

    python scripts/build_assets.py      -> frontend/static/assets/images/**, ASSETS.md
"""
import hashlib
import json
import sys
from pathlib import Path

import cv2
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from training.class_mapping import UNIFIED_CLASSES  # noqa: E402

OUT = ROOT / "frontend" / "static" / "assets" / "images"
SOURCES = {s["id"]: s for s in json.loads((ROOT / "training" / "sources.json").read_text())["sources"]}
ATTRIB = {"rf_textile_hammad": "Roboflow user hammad-mehdi", "rf_fabric_fvlhp_hammad": "Roboflow user hammad-mehdi",
          "rf_tilda_patterned": "TILDA Fabric Defect Detection and Classification (Roboflow Universe)"}

# (dataset uid, category, filename, description, draw ground truth)
SELECTION = [
    ("rf_textile_hammad__WhatsApp-Image-2020-09-02-at-19-46-39-1-_jpeg_jpg_rf_ScrCkL0_c95a3ec269", "hero", "hero-dark-twill-fabric", "Dark twill fabric close-up (hero background)", False),
    ("rf_fabric_fvlhp_hammad__Camera-HT-SUA630C-0002-0001-Snapshot-20201231135533-33219758_fa9148199c", "fabrics", "fabric-denim-closeup-teal", "Teal denim weave close-up from an inspection camera", False),
    ("rf_tilda_patterned__c3r3e0n29_jpg_rf_b07c55759a0a62f962c3336212f48a18_9ea99d7dfc", "fabrics", "fabric-striped-weave-tilda", "Striped patterned fabric (TILDA), defect-free", False),
    ("rf_textile_hammad__2_jpg_rf_5MncwYtY79trFP58Z1kU_8131dfcd76", "fabrics", "fabric-grey-knit-closeup", "Grey knitted fabric close-up", False),
    ("rf_fabric_fvlhp_hammad__IMG_4086_JPG_rf_ch7atDd8VHmsSGtr3ZIz_8c793166f6", "fabrics", "fabric-cotton-violet", "Violet cotton fabric on an inspection table", False),
    ("rf_fabric_fvlhp_hammad__1351_jpg_rf_NeEEJCnfzafNP7EIYRP2_17a78037f9", "fabrics", "fabric-dark-weave-macro", "Dark woven fabric macro", False),
    ("rf_textile_hammad__9_jpg_rf_WuchkcqvfNhvnCxO3DA3_4056668875", "defects", "defect-hole-denim", "Hole in denim", True),
    ("rf_fabric_fvlhp_hammad__Camera-HT-SUA630C-0002-0001-Snapshot-20201231135533-33219758_42f75d433e", "defects", "defect-stain-denim", "Stain on denim", True),
    ("rf_textile_hammad__18_jpg_rf_Adt5djELC8xhk6YW7uXR_7392570090", "defects", "defect-knot-twill", "Yarn knot on twill", True),
    ("rf_textile_hammad__WhatsApp-Image-2020-09-02-at-19-46-39-1-_jpeg_jpg_rf_hNiCGBw_2653973684", "defects", "defect-knot-dark-twill", "Knot on dark twill", True),
    ("rf_fabric_fvlhp_hammad__1225009-19-1-_jpg_rf_5MvXL42KrKlp4tPqYaUk_ae52a1c1ba", "defects", "defect-pulled-thread", "Pulled / thick thread", True),
    ("rf_tilda_patterned__c3r3e4n22_jpg_rf_c0d87f1ebd62b3465010cee0dfe190b2_899d8d0a14", "defects", "defect-foreign-fibre-striped", "Foreign fibre on striped fabric", True),
]


def main():
    recs = {r["uid"]: r for r in json.loads((ROOT / "datasets/metadata/records.json").read_text())}
    inventory = []
    for uid, cat, name, desc, gt in SELECTION:
        r = recs[uid]
        assert "stock" not in r["original_file"].lower(), f"stock image refused: {r['original_file']}"
        img = cv2.imread(str(ROOT / "datasets/processed/images" / f"{uid}.jpg"))
        h, w = img.shape[:2]
        labels = []
        if gt:
            for line in (ROOT / "datasets/processed/labels" / f"{uid}.txt").read_text().splitlines():
                c, cx, cy, bw, bh = line.split(); c = int(c)
                x1, y1 = int((float(cx) - float(bw) / 2) * w), int((float(cy) - float(bh) / 2) * h)
                x2, y2 = int((float(cx) + float(bw) / 2) * w), int((float(cy) + float(bh) / 2) * h)
                cv2.rectangle(img, (x1, y1), (x2, y2), (40, 210, 255), 3, cv2.LINE_AA)  # BGR yellow
                labels.append(UNIFIED_CLASSES[c])
        (OUT / cat).mkdir(parents=True, exist_ok=True)
        dst = OUT / cat / f"{name}.webp"
        Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).save(dst, "WEBP", quality=80, method=6)
        src = SOURCES[r["source"]]
        inventory.append({"file": str(dst.relative_to(ROOT / "frontend/static")), "category": cat, "description": desc,
                          "ground_truth_boxes": labels, "dataset": src["name"], "source_url": src["original_url"],
                          "original_file": Path(r["original_file"]).name, "license": src["license"],
                          "attribution": ATTRIB[r["source"]], "bytes": dst.stat().st_size,
                          "size_px": f"{w}x{h}", "sha256": hashlib.sha256(dst.read_bytes()).hexdigest()[:16]})
        print(dst.relative_to(ROOT), dst.stat().st_size)
    (OUT.parent / "inventory.json").write_text(json.dumps(inventory, indent=2))
    write_doc(inventory)


ORIGINAL = [
    ("assets/images/illustrations/inspection-machine.svg", "Animated illustration of a camera gantry scanning fabric between rollers"),
    ("assets/images/illustrations/weaving-loom.svg", "Animated illustration of a weaving loom (warp, heddles, shuttle)"),
    ("assets/images/illustrations/ai-vision-pipeline.svg", "Dual-model pipeline illustration (image, Model A/B, fusion, decision)"),
    ("assets/images/illustrations/dashboard-analytics.svg", "Analytics panels illustration"),
    ("assets/images/hero/hero-grid-pattern.svg", "Tiling grid pattern for hero backgrounds"),
    ("assets/icons/logo.svg", "FabricEye logo / favicon"),
]


def write_doc(inventory):
    static = ROOT / "frontend" / "static"
    L = ["# FabricEye 2.0 - Visual asset inventory", "",
         "Generated by `python scripts/build_assets.py`. Every file below is stored locally; nothing is hot-linked at runtime.", "",
         "## Why no stock photography", "",
         "Unsplash (images.unsplash.com), Pexels (images.pexels.com), Pixabay (cdn.pixabay.com) and Wikimedia Commons "
         "(upload.wikimedia.org) were all refused by the build environment's network policy (HTTP 403 connect_rejected, 2026-12-20). "
         "No image was fetched from them, and no URL from them is used. To add licensed manufacturing or machinery photography later, "
         "place the files in `frontend/static/assets/images/manufacturing/` and record them in this document.", "",
         "## Real photographs (from the project's CC BY 4.0 training datasets)", "",
         "Images are real fabric photographs from the Roboflow Universe datasets used to train the model. Files whose original "
         "names mark them as third-party stock photos or vectors (`stock-photo-*`, `stock-vector-*`) were excluded: a dataset's "
         "CC BY licence cannot cover a stock agency's image. Defect examples show the datasets' own human ground-truth boxes in "
         "yellow and are captioned as annotations, never as model predictions. Encoded as WebP (quality 80).", "",
         "| Local file | Category | Description | Source dataset | Original file | Licence | Attribution | Size |",
         "|---|---|---|---|---|---|---|---|"]
    for a in inventory:
        L.append(f"| `{a['file']}` | {a['category']} | {a['description']}{' (ground truth: ' + ', '.join(a['ground_truth_boxes']) + ')' if a['ground_truth_boxes'] else ''} "
                 f"| [{a['dataset']}]({a['source_url']}) | `{a['original_file']}` | {a['license']} | {a['attribution']} | {a['bytes'] // 1024} KB |")
    L += ["", "## Original illustrations (created for this project)", "",
          "Drawn by hand as SVG for FabricEye 2.0; labelled as illustrations in the UI where they could be mistaken for photos. "
          "Animated with SMIL so they work under the strict Content Security Policy. Licence: project-owned.", "",
          "| Local file | Description | Size |", "|---|---|---|"]
    for f, d in ORIGINAL:
        L.append(f"| `{f}` | {d} | {(static / f).stat().st_size // 1024 + 1} KB |")
    L += ["", "## Fonts and libraries (vendored from the npm registry)", "",
          "| Local file | Package | Licence |", "|---|---|---|",
          "| `assets/fonts/inter-latin-variable.woff2` | @fontsource-variable/inter 5.1.0 (Inter by Rasmus Andersson) | SIL Open Font License 1.1 (`assets/fonts/Inter-LICENSE-OFL.txt`) |",
          "| `vendor/bootstrap.min.css`, `vendor/bootstrap.bundle.min.js` | bootstrap 5.3.3 | MIT |",
          "| `vendor/bootstrap-icons.min.css`, `vendor/fonts/bootstrap-icons.woff2` | bootstrap-icons 1.11.3 | MIT |",
          "| `vendor/chart.umd.min.js` | chart.js 4.4.4 | MIT |",
          "", "No animation library (GSAP, Lottie) was added: CSS animations, SMIL and ~60 lines of requestAnimationFrame cover the motion."]
    (ROOT / "ASSETS.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
