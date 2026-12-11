# Master Build 11 — AI Truth, Garbage Density Validation & Video Inference Forensic Audit

**Date:** 2026-12-11  
**Inspected Video:** `storage/videos/VID-418EC89C.mp4` (`1280×720`, `24.0 fps`, `240` frames, `10.0s`)

---

## 1. Exact Inference Pipeline Trace

`Uploaded Video` → `router.py:upload_video_for_processing` (`validate_video_container` + `inspect_video_metadata`) → `video_service.py:execute_video_job` (`cv2.VideoCapture` sampling at `1.0s` = every `24` frames) → `detector.py:GarbageDetector.detect_and_estimate` (`model.predict(img_bgr, conf=0.25, iou=0.45, imgsz=640, device='cpu')` + `yolov8n.pt` scene validation + `roi.py:box_intersects_roi`) → `density.py:estimate_garbage_density` → `store.py:add_observation` → `consolidation.py:consolidate_observations` → `CameraMonitoringTab.jsx`.

* **Genuine vs Mocked:** 100% genuine `Ultralytics YOLO` (`yolov8s-garbage-detection.pt`, SHA-256 `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e`, classes `{0:'biological', 1:'cardboard', 2:'metal', 3:'paper', 4:'plastic', 5:'other'}`). No hardcoded or mocked detections exist in production.

---

## 2. Why All 7 Positive Samples Scored `64/100` (Independent Mathematical Proof)

Every positive frame in `VID-418EC89C.mp4` produced **1 frame-spanning `plastic` bounding box** covering ~100% of the `bus_front_roadside` ROI (`roi_area = 497,664.0 px` on `1280×720`):

$$\text{Score} = \text{round}\left(100 \times \left(0.4 \cdot \min\left(\frac{N}{10}, 1.0\right) + 0.6 \cdot \min\left(\frac{A_{\text{union}}}{A_{\text{ROI}}}, 1.0\right)\right)\right)$$

For `N = 1` and `A_union / A_ROI ≈ 1.0`:
$$\text{Score} = \text{round}\left(100 \times (0.4 \times 0.1 + 0.6 \times 1.0)\right) = \text{round}(4.0 + 60.0) = \mathbf{64}$$

### Frame-by-Frame Forensic Table (`VID-418EC89C.mp4`)

| Frame | Time | Class | Conf | Bounding Box | Union Area (px) | `cnt_r` | `area_r` | Score | Severity |
|---:|---:|---|---:|---|---:|---:|---:|---:|---|
| 0 | 0.00s | `plastic` | 0.3016 | `(0, 0, 1267, 720)` | 497,739 | 0.1 | 1.0000 | **64** | `high` |
| 24 | 1.00s | — | — | `[]` | 0 | 0.0 | 0.0000 | **0** | `low` |
| 48 | 2.00s | — | — | `[]` | 0 | 0.0 | 0.0000 | **0** | `low` |
| 72 | 3.00s | `plastic` | 0.7382 | `(5, 0, 1280, 720)` | 498,025 | 0.1 | 1.0000 | **64** | `high` |
| 96 | 4.00s | `plastic` | 0.8552 | `(22, 0, 1280, 720)` | 497,244 | 0.1 | 0.9992 | **64** | `high` |
| 120 | 5.00s | — | — | `[]` | 0 | 0.0 | 0.0000 | **0** | `low` |
| 144 | 6.00s | `plastic` | 0.7657 | `(10, 0, 1258, 720)` | 497,004 | 0.1 | 0.9987 | **64** | `high` |
| 168 | 7.00s | `plastic` | 0.7488 | `(3, 0, 1277, 720)` | 498,027 | 0.1 | 1.0000 | **64** | `high` |
| 192 | 8.00s | `plastic` | 0.2600 | `(6, 0, 1278, 720)` | 497,992 | 0.1 | 1.0000 | **64** | `high` |
| 216 | 9.00s | `plastic` | 0.3569 | `(12, 0, 1276, 720)` | 497,781 | 0.1 | 1.0000 | **64** | `high` |

**Conclusion:** The `64/100` score is **not hardcoded**—it is the exact mathematical result of `1` frame-spanning detection (`4` count points) + `100%` ROI coverage (`60` area points). However, it highlights that single-box bounding-box detection on close-up waste scenes caps at `64/100` regardless of item count inside the pile; instance segmentation (`yolov8s-seg`) or multi-item annotation would provide finer granularity.

---

## 3. Visual Evidence, GPS & Model Accuracy

* **Visual Evidence Fixed:** Updated `video_service.py` to save both the **original frame** (`cam_orig_*`) and **annotated frame** (`cam_obs_*` with YOLO boxes, class/confidence tags, ROI polygon, and density score) for every sampled frame, and updated `CameraMonitoringTab.jsx` with an **Annotated / Original** toggle and formula breakdown.
* **GPS (`unlocated`):** No GPS telemetry or manual coordinates were attached to the video upload, so `telemetry.py` truthfully marked all 10 observations `unlocated` (`None, None`) rather than inventing Bengaluru coordinates.
* **Model Accuracy:** No labeled ground-truth evaluation dataset exists in `datasets/bengaluru_garbage/labels/` yet; therefore Precision, Recall, F1, and mAP@50 are **not yet established** and are explicitly labeled as unavailable in the UI.
