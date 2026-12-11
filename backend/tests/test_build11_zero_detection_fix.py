from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import cv2
import numpy as np

from app.camera.store import CameraStore
from app.camera.video_service import execute_video_job
from app.cv.detector import DetectionBox, GarbageDetector, InferenceOutput
from app.cv.density import estimate_garbage_density
from app.cv.roi import get_roi_for_source


def _make_video(tmp_path: Path) -> Path:
    p = tmp_path / "sample.avi"
    writer = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (160, 120))
    for _ in range(8):
        writer.write(np.full((120, 160, 3), 100, dtype=np.uint8))
    writer.release()
    return p


def _new_job(store: CameraStore, job_id: str) -> None:
    now = datetime.now(timezone.utc)
    store.save_job({
        "job_id": job_id, "source_type": "uploaded_video", "camera_id": None,
        "uploaded_video_id": "VID-1", "submitted_by": None,
        "status": "queued", "progress_percentage": 0.0, "total_frames": 8,
        "processed_frames": 0, "detections_count": 0, "incidents_created": 0,
        "sampling_strategy": "fixed_time", "sample_interval_sec": 1.0,
        "error_message": None, "created_at": now, "started_at": None, "completed_at": None,
    })


def test_relative_repo_model_path_resolves_from_backend_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(Path(__file__).resolve().parents[1])  # cwd = backend/
    det = GarbageDetector(model_path="backend/models/yolov8s-garbage-detection.pt")
    assert Path(det.model_path).is_file()


def test_video_job_fails_when_ai_model_unavailable(tmp_path):
    store = CameraStore()
    _new_job(store, "JOB-UNAVAIL")
    vid = _make_video(tmp_path)
    roi = get_roi_for_source("bus_camera")
    unavail_density = estimate_garbage_density([], roi, 160, 120, inference_status="model_unavailable", error_message="Model missing")
    unavail_out = InferenceOutput(
        status="model_unavailable", model_id="unconfigured", model_type="none",
        model_path=None, detected_classes=[], valid_garbage_detections=[],
        other_detections=[], density=unavail_density, annotated_image_rel_path=None,
        inference_time_ms=1.0, error_message="Model missing",
    )
    fake_det = SimpleNamespace(detect_and_estimate=lambda **kwargs: unavail_out)
    res = execute_video_job(store=store, job_id="JOB-UNAVAIL", video_path=vid, evidence_output_dir=tmp_path, detector=fake_det)
    assert res["status"] == "failed"
    assert res["ai_status"] == "model_unavailable"
    assert "Model missing" in res["error_message"]


def test_video_job_distinguishes_zero_detections_from_detections(tmp_path):
    store = CameraStore()
    _new_job(store, "JOB-ZERO")
    vid = _make_video(tmp_path)
    roi = get_roi_for_source("bus_camera")
    zero_density = estimate_garbage_density([], roi, 160, 120)
    zero_out = InferenceOutput(
        status="no_detections", model_id="yolov8s-garbage-detection", model_type="ultralytics_yolo",
        model_path=None, detected_classes=[], valid_garbage_detections=[],
        other_detections=[], density=zero_density, annotated_image_rel_path=None,
        inference_time_ms=5.0,
    )
    res_zero = execute_video_job(
        store=store, job_id="JOB-ZERO", video_path=vid, evidence_output_dir=tmp_path,
        detector=SimpleNamespace(detect_and_estimate=lambda **kwargs: zero_out),
    )
    assert res_zero["status"] == "completed"
    assert res_zero["ai_status"] == "completed_zero_detections"
    assert res_zero["frames_with_detections"] == 0

    _new_job(store, "JOB-POS")
    det_box = DetectionBox(x1=20, y1=60, x2=100, y2=110, confidence=0.75, class_id=4, class_name="plastic")
    pos_density = estimate_garbage_density([(20, 60, 100, 110, 0.75, "plastic")], roi, 160, 120)
    pos_out = InferenceOutput(
        status="completed", model_id="yolov8s-garbage-detection", model_type="ultralytics_yolo",
        model_path=None, detected_classes=["plastic"], valid_garbage_detections=[det_box],
        other_detections=[], density=pos_density, annotated_image_rel_path=None,
        inference_time_ms=8.0,
    )
    res_pos = execute_video_job(
        store=store, job_id="JOB-POS", video_path=vid, evidence_output_dir=tmp_path,
        detector=SimpleNamespace(detect_and_estimate=lambda **kwargs: pos_out),
    )
    assert res_pos["status"] == "completed"
    assert res_pos["ai_status"] == "completed_with_detections"
    assert res_pos["frames_with_detections"] >= 1
    assert res_pos["detections_count"] >= 1
