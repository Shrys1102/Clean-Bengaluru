# Master Build 10 — Security & Production Readiness Audit

**Status:** `VERIFIED` for application-level controls (in-memory/dev & test suite); `PARTIALLY VERIFIED` for production HTTPS/Nginx/MySQL deployment (Docker offline).

---

## 1. Security Controls Verified

| Control | Implementation | Evidence |
|---|---|---|
| **Password Hashing** | `hashlib.scrypt` (`N=16384, r=8, p=1`, random 16B salt) + `hmac.compare_digest` | `backend/app/main.py:143-152` |
| **Session Cookies & Tokens** | `HttpOnly`, `SameSite=lax`, `Secure` (in production) cookies + Bearer transition; 8h expiry; `/logout` revokes session & clears cookies | `test_httponly_cookie_auth_and_logout` |
| **RBAC Enforcement** | `admin_user` dependency enforced on `/api/v1/reports`, `/status`, `/reanalyze`, `/cameras/*`, `/videos/*`, `/municipal/*`, `/analytics/*`, `/intelligence/*`, `/ai/diagnostics` | `verify_security.py`, `test_api.py`, `test_build06` |
| **EXIF Privacy** | GPS extracted in memory before storage; `sanitize_image_bytes()` re-encodes with `exif_transpose` and strips all EXIF/GPS/device tags | `test_exif_gps_extracted_then_stripped_from_stored_evidence` |
| **Upload & Rate Limiting** | Magic-byte checks (JPEG/PNG/WebP & MP4/MOV/AVI/MKV/WebM), 10 MB image / 100 MB video limits, sliding-window `429` rate limiter | `rate_limit.py`, `test_upload_validation_and_size_limits`, `test_upload_rate_limiting_enforced` |
| **Camera HMAC & Replay** | Per-camera 256-bit secret (`enc_v1` encrypted at rest, never returned after creation), HMAC-SHA256 over `METHOD+PATH+TS+NONCE+BODY_SHA256`, persistent nonces, secret rotation, disabled camera `403` | `test_camera_hmac_auth_timestamp_and_replay_protection`, `test_phase3_secret_rotation_body_integrity_concurrent_replay_and_restart` |
| **Nginx CSP** | Restricts scripts to `'self'`, allows `https://*.tile.openstreetmap.org` and `blob:` for Leaflet & `EvidenceImage` | `test_nginx_csp_allows_osm_tiles_and_blob_evidence` |
| **Readiness Probe (`/ready`)** | Returns `503` when DB unreachable or primary YOLO model unavailable | `test_ready_returns_503_when_primary_model_unavailable` |

---

## 2. Residual Production Risks

* **In-Memory Rate Limiter:** Sliding-window limiter is per-process; multi-worker production deployments should back it with Redis.
* **Transition Bearer Support:** `localStorage` Bearer tokens remain supported alongside `HttpOnly` cookies for backward compatibility; remove `localStorage` token storage once all clients rely solely on cookies.
* **HTTPS Termination:** Production Nginx (`infra/nginx.conf`) listens on port 80; terminate TLS at an upstream load balancer/reverse proxy in production.
