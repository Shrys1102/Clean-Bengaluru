#!/usr/bin/env python3
"""
Clean Bengaluru — Reproducible YOLO Transfer-Learning & Experiment Tracking (Build 13).
Refuses to train when labeled data is missing or invalid; never overwrites original weights.
"""

from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
import torch
import ultralytics
from ultralytics import YOLO

backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))

from app.cv.dataset_tools import CANONICAL_CLASSES, validate_yolo_annotations
from app.cv.model_registry import compute_sha256


def main() -> int:
    parser = argparse.ArgumentParser(description="Train Bengaluru-specific YOLOv8 garbage detector")
    parser.add_argument("--data", default="backend/scripts/garbage_dataset.yaml")
    parser.add_argument("--base-weights", default="backend/models/yolov8s-garbage-detection.pt")
    parser.add_argument("--dataset-root", default="datasets/bengaluru_garbage")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--lr0", type=float, default=0.005)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="auto", help="'auto', 'cpu', or '0'")
    parser.add_argument("--min-train-labels", type=int, default=20)
    args = parser.parse_args()

    ds_root = Path(args.dataset_root)
    train_lbl_dir = ds_root / "labels" / "train"
    val_lbl_dir = ds_root / "labels" / "val"
    train_labels = list(train_lbl_dir.glob("*.txt")) if train_lbl_dir.is_dir() else []
    val_labels = list(val_lbl_dir.glob("*.txt")) if val_lbl_dir.is_dir() else []

    if len(train_labels) < args.min_train_labels or len(val_labels) == 0:
        print(
            f"TRAINING GATE BLOCKED: Found {len(train_labels)} train labels (min={args.min_train_labels}) "
            f"and {len(val_labels)} val labels in {ds_root}. "
            "Annotate extracted frames in YOLO format and run prepare_dataset.py before training."
        )
        return 2

    val_check = validate_yolo_annotations(ds_root / "images" / "train", num_classes=len(CANONICAL_CLASSES))
    if not val_check["valid"]:
        print("TRAINING GATE BLOCKED: Annotation validation errors:", val_check["errors"][:10])
        return 2

    base_p = Path(args.base_weights)
    if not base_p.is_file():
        print(f"Base weights not found: {base_p}")
        return 1

    eff_device = ("0" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device
    exp_id = f"exp_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    exp_dir = Path("runs/garbage_training") / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    manifest_p = ds_root / "metadata" / "dataset_manifest.json"
    manifest_hash = hashlib.sha256(manifest_p.read_bytes()).hexdigest() if manifest_p.is_file() else "none"
    init_hash = compute_sha256(base_p)

    t0 = time.perf_counter()
    model = YOLO(str(base_p))
    results = model.train(
        data=args.data,
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        lr0=args.lr0,
        patience=args.patience,
        seed=args.seed,
        device=eff_device,
        project="runs/garbage_training",
        name=exp_id,
        exist_ok=True,
    )
    duration_sec = round(time.perf_counter() - t0, 2)

    best_pt = exp_dir / "weights" / "best.pt"
    meta = {
        "experiment_id": exp_id,
        "architecture": "YOLOv8s",
        "initial_checkpoint": str(base_p),
        "initial_checkpoint_sha256": init_hash,
        "dataset_manifest_sha256": manifest_hash,
        "device": eff_device,
        "pytorch_version": torch.__version__,
        "ultralytics_version": ultralytics.__version__,
        "config": vars(args),
        "duration_sec": duration_sec,
        "best_checkpoint": str(best_pt) if best_pt.is_file() else None,
        "best_checkpoint_sha256": compute_sha256(best_pt) if best_pt.is_file() else None,
        "metrics": getattr(results, "results_dict", {}),
    }
    (exp_dir / "experiment_metadata.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    print(f"Training completed -> {exp_dir / 'experiment_metadata.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
