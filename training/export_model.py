"""Export the trained FabricEye YOLO model to ONNX for deployment without PyTorch.

    python -m training.export_model
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
W = ROOT / "models" / "weights"


def main():
    from ultralytics import YOLO
    meta = json.loads((W / "model_metadata.json").read_text())
    path = Path(YOLO(str(W / "best.pt")).export(format="onnx", imgsz=meta["image_size"], dynamic=False, simplify=False))
    target = W / "best.onnx"
    if path != target:
        path.replace(target)
    meta["onnx_export"] = {"file": target.name, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                           "size_mb": round(target.stat().st_size / 1e6, 2), "imgsz": meta["image_size"]}
    (W / "model_metadata.json").write_text(json.dumps(meta, indent=2))
    print(meta["onnx_export"])


if __name__ == "__main__":
    main()
