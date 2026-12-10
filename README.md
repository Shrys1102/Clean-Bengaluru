# Clean Bengaluru

**Computer Vision-Based Roadside Garbage Density Estimation & Municipal Action Platform**

Clean Bengaluru is an AI-assisted civic cleanliness platform designed for municipal operations and citizen reporting in Bengaluru. Residents can file reports with photographic evidence, municipal teams can track and resolve incidents, and computer vision models estimate roadside garbage density and prioritize cleanup response.

---

## 1. System Architecture & Repository Layout

```text
clean-bengaluru/
├── frontend/             # Reconstructed modular React 19 + Vite web application
│   ├── src/
│   │   ├── components/   # Modular UI components (auth, dashboard, layout, map, reports)
│   │   │   ├── map/      # Real Leaflet maps (CityHotspotMap, LocationPickerModal, mapIcons)
│   │   │   ├── reports/  # LocationSelectorField, ReportComposerModal, PublicReportModal
│   │   │   └── ...
│   │   ├── hooks/        # useGeolocation browser GPS hook
│   │   ├── pages/        # HomePage, ResidentPortal, AdminPortal
│   │   ├── services/     # Centralized api.js client & session handling
│   │   ├── App.jsx       # State router & auth bootstrap
│   │   └── main.jsx      # Clean React 19 createRoot entry point with Leaflet styles
│   ├── package.json
│   └── Dockerfile        # Multi-stage Node 22 build + Nginx alpine serving
├── backend/              # FastAPI Python service & Computer Vision inference engine
│   ├── app/
│   │   ├── cv/           # YOLOv8s detector, scene context validator, ROI, density & EXIF GPS
│   │   │   ├── detector.py       # GarbageDetector & scene context suppression
│   │   │   ├── density.py        # Density score calculation (0-100) & severity triage
│   │   │   ├── roi.py            # Region of Interest polygons & union area computation
│   │   │   ├── exif_extractor.py # Safe image EXIF GPS metadata extraction (Pillow)
│   │   │   └── model_registry.py # Checksum verification & canonical model specifications
│   │   ├── geo/          # Geospatial clustering & distance engine
│   │   │   └── hotspots.py       # Haversine distance clustering & hotspot aggregation
│   │   ├── main.py       # FastAPI application, REST endpoints, CORS & persistence
│   │   └── seeds.py      # Canonical test residents, admin account & sample reports
│   ├── models/           # YOLO weights (gitignored; verified via setup_models.py)
│   │   ├── yolov8s-garbage-detection.pt # Primary municipal waste detector (21.54 MB)
│   │   └── yolov8n.pt                   # Secondary context suppressor (6.25 MB)
│   ├── scripts/
│   │   └── setup_models.py # Model verification & download utility
│   ├── tests/            # Pytest suite (51 unit, CV, geospatial, and integration tests)
│   ├── requirements.txt  # Pinned backend production runtime dependencies
│   ├── requirements-dev.txt # Development & test dependencies
│   └── Dockerfile        # Production CPU-optimized non-root container build
├── database/             # MySQL DDL migration scripts & schema definitions
│   └── mysql/
├── infra/                # Production container deployment configurations
│   ├── docker-compose.yml # Compose specification (MySQL 8.4, API, Web, Networks)
│   └── nginx.conf        # Production reverse proxy, CSP headers & API routing
├── storage/              # Persistent data directory
│   ├── uploads/          # Resident & camera evidence photos (.jpg, .png)
│   └── dev_store.json    # Development local persistent JSON store
└── .env.example          # Canonical environment configuration template
```

---

## 2. Local Backend Setup & Development

### A. Python Environment Creation
The backend is tested and supported on **Python 3.11, 3.12, 3.13, and 3.14**.

**On Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**On Linux / macOS:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
```

### B. Dependency Installation
Install backend production and development dependencies using:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

> [!IMPORTANT]
> **OpenCV Packaging Rule:** The manifest installs `opencv-python-headless` to eliminate GUI and X11 (`libGL.so`) library requirements on headless servers and containers. Never install both `opencv-python` and `opencv-python-headless` simultaneously.

### C. Model Checkpoint Acquisition & Verification
The platform relies on two YOLOv8 checkpoints located in `backend/models/`:

1. **`yolov8s-garbage-detection.pt`** (Primary Garbage Model): Fine-tuned YOLOv8s weights recognizing 6 roadside waste classes (`biological`, `cardboard`, `metal`, `paper`, `plastic`, `other`). Size: ~21.54 MB.
2. **`yolov8n.pt`** (Secondary Context Validator): Standard COCO checkpoint used to detect persons, vehicles, and animals to suppress false-positive waste detections on human clothing or vehicles. Size: ~6.25 MB.

To verify existing models or download the secondary scene validator:

```bash
# Verify both checkpoints and their SHA-256 checksums
python backend/scripts/setup_models.py --verify

# Automatically download yolov8n.pt from official Ultralytics release if missing
python backend/scripts/setup_models.py --download-scene-validator
```

Canonical SHA-256 checksums:
- `yolov8s-garbage-detection.pt`: `ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e`
- `yolov8n.pt`: `f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36`

### D. Environment Configuration
Copy `.env.example` to `.env` in the repository root:

```bash
cp .env.example .env        # Linux/macOS
Copy-Item .env.example .env # Windows PowerShell
```

Key environment variables:
- `ENVIRONMENT`: Set to `development` (enables local JSON store) or `production` (enforces MySQL and strong keys).
- `MYSQL_DATABASE_URL`: Connection URL, e.g. `mysql+pymysql://clean_app:password@127.0.0.1:3306/clean_bengaluru`.
- `YOLO_MODEL_PATH`: Custom path to primary model (defaults to `backend/models/yolov8s-garbage-detection.pt`).
- `SCENE_VALIDATOR_PATH`: Custom path to secondary validator (defaults to `backend/models/yolov8n.pt`).
- `UPLOAD_DIR`: Path for uploaded evidence images (defaults to `storage/uploads`).
- `CAMERA_INGEST_KEY`: Authentication secret for bus cameras (must be >= 32 characters in production).

### E. Dual-Mode Persistence (Development vs. MySQL)

1. **Instant Development Mode:**
   If `MYSQL_DATABASE_URL` is omitted, the API starts in development mode. Data is persisted automatically to `storage/dev_store.json` so reports, user accounts, and events survive backend restarts without requiring a database server.
2. **Production MySQL Mode:**
   When `MYSQL_DATABASE_URL` is provided, SQLAlchemy connects to MySQL. Run the SQL schema script:
   ```bash
   mysql -u clean_app -p clean_bengaluru < database/mysql/001_auth_and_reports.sql
   mysql -u clean_app -p clean_bengaluru < database/mysql/002_ai_inference_metadata.sql
   ```

### F. Starting the Backend API
```bash
cd backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- API Base URL: `http://127.0.0.1:8000`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`
- Health Probe: `http://127.0.0.1:8000/health`
- Readiness Probe: `http://127.0.0.1:8000/ready`

---

## 3. Local Frontend Setup

The frontend is built with React 19 and Vite 8:

```bash
cd frontend
npm install
npm run dev
```
The application opens at **`http://localhost:5173`**.

To create a production build:
```bash
npm run build
```

---

## 4. Docker & Container Deployment

### A. Architecture & Services
The containerized deployment configured in `infra/docker-compose.yml` includes:
- **`mysql`**: MySQL 8.4 LTS, persistent volume `clean_bengaluru_mysql`, bound to `127.0.0.1:3306`.
- **`api`**: FastAPI Python 3.11-slim non-root runtime with CPU PyTorch, YOLOv8s model, and volume `clean_bengaluru_uploads`.
- **`web`**: Nginx Alpine reverse proxy serving compiled React 19 static assets and routing `/api/`, `/health`, and `/ready` to `api:8000`.

### B. Building & Running with Docker Compose
Ensure `.env` contains valid production passwords and keys:

```bash
# Build and start all services in the background
docker compose --env-file .env -f infra/docker-compose.yml up --build -d

# Check service status and health probes
docker compose -f infra/docker-compose.yml ps

# Inspect logs
docker compose -f infra/docker-compose.yml logs -f api
```

The web application is available via Nginx at **`http://localhost:8080`**.

### C. Stopping the Stack
```bash
# Stop containers while preserving database and upload volumes
docker compose -f infra/docker-compose.yml down

# Stop containers and delete persistent volumes (caution: wipes database)
docker compose -f infra/docker-compose.yml down -v
```

---

## 5. CPU vs. GPU Inference Specifications

- **CPU Support (Standard / Default):**
  The current Docker image and requirements manifest are pinned and optimized for CPU inference using PyTorch CPU wheels (`torchvision`, OpenMP). On standard x86_64 CPUs, average inference latency is **~650–850 ms per frame**, which satisfies the municipal 10-minute aggregation cadence.
- **GPU Acceleration (Optional / Advanced):**
  GPU support is **not** enabled by default in Docker to keep the container image under 1.5 GB. To enable NVIDIA CUDA acceleration:
  1. Install NVIDIA Container Toolkit on the host (`nvidia-smi` must succeed).
  2. Replace PyTorch CPU wheels in `backend/Dockerfile` with the CUDA wheel matching host drivers (e.g. `cu121` or `cu124`).
  3. Add `deploy.resources.reservations.devices` with driver `nvidia` in `infra/docker-compose.yml`.

---

## 6. Troubleshooting & Diagnostics

### Missing Model Checkpoint Error
**Symptoms:** `ready` endpoint reports `"primary_loaded": false`, or report submission returns `ai_status: "model_unavailable"`.  
**Remedy:**
1. Check that `yolov8s-garbage-detection.pt` is in `backend/models/`.
2. Run `python backend/scripts/setup_models.py --verify`.
3. If using Docker, ensure the model was not excluded or mounted over.

### Database Connection Failure
**Symptoms:** Status 503 from `/ready` with `detail: "Database is not ready"`.  
**Remedy:** Verify MySQL is healthy (`mysqladmin ping`). In development, unset `MYSQL_DATABASE_URL` to automatically fall back to the JSON dev store.

---

## 7. Geospatial Intelligence, EXIF & Mapping Architecture

Clean Bengaluru features a production-grade geospatial engine connecting citizen field reports, transit cameras, and municipal operations.

### A. Location Hierarchy & Acquisition Priority
1. **Explicit Citizen Selection (Highest Priority):** Coordinates submitted via the browser Geolocation API (`location_source='gps'`) or adjusted via the interactive OpenStreetMap Leaflet picker (`location_source='map_picker'`).
2. **Image EXIF GPS Metadata Fallback:** When a resident submits evidence without direct coordinates, Pillow safely inspects EXIF IFD tags (tag 34853). DMS rationales are transformed into decimal degrees, validated within `[-90, 90]` and `[-180, 180]`, and marked with `location_source='image_exif'`.
3. **Unspecified:** Reports lacking both coordinates and EXIF GPS are marked with `location_source='unspecified'` and excluded from spatial clustering to preserve map accuracy.

### B. Haversine Distance-Based Spatial Clustering
- Reports are clustered using connected-component spatial graph traversal based on great-circle Haversine distances (`R = 6,371 km`).
- Default clustering radius is set to **300 meters** (configurable via `radius_meters`).
- Each cluster computes:
  - Precise centroid latitude and longitude.
  - Spatial spread radius (with a 25m minimum display footprint).
  - Peak and average garbage density scores.
  - Dominant severity level (critical, high, moderate, low).
  - Breakdown of waste categories (plastic, organic, debris, etc.).
  - Unresolved vs resolved case counts.
- Isolated single reports are preserved as individual hotspots rather than dropped.

### C. Interactive Leaflet City Map
- Rendered in `CityPulseSection.jsx` using `react-leaflet` and real OpenStreetMap tiles.
- Zero external image asset dependencies: custom SVG div-icons display live density scores and pulse for critical/high priority zones.
- Interactive severity and status filters dynamically query `/api/v1/hotspots`.
- Clickable inspection cards allow municipal ward teams to drill down into cluster incidents.
- Tile attribution: *© OpenStreetMap contributors*.

---

## 8. Automated Testing Suite

Run the full pytest suite (51 tests covering API endpoints, YOLO inference, ROI polygon clipping, density formulation, model packaging, EXIF GPS extraction, and Haversine geospatial clustering):

```bash
cd backend
python -m pytest -v
```

All 51 tests must pass before deploying to staging or production.
