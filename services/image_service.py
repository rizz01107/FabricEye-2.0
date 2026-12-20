"""Image storage with server-generated, traversal-safe file names."""
import uuid
from pathlib import Path

import cv2
import numpy as np


class ImageService:
    def __init__(self, storage_dir: Path):
        self.root = Path(storage_dir).resolve()
        for sub in ("originals", "annotated", "heatmaps", "reports"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    def new_name(self, ext="jpg"):
        return f"{uuid.uuid4().hex}.{ext}"

    def save_original(self, data: bytes, ext: str) -> str:
        ext = ext.lower() if ext.lower() in ("jpg", "jpeg", "png", "bmp", "tif", "tiff") else "bin"
        name = self.new_name(ext)
        (self.root / "originals" / name).write_bytes(data)
        return f"originals/{name}"

    def save_bgr(self, sub: str, img: np.ndarray) -> str:
        name = self.new_name("jpg")
        cv2.imwrite(str(self.root / sub / name), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        return f"{sub}/{name}"

    def resolve(self, rel: str) -> Path:
        """Resolve a stored relative path; refuses anything outside storage."""
        p = (self.root / rel).resolve()
        if self.root not in p.parents:
            raise PermissionError("path outside storage")
        return p

    def delete(self, rel):
        if rel:
            try:
                self.resolve(rel).unlink(missing_ok=True)
            except PermissionError:
                pass
