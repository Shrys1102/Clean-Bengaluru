from __future__ import annotations
import hashlib
import math
from datetime import datetime, timezone, timedelta
from typing import Any, Sequence

SEVERITY_LEVELS = ["low", "moderate", "high", "critical"]
SEVERITY_RANK = {"low": 1, "moderate": 2, "high": 3, "critical": 4}

def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on the Earth's surface
    using the Haversine formula. Returns distance in meters.
    """
    R = 6371000.0  # Earth's mean radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return R * c

def is_valid_coordinate(lat: Any, lng: Any) -> bool:
    """Validate latitude [-90.0, 90.0] and longitude [-180.0, 180.0]."""
    try:
        if lat is None or lng is None:
            return False
        lat_f = float(lat)
        lng_f = float(lng)
        if math.isnan(lat_f) or math.isnan(lng_f) or math.isinf(lat_f) or math.isinf(lng_f):
            return False
        return -90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0
    except (ValueError, TypeError):
        return False

def _extract_datetime(val: Any) -> datetime | None:
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if isinstance(val, str):
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None

def cluster_geospatial_reports(
    reports: Sequence[dict[str, Any]],
    cluster_radius_meters: float = 300.0,
    min_cluster_size: int = 1,
    min_severity: str | None = None,
    since_hours: int | None = None,
    status_filter: str | None = None,
    category_filter: str | None = None
) -> dict[str, Any]:
    """
    Geographically cluster valid reports within `cluster_radius_meters` using distance-based
    connected-component spatial clustering.
    
    Guarantees:
    - Reports without valid coordinates are strictly excluded from clustering.
    - Each report is assigned to exactly one cluster (no duplicate counting).
    - Deterministic output for identical inputs.
    - Stable cluster IDs based on constituent case IDs.
    - Preserves isolated single reports as individual clusters.
    """
    # 1. Filter reports with valid coordinates
    valid_reps = [r for r in reports if is_valid_coordinate(r.get("latitude"), r.get("longitude"))]

    # 2. Apply temporal filter
    if since_hours is not None and since_hours > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=since_hours)
        valid_reps = [r for r in valid_reps if (_extract_datetime(r.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff]

    # 3. Apply status filter
    if status_filter and status_filter.lower() not in {"all", ""}:
        stat_target = status_filter.lower().strip()
        if stat_target == "open" or stat_target == "unresolved":
            valid_reps = [r for r in valid_reps if str(r.get("status", "")).lower() != "resolved"]
        else:
            valid_reps = [r for r in valid_reps if str(r.get("status", "")).lower() == stat_target]

    # 4. Apply category filter
    if category_filter and category_filter.lower() not in {"all", ""}:
        cat_target = category_filter.lower().strip()
        valid_reps = [r for r in valid_reps if str(r.get("category", "")).lower().replace(" ", "_") == cat_target.replace(" ", "_")]

    # 5. Distance-based spatial clustering (connected components)
    n = len(valid_reps)
    visited = [False] * n
    clusters_raw: list[list[dict[str, Any]]] = []

    for i in range(n):
        if visited[i]:
            continue
        # Start a new cluster component
        component: list[dict[str, Any]] = []
        queue = [i]
        visited[i] = True

        while queue:
            curr_idx = queue.pop(0)
            curr_rep = valid_reps[curr_idx]
            component.append(curr_rep)
            curr_lat = float(curr_rep["latitude"])
            curr_lng = float(curr_rep["longitude"])

            for neighbor_idx in range(n):
                if not visited[neighbor_idx]:
                    n_rep = valid_reps[neighbor_idx]
                    n_lat = float(n_rep["latitude"])
                    n_lng = float(n_rep["longitude"])
                    dist = haversine_distance_meters(curr_lat, curr_lng, n_lat, n_lng)
                    if dist <= cluster_radius_meters:
                        visited[neighbor_idx] = True
                        queue.append(neighbor_idx)

        if len(component) >= min_cluster_size:
            clusters_raw.append(component)

    # 6. Aggregate cluster statistics
    hotspots: list[dict[str, Any]] = []

    for comp in clusters_raw:
        # Sort component reports deterministically by case_id
        comp.sort(key=lambda x: str(x.get("case_id", "")))
        
        # Calculate centroid
        centroid_lat = sum(float(r["latitude"]) for r in comp) / len(comp)
        centroid_lng = sum(float(r["longitude"]) for r in comp) / len(comp)

        # Calculate max spread radius from centroid
        spread = max(haversine_distance_meters(centroid_lat, centroid_lng, float(r["latitude"]), float(r["longitude"])) for r in comp)
        
        # Scores and severities
        scores = [int(r["density_score"]) for r in comp if r.get("density_score") is not None]
        avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0
        max_score = max(scores) if scores else 0

        # Highest severity ranking
        highest_sev = "low"
        max_rank = 0
        for r in comp:
            sev = str(r.get("severity", "low")).lower()
            rank = SEVERITY_RANK.get(sev, 1)
            if rank > max_rank:
                max_rank = rank
                highest_sev = sev

        # If density score indicates higher severity, align severity
        if max_score >= 80 and max_rank < 4:
            highest_sev = "critical"
        elif max_score >= 60 and max_rank < 3:
            highest_sev = "high"
        elif max_score >= 35 and max_rank < 2:
            highest_sev = "moderate"

        # Apply min_severity filter at cluster level
        if min_severity and min_severity.lower() in SEVERITY_RANK:
            target_rank = SEVERITY_RANK[min_severity.lower()]
            if SEVERITY_RANK.get(highest_sev, 1) < target_rank:
                continue

        # Status counts
        unresolved_count = sum(1 for r in comp if str(r.get("status", "")).lower() != "resolved")
        resolved_count = sum(1 for r in comp if str(r.get("status", "")).lower() == "resolved")

        # Most recent timestamp
        dates = [_extract_datetime(r.get("created_at")) for r in comp if r.get("created_at")]
        valid_dates = [d for d in dates if d is not None]
        last_reported_at = max(valid_dates).isoformat() if valid_dates else None

        # Dominant location label
        location_labels = [str(r.get("location_label", "")).strip() for r in comp if r.get("location_label")]
        primary_name = location_labels[0] if location_labels else "Bengaluru Route"
        
        # Extract area/ward
        area_name = primary_name.split(",")[-1].strip() if "," in primary_name else primary_name

        # Stable cluster ID based on constituent case IDs
        case_ids_joined = ",".join(str(r.get("case_id", "")) for r in comp)
        cluster_hash = hashlib.sha256(case_ids_joined.encode()).hexdigest()[:8].upper()
        cluster_id = f"HSP-{cluster_hash}"

        # Category breakdown in this cluster
        cat_counts: dict[str, int] = {}
        for r in comp:
            cat = str(r.get("category", "roadside_garbage")).lower().replace(" ", "_")
            cat_counts[cat] = cat_counts.get(cat, 0) + 1

        # Public sanitized summaries of reports in cluster
        report_summaries = []
        for r in comp:
            report_summaries.append({
                "case_id": r.get("case_id"),
                "category": r.get("category"),
                "status": r.get("status"),
                "density_score": r.get("density_score"),
                "severity": r.get("severity"),
                "location_label": r.get("location_label"),
                "latitude": float(r["latitude"]),
                "longitude": float(r["longitude"]),
                "created_at": r.get("created_at"),
                "source": r.get("source")
            })

        hotspots.append({
            "id": cluster_id,
            "name": primary_name,
            "area": area_name,
            "latitude": round(centroid_lat, 6),
            "longitude": round(centroid_lng, 6),
            "report_count": len(comp),
            "average_density": avg_score,
            "score": max_score, # For backward compatibility with existing UI
            "max_density": max_score,
            "severity": highest_sev,
            "unresolved_count": unresolved_count,
            "resolved_count": resolved_count,
            "last_reported_at": last_reported_at,
            "radius_meters": max(round(spread, 1), 25.0), # Minimum 25m footprint
            "category_breakdown": cat_counts,
            "reports": report_summaries
        })

    # Sort hotspots deterministically by severity rank desc, max density desc, report count desc
    hotspots.sort(
        key=lambda h: (SEVERITY_RANK.get(h["severity"], 1), h["max_density"], h["report_count"]),
        reverse=True
    )

    # Citywide summary statistics
    total_geolocated = len(valid_reps)
    critical_count = sum(1 for h in hotspots if h["severity"] == "critical")
    high_count = sum(1 for h in hotspots if h["severity"] == "high")
    total_unresolved = sum(h["unresolved_count"] for h in hotspots)

    summary = {
        "total_geolocated_reports": total_geolocated,
        "active_hotspots": len(hotspots),
        "critical_hotspots": critical_count,
        "high_hotspots": high_count,
        "total_unresolved_reports": total_unresolved,
        "clustering_radius_meters": cluster_radius_meters
    }

    return {
        "total": len(hotspots),
        "summary": summary,
        "items": hotspots
    }
