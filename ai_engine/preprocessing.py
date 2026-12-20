"""Upload validation and image preprocessing."""
import hashlib
import io

import cv2
import numpy as np
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 150_000_000  # decompression-bomb guard

ALLOWED_FORMATS = {"JPEG", "PNG", "BMP", "TIFF", "MPO"}


class ImageValidationError(ValueError):
    pass


def validate_and_decode(data: bytes, allowed_ext: set, filename: str, min_side=64, max_side=12000):
    """Validate an uploaded image by content (not just extension).

    Returns (bgr_image, info). Raises ImageValidationError with a user-facing reason.
    """
    if not data:
        raise ImageValidationError("The uploaded file is empty.")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in allowed_ext:
        raise ImageValidationError(f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(allowed_ext))}.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = im.format
            im.verify()  # structural integrity check
        with Image.open(io.BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGB")
            rgb = np.asarray(im)
    except Image.DecompressionBombError:
        raise ImageValidationError("Image exceeds the maximum pixel count.") from None
    except Exception as e:
        # Any decoder failure means the upload is not a usable image. Catch broadly:
        # third-party libraries (e.g. Ultralytics) patch PIL.Image.open and can raise
        # unrelated exceptions (ModuleNotFoundError for optional HEIF support).
        raise ImageValidationError(f"The file is not a readable image ({type(e).__name__}).") from None
    if fmt not in ALLOWED_FORMATS:
        raise ImageValidationError(f"Image content format {fmt} is not supported.")
    h, w = rgb.shape[:2]
    if min(h, w) < min_side:
        raise ImageValidationError(f"Image too small ({w}x{h}); minimum side is {min_side}px.")
    if max(h, w) > max_side:
        raise ImageValidationError(f"Image too large ({w}x{h}); maximum side is {max_side}px.")
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    info = {
        "width": w, "height": h, "format": fmt,
        "sha256": hashlib.sha256(data).hexdigest(),
        "mean_intensity": float(gray.mean()),
        "contrast_std": float(gray.std()),
        "sharpness_laplacian_var": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
    }
    info["quality_warnings"] = image_quality_warnings(info)
    return bgr, info


def image_quality_warnings(info):
    warns = []
    if info["mean_intensity"] < 25:
        warns.append("Image is very dark; detection reliability may be reduced.")
    if info["mean_intensity"] > 235:
        warns.append("Image is overexposed; detection reliability may be reduced.")
    if info["contrast_std"] < 6:
        warns.append("Very low contrast image.")
    if info["sharpness_laplacian_var"] < 15:
        warns.append("Image appears blurred.")
    return warns


def encode_jpeg(bgr, quality=92) -> bytes:
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buf.tobytes()


def resize_max(bgr, max_side=1600):
    h, w = bgr.shape[:2]
    s = max_side / max(h, w)
    if s >= 1:
        return bgr, 1.0
    return cv2.resize(bgr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA), s
