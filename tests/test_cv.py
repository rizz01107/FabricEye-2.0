"""Computer-vision components: preprocessing, texture, geometry, spatial analysis."""
import io

import cv2
import numpy as np
import pytest
from PIL import Image

from ai_engine import defect_measurement, spatial_analysis, texture_analysis
from ai_engine.preprocessing import ImageValidationError, resize_max, validate_and_decode
from tests.conftest import det, sample_image

EXT = {"jpg", "jpeg", "png", "bmp", "tif", "tiff"}


def test_valid_jpeg_decodes(fabric_jpeg_bytes):
    img, info = validate_and_decode(fabric_jpeg_bytes, EXT, "a.jpg")
    assert img.ndim == 3 and img.dtype == np.uint8 and info["width"] == img.shape[1]
    assert len(info["sha256"]) == 64


def test_png_and_color_conversion(synthetic_png):
    img, info = validate_and_decode(synthetic_png, EXT, "x.png")
    assert img.shape == (300, 400, 3) and info["format"] == "PNG"


def test_grayscale_input_converted_to_bgr():
    buf = io.BytesIO(); Image.fromarray(np.full((100, 100), 90, np.uint8)).save(buf, "PNG")
    img, _ = validate_and_decode(buf.getvalue(), EXT, "g.png")
    assert img.shape == (100, 100, 3)


def test_exif_orientation_applied():
    im = Image.fromarray(np.zeros((100, 200, 3), np.uint8))
    exif = im.getexif(); exif[0x0112] = 6  # rotate 90
    buf = io.BytesIO(); im.save(buf, "JPEG", exif=exif)
    img, info = validate_and_decode(buf.getvalue(), EXT, "r.jpg")
    assert (info["width"], info["height"]) == (100, 200)


@pytest.mark.parametrize("data,name,msg", [
    (b"", "a.jpg", "empty"),
    (b"GIF89a....", "a.gif", "Unsupported file type"),
    (b"\xff\xd8\xff\xe0 truncated garbage", "a.jpg", "not a readable image"),
    (b"<?php system($_GET['c']); ?>", "shell.jpg", "not a readable image"),
])
def test_invalid_inputs_rejected(data, name, msg):
    with pytest.raises(ImageValidationError, match=msg):
        validate_and_decode(data, EXT, name)


def test_too_small_rejected():
    buf = io.BytesIO(); Image.fromarray(np.zeros((20, 20, 3), np.uint8)).save(buf, "PNG")
    with pytest.raises(ImageValidationError, match="too small"):
        validate_and_decode(buf.getvalue(), EXT, "s.png")


def test_corrupted_real_image_rejected(fabric_jpeg_bytes):
    broken = fabric_jpeg_bytes[: len(fabric_jpeg_bytes) // 3]
    with pytest.raises(ImageValidationError):
        validate_and_decode(broken, EXT, "b.jpg")


def test_quality_warnings_for_dark_blurred():
    buf = io.BytesIO(); Image.fromarray(np.full((200, 200, 3), 5, np.uint8)).save(buf, "PNG")
    _, info = validate_and_decode(buf.getvalue(), EXT, "d.png")
    assert any("dark" in w for w in info["quality_warnings"]) and any("blurred" in w for w in info["quality_warnings"])


def test_resize_max():
    img = np.zeros((3000, 1500, 3), np.uint8)
    out, s = resize_max(img, 1000)
    assert out.shape[:2] == (1000, 500) and s == pytest.approx(1 / 3)


def test_texture_features_finite_and_fixed_length():
    p, _ = sample_image()
    g = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
    f = texture_analysis.features(g)
    assert len(f) == len(texture_analysis.FEATURE_NAMES) and np.all(np.isfinite(f))
    flat = texture_analysis.features(np.full((64, 64), 128, np.uint8))  # zero-variance patch
    assert np.all(np.isfinite(flat))


def test_lbp_glcm_gabor_edges_respond_to_texture():
    rng = np.random.default_rng(1)
    noise = rng.integers(0, 255, (96, 96), dtype=np.uint8)
    flat = np.full((96, 96), 128, np.uint8)
    stripes = np.tile((np.arange(96) // 4 % 2 * 255).astype(np.uint8), (96, 1))
    fn, ff, fs = (dict(zip(texture_analysis.FEATURE_NAMES, texture_analysis.features(x))) for x in (noise, flat, stripes))
    assert fn["glcm_contrast"] > ff["glcm_contrast"] and fn["edge_density"] > ff["edge_density"]
    assert fs["gabor_std_0"] != fs["gabor_std_2"]  # orientation-selective response


def test_texture_analyse_regions():
    p, _ = sample_image()
    img = cv2.imread(str(p))
    r = texture_analysis.analyse(img, [det(0, 100, 100, 200, 200), det(1, 0, 0, 3, 3)])
    assert r["defect_regions"][0]["texture_deviation"] >= 0
    assert "skipped" in r["defect_regions"][1]
    assert all(np.isfinite(v) for v in r["global"].values())


def test_geometry_measurements():
    ds = [det(0, 0, 0, 100, 50), det(1, 300, 300, 310, 400)]
    m, s = defect_measurement.measure(ds, 1000, 500)
    assert m[0]["bbox_area_px"] == 5000 and m[0]["bbox_area_fraction"] == pytest.approx(0.01)
    assert m[0]["aspect_ratio"] == 2.0 and m[1]["elongation"] == "elongated"
    assert m[0]["region"] == "top-left" and m[0]["nearest_defect_px"] > 0
    assert "width_mm" not in m[0] and "no scale" in s["units"]


def test_geometry_with_calibration():
    m, s = defect_measurement.measure([det(0, 0, 0, 40, 20)], 400, 400, px_per_mm=4)
    assert m[0]["width_mm"] == 10 and m[0]["height_mm"] == 5 and m[0]["bbox_area_mm2"] == 50


def test_geometry_empty_and_single():
    m, s = defect_measurement.measure([], 10, 10)
    assert m == [] and s["count"] == 0 and s["mean_nearest_defect_norm"] is None
    m, _ = defect_measurement.measure([det(0, 1, 1, 2, 2)], 10, 10)
    assert m[0]["nearest_defect_px"] is None


def test_heatmap_valid():
    hm = spatial_analysis.heatmap([det(0, 10, 10, 60, 60, 0.9), det(0, 200, 200, 220, 230, 0.4)], 400, 300)
    assert hm.max() == pytest.approx(1.0) and hm.min() >= 0 and np.all(np.isfinite(hm))
    assert spatial_analysis.heatmap([], 100, 100).max() == 0


def test_density_grid_and_clusters():
    ds = [det(0, 10 + i * 5, 10, 20 + i * 5, 20) for i in range(4)] + [det(0, 380, 380, 390, 390)]
    sp = spatial_analysis.analyse(ds, 400, 400)
    assert sum(map(sum, sp["density_grid"])) == 5
    assert sp["clusters"] and sp["clusters"][0]["size"] == 4
    assert sp["concentration_index"] == pytest.approx(0.8)


def test_overlay_heatmap_shape():
    img = np.zeros((100, 150, 3), np.uint8)
    hm = spatial_analysis.heatmap([det(0, 10, 10, 50, 50)], 150, 100)
    assert spatial_analysis.overlay_heatmap(img, hm).shape == img.shape
