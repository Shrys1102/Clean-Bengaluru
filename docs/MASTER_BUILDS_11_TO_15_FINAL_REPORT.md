# Clean Bengaluru — Master Builds 11–15 Final Report

**Date:** 2026-12-11  

---

## 1. Executive Summary
* **Build 11 (Zero-Detection Investigation):** Identified and resolved the exact root cause (`YOLO_MODEL_PATH` relative path failure from `cwd=backend/` + silent `model_unavailable` masking in `video_service.py` + `_save_json` comprehension typo in `store.py`). Verified real `yolov8s-garbage-detection.pt` inference on `12487565_1920_1080_30fps.mp4` (`6/13` frames with detections, `7` detections, `1` consolidated incident).
* **Build 12 (Dataset Engineering):** Created `datasets/bengaluru_garbage/` structure, `extract_dataset_frames.py` (extracted 13 frames from `VID-A2314812.mp4` with blur/dHash/SHA-256 checks), `prepare_dataset.py` (source-video-grouped splitting), and `docs/DATASET_CARD.md`.
* **Build 13 (YOLO Training):** Created `garbage_dataset.yaml`, `train_garbage_model.py`, `validate_garbage_model.py`, `export_garbage_model.py`, and `compare_garbage_models.py`. Training gate honestly blocks training until human annotations are added (`0` train labels).
* **Build 14 (Scientific Evaluation):** Evaluated `yolov8s-garbage-detection.pt` on real traffic-signal video `VID-A2314812.mp4` (`~85–139 ms/frame` warm CPU latency) and documented error modes (`smoke`/`open_burning`, small distant items). Retained `yolov8s-garbage-detection.pt` as active production model.
* **Build 15 (Production Integration):** Implemented `VersionedModelRegistry` with `activate`/`rollback` APIs, `reload_detector()`, enriched `/api/v1/ai/diagnostics`, `CameraMonitoringTab.jsx` AI model status bar, and `docs/AI_MODEL_CARD.md`.

## 2. Environment & Remaining Blockers
* **GPU Hardware:** `NVIDIA GeForce RTX 5050 Laptop GPU` (8151 MiB VRAM) detected by `nvidia-smi`, but `.venv` has `PyTorch 2.14.1+cpu` (`CUDA available: False`).
* **Docker Desktop:** Offline during this session; Linux container verification remains pending Docker Desktop startup.
* **Labeled Dataset:** `datasets/bengaluru_garbage/labels/` awaits human bounding-box annotations before Build 13 fine-tuning and Build 14 held-out mAP comparison can run.
