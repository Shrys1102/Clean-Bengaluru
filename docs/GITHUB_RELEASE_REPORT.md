# Clean Bengaluru — GitHub Release Report

**Date:** 2026-12-10  
**Target Repository URL:** `https://github.com/Shrys1102/Clean-Bengaluru1.git`  
**Previous Origin (Preserved as `upstream`):** `https://github.com/Saksham5437/Clean-Bengaluru.git`  
**Publishing Branch:** `main`  
**Commit Hash (Pre-Report Commit):** `5f98937` (`Release: Complete Clean Bengaluru Master Builds 01-10`)  

---

## 1. Git Push Result

* **Status:** **BLOCKED (Environment TLS/Proxy Root Certificate)**
* **Command Run:** `git fetch origin` / `git ls-remote --heads origin`
* **Exact Error:**
  `fatal: unable to access 'https://github.com/Shrys1102/Clean-Bengaluru1.git/': schannel: SEC_E_UNTRUSTED_ROOT (0x80090325) - The certificate chain was issued by an authority that is not trusted.`
* **Note:** Everything is staged and committed locally on `main` with `origin` configured to `https://github.com/Shrys1102/Clean-Bengaluru1.git`. No `--force` push or SSL-disable bypass was used.

### How to Complete the Push from Your Local Terminal
Open Windows PowerShell or Git Bash outside the sandboxed environment and run:
```powershell
cd "C:\Users\Shreyas Adithya\Desktop\Clean-Bengaluru"
git fetch origin
git push -u origin main
```
*(If `Clean-Bengaluru1.git` already has an initial README/commit, run `git pull origin main --allow-unrelated-histories` first, resolve any conflict, and then `git push -u origin main`.)*

---

## 2. Files Included & Excluded

* **Included (111 files changed, +14,673 / -176 lines):**
  * Complete React 19 + Vite 8 frontend (`frontend/src/`, `CameraMonitoringTab.jsx`, `MunicipalOpsTab.jsx`, Vitest suite)
  * Complete FastAPI backend (`backend/app/main.py`, `camera/`, `cv/`, `geo/`, `municipal/`, `intelligence/`, `rate_limit.py`, `seeds.py`)
  * MySQL 8.4 migrations (`database/mysql/001`–`006`)
  * Docker & Nginx configuration (`backend/Dockerfile`, `frontend/Dockerfile`, `infra/docker-compose.yml`, `infra/nginx.conf`)
  * All backend tests (`backend/tests/test_build04..09`, `test_api.py`, `test_cv_pipeline.py`, `test_geospatial_and_exif.py`, `test_model_packaging_and_config.py`, `verify_*.py`)
  * Master Build 10 documentation (`docs/MASTER_BUILD_10_*.md`, `docs/edge-jetson-deployment.md`)
  * Dataset structure & docs (`datasets/README.md`, `.gitkeep` folders)
* **AI Model Files Included (both < 100 MB GitHub limit):**
  * `backend/models/yolov8s-garbage-detection.pt` (21.54 MB)
  * `backend/models/yolov8n.pt` (6.25 MB)
* **Intentionally Excluded via `.gitignore` (Security & Cleanliness Verified):**
  * `.env`, `.env.*` (only `.env.example` with placeholders is included)
  * `**/node_modules/`, `**/.venv/`, `**/venv/`, `backend/.runtime-packages/`
  * `**/dist/`, `**/build/`, `**/__pycache__/`, `**/*.pyc`, `**/.pytest_cache/`
  * `storage/dev_store.json`, `storage/videos/`, `storage/uploads/*` (except `.gitkeep` and sample `*_evidence.jpg`)
  * `scratch/`, `backend/scratch_ue.txt`, `*.log`, `*.sqlite3`, `*.db`
