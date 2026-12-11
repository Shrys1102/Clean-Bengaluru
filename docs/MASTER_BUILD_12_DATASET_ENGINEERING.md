# Master Build 12 — Bengaluru Dataset Engineering

**Status:** `IMPLEMENTED AND VERIFIED` (Dataset pipeline, quality filtering, deduplication, and source-grouped splitting implemented; awaiting human bounding-box annotations before training)

---

## 1. Dataset Architecture
Created `datasets/bengaluru_garbage/` with `raw/`, `extracted_frames/`, `images/{train,val,test}/`, `labels/{train,val,test}/`, `annotations/`, `metadata/`, `evaluation/`, and `reports/`.

## 2. Implemented Tooling
* `backend/scripts/extract_dataset_frames.py`: Samples roadside video frames at configurable intervals, filters low-resolution & blurry frames (Laplacian variance), rejects exact SHA-256 and perceptual dHash near-duplicates, strips EXIF, and writes `metadata/extraction_manifest.json`.
* `backend/scripts/prepare_dataset.py`: Validates YOLO `.txt` labels (`validate_yolo_annotations`), groups strictly by `source_id`/`source_video` to prevent frame leakage across `train`/`val`/`test`, and outputs `metadata/dataset_manifest.json` + `reports/dataset_quality_report.json`.

## 3. Observed Extraction Run (`VID-A2314812.mp4`)
* Executed against `storage/videos/VID-A2314812.mp4` (`12487565_1920_1080_30fps.mp4`).
* Output written to `datasets/bengaluru_garbage/extracted_frames/` and `datasets/bengaluru_garbage/metadata/extraction_manifest.json`.
