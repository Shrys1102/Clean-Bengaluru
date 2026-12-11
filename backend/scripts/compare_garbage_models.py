#!/usr/bin/env python3
"""Compare baseline and candidate YOLO garbage checkpoints on the same held-out test set."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import torch
from ultralytics import YOLO


def _eval_one(weights: str, data: str, imgsz: int, conf: float, iou: float, device: str) -> dict:
    model = YOLO(weights)
    res = model.val(data=data, split="test", imgsz=imgsz, conf=conf, iou=iou, device=device)
    return {
        "weights": weights,
        "size_mb": round(Path(weights).stat().st_size / (1024 * 1024), 2),
        "metrics": getattr(res, "results_dict", {}),
        "speed_ms": getattr(res, "speed", {}),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fair side-by-side comparison of two YOLO checkpoints")
    parser.add_argument("--baseline", default="backend/models/yolov8s-garbage-detection.pt")
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--data", default="backend/scripts/garbage_dataset.yaml")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--iou", type=float, default=0.45)
    args = parser.parse_args()

    device = "0" if torch.cuda.is_available() else "cpu"
    out = {
        "device": device,
        "imgsz": args.imgsz,
        "conf": args.conf,
        "iou": args.iou,
        "baseline": _eval_one(args.baseline, args.data, args.imgsz, args.conf, args.iou, device),
        "candidate": _eval_one(args.candidate, args.data, args.imgsz, args.conf, args.iou, device),
    }
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
