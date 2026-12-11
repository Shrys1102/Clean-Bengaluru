"""
Asynchronous video validation, frame sampling, AI inference, and background job execution.
"""

from __future__ import annotations
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable
from uuid import uuid4
import cv2
import numpy as np

from app.camera.consolidation import consolidate_observations
from app.camera.store import CameraStore, VIDEO_UPLOAD_ROOT
from app.camera.telemetry import associate_frame_location
from app.cv.detector import GarbageDetector, get_detector
from app.cv.roi import draw_roi_visualization, get_roi_for_source

logger = logging.getLogger("clean_bengaluru.camera.video")

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
ALLOWED_VIDEO_MIMES = {
    "video/mp4",
    "video/quicktime",
    "video/x-msvideo",
    "video/x-matroska",
    "video/webm",
    "application/octet-stream",
}

MAX_VIDEO_BYTES = int(os.getenv("VIDEO_MAX_BYTES", str(100 * 1024 * 1024)))
MAX_VIDEO_DURATION_SEC = float(os.getenv("VIDEO_MAX_DURATION_SEC", "600"))
MAX_VIDEO_WIDTH = int(os.getenv("VIDEO_MAX_WIDTH", "3840"))
MAX_VIDEO_HEIGHT = int(os.getenv("VIDEO_MAX_HEIGHT", "2160"))
MAX_VIDEO_FRAMES = int(os.getenv("VIDEO_MAX_FRAMES", "18000"))
VIDEO_JOB_TIMEOUT_SEC = float(os.getenv("VIDEO_JOB_TIMEOUT_SEC", "300.0"))

_cancel_events: dict[str, threading.Event] = {}
_cancel_lock = threading.Lock()


def validate_video_container(content: bytes, filename: str) -> tuple[bool, str | None]:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        return False, f"Unsupported video extension '{ext}'. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}"
    if len(content) < 12:
        return False, "Video file is too small or corrupted"
    if len(content) > MAX_VIDEO_BYTES:
        return False, f"Video exceeds maximum allowed size ({MAX_VIDEO_BYTES // (1024 * 1024)} MB)"

    # Container magic-byte inspection
    if ext in {".mp4", ".mov"}:
        if content[4:8] not in {b"ftyp", b"moov", b"mdat", b"free", b"wide"}:
            return False, "Invalid MP4/MOV container signature"
    elif ext == ".avi":
        if not (content.startswith(b"RIFF") and content[8:12] == b"AVI "):
            return False, "Invalid AVI container signature"
    elif ext in {".mkv", ".webm"}:
        if not content.startswith(b"\x1a\x45\xdf\xa3"):
            return False, "Invalid Matroska/WebM container signature"

    return True, None


def inspect_video_metadata(video_path: Path) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ValueError("Unable to open video stream or unsupported codec")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if fps <= 0:
            fps = 25.0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration_sec = (frame_count / fps) if frame_count > 0 else 0.0

        if width > MAX_VIDEO_WIDTH or height > MAX_VIDEO_HEIGHT:
            raise ValueError(f"Video resolution {width}x{height} exceeds max {MAX_VIDEO_WIDTH}x{MAX_VIDEO_HEIGHT}")
        if duration_sec > MAX_VIDEO_DURATION_SEC:
            raise ValueError(f"Video duration {duration_sec:.1f}s exceeds max {MAX_VIDEO_DURATION_SEC}s")
        if frame_count > MAX_VIDEO_FRAMES:
            raise ValueError(f"Video frame count {frame_count} exceeds max {MAX_VIDEO_FRAMES}")

        return {
            "fps": round(fps, 2),
            "frame_count": frame_count,
            "width": width,
            "height": height,
            "duration_sec": round(duration_sec, 2),
        }
    finally:
        cap.release()


def request_job_cancellation(job_id: str) -> bool:
    with _cancel_lock:
        ev = _cancel_events.get(job_id)
        if ev is not None:
            ev.set()
            return True
    return False


def execute_video_job(
    store: CameraStore,
    job_id: str,
    video_path: Path,
    evidence_output_dir: Path,
    report_creator: Callable[[dict[str, Any]], str | None] | None = None,
    detector: GarbageDetector | None = None,
    telemetry_override: list[dict[str, Any]] | None = None,
    manual_location_label: str = "Bengaluru Bus Corridor",
    manual_lat: float | None = None,
    manual_lng: float | None = None,
    timeout_sec: float | None = None,
) -> dict[str, Any]:
    """Execute video processing job with atomic claiming, timeout enforcement, and cancellation safety."""
    start_wall = time.monotonic()
    effective_timeout = timeout_sec if timeout_sec is not None else VIDEO_JOB_TIMEOUT_SEC
    job = store.get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")

    if job.get("status") == "cancelled":
        return job

    if not store.claim_job(job_id):
        logger.info("Duplicate worker skipped already-claimed job_id=%s", job_id)
        return store.get_job(job_id)

    cancel_ev = threading.Event()
    with _cancel_lock:
        _cancel_events[job_id] = cancel_ev

    try:
        logger.info("Starting video job_id=%s strategy=%s", job_id, job.get("sampling_strategy"))
        store.update_job(job_id, {"progress_percentage": 5.0})
        meta = inspect_video_metadata(video_path)
        total_frames = max(1, meta["frame_count"])
        store.update_job(job_id, {"status": "processing", "total_frames": meta["frame_count"], "progress_percentage": 10.0})

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError("Unable to open video stream during processing")

        active_detector = detector or get_detector()
        roi = get_roi_for_source("bus_camera")
        strategy = job.get("sampling_strategy", "fixed_time")
        interval_sec = float(job.get("sample_interval_sec") or 1.0)
        fps = float(meta["fps"] or 25.0)
        frame_step = max(1, int(round(fps * interval_sec))) if strategy != "fixed_frame" else max(1, int(round(interval_sec)))

        camera_id = job.get("camera_id")
        telemetry_pts = telemetry_override if telemetry_override is not None else (store.get_telemetry(camera_id) if camera_id else [])

        observations: list[dict[str, Any]] = []
        processed_frames = 0
        frames_with_detections = 0
        detections_total = 0
        ai_unavailable_errors: list[str] = []
        prev_gray: np.ndarray | None = None
        frame_idx = 0

        evidence_output_dir.mkdir(parents=True, exist_ok=True)

        try:
            while True:
                if (time.monotonic() - start_wall) > effective_timeout:
                    raise TimeoutError(f"Video job exceeded processing timeout ({effective_timeout}s)")

                if cancel_ev.is_set() or (store.get_job(job_id) or {}).get("status") == "cancelled":
                    store.update_job(job_id, {"status": "cancelled", "completed_at": datetime.now(timezone.utc)})
                    return store.get_job(job_id)

                ret, frame = cap.read()
                if not ret:
                    break

                should_sample = (frame_idx % frame_step == 0)
                if should_sample and strategy == "adaptive":
                    gray = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (160, 90))
                    if prev_gray is not None:
                        diff = float(np.mean(cv2.absdiff(prev_gray, gray)))
                        if diff < 3.5:
                            should_sample = False
                        else:
                            prev_gray = gray
                    else:
                        prev_gray = gray

                if should_sample:
                    processed_frames += 1
                    pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
                    ts_sec = round((pos_msec / 1000.0) if pos_msec > 0 else (frame_idx / fps), 2)

                    # Resize oversized frames for bounded CPU inference
                    h, w = frame.shape[:2]
                    infer_frame = cv2.resize(frame, (1280, int(h * 1280 / w))) if w > 1280 else frame

                    out = active_detector.detect_and_estimate(
                        image_path=infer_frame,
                        source="bus_camera",
                        roi=roi,
                        output_dir=None,
                    )

                    loc = associate_frame_location(
                        frame_timestamp_sec=ts_sec,
                        telemetry_points=telemetry_pts,
                        manual_lat=manual_lat,
                        manual_lng=manual_lng,
                    )

                    valid_dets = out.valid_garbage_detections
                    raw_det_count = out.total_raw_detections
                    filtered_det_count = len(valid_dets)
                    logger.info(
                        "video_frame_inference job_id=%s frame=%d ts=%.2fs ai_status=%s raw_dets=%d filtered_dets=%d score=%s latency_ms=%.1f",
                        job_id, frame_idx, ts_sec, out.status, raw_det_count, filtered_det_count,
                        out.density_score, out.inference_time_ms,
                    )
                    if out.status in {"model_unavailable", "incompatible_classes", "failed"}:
                        ai_unavailable_errors.append(out.error_message or f"AI inference status: {out.status}")

                    if filtered_det_count > 0:
                        frames_with_detections += 1
                    detections_total += filtered_det_count

                    orig_name = f"cam_orig_{job_id}_f{frame_idx}.jpg"
                    ann_name = f"cam_obs_{job_id}_f{frame_idx}.jpg"
                    cv2.imwrite(str(evidence_output_dir / orig_name), infer_frame)

                    raw_boxes = [(d.x1, d.y1, d.x2, d.y2, d.confidence, d.class_name) for d in valid_dets]
                    vis_img = draw_roi_visualization(image=infer_frame, roi=roi, boxes=raw_boxes)
                    score_lbl = f"Density: {out.density_score if out.density_score is not None else 'N/A'}/100 ({out.severity or 'n/a'})"
                    cv2.rectangle(vis_img, (8, 8), (340, 36), (20, 40, 30), -1)
                    cv2.putText(vis_img, score_lbl, (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (212, 227, 143), 1, cv2.LINE_AA)
                    cv2.imwrite(str(evidence_output_dir / ann_name), vis_img)

                    orig_rel_path = f"/api/v1/cameras/evidence/{orig_name}"
                    ev_rel_path = f"/api/v1/cameras/evidence/{ann_name}"

                    obs = {
                        "observation_id": f"OBS-{uuid4().hex[:10].upper()}",
                        "job_id": job_id,
                        "camera_id": camera_id,
                        "frame_index": frame_idx,
                        "timestamp_sec": ts_sec,
                        "latitude": loc["latitude"],
                        "longitude": loc["longitude"],
                        "location_accuracy": loc["location_accuracy"],
                        "location_source": loc["location_source"],
                        "telemetry_timestamp": loc["telemetry_timestamp"],
                        "interpolation_method": loc["interpolation_method"],
                        "detected_classes_json": json.dumps([d.class_name for d in valid_dets]),
                        "confidence_values_json": json.dumps([round(d.confidence, 4) for d in valid_dets]),
                        "bounding_boxes_json": json.dumps([[d.x1, d.y1, d.x2, d.y2] for d in valid_dets]),
                        "density_score": out.density_score,
                        "severity": out.severity,
                        "density_breakdown": {
                            "count_ratio": out.density.count_ratio,
                            "area_ratio": out.density.area_ratio,
                            "visible_garbage_area_px": out.density.visible_garbage_area_px,
                            "roi_area_px": out.density.roi_area_px,
                            "visible_garbage_percentage": out.density.visible_garbage_percentage,
                            "estimation_mode": out.estimation_mode,
                        },
                        "evidence_rel_path": ev_rel_path,
                        "original_evidence_rel_path": orig_rel_path,
                    }
                    store.add_observation(obs)
                    observations.append(obs)

                    pct = min(85.0, 10.0 + (frame_idx / total_frames) * 75.0)
                    store.update_job(
                        job_id,
                        {
                            "progress_percentage": round(pct, 1),
                            "processed_frames": processed_frames,
                            "detections_count": detections_total,
                        },
                    )

                frame_idx += 1
        finally:
            cap.release()

        if processed_frames > 0 and len(ai_unavailable_errors) == processed_frames:
            err_msg = ai_unavailable_errors[0]
            logger.error("Video job %s failed because AI model was unavailable: %s", job_id, err_msg)
            store.update_job(
                job_id,
                {
                    "status": "failed",
                    "ai_status": "model_unavailable",
                    "processed_frames": processed_frames,
                    "frames_with_detections": 0,
                    "detections_count": 0,
                    "incidents_created": 0,
                    "error_message": err_msg,
                    "completed_at": datetime.now(timezone.utc),
                },
            )
            return store.get_job(job_id)

        store.update_job(job_id, {"status": "consolidating", "progress_percentage": 90.0})
        incidents = consolidate_observations(
            observations=observations,
            job_id=job_id,
            camera_id=camera_id,
            location_label=manual_location_label,
            report_creator=report_creator,
        )
        for inc in incidents:
            store.save_incident(inc)

        final_ai_status = "completed_with_detections" if detections_total > 0 else "completed_zero_detections"
        store.update_job(
            job_id,
            {
                "status": "completed",
                "ai_status": final_ai_status,
                "progress_percentage": 100.0,
                "processed_frames": processed_frames,
                "frames_with_detections": frames_with_detections,
                "detections_count": detections_total,
                "incidents_created": len(incidents),
                "completed_at": datetime.now(timezone.utc),
            },
        )
        return store.get_job(job_id)

    except Exception as exc:
        logger.error("Video job %s failed: %s", job_id, exc)
        store.update_job(
            job_id,
            {
                "status": "failed",
                "error_message": str(exc),
                "completed_at": datetime.now(timezone.utc),
            },
        )
        return store.get_job(job_id)
    finally:
        with _cancel_lock:
            _cancel_events.pop(job_id, None)


def launch_video_job_async(**kwargs) -> threading.Thread:
    t = threading.Thread(target=execute_video_job, kwargs=kwargs, daemon=True)
    t.start()
    return t
