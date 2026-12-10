from __future__ import annotations
from collections import Counter
import csv
from datetime import datetime, timezone
import io
import json
import logging
from pathlib import Path
import sys
import threading
from typing import Any, Callable, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.cv.exif_extractor import sanitize_image_bytes

logger = logging.getLogger("clean_bengaluru.municipal")

MUNICIPAL_STORE_PATH = Path(__file__).resolve().parents[3] / "storage" / "municipal_store.json"


class WardCreate(BaseModel):
    ward_id: str = Field(min_length=1, max_length=64)
    ward_name: str = Field(min_length=2, max_length=120)
    zone_name: str | None = Field(default=None, max_length=120)


class TeamCreate(BaseModel):
    team_name: str = Field(min_length=2, max_length=120)
    ward_id: str | None = Field(default=None, max_length=64)
    supervisor_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=24)


class AssignRequest(BaseModel):
    team_id: str = Field(min_length=2, max_length=64)
    ward_id: str | None = Field(default=None, max_length=64)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    officer_notes: str | None = Field(default=None, max_length=1000)


class VerifyCleanupRequest(BaseModel):
    decision: Literal["approve", "reopen"]
    note: str | None = Field(default=None, max_length=500)


class MunicipalStore:
    def __init__(self, engine=None) -> None:
        self.engine = engine
        self._lock = threading.RLock()
        self.wards: dict[str, dict[str, Any]] = {}
        self.teams: dict[str, dict[str, Any]] = {}
        self.assignments: list[dict[str, Any]] = []
        self.verifications: dict[str, dict[str, Any]] = {}
        if not self.engine and "pytest" not in sys.modules:
            self._load()

    def set_engine(self, engine) -> None:
        self.engine = engine

    def reset_memory(self) -> None:
        with self._lock:
            self.wards.clear()
            self.teams.clear()
            self.assignments.clear()
            self.verifications.clear()

    def _save(self) -> None:
        if self.engine or "pytest" in sys.modules:
            return
        try:
            MUNICIPAL_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
            def _ser(d: dict) -> dict:
                return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in d.items()}
            payload = {
                "wards": {k: _ser(v) for k, v in self.wards.items()},
                "teams": {k: _ser(v) for k, v in self.teams.items()},
                "assignments": [_ser(a) for a in self.assignments],
                "verifications": {k: _ser(v) for k, v in self.verifications.items()},
            }
            tmp = MUNICIPAL_STORE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(MUNICIPAL_STORE_PATH)
        except Exception as exc:
            logger.warning("Failed to save municipal_store.json: %s", exc)

    def _load(self) -> None:
        if not MUNICIPAL_STORE_PATH.is_file():
            return
        try:
            data = json.loads(MUNICIPAL_STORE_PATH.read_text(encoding="utf-8"))
            self.wards = data.get("wards", {})
            self.teams = data.get("teams", {})
            self.assignments = data.get("assignments", [])
            self.verifications = data.get("verifications", {})
        except Exception as exc:
            logger.warning("Failed to load municipal_store.json: %s", exc)


municipal_store = MunicipalStore()


def build_municipal_router(
    store: MunicipalStore,
    admin_dep: Callable,
    report_rows_fn: Callable[[], list[dict]],
    update_report_fn: Callable[[str, dict[str, Any], str], bool],
    upload_root_getter: Callable[[], Path],
    camera_count_fn: Callable[[], int],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["municipal-and-analytics"])

    @router.get("/stats")
    def public_platform_stats():
        """Live platform summary derived strictly from persisted records (no hardcoded KPIs)."""
        rows = report_rows_fn()
        total = len(rows)
        resolved = sum(1 for r in rows if r.get("status") == "resolved")
        resolved_pct = round((resolved / total) * 100) if total > 0 else 0
        bus_reports = sum(1 for r in rows if r.get("source") == "bus_camera")
        return {
            "total_reports": total,
            "resolved_reports": resolved,
            "resolved_percentage": resolved_pct,
            "bus_camera_reports": bus_reports,
            "registered_cameras": camera_count_fn(),
        }

    @router.get("/municipal/wards")
    def list_wards(user: dict = Depends(admin_dep)):
        if store.engine:
            with store.engine.begin() as conn:
                items = [dict(r) for r in conn.execute(text("SELECT * FROM municipal_wards ORDER BY ward_name")).mappings().all()]
        else:
            items = list(store.wards.values())
        return {"items": items, "total": len(items)}

    @router.post("/municipal/wards", status_code=201)
    def create_ward(payload: WardCreate, user: dict = Depends(admin_dep)):
        now = datetime.now(timezone.utc)
        w = {"ward_id": payload.ward_id.strip(), "ward_name": payload.ward_name.strip(), "zone_name": payload.zone_name, "created_at": now}
        if store.engine:
            with store.engine.begin() as conn:
                conn.execute(text("INSERT INTO municipal_wards (ward_id, ward_name, zone_name) VALUES (:ward_id, :ward_name, :zone_name) ON DUPLICATE KEY UPDATE ward_name=VALUES(ward_name), zone_name=VALUES(zone_name)"), w)
        else:
            store.wards[w["ward_id"]] = w
            store._save()
        return w

    @router.get("/municipal/teams")
    def list_teams(user: dict = Depends(admin_dep)):
        if store.engine:
            with store.engine.begin() as conn:
                items = [dict(r) for r in conn.execute(text("SELECT * FROM municipal_teams ORDER BY created_at DESC")).mappings().all()]
        else:
            items = list(store.teams.values())
        return {"items": items, "total": len(items)}

    @router.post("/municipal/teams", status_code=201)
    def create_team(payload: TeamCreate, user: dict = Depends(admin_dep)):
        now = datetime.now(timezone.utc)
        tid = f"TEAM-{uuid4().hex[:6].upper()}"
        t = {
            "team_id": tid,
            "team_name": payload.team_name.strip(),
            "ward_id": payload.ward_id,
            "supervisor_name": payload.supervisor_name,
            "contact_phone": payload.contact_phone,
            "is_active": True,
            "created_at": now,
        }
        if store.engine:
            with store.engine.begin() as conn:
                conn.execute(text("INSERT INTO municipal_teams (team_id, team_name, ward_id, supervisor_name, contact_phone, is_active) VALUES (:team_id, :team_name, :ward_id, :supervisor_name, :contact_phone, TRUE)"), t)
        else:
            store.teams[tid] = t
            store._save()
        return t

    @router.post("/municipal/reports/{case_id}/assign")
    def assign_report(case_id: str, payload: AssignRequest, user: dict = Depends(admin_dep)):
        team = store.teams.get(payload.team_id) if not store.engine else None
        if store.engine:
            with store.engine.begin() as conn:
                row = conn.execute(text("SELECT * FROM municipal_teams WHERE team_id = :tid"), {"tid": payload.team_id}).mappings().first()
                team = dict(row) if row else None
        if not team:
            raise HTTPException(status_code=404, detail="Municipal team not found")

        now = datetime.now(timezone.utc)
        assign = {
            "assignment_id": f"ASN-{uuid4().hex[:8].upper()}",
            "case_id": case_id,
            "team_id": payload.team_id,
            "ward_id": payload.ward_id or team.get("ward_id"),
            "priority": payload.priority,
            "officer_notes": payload.officer_notes,
            "assigned_by": user.get("id"),
            "assigned_at": now,
        }
        ok = update_report_fn(
            case_id,
            {"status": "assigned", "assigned_team_id": payload.team_id, "ward_id": assign["ward_id"]},
            f"Assigned to {team['team_name']} (priority={payload.priority})",
        )
        if not ok:
            raise HTTPException(status_code=404, detail="Report not found")

        if store.engine:
            with store.engine.begin() as conn:
                conn.execute(text("INSERT INTO incident_assignments (assignment_id, case_id, team_id, ward_id, priority, officer_notes, assigned_by) VALUES (:assignment_id, :case_id, :team_id, :ward_id, :priority, :officer_notes, :assigned_by)"), assign)
        else:
            store.assignments.append(assign)
            store._save()
        return {"assignment": assign, "status": "assigned"}

    @router.post("/municipal/reports/{case_id}/cleanup-evidence", status_code=201)
    async def submit_cleanup_evidence(
        case_id: str,
        cleanup_notes: str = Form(default="Cleanup completed"),
        latitude: float | None = Form(default=None),
        longitude: float | None = Form(default=None),
        after_photo: UploadFile = File(...),
        user: dict = Depends(admin_dep),
    ):
        if after_photo.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise HTTPException(status_code=415, detail="Only JPG, PNG, and WebP images are accepted")
        raw = await after_photo.read(10 * 1024 * 1024 + 1)
        clean = sanitize_image_bytes(raw, after_photo.content_type)
        fname = f"cleanup_after_{case_id}_{uuid4().hex[:6]}.jpg"
        out_path = upload_root_getter() / fname
        out_path.write_bytes(clean)

        rows = report_rows_fn()
        rep = next((r for r in rows if r["case_id"] == case_id), None)
        if not rep:
            out_path.unlink(missing_ok=True)
            raise HTTPException(status_code=404, detail="Report not found")

        ver = {
            "verification_id": f"VER-{uuid4().hex[:8].upper()}",
            "case_id": case_id,
            "team_id": rep.get("assigned_team_id"),
            "before_evidence_url": rep.get("evidence_url"),
            "after_evidence_url": f"/api/v1/municipal/cleanup-photo/{fname}",
            "cleanup_notes": cleanup_notes.strip(),
            "verified_by": None,
            "verified_status": "awaiting_verification",
            "latitude": latitude,
            "longitude": longitude,
            "submitted_at": datetime.now(timezone.utc),
            "verified_at": None,
        }
        # Never auto-resolve on upload; keep in_progress until authorized verification
        update_report_fn(case_id, {"status": "in_progress"}, "After-cleanup evidence uploaded; awaiting verification")
        if store.engine:
            with store.engine.begin() as conn:
                conn.execute(text("INSERT INTO cleanup_verifications (verification_id, case_id, team_id, before_evidence_url, after_evidence_url, cleanup_notes, verified_status, latitude, longitude) VALUES (:verification_id, :case_id, :team_id, :before_evidence_url, :after_evidence_url, :cleanup_notes, :verified_status, :latitude, :longitude)"), ver)
        else:
            store.verifications[case_id] = ver
            store._save()
        return {"verification": ver, "report_status": "in_progress"}

    @router.post("/municipal/reports/{case_id}/verify-cleanup")
    def verify_cleanup(case_id: str, payload: VerifyCleanupRequest, user: dict = Depends(admin_dep)):
        now = datetime.now(timezone.utc)
        if payload.decision == "approve":
            new_status = "resolved"
            ver_status = "verified_resolved"
            note = payload.note or f"Cleanup verified and resolved by {user['full_name']}"
        else:
            new_status = "in_progress"
            ver_status = "reopened"
            note = payload.note or f"Cleanup reopened by {user['full_name']}"

        ok = update_report_fn(case_id, {"status": new_status}, note)
        if not ok:
            raise HTTPException(status_code=404, detail="Report not found")

        if store.engine:
            with store.engine.begin() as conn:
                conn.execute(text("UPDATE cleanup_verifications SET verified_status = :vs, verified_by = :vb, verified_at = :va WHERE case_id = :cid"), {"vs": ver_status, "vb": user.get("id"), "va": now, "cid": case_id})
        elif case_id in store.verifications:
            store.verifications[case_id]["verified_status"] = ver_status
            store.verifications[case_id]["verified_by"] = user.get("id")
            store.verifications[case_id]["verified_at"] = now
            store._save()

        return {"case_id": case_id, "decision": payload.decision, "status": new_status}

    @router.get("/municipal/cleanup-photo/{filename}")
    def get_cleanup_photo(filename: str, user: dict = Depends(admin_dep)):
        safe_name = Path(filename).name
        if safe_name != filename:
            raise HTTPException(status_code=400, detail="Invalid filename")
        p = upload_root_getter() / safe_name
        if not p.is_file():
            raise HTTPException(status_code=404, detail="Cleanup photo not found")
        return FileResponse(p)

    @router.get("/analytics/summary")
    def analytics_summary(user: dict = Depends(admin_dep)):
        rows = report_rows_fn()
        by_severity = Counter(str(r.get("severity") or "unknown") for r in rows)
        by_status = Counter(str(r.get("status") or "submitted") for r in rows)
        by_source = Counter(str(r.get("source") or "citizen") for r in rows)
        by_category = Counter(str(r.get("category") or "roadside_garbage") for r in rows)
        by_ward = Counter(str(r.get("ward_id") or "unassigned") for r in rows)
        by_team = Counter(str(r.get("assigned_team_id") or "unassigned") for r in rows)
        scores = [int(r["density_score"]) for r in rows if r.get("density_score") is not None]
        return {
            "total_reports": len(rows),
            "open_reports": sum(1 for r in rows if r.get("status") != "resolved"),
            "resolved_reports": sum(1 for r in rows if r.get("status") == "resolved"),
            "average_density_score": round(sum(scores) / len(scores), 1) if scores else 0.0,
            "by_severity": dict(by_severity),
            "by_status": dict(by_status),
            "by_source": dict(by_source),
            "by_category": dict(by_category),
            "by_ward": dict(by_ward),
            "by_team": dict(by_team),
        }

    @router.get("/analytics/export.csv")
    def export_reports_csv(
        status: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: dict = Depends(admin_dep),
    ):
        rows = report_rows_fn()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["case_id", "source", "category", "location_label", "latitude", "longitude", "density_score", "severity", "status", "ward_id", "assigned_team_id", "created_at"])
        for r in rows:
            if status and r.get("status") != status:
                continue
            if severity and r.get("severity") != severity:
                continue
            if source and r.get("source") != source:
                continue
            writer.writerow([
                r.get("case_id"), r.get("source"), r.get("category"), r.get("location_label"),
                r.get("latitude"), r.get("longitude"), r.get("density_score"), r.get("severity"),
                r.get("status"), r.get("ward_id"), r.get("assigned_team_id"), r.get("created_at"),
            ])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="clean_bengaluru_reports.csv"'},
        )

    return router
