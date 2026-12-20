"""Industrial inspection report (FPDF2)."""
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

DECISION_COLORS = {"PASS": (34, 139, 34), "REJECT": (200, 30, 30), "REVIEW": (220, 140, 0)}
NAVY = (20, 40, 70)


def _t(s):
    """FPDF core fonts are latin-1: replace anything outside it."""
    return str(s if s is not None else "-").encode("latin-1", "replace").decode("latin-1")


class InspectionPDF(FPDF):
    def __init__(self, code):
        super().__init__(format="A4")
        self.code = code
        self.set_auto_page_break(True, margin=18)
        self.set_margins(15, 15, 15)

    def header(self):
        self.set_fill_color(*NAVY)
        self.rect(0, 0, 210, 16, "F")
        self.set_xy(15, 4)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 13)
        self.cell(100, 8, "FabricEye 2.0", new_x=XPos.RIGHT, new_y=YPos.TOP)
        self.set_font("Helvetica", "", 9)
        self.cell(80, 8, _t(f"Fabric Quality Inspection Report  |  {self.code}"), align="R")
        self.set_text_color(0, 0, 0)
        self.set_y(22)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(110, 110, 110)
        self.cell(0, 5, _t(f"Generated {datetime.now():%Y-%m-%d %H:%M}  |  AI-assisted inspection; decisions marked REVIEW require human verification."
                           f"  |  Page {self.page_no()}/{{nb}}"), align="C")

    def section(self, title):
        if self.get_y() > 255:
            self.add_page()
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(*NAVY)
        self.cell(0, 7, _t(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*NAVY)
        self.line(15, self.get_y(), 195, self.get_y())
        self.ln(1.5)
        self.set_text_color(0, 0, 0)

    def kv_table(self, rows, col=(55, 125)):
        self.set_font("Helvetica", "", 9)
        for k, v in rows:
            self.set_font("Helvetica", "B", 9)
            self.cell(col[0], 6, _t(k), border="B")
            self.set_font("Helvetica", "", 9)
            self.multi_cell(col[1], 6, _t(v), border="B", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def table(self, headers, rows, widths, font=8):
        self.set_font("Helvetica", "B", font)
        self.set_fill_color(230, 235, 242)
        for h, w in zip(headers, widths):
            self.cell(w, 6, _t(h), border=1, fill=True, align="C")
        self.ln()
        self.set_font("Helvetica", "", font)
        if not rows:
            self.cell(sum(widths), 6, "No detections", border=1, align="C")
            self.ln()
        for r in rows:
            if self.get_y() > 270:
                self.add_page()
                self.set_font("Helvetica", "B", font)
                for h, w in zip(headers, widths):
                    self.cell(w, 6, _t(h), border=1, fill=True, align="C")
                self.ln()
                self.set_font("Helvetica", "", font)
            for v, w in zip(r, widths):
                self.cell(w, 5.5, _t(v), border=1, align="C")
            self.ln()

    def bullets(self, items, size=9):
        self.set_font("Helvetica", "", size)
        for it in items or ["-"]:
            self.multi_cell(180, 5, _t(f"-  {it}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def build_report(insp: dict, storage_root: Path, out_path: Path, model_status: dict) -> Path:
    q = insp["quality"] or {}
    a = q.get("analysis") or {}
    qf = a.get("quality_full", {})
    pdf = InspectionPDF(insp["inspection_code"])
    pdf.alias_nb_pages()
    pdf.add_page()

    # decision banner
    dec = insp.get("decision") or "N/A"
    pdf.set_fill_color(*DECISION_COLORS.get(dec, (120, 120, 120)))
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(60, 16, _t(dec), fill=True, align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 10)
    x = pdf.get_x() + 4
    y0 = pdf.get_y()
    pdf.set_xy(x, y0)
    pdf.cell(120, 5.3, _t(f"Quality Index: {q.get('quality_index', '-')} / 100"), new_x=XPos.LEFT, new_y=YPos.NEXT)
    agree = q.get("model_agreement_score")
    pdf.cell(120, 5.3, _t(f"Model agreement: {'n/a (one model unavailable)' if agree is None else agree}   |   "
                          f"Inspection confidence: {q.get('inspection_confidence', '-')}"), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.cell(120, 5.3, _t(f"Defects (fused): {sum(1 for d in insp['detections'] if d['kind'] == 'fused')}   |   "
                          f"Profile: {qf.get('profile_label', insp['fabric_type'])}"))
    pdf.set_xy(15, y0 + 19)

    pdf.section("1. Inspection details")
    pdf.kv_table([
        ("Inspection ID", insp["inspection_code"]), ("Lot / Roll", f"{insp['lot_number']} / {insp['roll_number']}"),
        ("Fabric type", insp["fabric_type"]), ("Composition", insp.get("fabric_composition") or "-"),
        ("Colour", insp.get("fabric_color") or "-"), ("Production batch", insp.get("production_batch") or "-"),
        ("Inspector", insp["inspector_name"]), ("Inspection date", insp["inspection_date"]),
        ("Image", f"{insp['image_width']} x {insp['image_height']} px, SHA-256 {insp['image_sha256'][:16]}..."),
        ("Scale calibration", f"{insp['px_per_mm']} px/mm" if insp.get("px_per_mm") else "none (measurements in pixels)"),
        ("Notes", insp.get("notes") or "-"),
    ])

    pdf.section("2. Images")
    y = pdf.get_y()
    for i, (rel, cap) in enumerate(((insp["original_path"], "Original"), (insp["annotated_path"], "Fused detections (severity colours)"))):
        p = storage_root / rel if rel else None
        if p and p.exists() and p.suffix.lower() in (".jpg", ".jpeg", ".png"):
            pdf.image(str(p), x=15 + i * 92, y=y, w=88, h=88 * insp["image_height"] / insp["image_width"] if insp["image_width"] else 88)
        pdf.set_xy(15 + i * 92, y + min(88, 88 * insp["image_height"] / max(1, insp["image_width"])) + 1)
        pdf.set_font("Helvetica", "I", 8)
        pdf.cell(88, 4, _t(cap), align="C")
    pdf.set_y(y + min(88, 88 * insp["image_height"] / max(1, insp["image_width"])) + 7)

    preds = {p["model_source"]: p for p in insp["model_predictions"]}
    for idx, (src, label) in enumerate((("roboflow", "3. Model A - Roboflow results"), ("yolo", "4. Model B - custom YOLO results"))):
        pdf.section(label)
        p = preds.get(src, {})
        pdf.set_font("Helvetica", "", 8.5)
        pdf.multi_cell(180, 5, _t(f"Status: {p.get('status', '-')}   Version: {p.get('version', '-')}   "
                                  f"Latency: {round(p['latency_ms'], 1) if p.get('latency_ms') else '-'} ms"
                                  + (f"   Error: {p['error']}" if p.get("error") else "")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        rows = [(d["class_name"], d.get("original_class") or "-", f"{d['confidence']:.3f}",
                 f"{d['x1']:.0f},{d['y1']:.0f},{d['x2']:.0f},{d['y2']:.0f}")
                for d in insp["detections"] if d["kind"] == "raw" and d["model_source"] == src]
        pdf.table(["Class", "Original class", "Confidence", "Box (x1,y1,x2,y2 px)"], rows, [45, 45, 30, 60])

    pdf.section("5. Fused predictions, measurements and severity")
    fused = [d for d in insp["detections"] if d["kind"] == "fused"]
    rows = [(i + 1, d["class_name"], f"{d['confidence']:.3f}", d.get("match_status") or "-",
             f"{d['width_px']:.0f}x{d['height_px']:.0f}" if d.get("width_px") is not None else "-",
             f"{d['bbox_area_fraction'] * 100:.2f}%" if d.get("bbox_area_fraction") is not None else "-",
             d.get("region") or "-", (d.get("severity") or "-").upper())
            for i, d in enumerate(fused)]
    pdf.table(["#", "Class", "Conf.", "Agreement", "Box WxH px", "Area %", "Region", "Severity"], rows,
              [8, 30, 16, 30, 26, 20, 30, 20])
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.multi_cell(180, 4, _t("Box dimensions are bounding-box approximations of defect extent, not segmented areas. "
                              "Confidence is model certainty and is not used as severity."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    sev = a.get("severity", {})
    if sev.get("items"):
        pdf.section("6. Severity analysis")
        pdf.set_font("Helvetica", "", 8.5)
        pdf.multi_cell(180, 5, _t(f"Basis: {sev.get('basis')}. Distribution: {sev.get('distribution')}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        for it in sev["items"][:25]:
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(180, 5, _t(f"#{it['index'] + 1} {it['class_name']}: {it['severity'].upper()} (score {it['severity_score']})"
                                + ("  [provisional]" if it["provisional"] else "")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.bullets(it["explanation"], 8)

    pdf.section("7. Quality assessment and decision")
    cmp = a.get("comparison", {})
    pdf.kv_table([
        ("Decision", dec), ("Quality Index", q.get("quality_index")), ("Defect density score", q.get("defect_density_score")),
        ("Penalty points", qf.get("penalty_points")), ("Severity distribution", q.get("severity_distribution")),
        ("Model agreement", f"{agree} (matched {cmp.get('matched')}, Roboflow-only {cmp.get('roboflow_only')}, YOLO-only {cmp.get('yolo_only')}, class conflicts {len(cmp.get('class_conflicts', []))})"),
        ("Inspection confidence", q.get("inspection_confidence")),
        ("Thresholds", qf.get("thresholds")),
    ])
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(180, 6, "Decision explanation", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.bullets(q.get("explanation"))
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.multi_cell(180, 4, _t(qf.get("calibration_note", "")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.section("8. Recommendations")
    pdf.bullets(q.get("recommendations"))

    pdf.section("9. Models and sign-off")
    y_meta = (model_status.get("yolo") or {}).get("metadata") or {}
    ev = model_status.get("evaluation") or {}
    pdf.kv_table([
        ("Custom YOLO", f"{y_meta.get('architecture', '-')} {y_meta.get('model_version', '')}; test mAP50 {ev.get('overall', {}).get('mAP50', '-')}"),
        ("Roboflow", (model_status.get("roboflow") or {}).get("model_version", "-")),
        ("Fusion", f"{a.get('fusion', {}).get('method', '-')} (IoU {a.get('fusion', {}).get('iou', '-')})"),
        ("Inspector signature", "______________________________      Date: ______________"),
    ])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))
    return out_path
