"""
FastAPI router for Master Build 06: Bus Camera Registry, HMAC Auth, Telemetry,
Video Processing Jobs, and Consolidated Camera Incidents.
"""

from __future__ import annotations
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import secrets
from typing import Any, Callable, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.camera.auth import (
    generate_camera_secret,
    sanitize_camera_public,
    verify_camera_hmac,
)
from app.camera.store import CameraStore, VIDEO_UPLOAD_ROOT
from app.camera.telemetry import validate_telemetry_point
from app.camera.video_service import (
    execute_video_job,
    inspect_video_metadata,
    launch_video_job_async,
    request_job_cancellation,
    validate_video_container,
)
from app.cv.detector import get_detector
from app.cv.exif_extractor import sanitize_image_bytes
from app.rate_limit import enforce_rate_limit

logger = logging.getLogger("clean_bengaluru.camera.router")


class CameraCreateRequest(BaseModel):
    camera_name: str = Field(min_length=2, max_length=120)
    transport_operator: Literal["BMTC", "KSRTC", "TEST_DEMO"] = "BMTC"
    bus_registration_number: str = Field(min_length=3, max_length=32)
    bus_identifier: str = Field(min_length=2, max_length=64)
    camera_identifier: str = Field(min_length=2, max_length=64)
    camera_type: str = Field(default="roadside_dashcam", max_length=64)
    mounting_position: str = Field(default="front_left_curb", max_length=64)
    route_id: str = Field(min_length=1, max_length=64)
    route_name: str | None = Field(default=None, max_length=160)
    ward_id: str | None = Field(default=None, max_length=64)
    status: Literal["active", "inactive", "offline", "maintenance", "disabled", "simulated"] = "active"


class CameraUpdateRequest(BaseModel):
    camera_name: str | None = Field(default=None, min_length=2, max_length=120)
    route_id: str | None = Field(default=None, max_length=64)
    route_name: str | None = Field(default=None, max_length=160)
    ward_id: str | None = Field(default=None, max_length=64)
    mounting_position: str | None = Field(default=None, max_length=64)
    status: Literal["active", "inactive", "offline", "maintenance", "disabled", "simulated"] | None = None


class TelemetryPointIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0)
    speed: float | None = Field(default=None, ge=0)
    heading: float | None = Field(default=None, ge=0, le=360)
    timestamp: str


class TelemetryBatchRequest(BaseModel):
    points: list[TelemetryPointIn] = Field(min_length=1, max_length=500)


def build_camera_router(
    store: CameraStore,
    admin_dep: Callable,
    upload_root_getter: Callable[[], Path],
    report_creator: Callable[[dict[str, Any]], str | None],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["cameras-and-video"])

    @router.get("/cameras/overview")
    def fleet_overview(user: dict = Depends(admin_dep)):
        cams = store.list_cameras()
        jobs = store.list_jobs()
        incidents = store.list_incidents()
        status_counts: dict[str, int] = {}
        for c in cams:
            st = str(c.get("status", "offline"))
            status_counts[st] = status_counts.get(st, 0) + 1
        return {
            "total_cameras": len(cams),
            "active_cameras": status_counts.get("active", 0),
            "offline_cameras": status_counts.get("offline", 0) + status_counts.get("inactive", 0),
            "maintenance_cameras": status_counts.get("maintenance", 0),
            "disabled_cameras": status_counts.get("disabled", 0),
            "simulated_cameras": status_counts.get("simulated", 0),
            "total_videos_processed": sum(1 for j in jobs if j.get("status") == "completed"),
            "active_jobs": sum(1 for j in jobs if j.get("status") in {"queued", "validating", "processing", "consolidating"}),
            "total_jobs": len(jobs),
            "incidents_generated": len(incidents),
        }

    @router.get("/cameras")
    def list_cameras(
        search: str | None = None,
        status: str | None = None,
        operator: str | None = None,
        user: dict = Depends(admin_dep),
    ):
        cams = store.list_cameras()
        incidents = store.list_incidents()
        inc_counts: dict[str, int] = {}
        for inc in incidents:
            cid = inc.get("camera_id")
            if cid:
                inc_counts[cid] = inc_counts.get(cid, 0) + 1

        results = []
        for c in cams:
            if status and status != "all" and c.get("status") != status:
                continue
            if operator and operator != "all" and c.get("transport_operator") != operator:
                continue
            if search:
                q = search.lower().strip()
                hay = f"{c.get('camera_name','')} {c.get('bus_registration_number','')} {c.get('route_id','')} {c.get('camera_id','')}".lower()
                if q not in hay:
                    continue
            pub = sanitize_camera_public(c)
            pub["recent_incident_count"] = inc_counts.get(c["camera_id"], 0)
            results.append(pub)
        return {"items": results, "total": len(results)}

    @router.post("/cameras", status_code=201)
    def register_camera(payload: CameraCreateRequest, user: dict = Depends(admin_dep)):
        plaintext_secret, secret_hash, secret_encrypted = generate_camera_secret()
        now = datetime.now(timezone.utc)
        cam_id = f"CAM-{uuid4().hex[:8].upper()}"
        cam = {
            "camera_id": cam_id,
            "camera_name": payload.camera_name.strip(),
            "transport_operator": payload.transport_operator,
            "bus_registration_number": payload.bus_registration_number.strip().upper(),
            "bus_identifier": payload.bus_identifier.strip(),
            "camera_identifier": payload.camera_identifier.strip(),
            "camera_type": payload.camera_type.strip(),
            "mounting_position": payload.mounting_position.strip(),
            "route_id": payload.route_id.strip(),
            "route_name": payload.route_name.strip() if payload.route_name else None,
            "ward_id": payload.ward_id.strip() if payload.ward_id else None,
            "status": payload.status,
            "secret_hash": secret_hash,
            "secret_encrypted": secret_encrypted,
            "last_heartbeat": None,
            "created_at": now,
            "updated_at": now,
        }
        store.upsert_camera(cam)
        resp = sanitize_camera_public(cam)
        # Returned once at provisioning only; never stored in plaintext or returned again
        resp["api_secret"] = plaintext_secret
        return resp

    @router.get("/cameras/incidents/list")
    def list_camera_incidents(camera_id: str | None = None, user: dict = Depends(admin_dep)):
        items = store.list_incidents(camera_id=camera_id)
        return {"items": items, "total": len(items)}

    @router.get("/cameras/evidence/{filename}")
    def get_camera_evidence(filename: str, user: dict = Depends(admin_dep)):
        safe_name = Path(filename).name
        if safe_name != filename or ".." in filename:
            raise HTTPException(status_code=400, detail="Invalid evidence filename")
        target = upload_root_getter() / safe_name
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Camera evidence not found")
        return FileResponse(target)

    @router.get("/cameras/{camera_id}")
    def get_camera_detail(camera_id: str, user: dict = Depends(admin_dep)):
        cam = store.get_camera(camera_id)
        if not cam:
            raise HTTPException(status_code=404, detail="Camera not found")
        return {
            "camera": sanitize_camera_public(cam),
            "jobs": store.list_jobs(camera_id=camera_id)[:20],
            "incidents": store.list_incidents(camera_id=camera_id)[:30],
            "telemetry_count": len(store.get_telemetry(camera_id)),
        }

    @router.patch("/cameras/{camera_id}")
    def update_camera(camera_id: str, payload: CameraUpdateRequest, user: dict = Depends(admin_dep)):
        updates = {k: v for k, v in payload.model_dump().items() if v is not None}
        if not updates:
            raise HTTPException(status_code=400, detail="No updates provided")
        updated = store.update_camera_fields(camera_id, updates)
        if not updated:
            raise HTTPException(status_code=404, detail="Camera not found")
        return {"camera": sanitize_camera_public(updated)}

    @router.post("/cameras/{camera_id}/rotate-secret")
    def rotate_camera_secret(camera_id: str, user: dict = Depends(admin_dep)):
        cam = store.get_camera(camera_id)
        if not cam:
            raise HTTPException(status_code=404, detail="Camera not found")
        plaintext_secret, secret_hash, secret_encrypted = generate_camera_secret()
        updated = store.update_camera_fields(camera_id, {
            "secret_hash": secret_hash,
            "secret_encrypted": secret_encrypted,
        })
        resp = sanitize_camera_public(updated)
        resp["api_secret"] = plaintext_secret
        return resp

    @router.post("/cameras/{camera_id}/heartbeat")
    async def camera_heartbeat(
        camera_id: str,
        request: Request,
        x_camera_id: str | None = Header(default=None, alias="X-Camera-Id"),
        x_camera_timestamp: str | None = Header(default=None, alias="X-Camera-Timestamp"),
        x_camera_nonce: str | None = Header(default=None, alias="X-Camera-Nonce"),
        x_camera_signature: str | None = Header(default=None, alias="X-Camera-Signature"),
    ):
        body = await request.body()
        verify_camera_hmac(
            store, x_camera_id or camera_id, x_camera_timestamp, x_camera_nonce, x_camera_signature,
            request.method, request.url.path, body,
        )
        now = datetime.now(timezone.utc)
        store.update_camera_fields(camera_id, {"last_heartbeat": now})
        return {"ok": True, "camera_id": camera_id, "last_heartbeat": now}

    @router.post("/cameras/{camera_id}/telemetry")
    async def ingest_camera_telemetry(
        camera_id: str,
        request: Request,
        x_camera_id: str | None = Header(default=None, alias="X-Camera-Id"),
        x_camera_timestamp: str | None = Header(default=None, alias="X-Camera-Timestamp"),
        x_camera_nonce: str | None = Header(default=None, alias="X-Camera-Nonce"),
        x_camera_signature: str | None = Header(default=None, alias="X-Camera-Signature"),
    ):
        body = await request.body()
        verify_camera_hmac(
            store, x_camera_id or camera_id, x_camera_timestamp, x_camera_nonce, x_camera_signature,
            request.method, request.url.path, body,
        )
        payload = TelemetryBatchRequest.model_validate_json(body)
        accepted: list[dict[str, Any]] = []
        rejected = 0
        for pt in payload.points:
            d = {
                "camera_id": camera_id,
                "latitude": pt.latitude,
                "longitude": pt.longitude,
                "accuracy": pt.accuracy,
                "speed": pt.speed,
                "heading": pt.heading,
                "telemetry_timestamp": pt.timestamp,
            }
            ok, _ = validate_telemetry_point(d)
            if ok:
                accepted.append(d)
            else:
                rejected += 1
        if accepted:
            store.add_telemetry_points(camera_id, accepted)
        return {"accepted": len(accepted), "rejected": rejected}

    @router.post("/cameras/{camera_id}/ingest-frame", status_code=201)
    async def ingest_camera_frame(
        camera_id: str,
        request: Request,
        location: str = Form(default="Bus Corridor Observation", min_length=3, max_length=240),
        latitude: float | None = Form(default=None, ge=-90, le=90),
        longitude: float | None = Form(default=None, ge=-180, le=180),
        frame: UploadFile = File(...),
        x_camera_id: str | None = Header(default=None, alias="X-Camera-Id"),
        x_camera_timestamp: str | None = Header(default=None, alias="X-Camera-Timestamp"),
        x_camera_nonce: str | None = Header(default=None, alias="X-Camera-Nonce"),
        x_camera_signature: str | None = Header(default=None, alias="X-Camera-Signature"),
    ):
        enforce_rate_limit(request, "camera_frame_ingest", "RATE_LIMIT_CAMERA_INGEST", 60, 60, subject=camera_id)
        # For multipart frame ingest, HMAC signs method + path + timestamp + nonce + empty body hash
        cam = verify_camera_hmac(
            store, x_camera_id or camera_id, x_camera_timestamp, x_camera_nonce, x_camera_signature,
            request.method, request.url.path, b"",
        )
        if frame.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise HTTPException(status_code=415, detail="Only JPG, PNG, and WebP frames are supported")
        raw_bytes = await frame.read(10 * 1024 * 1024 + 1)
        clean_bytes = sanitize_image_bytes(raw_bytes, frame.content_type)
        fname = f"cam_frame_{camera_id}_{uuid4().hex[:8]}.jpg"
        out_dir = upload_root_getter()
        out_path = out_dir / fname
        out_path.write_bytes(clean_bytes)

        detector = get_detector()
        cv_out = detector.detect_and_estimate(image_path=out_path, source="bus_camera", output_dir=out_dir)
        now = datetime.now(timezone.utc)
        store.update_camera_fields(camera_id, {"last_heartbeat": now})

        inc = {
            "incident_id": f"INC-{uuid4().hex[:8].upper()}",
            "case_id": None,
            "job_id": None,
            "camera_id": camera_id,
            "first_seen_at": 0.0,
            "last_seen_at": 0.0,
            "observation_count": 1,
            "location_label": location.strip(),
            "latitude": latitude,
            "longitude": longitude,
            "location_source": "bus_telemetry" if (latitude is not None and longitude is not None) else "unlocated",
            "dominant_waste_category": next(iter(cv_out.class_counts.keys()), "roadside_garbage"),
            "max_density": cv_out.density_score or 0,
            "average_density": float(cv_out.density_score or 0),
            "severity": cv_out.severity or "low",
            "status": "submitted",
            "best_evidence_rel_path": f"/api/v1/cameras/evidence/{fname}",
            "created_at": now,
            "updated_at": now,
        }
        if (cv_out.density_score or 0) > 0:
            inc["case_id"] = report_creator(inc)
            store.save_incident(inc)

        return {
            "camera_id": camera_id,
            "route_id": cam.get("route_id"),
            "ai_status": cv_out.status,
            "density_score": cv_out.density_score,
            "severity": cv_out.severity,
            "incident_created": (cv_out.density_score or 0) > 0,
            "incident": inc if (cv_out.density_score or 0) > 0 else None,
        }

    @router.post("/videos/upload", status_code=202)
    async def upload_video_for_processing(
        request: Request,
        video: UploadFile = File(...),
        camera_id: str | None = Form(default=None),
        sampling_strategy: Literal["fixed_time", "fixed_frame", "adaptive"] = Form(default="fixed_time"),
        sample_interval_sec: float = Form(default=1.0, gt=0.1, le=60.0),
        location_label: str = Form(default="Bengaluru Bus Corridor", min_length=3, max_length=240),
        latitude: float | None = Form(default=None, ge=-90, le=90),
        longitude: float | None = Form(default=None, ge=-180, le=180),
        telemetry_json: str | None = Form(default=None),
        run_sync: bool = Form(default=False),
        user: dict = Depends(admin_dep),
    ):
        enforce_rate_limit(request, "admin_video_upload", "RATE_LIMIT_VIDEO_UPLOAD", 10, 60, subject=str(user["id"]))
        if camera_id and not store.get_camera(camera_id):
            raise HTTPException(status_code=404, detail="Selected camera_id not found")

        content = await video.read(105 * 1024 * 1024)
        ok, err_msg = validate_video_container(content, video.filename or "")
        if not ok:
            raise HTTPException(status_code=415, detail=err_msg)

        video_id = f"VID-{uuid4().hex[:8].upper()}"
        ext = Path(video.filename or "upload.mp4").suffix.lower()
        stored_name = f"{video_id}{ext}"
        stored_path = VIDEO_UPLOAD_ROOT / stored_name
        stored_path.write_bytes(content)

        try:
            meta = inspect_video_metadata(stored_path)
        except Exception as exc:
            stored_path.unlink(missing_ok=True)
            raise HTTPException(status_code=415, detail=str(exc))

        telemetry_override = None
        if telemetry_json:
            try:
                parsed = json.loads(telemetry_json)
                if isinstance(parsed, list):
                    telemetry_override = parsed
            except Exception:
                stored_path.unlink(missing_ok=True)
                raise HTTPException(status_code=422, detail="Invalid telemetry_json array")

        now = datetime.now(timezone.utc)
        loc_src = "bus_telemetry" if telemetry_override else ("manual_operator" if (latitude is not None and longitude is not None) else "unlocated")
        store.save_video({
            "video_id": video_id,
            "camera_id": camera_id,
            "original_filename": Path(video.filename or "video.mp4").name,
            "stored_filename": stored_name,
            "content_type": video.content_type or "video/mp4",
            "size_bytes": len(content),
            "duration_sec": meta["duration_sec"],
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
            "frame_count": meta["frame_count"],
            "location_source": loc_src,
            "manual_location_label": location_label.strip(),
            "manual_latitude": latitude,
            "manual_longitude": longitude,
            "route_id": (store.get_camera(camera_id) or {}).get("route_id") if camera_id else None,
            "submitted_by": user.get("id"),
            "created_at": now,
        })

        job_id = f"JOB-{uuid4().hex[:8].upper()}"
        job = {
            "job_id": job_id,
            "source_type": "simulated_camera" if (camera_id and (store.get_camera(camera_id) or {}).get("status") == "simulated") else ("bus_camera" if camera_id else "uploaded_video"),
            "camera_id": camera_id,
            "uploaded_video_id": video_id,
            "submitted_by": user.get("id"),
            "status": "queued",
            "progress_percentage": 0.0,
            "total_frames": meta["frame_count"],
            "processed_frames": 0,
            "detections_count": 0,
            "incidents_created": 0,
            "sampling_strategy": sampling_strategy,
            "sample_interval_sec": sample_interval_sec,
            "error_message": None,
            "created_at": now,
            "started_at": None,
            "completed_at": None,
        }
        store.save_job(job)

        job_kwargs = dict(
            store=store,
            job_id=job_id,
            video_path=stored_path,
            evidence_output_dir=upload_root_getter(),
            report_creator=report_creator,
            telemetry_override=telemetry_override,
            manual_location_label=location_label.strip(),
            manual_lat=latitude,
            manual_lng=longitude,
        )
        if run_sync:
            final_job = execute_video_job(**job_kwargs)
            return {"job": final_job, "video_id": video_id}

        launch_video_job_async(**job_kwargs)
        return {"job": job, "video_id": video_id}

    @router.get("/videos/jobs")
    def list_video_jobs(camera_id: str | None = None, user: dict = Depends(admin_dep)):
        items = store.list_jobs(camera_id=camera_id)
        return {"items": items, "total": len(items)}

    @router.get("/videos/jobs/{job_id}")
    def get_video_job_status(job_id: str, user: dict = Depends(admin_dep)):
        job = store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Video processing job not found")
        obs = store.get_observations(job_id)
        incidents = [i for i in store.list_incidents() if i.get("job_id") == job_id]
        return {"job": job, "observations": obs, "incidents": incidents}

    @router.post("/videos/jobs/{job_id}/cancel")
    def cancel_video_job(job_id: str, user: dict = Depends(admin_dep)):
        job = store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Video processing job not found")
        if job.get("status") in {"completed", "failed", "cancelled"}:
            return {"job": job, "cancelled": False}
        request_job_cancellation(job_id)
        updated = store.update_job(job_id, {"status": "cancelled", "completed_at": datetime.now(timezone.utc)})
        return {"job": updated, "cancelled": True}

    @router.post("/videos/jobs/{job_id}/retry")
    def retry_video_job(job_id: str, run_sync: bool = False, user: dict = Depends(admin_dep)):
        job = store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Video processing job not found")
        if job.get("status") not in {"failed", "cancelled"}:
            raise HTTPException(status_code=409, detail=f"Only failed or cancelled jobs can be retried (current={job.get('status')})")
        vid = store.get_video(job.get("uploaded_video_id") or "")
        if not vid:
            raise HTTPException(status_code=404, detail="Original uploaded video metadata not found")
        stored_path = VIDEO_UPLOAD_ROOT / vid["stored_filename"]
        if not stored_path.is_file():
            raise HTTPException(status_code=404, detail="Original video file no longer exists on disk")
        retries = int(job.get("retry_count") or 0)
        updated = store.update_job(job_id, {
            "status": "queued",
            "progress_percentage": 0.0,
            "error_message": None,
            "retry_count": retries + 1,
            "completed_at": None,
        })
        job_kwargs = dict(
            store=store,
            job_id=job_id,
            video_path=stored_path,
            evidence_output_dir=upload_root_getter(),
            report_creator=report_creator,
            manual_location_label=vid.get("manual_location_label") or "Bengaluru Bus Corridor",
            manual_lat=vid.get("manual_latitude"),
            manual_lng=vid.get("manual_longitude"),
        )
        if run_sync:
            return {"job": execute_video_job(**job_kwargs)}
        launch_video_job_async(**job_kwargs)
        return {"job": updated}

    return router
