# Master Build 10 — Real AI & Video Pipeline Validation

**Status:** `BLOCKED` on Windows host (`[WinError 4551]`); `VERIFIED` for checkpoint integrity, ROI/density math, and video job pipeline mechanics.

---

## 1. Checkpoint & Runtime Inspection

* **Primary Checkpoint:** `backend/models/yolov8s-garbage-detection.pt` (21.54 MB)
  * **SHA-256:** `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e` (**MATCH**)
  * **Classes (6):** `biological`, `cardboard`, `metal`, `paper`, `plastic`, `other`
* **Secondary Scene Validator:** `backend/models/yolov8n.pt` (6.25 MB)
  * **SHA-256:** `f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36` (**MATCH**)
* **Host Blocker Observed Today (2026-12-10):**
  * Loading PyTorch in `backend/.venv` (`Python 3.14.7`) fails with:
    `[WinError 4551] An Application Control policy has blocked this file. Error loading "...\torch\lib\torch_python.dll" or one of its dependencies.`
  * Live `GET /ready` accurately returns **HTTP 503** (`"primary_loaded": false`) instead of falsely reporting ready.
  * **Resolution:** Execute inside the configured Linux Docker container (`backend/Dockerfile`, `python:3.11-slim` + CPU PyTorch + `ffmpeg`) once Docker Desktop is running. Do **not** disable Windows Application Control.

---

## 2. Density & ROI Verification

* Formula (`backend/app/cv/density.py:195-200`):
  `round(100 * (0.4 * min(N / 10, 1.0) + 0.6 * min(union_area / roi_area, 1.0)))`
* **Heuristic Disclosure:** Measures 2D visible surface coverage inside the roadside ROI, **not** physical waste mass or volume.
* Severity thresholds: `0–34` Low, `35–59` Moderate, `60–79` High, `80–100` Critical.
* Verified by `test_cv_pipeline.py` (ROI clipping, Shapely/mask union non-double-counting, 0–100 bounding, zero-detection handling).
