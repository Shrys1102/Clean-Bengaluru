# Master Build 10 — GPS Telemetry & Incident Consolidation Validation

**Status:** `VERIFIED` (Automated unit & integration tests passing in `test_geospatial_and_exif.py`, `test_build06_bus_camera_video.py`, and `test_build09_hardening_consolidation.py`)

---

## 1. Configured Thresholds

| Parameter | Default | Env Override | Purpose |
|---|---|---|---|
| `cluster_radius_meters` | `300.0` m | Query param | Connected-component hotspot clustering radius |
| `MAX_GPS_ACCURACY_METERS` | `100.0` m | Code constant | Reject low-accuracy GPS fixes |
| `MAX_INTERPOLATION_GAP_SEC` | `15.0` s | Code constant | Max gap for linear telemetry interpolation |
| `CONSOLIDATION_TIME_WINDOW_SEC` | `6.0` s | `CONSOLIDATION_TIME_WINDOW_SEC` | Max time gap to merge same-pile observations |
| `CONSOLIDATION_SPATIAL_RADIUS_M` | `50.0` m | `CONSOLIDATION_SPATIAL_RADIUS_M` | Max Haversine distance to merge same-pile observations |

---

## 2. Verified Scenarios

* **Coordinate Priority (`create_report`):** Explicit citizen/map coordinates > EXIF GPS (`image_exif`) > `unspecified` (`None, None`).
* **Telemetry Validation (`telemetry.py`):** Rejects out-of-bounds lat/lng, accuracy > 100m, impossible speeds (> 160), and invalid headings.
* **Linear Interpolation & Unlocated Safety:** Interpolates linearly between bracketing telemetry samples within 15s; missing telemetry returns `location_source="unlocated"` with `latitude=None, longitude=None` (never fabricates Bengaluru's center).
* **Consolidation (`consolidation.py`):**
  * Merges adjacent sightings of the same pile with noisy GPS (within 50m & 6s & overlapping classes).
  * Keeps distinct piles >50m apart, observations >6s apart, or conflicting classes (`plastic` vs `biological`) as separate `CameraIncident`s.
  * Preserves individual `VideoObservation` records with `job_id`, `frame_index`, and `timestamp_sec`.
