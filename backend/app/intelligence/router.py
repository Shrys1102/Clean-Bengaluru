from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
import threading
from typing import Any, Callable, Literal
from uuid import uuid4

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.geo.hotspots import haversine_distance_meters, is_valid_coordinate

logger = logging.getLogger("clean_bengaluru.intelligence")

INTELLIGENCE_STORE_PATH = Path(__file__).resolve().parents[3] / "storage" / "intelligence_store.json"


class CalibrationUpsert(BaseModel):
    camera_id: str = Field(min_length=2, max_length=64)
    mounting_height_m: float = Field(gt=0.3, le=15.0)
    tilt_deg: float = Field(ge=-45.0, le=85.0)
    homography_matrix: list[list[float]] | None = None
    notes: str | None = Field(default=None, max_length=300)


class ReviewedAnnotationCreate(BaseModel):
    decision: Literal["confirm", "correct_class", "false_positive", "missed_garbage"]
    corrected_class: str | None = Field(default=None, max_length=64)
    validated_severity: Literal["low", "moderate", "high", "critical"] | None = None
    notes: str | None = Field(default=None, max_length=500)


class DedupCheckRequest(BaseModel):
    case_id_a: str
    case_id_b: str
    max_distance_m: float = Field(default=50.0, gt=0)
    max_hours: float = Field(default=24.0, gt=0)


class IntelligenceStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.calibrations: dict[str, dict[str, Any]] = {}
        self.annotations: list[dict[str, Any]] = []
        if "pytest" not in sys.modules:
            self._load()

    def reset_memory(self) -> None:
        with self._lock:
            self.calibrations.clear()
            self.annotations.clear()

    def _save(self) -> None:
        if "pytest" in sys.modules:
            return
        try:
            INTELLIGENCE_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = INTELLIGENCE_STORE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps({"calibrations": self.calibrations, "annotations": self.annotations}, indent=2, default=str), encoding="utf-8")
            tmp.replace(INTELLIGENCE_STORE_PATH)
        except Exception as exc:
            logger.warning("Failed to save intelligence_store.json: %s", exc)

    def _load(self) -> None:
        if not INTELLIGENCE_STORE_PATH.is_file():
            return
        try:
            d = json.loads(INTELLIGENCE_STORE_PATH.read_text(encoding="utf-8"))
            self.calibrations = d.get("calibrations", {})
            self.annotations = d.get("annotations", [])
        except Exception as exc:
            logger.warning("Failed to load intelligence_store.json: %s", exc)


intelligence_store = IntelligenceStore()


def validate_homography(matrix: list[list[float]]) -> bool:
    if len(matrix) != 3 or any(len(row) != 3 for row in matrix):
        return False
    arr = np.array(matrix, dtype=np.float64)
    return abs(float(np.linalg.det(arr))) > 1e-6


def explain_duplicate_pair(rep_a: dict[str, Any], rep_b: dict[str, Any], max_distance_m: float = 50.0, max_hours: float = 24.0) -> dict[str, Any]:
    reasons: list[str] = []
    score = 0.0

    lat_a, lng_a = rep_a.get("latitude"), rep_a.get("longitude")
    lat_b, lng_b = rep_b.get("latitude"), rep_b.get("longitude")
    dist_m = None
    if is_valid_coordinate(lat_a, lng_a) and is_valid_coordinate(lat_b, lng_b):
        dist_m = round(haversine_distance_meters(float(lat_a), float(lng_a), float(lat_b), float(lng_b)), 2)
        if dist_m <= max_distance_m:
            score += 0.5
            reasons.append(f"Spatial proximity {dist_m}m <= {max_distance_m}m")
        else:
            reasons.append(f"Spatial separation {dist_m}m > {max_distance_m}m")
    else:
        reasons.append("Missing valid coordinates on one or both reports")

    if rep_a.get("category") == rep_b.get("category"):
        score += 0.25
        reasons.append(f"Matching category '{rep_a.get('category')}'")

    dt_a = rep_a.get("created_at")
    dt_b = rep_b.get("created_at")
    if isinstance(dt_a, datetime) and isinstance(dt_b, datetime):
        delta_h = abs((dt_a - dt_b).total_seconds()) / 3600.0
        if delta_h <= max_hours:
            score += 0.25
            reasons.append(f"Within {delta_h:.1f}h <= {max_hours}h window")

    return {
        "case_id_a": rep_a.get("case_id"),
        "case_id_b": rep_b.get("case_id"),
        "is_duplicate": score >= 0.75,
        "confidence": round(score, 2),
        "distance_meters": dist_m,
        "reasons": reasons,
    }


def build_intelligence_router(
    store: IntelligenceStore,
    admin_dep: Callable,
    report_rows_fn: Callable[[], list[dict]],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/intelligence", tags=["advanced-intelligence"])

    @router.post("/calibrations", status_code=201)
    def upsert_calibration(payload: CalibrationUpsert, user: dict = Depends(admin_dep)):
        if payload.homography_matrix is not None and not validate_homography(payload.homography_matrix):
            raise HTTPException(status_code=422, detail="Homography matrix must be an invertible 3x3 matrix")
        prev = store.calibrations.get(payload.camera_id)
        version = (prev.get("version", 0) + 1) if prev else 1
        rec = {
            "camera_id": payload.camera_id,
            "version": version,
            "mounting_height_m": payload.mounting_height_m,
            "tilt_deg": payload.tilt_deg,
            "homography_matrix": payload.homography_matrix,
            "is_calibrated": payload.homography_matrix is not None,
            "notes": payload.notes,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        store.calibrations[payload.camera_id] = rec
        store._save()
        return rec

    @router.get("/calibrations/{camera_id}")
    def get_calibration(camera_id: str, user: dict = Depends(admin_dep)):
        rec = store.calibrations.get(camera_id)
        if not rec:
            return {"camera_id": camera_id, "is_calibrated": False, "note": "Uncalibrated; using uncalibrated 2D pixel density heuristic"}
        return rec

    @router.post("/dedup/explain")
    def explain_dedup(payload: DedupCheckRequest, user: dict = Depends(admin_dep)):
        rows = report_rows_fn()
        a = next((r for r in rows if r.get("case_id") == payload.case_id_a), None)
        b = next((r for r in rows if r.get("case_id") == payload.case_id_b), None)
        if not a or not b:
            raise HTTPException(status_code=404, detail="One or both case_ids not found")
        return explain_duplicate_pair(a, b, payload.max_distance_m, payload.max_hours)

    @router.get("/predictions/accumulation")
    def experimental_accumulation_risk(user: dict = Depends(admin_dep)):
        rows = report_rows_fn()
        by_area: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            lbl = str(r.get("location_label") or "Unknown").strip()
            by_area[lbl].append(r)

        estimates = []
        for area, items in by_area.items():
            scores = [int(i["density_score"]) for i in items if i.get("density_score") is not None]
            avg_d = round(sum(scores) / len(scores), 1) if scores else 0.0
            unresolved = sum(1 for i in items if i.get("status") != "resolved")
            risk = min(100, int(round(0.5 * avg_d + 15 * min(len(items), 3) + 10 * min(unresolved, 2))))
            estimates.append({
                "location_label": area,
                "historical_reports": len(items),
                "unresolved_reports": unresolved,
                "average_density": avg_d,
                "estimated_recurrence_risk": risk,
                "uncertainty": "high" if len(items) < 3 else "moderate",
            })
        estimates.sort(key=lambda x: x["estimated_recurrence_risk"], reverse=True)
        return {
            "experimental": True,
            "model_type": "statistical_recurrence_baseline",
            "disclaimer": "Experimental statistical estimate based on historical report frequency and density; not a guaranteed forecast.",
            "total_reports_analyzed": len(rows),
            "items": estimates[:20],
        }

    @router.post("/annotations/{case_id}", status_code=201)
    def review_annotation(case_id: str, payload: ReviewedAnnotationCreate, user: dict = Depends(admin_dep)):
        rows = report_rows_fn()
        rep = next((r for r in rows if r.get("case_id") == case_id), None)
        if not rep:
            raise HTTPException(status_code=404, detail="Report not found")
        rec = {
            "annotation_id": f"ANN-{uuid4().hex[:8].upper()}",
            "case_id": case_id,
            "decision": payload.decision,
            "corrected_class": payload.corrected_class,
            "validated_severity": payload.validated_severity,
            "notes": payload.notes,
            "reviewed_by": user.get("email"),
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "evidence_url": rep.get("evidence_url"),
        }
        store.annotations.append(rec)
        store._save()
        return rec

    @router.get("/annotations/export")
    def export_reviewed_annotations(user: dict = Depends(admin_dep)):
        return {
            "count": len(store.annotations),
            "note": "Human-reviewed annotations only; never auto-retrains production weights without offline evaluation.",
            "items": store.annotations,
        }

    return router
