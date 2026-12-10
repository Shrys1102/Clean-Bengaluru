# Master Build 10 — Deployment Guide

## 1. Instant Local Development Mode (No Docker / No MySQL Required)

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

* Web App: `http://localhost:5173`
* API & Swagger: `http://localhost:8000/docs`

---

## 2. Production Docker Compose Deployment (MySQL 8.4 + FastAPI + YOLOv8 + FFmpeg + Nginx)

1. Start **Docker Desktop** (Linux container engine).
2. Create `.env` from `.env.example` and set strong values for:
   * `ENVIRONMENT=production`
   * `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD`, `MYSQL_DATABASE_URL`
   * `CAMERA_INGEST_KEY` (>= 32 characters)
   * `CAMERA_SECRET_MASTER_KEY` (random 32+ char key)
   * `CORS_ORIGINS=http://localhost:8080`
3. Validate & launch:
   ```powershell
   docker compose --env-file .env -f infra/docker-compose.yml config
   docker compose --env-file .env -f infra/docker-compose.yml up --build -d
   ```
4. Verify health & readiness:
   * `curl -f http://localhost:8080/health`
   * `curl -f http://localhost:8080/ready` (returns `200` only when MySQL 8.4 AND `yolov8s-garbage-detection.pt` are both ready).
