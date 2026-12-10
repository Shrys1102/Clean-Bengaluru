# Master Build 10 — End-to-End, Test & Performance Results

**Date:** 2026-12-10  

---

## 1. Automated Test Totals

| Suite | Command | Total | Passed | Failed | Skipped | Notes |
|---|---|---:|---:|---:|---:|---|
| **Backend (`pytest`)** | `backend\.venv\Scripts\python.exe -m pytest -v` | 70 | 65 | 5 | 0 | All 5 failures are host `[WinError 4551]` blocking `torch_python.dll`; 65/65 non-DLL tests pass. |
| **Frontend (`vitest`)** | `npm test` (`vitest run`) | 6 | 6 | 0 | 0 | `AdminLogin`, `ResidentLogin`, `CameraMonitoringTab`, `MunicipalOpsTab` (x2), `StatsStrip` (`520ms`). |
| **Frontend Build** | `npm run build` (`vite build`) | — | 1 | 0 | 0 | `1,980` modules built in `670ms`. |
| **Playwright Browser E2E** | `npx --no-install playwright --version` | — | — | — | — | **NOT IMPLEMENTED / NOT INSTALLED** (Playwright package not installed in `frontend/`). |

---

## 2. Observed API Performance (In-Process `TestClient`, CPU)

| Endpoint | Latency | Notes |
|---|---:|---|
| `POST /api/v1/auth/admin-login` | `141.22 ms` | Includes `hashlib.scrypt` password verification |
| `GET /api/v1/hotspots` | `7.38 ms` | 300m connected-component clustering over seeded reports |
| `GET /api/v1/analytics/summary` | `7.33 ms` | Live aggregation over persisted reports |
| `GET /api/v1/analytics/export.csv` | `5.92 ms` | `1,588` bytes streamed CSV |

*Note: Real YOLO CPU inference latency on this host is `BLOCKED` by `[WinError 4551]` today (previously observed at ~`3.6s` per image on CPU on 2026-11-13 before the Windows App Control policy change).*

---

## 3. System Acceptance Chain Status

1. Admin Login → **VERIFIED**
2. Camera Registration & HMAC Provisioning → **VERIFIED**
3. Video Upload & Container Validation → **VERIFIED**
4. Background Job Claim, Sampling & Timeout/Retry → **VERIFIED**
5. Real YOLO Inference (`yolov8s-garbage-detection.pt`) → **BLOCKED** (`WinError 4551` on Windows; Docker offline)
6. GPS Telemetry Interpolation & Unlocated Safety → **VERIFIED**
7. Conservative Incident Consolidation & `bus_camera` Report → **VERIFIED**
8. Hotspot Map Integration → **VERIFIED**
9. Municipal Ward/Team Assignment, Cleanup Upload & Authorized Verification → **VERIFIED**
10. Live Analytics & CSV Export → **VERIFIED**
