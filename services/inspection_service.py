"""Inspection workflow: validate -> store -> dual-model pipeline -> persist."""
import json
import logging
import secrets
from datetime import datetime

import cv2

from ai_engine.detection_pipeline import draw
from ai_engine.preprocessing import validate_and_decode
from ai_engine.spatial_analysis import overlay_heatmap
from database.db import transaction
from database.repositories.repos import InspectionRepository, LotRollRepository, ModelVersionRepository

log = logging.getLogger(__name__)
FABRIC_TYPES = {"general": "General woven/knit", "denim": "Denim / heavy cotton", "knit": "Knitted fabric",
                "premium": "Premium / silk / patterned"}


class DuplicateInspection(Exception):
    def __init__(self, existing_id):
        super().__init__("This image was already inspected for this roll")
        self.existing_id = existing_id


class InspectionService:
    def __init__(self, conn, registry, images, cfg):
        self.c = conn
        self.registry = registry
        self.images = images
        self.cfg = cfg

    def run(self, form: dict, filename: str, data: bytes, user: dict, px_per_mm=None, fusion_method=None, progress=None):
        emit = progress or (lambda *a, **k: None)
        emit("validation", "running", "checking file content and size")
        bgr, info = validate_and_decode(data, self.cfg.ALLOWED_EXTENSIONS, filename,
                                        self.cfg.MIN_IMAGE_SIDE, self.cfg.MAX_IMAGE_SIDE)
        emit("validation", "done", f"{info['format']} {info['width']}x{info['height']}" + (f"; {len(info['quality_warnings'])} quality warning(s)" if info['quality_warnings'] else ""))
        lots = LotRollRepository(self.c)
        insp = InspectionRepository(self.c)
        with transaction(self.c):
            lot_id = lots.get_or_create_lot(form["lot_number"])
            roll_id = lots.get_or_create_roll(lot_id, form["roll_number"], form["fabric_type"],
                                              form.get("fabric_composition"), form.get("fabric_color"),
                                              form.get("production_batch"))
            dup = insp.find_duplicate(roll_id, info["sha256"])
            if dup:
                raise DuplicateInspection(dup["id"])
            ext = filename.rsplit(".", 1)[-1]
            orig = self.images.save_original(data, ext)
            code = f"FE-{datetime.now():%Y%m%d}-{secrets.token_hex(3).upper()}"
            iid = insp.create(inspection_code=code, roll_id=roll_id, user_id=user["id"],
                              inspector_name=form["inspector_name"], inspection_date=form["inspection_date"],
                              notes=form.get("notes"), image_sha256=info["sha256"], original_path=orig,
                              image_width=info["width"], image_height=info["height"], px_per_mm=px_per_mm,
                              status="processing")
        try:
            res = self.registry.pipeline(fusion_method).run(bgr, info, code, form["fabric_type"], px_per_mm, progress=emit)
            self._persist(iid, res, bgr, info)
            emit("quality", "done", f"{res['quality']['decision']} - Quality Index {res['quality']['quality_index']}")
        except Exception as e:
            log.exception("inspection %s failed", iid)
            with transaction(self.c):
                insp.update(iid, status="failed", error=f"{type(e).__name__}: {e}")
            raise
        return iid

    def _persist(self, iid, res, bgr, info):
        insp = InspectionRepository(self.c)
        mv = ModelVersionRepository(self.c)
        sev = {s["index"]: s for s in res["severity"]["items"]}
        annotated = draw(bgr, res["fused"], res["severity"]["items"], color_by="severity")
        ann_path = self.images.save_bgr("annotated", annotated)
        rf_img = self.images.save_bgr("annotated", draw(bgr, res["roboflow"].detections)) if res["roboflow"].ok else None
        y_img = self.images.save_bgr("annotated", draw(bgr, res["yolo"].detections)) if res["yolo"].ok else None
        hm_path = self.images.save_bgr("heatmaps", overlay_heatmap(bgr, res["heatmap"]))
        analysis = {k: res[k] for k in ("comparison", "disagreement", "measurement_summary", "spatial", "texture",
                                         "anomaly", "inspection_confidence", "timings", "fusion", "matched", "unmatched")}
        analysis["severity"] = res["severity"]
        analysis["quality_full"] = res["quality"]
        analysis["image_info"] = info
        analysis["images"] = {"roboflow": rf_img, "yolo": y_img}
        analysis["model_errors"] = {"roboflow": res["roboflow"].error, "yolo": res["yolo"].error}
        with transaction(self.c):
            for r in (res["roboflow"], res["yolo"]):
                details = self.registry.yolo.metadata if r.model_source == "yolo" else {"api_url": self.registry.roboflow.api_url}
                vid = mv.register(r.model_source, r.model_version, details,
                                  self.registry.yolo.metadata.get("weights_sha256") if r.model_source == "yolo" else None)
                insp.add_model_prediction(iid, vid, r)
                for d in r.detections:
                    insp.add_detection(iid, "raw", d)
            mv.register("fusion", res["fusion"]["method"], res["fusion"])
            for i, d in enumerate(res["fused"]):
                did = insp.add_detection(iid, "fused", d, sev[i]["severity"], sev[i]["severity_score"])
                insp.add_measurement(did, res["measurements"][i])
            q = res["quality"]
            insp.add_quality(iid, q, analysis)
            insp.update(iid, status="completed", decision=q["decision"], annotated_path=ann_path, heatmap_path=hm_path,
                        roboflow_status=res["roboflow"].status, yolo_status=res["yolo"].status)
