# Master Build 13 — YOLO Training & Fine-Tuning

**Status:** `PARTIALLY VERIFIED` (Training, validation, export, and comparison scripts implemented and gated; actual fine-tuning `BLOCKED` pending human-annotated Bengaluru labels in `datasets/bengaluru_garbage/labels/`)

---

## 1. Training Environment Inspection
* **GPU Hardware:** `NVIDIA GeForce RTX 5050 Laptop GPU` (`8151 MiB` VRAM, Driver `617.71`, CUDA UMD `13.4`)
* **Python / PyTorch / Ultralytics:** `Python 3.14.7`, `PyTorch 2.14.1+cpu` (`CUDA available: False`), `Ultralytics 8.4.175`
* **Original Checkpoint:** `backend/models/yolov8s-garbage-detection.pt` (21.54 MB, SHA-256 `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e`) — preserved unmodified.

## 2. Implemented Training & Experiment Pipeline
* `backend/scripts/garbage_dataset.yaml`: 6-class dataset manifest.
* `backend/scripts/train_garbage_model.py`: Enforces label count & annotation validity gate before training, logs `experiment_metadata.json` with dataset manifest hash and checkpoint SHA-256 under `runs/garbage_training/`.
* `backend/scripts/validate_garbage_model.py`: Runs `model.val()` on `val`/`test` splits.
* `backend/scripts/export_garbage_model.py`: Exports `.pt` to ONNX with SHA-256.
* `backend/scripts/compare_garbage_models.py`: Fair side-by-side held-out test comparison.

## 3. Training Gate Verification
Running `train_garbage_model.py` on the current unlabeled dataset exited cleanly with code `2`:
`TRAINING GATE BLOCKED: Found 0 train labels (min=20) and 0 val labels in datasets\bengaluru_garbage.`
