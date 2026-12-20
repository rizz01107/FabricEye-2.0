"""In-process performance measurements of each pipeline stage.

    python scripts/perf_benchmark.py      -> reports/performance.json
"""
import json
import os
import platform
import resource
import statistics
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_engine.preprocessing import validate_and_decode  # noqa: E402
from config import Config  # noqa: E402
from models.model_registry import ModelRegistry  # noqa: E402
from reports.pdf_generator import build_report  # noqa: E402

EXT = Config.ALLOWED_EXTENSIONS


def timeit(fn, n=5):
    ts = []
    out = None
    for _ in range(n):
        t = time.perf_counter(); out = fn(); ts.append((time.perf_counter() - t) * 1000)
    return out, {"mean_ms": round(statistics.mean(ts), 1), "p50_ms": round(statistics.median(ts), 1),
                 "max_ms": round(max(ts), 1), "n": n}


def main():
    t0 = time.perf_counter()
    reg = ModelRegistry(Config)
    pipe = reg.pipeline()
    reg.yolo.load()
    load_ms = round((time.perf_counter() - t0) * 1000)
    labels = sorted((ROOT / "datasets/test/labels").glob("*.txt"))
    src = cv2.imread(str(ROOT / "datasets/test/images" / (next(l for l in labels if l.read_text().strip()).stem + ".jpg")))
    out = {"hardware": {"cpu_count": os.cpu_count(), "platform": platform.platform(), "python": platform.python_version(), "gpu": "none"},
           "model_load_ms": load_ms, "by_size": {}}
    for size in [(640, 640), (1280, 960), (2560, 1920), (4000, 3000)]:
        img = cv2.resize(src, size)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        data = buf.tobytes()
        (bgr, info), t_pre = timeit(lambda: validate_and_decode(data, EXT, "x.jpg"))
        _, t_yolo = timeit(lambda: reg.yolo.predict(bgr, "p"))
        res, t_full = timeit(lambda: pipe.run(bgr, info, "perf", "general"), n=3)
        out["by_size"][f"{size[0]}x{size[1]}"] = {"upload_bytes": len(data), "preprocessing": t_pre, "yolo_inference": t_yolo,
                                                   "full_pipeline_incl_analytics": t_full,
                                                   "stage_timings_last_run": res["timings"]}
    out["roboflow_latency"] = "not measured: Roboflow API unreachable from this environment"
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "performance.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
