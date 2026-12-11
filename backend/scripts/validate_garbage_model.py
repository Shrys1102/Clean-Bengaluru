#!/usr/bin/env python3
"""Validate a YOLO garbage checkpoint against a labeled split using Ultralytics val()."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import torch
from ultralytics import YOLO

backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))
from app.cv.model_registry import compute_sha256


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate YOLO garbage detection checkpoint")
    parser.add_argument("--weights", default="backend/models/yolov8s-garbage-detection.pt")
    parser.add_argument("--data", default="backend/scripts/garbage_dataset.yaml")
    parser.add_argument("--split", default="val", choices=["val", "test"])
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--iou", type=float, default=0.45)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    w_p = Path(args.weights)
    if not w_p.is_file():
        print(f"Weights not found: {w_p}")
        return 1

    device = "0" if torch.cuda.is_available() else "cpu"
    model = YOLO(str(w_p))
    res = model.val(data=args.data, split=args.split, imgsz=args.imgsz, conf=args.conf, iou=args.iou, device=device)
    report = {
        "weights": str(w_p),
        "sha256": compute_sha256(w_p),
        "split": args.split,
        "device": device,
        "metrics": getattr(res, "results_dict", {}),
        "speed_ms": getattr(res, "speed", {}),
    }
    txt = json.dumps(report, indent=2, default=str)
    if args.out:
        Path(args.out).write_text(txt, encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
