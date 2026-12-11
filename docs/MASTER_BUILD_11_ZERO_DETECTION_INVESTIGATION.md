# Master Build 11 — Zero-Detection AI Inference Investigation

**Date:** 2026-12-11  
**Target Video:** `12487565_1920_1080_30fps.mp4` (`storage/videos/VID-A2314812.mp4`, 1920×1080, 30 fps, 12.83s, 385 frames)

---

## 1. Root Cause Analysis

The zero-detection result (`detections: 0, incidents: 0, status: completed`) was caused by **two compounding bugs**:

1. **Relative Model Path Resolution Failure (`detector.py`, `model_registry.py`):**
   * `.env` sets `YOLO_MODEL_PATH=backend/models/yolov8s-garbage-detection.pt` and `SCENE_VALIDATOR_PATH=backend/models/yolov8n.pt` relative to the **repository root**.
   * When `uvicorn` ran with `cwd = backend/`, `Path("backend/models/yolov8s-garbage-detection.pt").is_file()` evaluated to `backend/backend/models/...` (`False`), and `detector.py` skipped fallback resolution because `configured_path` was non-empty. Consequently, `self.model` remained `None` (`status="model_unavailable"`).
2. **Silent `model_unavailable` Masking in Video Jobs (`video_service.py`):**
   * `execute_video_job()` did not check `out.status` for `{"model_unavailable", "incompatible_classes", "failed"}`. It treated empty detections from an unavailable model as `0` detections and marked the job `status="completed"`.
3. **Secondary Bug Found (`store.py`):**
   * `_save_json()` in `backend/app/camera/store.py` line 80 had a comprehension typo (`for k, jv in self.jobs.items()` referencing undefined `v`), which prevented `camera_store.json` from persisting jobs after `VID-A2314812`.

---

## 2. Model Verification & Direct Frame Inference

* **Checkpoint:** `backend/models/yolov8s-garbage-detection.pt` (21.54 MB, SHA-256 `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e`)
* **Classes (6):** `{0: 'biological', 1: 'cardboard', 2: 'metal', 3: 'paper', 4: 'plastic', 5: 'other'}`
* **Live `/ready` Endpoint (`http://127.0.0.1:8001/ready`):** `HTTP 200`, `primary_loaded: true`, `scene_validator_loaded: true`, `model_id: "yolov8s-garbage-detection"`, `device: "cpu"`.

### Direct Frame Inference (`VID-A2314812.mp4`, `imgsz=640`, `device=cpu`)

| Frame | `conf=0.10` | `conf=0.25` (default) | `conf=0.35` |
|---:|---|---|---|
| **0** | 1 det: `paper` (0.82) | 1 det: `paper` (0.82) | 1 det: `paper` (0.82) |
| **60** | 3 dets: `paper` (0.89), `plastic` (0.366, 0.175) | 2 dets: `paper` (0.89), `plastic` (0.366) | 2 dets: `paper` (0.89), `plastic` (0.366) |
| **120** | 3 dets: `paper` (0.47), `plastic` (0.459, 0.112) | 2 dets: `paper` (0.47), `plastic` (0.459) | 2 dets: `paper` (0.47), `plastic` (0.459) |
| **180** | 0 dets | 0 dets | 0 dets |
| **240** | 1 det: `plastic` (0.614) | 1 det: `plastic` (0.614) | 1 det: `plastic` (0.614) |
| **300** | 1 det: `plastic` (0.296) | 1 det: `plastic` (0.296) | 0 dets |
| **360** | 0 dets | 0 dets | 0 dets |

---

## 3. Before-and-After End-to-End Video Job Result (`VID-A2314812.mp4`)

* **Before Fix:** `status=completed`, `detections_count=0`, `incidents_created=0` (due to `model_unavailable` masked as 0 detections).
* **After Fix (`JOB-REAL-VID-TEST` with real `GarbageDetector` + `bus_camera` ROI):**
  * `status`: `completed`
  * `ai_status`: `completed_with_detections`
  * `processed_frames`: `13` (sampled at `1.0s` interval)
  * `frames_with_detections`: `6` (Frames `90`, `120`, `240`, `270`, `300`, `360`)
  * `detections_count`: `7` (`paper` up to `0.4051`, `plastic` up to `0.6238`)
  * `incidents_created`: `1` (consolidated `CameraIncident`)

---

## 4. Tests & Build Verification

* `backend/tests/test_build11_zero_detection_fix.py`: **3/3 passed** (`4.26s`).
* `frontend`: `npm test` (`vitest run`) and `npm run build` executed.
* **Remaining Limitation:** `yolov8s-garbage-detection.pt` detects discrete waste classes (`paper`, `plastic`, etc.) and does not have a dedicated `smoke` or `open_burning` class; on `VID-A2314812.mp4`, it reliably detects visible `paper` and `plastic` items.
