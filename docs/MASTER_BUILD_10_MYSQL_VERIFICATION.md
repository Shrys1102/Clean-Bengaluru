# Master Build 10 — MySQL 8.4 & Deployment Verification

**Status:** `PARTIALLY VERIFIED` (Static DDL & Compose config verified; live MySQL 8.4 container execution `BLOCKED` by offline Docker Desktop daemon and absent `.env` credentials)

---

## 1. Docker & Compose Verification

* `docker version`: Client `29.10.1` (`desktop-linux` context).
* `docker compose version`: `v5.8.1`.
* `docker info`: **FAILED** (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`).
* `docker compose --env-file .env.example -f infra/docker-compose.yml config --quiet`: **EXIT 0** (Compose syntax, volumes, networks, and service definitions valid).

### Exact Steps to Unblock Docker on Windows
1. Launch **Docker Desktop** from the Start Menu and wait until the status bar shows **Engine running** (`Linux containers`).
2. Copy `.env.example` to `.env` and set strong `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD`, `MYSQL_DATABASE_URL`, and `CAMERA_INGEST_KEY` (>= 32 chars).
3. Run:
   ```powershell
   docker compose --env-file .env -f infra/docker-compose.yml up --build -d
   ```

---

## 2. MySQL 8.4 Migration Audit (`001`–`006`)

All 6 migrations in `database/mysql/` were inspected and validated by `test_mysql_migrations_are_mysql84_compatible_and_have_parity`:
* `001_auth_and_reports.sql`: Core `users`, `sessions`, `reports`, `report_events` tables.
* `002_ai_inference_metadata.sql`: MySQL 8.4 `INFORMATION_SCHEMA` conditional `ALTER TABLE` for `ai_status`, `ai_model_id`, `ai_detection_count`, `ai_detections_json`, `ai_error_message`, `ai_processed_at`, and `reports_ai_status_idx`.
* `003_geospatial_metadata.sql`: Conditional `location_accuracy`, `location_source`, and `reports_lat_lng_idx`.
* `004_ai_diagnostics_and_schema_parity.sql`: `schema_migrations` table + `ai_estimation_mode`, `ai_class_counts`, `ai_visible_area_pct`, `ai_warning`, and `reports_source_created_idx`.
* `005_bus_camera_and_video_monitoring.sql`: `cameras`, `camera_nonces`, `camera_telemetry`, `uploaded_videos`, `video_processing_jobs`, `video_observations`, `camera_incidents`, and `reports` provenance columns (`camera_id`, `video_job_id`, `incident_id`).
* `006_municipal_operations_and_analytics.sql`: `municipal_wards`, `municipal_teams`, `incident_assignments`, `cleanup_verifications`, and `reports` assignment columns (`ward_id`, `assigned_team_id`).

**Live MySQL Restart Persistence:** `NOT TESTED / BLOCKED` (pending Docker Desktop or `.env` MySQL credentials).
