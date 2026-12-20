"""Local stand-in for the Roboflow hosted-inference HTTP API, used ONLY by the
end-to-end test script because detect.roboflow.com is unreachable from the
build environment. It speaks the same request/response contract:

    POST /<model>/<version>?api_key=..&confidence=..  body: base64 image
    -> {"predictions": [{"x","y","width","height","confidence","class","class_id"}], "image": {...}}

Its predictions come from the trained FabricEye YOLO model (mode 'agree'),
the same boxes with different classes (mode 'disagree'), or nothing ('empty').
It is never used by the production application.

    python scripts/roboflow_stub_server.py --port 8765 --mode agree
"""
import argparse
import base64
import sys
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config  # noqa: E402
from models.yolo_detector import YoloDetector  # noqa: E402

app = Flask(__name__)
STATE = {"mode": "agree", "calls": 0}
yolo = YoloDetector.from_config(Config)
SWAP = {"hole": "stain", "stain": "hole", "knot": "line", "line": "knot", "thread_defect": "broken yarn",
        "broken_yarn": "thread", "foreign_body": "hole"}


@app.post("/<model>/<version>")
def infer(model, version):
    STATE["calls"] += 1
    if request.args.get("api_key") != "stub-test-key-1234567890":
        return jsonify(message="Unauthorized"), 401
    img = cv2.imdecode(np.frombuffer(base64.b64decode(request.get_data()), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return jsonify(message="bad image"), 400
    preds = []
    if STATE["mode"] != "empty":
        for d in yolo.predict(img, "stub").detections:
            name = d.class_name if STATE["mode"] == "agree" else SWAP[d.class_name]
            preds.append({"x": (d.x1 + d.x2) / 2, "y": (d.y1 + d.y2) / 2, "width": d.width, "height": d.height,
                          "confidence": round(min(1.0, d.confidence * 0.95 + 0.03), 4), "class": name, "class_id": 0})
    return jsonify(time=0.05, image={"width": img.shape[1], "height": img.shape[0]}, predictions=preds)


@app.post("/_mode/<mode>")
def set_mode(mode):
    STATE["mode"] = mode
    return jsonify(STATE)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765); ap.add_argument("--mode", default="agree")
    a = ap.parse_args(); STATE["mode"] = a.mode
    app.run("127.0.0.1", a.port)
