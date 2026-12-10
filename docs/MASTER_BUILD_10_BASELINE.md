# Master Build 10 — Baseline Repository Audit

**Audit Timestamp:** 2026-12-10T17:16:09+05:30  
**Repository:** `Clean-Bengaluru` (BMS Institute of Technology and Management — Dept. of AI & ML)

---

## 1. Runtime & Environment Inventory

| Component | Observed Version / Status |
|---|---|
| **Python (`.venv`)** | `Python 3.14.7` |
| **Node.js / npm** | `v24.19.0` / `11.17.0` |
| **Docker CLI / Compose** | `29.10.1` / `v5.8.1` |
| **Docker Daemon (`desktop-linux`)** | **OFFLINE** (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`) |
| **Local MySQL Service** | `MySQL80` service `Running` (no `.env` credentials file present in workspace) |
| **FFmpeg CLI** | Not installed on Windows `PATH` (OpenCV bundled FFmpeg is active; `ffmpeg` is configured in `backend/Dockerfile`) |

---

## 2. Model Checkpoint Integrity (`setup_models.py --verify`)

| Checkpoint | Size | SHA-256 | Status |
|---|---|---|---|
| `backend/models/yolov8s-garbage-detection.pt` | 21.54 MB | `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e` | **MATCH [OK]** |
| `backend/models/yolov8n.pt` | 6.25 MB | `f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36` | **MATCH [OK]** |

---

## 3. Existing Architecture & Features

* **Frontend (`frontend/src/`):** React 19 + Vite 8 + React Leaflet (`App.jsx`, `HomePage.jsx`, `ResidentPortal.jsx`, `AdminPortal.jsx`, `CameraMonitoringTab.jsx`, `MunicipalOpsTab.jsx`, `CityHotspotMap.jsx`, `StatsStrip.jsx`, `services/api.js`).
* **Backend (`backend/app/`):** FastAPI (`main.py`), CV pipeline (`cv/`), Geospatial clustering (`geo/hotspots.py`), Camera & Video Jobs (`camera/`), Municipal Ops (`municipal/`), Advanced Intelligence (`intelligence/`), Rate Limiting (`rate_limit.py`).
* **Database Migrations (`database/mysql/`):** `001_auth_and_reports.sql` through `006_municipal_operations_and_analytics.sql`.

---

## 4. Baseline Test Results (Pre-Build 10)

* **Backend (`pytest -v`):** `70` collected — `65 passed`, `5 failed` (`29.17s`). All 5 failures are caused by Windows Application Control blocking `torch_python.dll` (`[WinError 4551]`).
* **Frontend (`vitest run`):** `4 passed` (`586ms`).
* **Frontend (`vite build`):** `Passed` (`1,980` modules, `689ms`).
* **Docker Compose Config (`docker compose --env-file .env.example -f infra/docker-compose.yml config --quiet`):** Exit code `0` (valid).

---

## 5. Known Host Blockers

1. **Docker Desktop Linux Engine Offline:** Prevents `docker compose up --build -d` and Linux container runtime testing.
2. **Windows Application Control (`WinError 4551`):** Blocks `backend\.venv\Lib\site-packages\torch\lib\torch_python.dll`, preventing local PyTorch/YOLO inference on this Windows host.
3. **No `.env` MySQL Credentials:** Local `MySQL80` is running, but no `.env` file with `MYSQL_DATABASE_URL` exists in the repo.
