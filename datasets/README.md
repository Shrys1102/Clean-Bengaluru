# Clean Bengaluru — Dataset & Evaluation Infrastructure

## Directory Structure

- `raw/`: Unmodified field captures and bus-camera frames (never commit private citizen data).
- `processed/`: Resized, EXIF-stripped, anonymized assets ready for annotation.
- `annotations/`: YOLO-format `.txt` ground-truth label files (`<class_id> <xc> <yc> <w> <h>`).
- `splits/`: Train / validation / test split manifests (`train.txt`, `val.txt`, `test.txt`).
- `evaluation/`: Held-out labeled Bengaluru roadside evaluation set for computing real Precision, Recall, F1, mAP@50, and mAP@50:95.
- `samples/`: Sanitized non-sensitive sample images for smoke testing.
- `external/`: Public datasets (e.g., TACO, RoLID-11K) with license & provenance files.

## Canonical Class Taxonomy (6 Classes)

| Class ID | Name | Description |
|---:|---|---|
| 0 | `biological` | Organic / wet / food waste |
| 1 | `cardboard` | Corrugated boxes, cartons, packaging |
| 2 | `metal` | Cans, scrap metal, tins |
| 3 | `paper` | Newspapers, wrappers, paper cups |
| 4 | `plastic` | Bottles, polythene bags, sachets, containers |
| 5 | `other` | Mixed uncategorized roadside debris |

## Evaluation Protocol

* **IoU Thresholds:** mAP@50 (`IoU >= 0.50`) and mAP@50:95 (`0.50..0.95` step `0.05`).
* **Confidence Threshold:** Default `0.25` (configurable via `YOLO_CONF_THRESHOLD`).
* **Real-World Status:** No labeled Bengaluru ground-truth evaluation dataset is bundled in this repository yet. All synthetic benchmark checks in `evaluate.py:run_benchmark_suite()` are **engineering smoke tests only** and do **not** represent real-world model accuracy.
