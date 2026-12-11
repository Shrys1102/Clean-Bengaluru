# Clean Bengaluru — AI Model Card (`yolov8s-garbage-detection`)

* **Model Name / Version:** `yolov8s-garbage-detection` (`v1.0.0-baseline`)
* **Architecture:** Ultralytics YOLOv8s (`DetectionModel`, 21.54 MB, SHA-256 `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e`)
* **Secondary Context Suppressor:** COCO `yolov8n.pt` (6.25 MB, suppresses person/vehicle false positives)
* **Classes (6):** `biological`, `cardboard`, `metal`, `paper`, `plastic`, `other`
* **Intended Use:** Roadside litter & municipal waste detection in citizen photos and bus-camera frames, feeding 2D ROI surface coverage density (`0–100` heuristic).
* **Known Limitations:**
  * Does **not** measure physical mass (kg) or volume.
  * Does **not** detect smoke, fire, or open-burning plumes.
  * Small distant wrappers (`conf < 0.25` at `imgsz=640`) may be missed.
  * Held-out Bengaluru Precision/Recall/mAP is pending human annotation of `datasets/bengaluru_garbage/`.
