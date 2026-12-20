"""Spatial defect analysis: heatmap, density grid, clustering, regions."""
import cv2
import numpy as np
from sklearn.cluster import DBSCAN

GRID = 4


def heatmap(detections, img_w, img_h, scale=0.25):
    """Confidence-weighted Gaussian density of defect boxes (0..1 float map)."""
    w, h = max(1, int(img_w * scale)), max(1, int(img_h * scale))
    acc = np.zeros((h, w), np.float32)
    for d in detections:
        x1, y1, x2, y2 = [int(v * scale) for v in (d.x1, d.y1, d.x2, d.y2)]
        cv2.rectangle(acc, (max(0, x1), max(0, y1)), (min(w - 1, x2), min(h - 1, y2)), float(d.confidence), -1)
    sigma = max(2.0, 0.03 * max(w, h))
    acc = cv2.GaussianBlur(acc, (0, 0), sigma)
    m = float(acc.max())
    return acc / m if m > 0 else acc


def overlay_heatmap(image_bgr, hm):
    hm_u8 = (cv2.resize(hm, (image_bgr.shape[1], image_bgr.shape[0])) * 255).astype(np.uint8)
    colored = cv2.applyColorMap(hm_u8, cv2.COLORMAP_JET)
    mask = (hm_u8 > 8)[..., None]
    blended = cv2.addWeighted(image_bgr, 0.55, colored, 0.45, 0)
    return np.where(mask, blended, image_bgr)


def density_grid(detections, img_w, img_h, n=GRID):
    g = np.zeros((n, n), int)
    for d in detections:
        cx, cy = (d.x1 + d.x2) / 2 / img_w, (d.y1 + d.y2) / 2 / img_h
        g[min(n - 1, int(cy * n)), min(n - 1, int(cx * n))] += 1
    return g


def analyse(detections, img_w, img_h):
    grid = density_grid(detections, img_w, img_h)
    out = {"grid_size": GRID, "density_grid": grid.tolist(), "clusters": [], "concentration_index": 0.0,
           "max_cell_count": int(grid.max()) if grid.size else 0, "occupied_cells": int((grid > 0).sum())}
    if not detections:
        return out
    # concentration: share of defects in the busiest cell (1.0 = all in one cell)
    out["concentration_index"] = round(float(grid.max()) / len(detections), 4)
    centres = np.array([[(d.x1 + d.x2) / 2 / img_w, (d.y1 + d.y2) / 2 / img_h] for d in detections])
    if len(detections) >= 2:
        labels = DBSCAN(eps=0.12, min_samples=2).fit_predict(centres)
        for k in sorted(set(labels) - {-1}):
            members = np.where(labels == k)[0]
            out["clusters"].append({"cluster": int(k), "size": int(len(members)),
                                    "centre_norm": [round(float(v), 4) for v in centres[members].mean(0)],
                                    "members": members.tolist()})
    out["clustered_defects"] = int(sum(c["size"] for c in out["clusters"]))
    return out
