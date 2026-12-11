# Master Build 14 — Scientific Model Evaluation

**Status:** `PARTIALLY VERIFIED` (Baseline `yolov8s-garbage-detection.pt` evaluated on real traffic-signal video `12487565_1920_1080_30fps.mp4`; held-out Precision/Recall/mAP `BLOCKED` until ground-truth labels are annotated)

---

## 1. Baseline Model Selection Decision
Because no newly fine-tuned Bengaluru checkpoint has been trained yet (awaiting labeled annotations in `datasets/bengaluru_garbage/labels/`), **`yolov8s-garbage-detection.pt` is retained as the active production model** in accordance with scientific model-selection rules.

## 2. Real Traffic-Signal Video Evaluation (`VID-A2314812.mp4`)
* **Video:** `12487565_1920_1080_30fps.mp4` (1920×1080, 30 fps, 12.83s, 385 frames)
* **Sampled Frames:** 13 (`1.0s` interval)
* **Device:** `cpu` (`PyTorch 2.14.1+cpu`, `imgsz=640`, `conf=0.25`, `iou=0.45`)
* **Results (Unlabeled Qualitative & Latency Evaluation — NOT Precision/Recall):**
  * **Frames with Detections:** `6 / 13`
  * **Total Valid Detections:** `7` (`paper`: 2 detections up to `0.4051`; `plastic`: 5 detections up to `0.6238`)
  * **Direct Frame Latency:** `~85–139 ms/frame` warm on CPU (`4461.7 ms` cold first-frame warmup).
  * **Consolidated Incidents:** `1` (`max_density=10`, `low` severity).

## 3. Error Analysis (Observed Failure Modes)
* **Open Burning & Smoke:** The 6-class model (`biological`, `cardboard`, `metal`, `paper`, `plastic`, `other`) has no `smoke`/`fire` class and is trained on discrete waste objects rather than diffuse smoke plumes.
* **Dense Mixed Piles & Small Distant Objects:** At `imgsz=640` on 1080p frames, small distant wrappers (`conf < 0.25`) are filtered out, and heavily mixed/charred piles produce conservative bounding-box counts.
* **Actionable Next Step:** Annotate 200+ Bengaluru frames (including `extracted_frames/vid_12487565_*.jpg`) and run `train_garbage_model.py` + `compare_garbage_models.py`.
