"""
Conservative multi-frame incident consolidation for bus camera and video observations.
Prevents unlimited duplicate reports for the same visible pile while keeping distinct piles separate.
"""

from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
import json
import os
from typing import Any, Callable
from uuid import uuid4

from app.geo.hotspots import haversine_distance_meters, is_valid_coordinate

SEVERITY_RANK = {"low": 1, "moderate": 2, "high": 3, "critical": 4}
DEFAULT_TIME_WINDOW_SEC = float(os.getenv("CONSOLIDATION_TIME_WINDOW_SEC", "6.0"))
DEFAULT_SPATIAL_RADIUS_M = float(os.getenv("CONSOLIDATION_SPATIAL_RADIUS_M", "50.0"))


def _should_merge_observations(
    cluster: list[dict[str, Any]],
    candidate: dict[str, Any],
    time_window_sec: float = 6.0,
    spatial_radius_m: float = 50.0,
) -> bool:
    last = cluster[-1]
    if abs(float(candidate["timestamp_sec"]) - float(last["timestamp_sec"])) > time_window_sec:
        return False

    c_lat, c_lng = candidate.get("latitude"), candidate.get("longitude")
    l_lat, l_lng = last.get("latitude"), last.get("longitude")
    if is_valid_coordinate(c_lat, c_lng) and is_valid_coordinate(l_lat, l_lng):
        dist = haversine_distance_meters(float(l_lat), float(l_lng), float(c_lat), float(c_lng))
        if dist > spatial_radius_m:
            return False

    cand_classes = set(json.loads(candidate.get("detected_classes_json") or "[]"))
    last_classes = set(json.loads(last.get("detected_classes_json") or "[]"))
    if cand_classes and last_classes and not (cand_classes & last_classes):
        return False

    return True


def consolidate_observations(
    observations: list[dict[str, Any]],
    job_id: str,
    camera_id: str | None,
    location_label: str,
    report_creator: Callable[[dict[str, Any]], str | None] | None = None,
    time_window_sec: float | None = None,
    spatial_radius_m: float | None = None,
) -> list[dict[str, Any]]:
    """
    Consolidate positive VideoObservations into CameraIncidents and persist linked bus_camera reports.
    """
    eff_window = time_window_sec if time_window_sec is not None else DEFAULT_TIME_WINDOW_SEC
    eff_radius = spatial_radius_m if spatial_radius_m is not None else DEFAULT_SPATIAL_RADIUS_M
    positive = [o for o in observations if (o.get("density_score") or 0) > 0]
    if not positive:
        return []

    positive.sort(key=lambda o: float(o["timestamp_sec"]))
    clusters: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []

    for obs in positive:
        if not current:
            current = [obs]
        elif _should_merge_observations(current, obs, eff_window, eff_radius):
            current.append(obs)
        else:
            clusters.append(current)
            current = [obs]
    if current:
        clusters.append(current)

    incidents: list[dict[str, Any]] = []
    for comp in clusters:
        peak_obs = max(comp, key=lambda o: int(o.get("density_score") or 0))
        scores = [int(o["density_score"]) for o in comp if o.get("density_score") is not None]
        max_density = max(scores) if scores else 0
        avg_density = round(sum(scores) / len(scores), 1) if scores else 0.0

        highest_sev = "low"
        max_rank = 0
        class_counter: Counter[str] = Counter()
        for o in comp:
            sev = str(o.get("severity") or "low").lower()
            if SEVERITY_RANK.get(sev, 1) > max_rank:
                max_rank = SEVERITY_RANK.get(sev, 1)
                highest_sev = sev
            for cls_name in json.loads(o.get("detected_classes_json") or "[]"):
                class_counter[cls_name] += 1

        dominant_cat = class_counter.most_common(1)[0][0] if class_counter else "roadside_garbage"
        located = [o for o in comp if is_valid_coordinate(o.get("latitude"), o.get("longitude"))]
        if located:
            lat = round(sum(float(o["latitude"]) for o in located) / len(located), 6)
            lng = round(sum(float(o["longitude"]) for o in located) / len(located), 6)
            loc_src = str(located[0].get("location_source") or "bus_telemetry")
        else:
            lat, lng, loc_src = None, None, "unlocated"

        inc_id = f"INC-{uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc)
        inc = {
            "incident_id": inc_id,
            "case_id": None,
            "job_id": job_id,
            "camera_id": camera_id,
            "first_seen_at": round(float(comp[0]["timestamp_sec"]), 2),
            "last_seen_at": round(float(comp[-1]["timestamp_sec"]), 2),
            "observation_count": len(comp),
            "location_label": location_label,
            "latitude": lat,
            "longitude": lng,
            "location_source": loc_src,
            "dominant_waste_category": dominant_cat,
            "max_density": max_density,
            "average_density": avg_density,
            "severity": highest_sev,
            "status": "submitted",
            "best_evidence_rel_path": peak_obs.get("evidence_rel_path"),
            "created_at": now,
            "updated_at": now,
        }

        if report_creator is not None:
            inc["case_id"] = report_creator(inc)

        incidents.append(inc)

    return incidents
