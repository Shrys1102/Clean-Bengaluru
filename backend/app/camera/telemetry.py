"""
GPS telemetry validation and frame-timestamp association for bus cameras and uploaded videos.
Never invents coordinates when trustworthy telemetry or manual coordinates are absent.
"""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Sequence

from app.geo.hotspots import is_valid_coordinate

MAX_GPS_ACCURACY_METERS = 100.0
MAX_INTERPOLATION_GAP_SEC = 15.0


def _to_epoch_sec(ts: Any) -> float | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return float(ts)
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    if isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except Exception:
            return None
    return None


def validate_telemetry_point(point: dict[str, Any]) -> tuple[bool, str | None]:
    lat = point.get("latitude")
    lng = point.get("longitude")
    if not is_valid_coordinate(lat, lng):
        return False, "Coordinates out of valid geographic bounds"

    acc = point.get("accuracy")
    if acc is not None and (float(acc) < 0 or float(acc) > MAX_GPS_ACCURACY_METERS):
        return False, f"GPS accuracy {acc}m exceeds acceptable threshold ({MAX_GPS_ACCURACY_METERS}m)"

    speed = point.get("speed")
    if speed is not None and (float(speed) < 0 or float(speed) > 160.0):
        return False, f"Impossible bus speed: {speed}"

    heading = point.get("heading")
    if heading is not None and not (0.0 <= float(heading) <= 360.0):
        return False, f"Invalid heading: {heading}"

    if _to_epoch_sec(point.get("telemetry_timestamp") or point.get("timestamp")) is None:
        return False, "Missing or invalid telemetry timestamp"

    return True, None


def associate_frame_location(
    frame_timestamp_sec: float,
    telemetry_points: Sequence[dict[str, Any]],
    video_start_epoch: float = 0.0,
    manual_lat: float | None = None,
    manual_lng: float | None = None,
    max_gap_sec: float = MAX_INTERPOLATION_GAP_SEC,
) -> dict[str, Any]:
    """
    Resolve geographic coordinates for a sampled video frame:
    Mode A: Direct or linearly interpolated GPS telemetry.
    Mode B: Operator-supplied manual coordinates (explicitly labeled).
    Fallback: Strictly unlocated (latitude=None, longitude=None).
    """
    target_epoch = video_start_epoch + frame_timestamp_sec

    valid_pts: list[tuple[float, dict[str, Any]]] = []
    for pt in telemetry_points:
        ok, _ = validate_telemetry_point(pt)
        if not ok:
            continue
        ep = _to_epoch_sec(pt.get("telemetry_timestamp") or pt.get("timestamp"))
        if ep is not None:
            valid_pts.append((ep, pt))

    valid_pts.sort(key=lambda x: x[0])

    if valid_pts:
        # Check exact or closest sample
        before = [p for p in valid_pts if p[0] <= target_epoch]
        after = [p for p in valid_pts if p[0] >= target_epoch]

        if before and after:
            t1, p1 = before[-1]
            t2, p2 = after[0]
            if t1 == t2 or abs(target_epoch - t1) < 0.05:
                return {
                    "latitude": round(float(p1["latitude"]), 6),
                    "longitude": round(float(p1["longitude"]), 6),
                    "location_accuracy": float(p1.get("accuracy") or 10.0),
                    "location_source": "bus_telemetry",
                    "telemetry_timestamp": datetime.fromtimestamp(t1, tz=timezone.utc),
                    "interpolation_method": "exact",
                }
            gap = t2 - t1
            if gap <= max_gap_sec:
                alpha = (target_epoch - t1) / gap
                lat = float(p1["latitude"]) + alpha * (float(p2["latitude"]) - float(p1["latitude"]))
                lng = float(p1["longitude"]) + alpha * (float(p2["longitude"]) - float(p1["longitude"]))
                acc = max(float(p1.get("accuracy") or 10.0), float(p2.get("accuracy") or 10.0))
                return {
                    "latitude": round(lat, 6),
                    "longitude": round(lng, 6),
                    "location_accuracy": acc,
                    "location_source": "bus_telemetry",
                    "telemetry_timestamp": datetime.fromtimestamp(target_epoch, tz=timezone.utc),
                    "interpolation_method": "linear",
                }

        # Single nearest sample within tolerance
        nearest_ep, nearest_pt = min(valid_pts, key=lambda x: abs(x[0] - target_epoch))
        if abs(nearest_ep - target_epoch) <= max_gap_sec:
            return {
                "latitude": round(float(nearest_pt["latitude"]), 6),
                "longitude": round(float(nearest_pt["longitude"]), 6),
                "location_accuracy": float(nearest_pt.get("accuracy") or 12.0),
                "location_source": "bus_telemetry",
                "telemetry_timestamp": datetime.fromtimestamp(nearest_ep, tz=timezone.utc),
                "interpolation_method": "nearest",
            }

    if is_valid_coordinate(manual_lat, manual_lng):
        return {
            "latitude": round(float(manual_lat), 6),
            "longitude": round(float(manual_lng), 6),
            "location_accuracy": 25.0,
            "location_source": "manual_operator",
            "telemetry_timestamp": None,
            "interpolation_method": "manual",
        }

    return {
        "latitude": None,
        "longitude": None,
        "location_accuracy": None,
        "location_source": "unlocated",
        "telemetry_timestamp": None,
        "interpolation_method": "none",
    }
