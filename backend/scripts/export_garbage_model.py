#!/usr/bin/env python3
"""Export a YOLO garbage checkpoint to ONNX and record SHA-256."""

from __future__ import annotations
import argparse
from pathlib import Path
import sys
from ultralytics import YOLO

backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))
from app.cv.model_registry import compute_sha256


def main() -> int:
    parser = argparse.ArgumentParser(description="Export YOLO garbage checkpoint to ONNX")
    parser.add_argument("--weights", default="backend/models/yolov8s-garbage-detection.pt")
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    model = YOLO(args.weights)
    exported = Path(model.export(format="onnx", imgsz=args.imgsz, simplify=True))
    print(f"Exported: {exported} (sha256={compute_sha256(exported)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
