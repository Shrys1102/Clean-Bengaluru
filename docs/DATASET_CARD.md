# Clean Bengaluru — Dataset Card (`bengaluru_garbage`)

## 1. Composition & Classes
* **Target Domain:** Urban roadside waste in Bengaluru (daylight, twilight, night, rain, bus-mounted dashcams, citizen captures).
* **Canonical Classes (6):** `0: biological`, `1: cardboard`, `2: metal`, `3: paper`, `4: plastic`, `5: other`.
* **Exclusions:** Smoke, open-burning flames, road shadows, pedestrians, and parked vehicles are **never** labeled as garbage.

## 2. Collection & Provenance
* Supports local field captures, BMTC/KSRTC bus-camera footage, and licensed public waste datasets (e.g., TACO, RoLID-11K) tracked in `metadata/dataset_manifest.json`.
* **Current Status:** Unlabeled frames extracted from `12487565_1920_1080_30fps.mp4`; human bounding-box annotation in Label Studio / CVAT is required before Build 13 training can execute.

## 3. Splitting & Privacy
* **Zero-Leakage Split:** Grouped strictly by `source_video` / `collection_session` (frames from the same video never appear in both `train` and `test`).
* **Privacy:** EXIF metadata is stripped during extraction; faces and vehicle license plates must be blurred prior to external publication.
