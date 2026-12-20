"""Texture feature extraction: LBP, GLCM, Gabor, edges, histogram statistics."""
import cv2
import numpy as np
from skimage.feature import graycomatrix, graycoprops, local_binary_pattern

LBP_P, LBP_R = 8, 1
GLCM_DIST = [1, 3]
GLCM_ANG = [0, np.pi / 4, np.pi / 2, 3 * np.pi / 4]
GABOR_KERNELS = [cv2.getGaborKernel((15, 15), 3.0, theta, 8.0, 0.5, 0, ktype=cv2.CV_32F)
                 for theta in (0, np.pi / 4, np.pi / 2, 3 * np.pi / 4)]
FEATURE_NAMES = (
    [f"lbp_{i}" for i in range(LBP_P + 2)]
    + ["glcm_contrast", "glcm_homogeneity", "glcm_energy", "glcm_correlation", "glcm_dissimilarity"]
    + [f"gabor_mean_{i}" for i in range(4)] + [f"gabor_std_{i}" for i in range(4)]
    + ["edge_density", "intensity_mean", "intensity_std", "intensity_skew", "intensity_entropy"]
)


def _finite(v):
    v = np.asarray(v, dtype=np.float64)
    return np.where(np.isfinite(v), v, 0.0)


def features(gray: np.ndarray) -> np.ndarray:
    """Fixed-length texture feature vector for one grayscale patch (uint8)."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    if gray.size == 0 or min(gray.shape) < 8:
        raise ValueError("patch too small for texture analysis")
    lbp = local_binary_pattern(gray, LBP_P, LBP_R, method="uniform")
    lbp_hist, _ = np.histogram(lbp, bins=LBP_P + 2, range=(0, LBP_P + 2), density=True)
    q = (gray // 8).astype(np.uint8)  # 32 grey levels keep GLCM stable on small patches
    glcm = graycomatrix(q, GLCM_DIST, GLCM_ANG, levels=32, symmetric=True, normed=True)
    g = [graycoprops(glcm, p).mean() for p in ("contrast", "homogeneity", "energy", "correlation", "dissimilarity")]
    f32 = gray.astype(np.float32) / 255.0
    resp = [cv2.filter2D(f32, cv2.CV_32F, k) for k in GABOR_KERNELS]
    gm = [float(np.abs(r).mean()) for r in resp]
    gs = [float(r.std()) for r in resp]
    edges = cv2.Canny(gray, 50, 150)
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    p = hist / hist.sum()
    mean, std = float(gray.mean()), float(gray.std())
    skew = float(((gray.astype(np.float64) - mean) ** 3).mean() / (std ** 3 + 1e-9))
    entropy = float(-(p[p > 0] * np.log2(p[p > 0])).sum())
    return _finite(list(lbp_hist) + g + gm + gs + [float((edges > 0).mean()), mean / 255, std / 255, skew, entropy / 8])


def analyse(image_bgr, detections, max_side=640):
    """Global texture descriptors plus defect-vs-surroundings contrast for each box."""
    h0, w0 = image_bgr.shape[:2]
    s = min(1.0, max_side / max(h0, w0))
    img = cv2.resize(image_bgr, (int(w0 * s), int(h0 * s)), interpolation=cv2.INTER_AREA) if s < 1 else image_bgr
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gvec = features(gray)
    named = dict(zip(FEATURE_NAMES, gvec))
    result = {
        "global": {k: round(float(named[k]), 5) for k in ("glcm_contrast", "glcm_homogeneity", "glcm_energy",
                                                           "glcm_correlation", "edge_density", "intensity_std",
                                                           "intensity_entropy")},
        "lbp_uniformity": round(float(named["lbp_8"] + named["lbp_0"]), 5),
        "dominant_orientation_deg": int([0, 45, 90, 135][int(np.argmax(gvec[15:19]))]),
        "defect_regions": [],
    }
    H, W = gray.shape
    for i, d in enumerate(detections):
        x1, y1, x2, y2 = [int(round(v * s)) for v in (d.x1, d.y1, d.x2, d.y2)]
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(W, x2), min(H, y2)
        if x2 - x1 < 8 or y2 - y1 < 8:
            result["defect_regions"].append({"index": i, "skipped": "box smaller than 8px at analysis scale"})
            continue
        inner = gray[y1:y2, x1:x2]
        pad = max(8, (x2 - x1 + y2 - y1) // 4)
        ox1, oy1, ox2, oy2 = max(0, x1 - pad), max(0, y1 - pad), min(W, x2 + pad), min(H, y2 + pad)
        ring = gray[oy1:oy2, ox1:ox2].astype(np.float64).copy()
        ring[y1 - oy1:y2 - oy1, x1 - ox1:x2 - ox1] = np.nan
        ring_vals = ring[np.isfinite(ring)]
        fi = features(inner)
        fo = features(gray[oy1:oy2, ox1:ox2])
        dist = float(np.linalg.norm((fi - fo) / (np.abs(fo) + 1e-3)) / np.sqrt(len(fi)))
        result["defect_regions"].append({
            "index": i,
            "intensity_contrast": round(float(inner.mean() - ring_vals.mean()) / 255, 4) if ring_vals.size else None,
            "texture_deviation": round(dist, 4),
            "edge_density_inside": round(float(fi[FEATURE_NAMES.index("edge_density")]), 4),
        })
    return result
