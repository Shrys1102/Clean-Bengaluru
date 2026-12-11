from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import cv2
import numpy as np

from app.camera.store import CameraStore
from app.camera.telemetry import associate_frame_location, validate_telemetry_point
from app.camera.video_service import execute_video_job
from app.cv.density import DensityConfig, determine_severity, estimate_garbage_density
from app.cv.detector import DetectionBox, GarbageDetector, InferenceOutput
from app.cv.roi import box_intersects_roi, get_roi_for_source


def test_density_truth_zero_one_multiple_overlapping_and_outside_roi():
    roi = get_roi_for_source("bus_camera")  # y >= 0.40 -> 497664 px on 1280x720
    w, h = 1280, 720
    cfg = DensityConfig()

    # 1. Zero detections -> score 0, low
    z = estimate_garbage_density([], roi, w, h, cfg)
    assert z.density_score == 0 and z.severity == "low"

    # 2. One full-ROI box -> count_ratio=0.1, area_ratio=1.0 -> round(100*(0.04+0.60)) = 64
    one_full = estimate_garbage_density([(0, 0, 1280, 720, 0.75, "plastic")], roi, w, h, cfg)
    assert one_full.count_ratio == 0.1
    assert one_full.area_ratio == 1.0
    assert one_full.density_score == 64
    assert one_full.severity == "high"

    # 3. Multiple detections (2 non-overlapping boxes inside ROI)
    two_boxes = estimate_garbage_density([
        (100, 400, 300, 600, 0.80, "plastic"),
        (400, 400, 600, 600, 0.70, "paper"),
    ], roi, w, h, cfg)
    assert two_boxes.eligible_count == 2
    assert two_boxes.count_ratio == 0.2
    assert two_boxes.density_score > 8

    # 4. Overlapping boxes -> union area must NOT double-count identical box
    dup_box = estimate_garbage_density([
        (100, 400, 300, 600, 0.80, "plastic"),
        (100, 400, 300, 600, 0.75, "plastic"),
    ], roi, w, h, cfg)
    single_box = estimate_garbage_density([(100, 400, 300, 600, 0.80, "plastic")], roi, w, h, cfg)
    assert dup_box.visible_garbage_area_px == single_box.visible_garbage_area_px

    # 5. Box completely outside bus_camera ROI (y < 0.40 * 720 = 288)
    intersects, area = box_intersects_roi((100, 10, 300, 200), roi, w, h)
    assert intersects is False and area == 0.0

    # 6. Changing coverage increases score monotonically
    small = estimate_garbage_density([(100, 500, 150, 550, 0.8, "plastic")], roi, w, h, cfg)
    large = estimate_garbage_density([(100, 400, 900, 700, 0.8, "plastic")], roi, w, h, cfg)
    assert large.density_score > small.density_score

    # 7. Low-confidence detection (< 0.25) excluded
    low_conf = estimate_garbage_density([(100, 400, 500, 600, 0.15, "plastic")], roi, w, h, cfg)
    assert low_conf.eligible_count == 0 and low_conf.density_score == 0


def test_severity_boundaries_and_incorrect_class_mapping():
    cfg = DensityConfig()
    assert determine_severity(0, cfg) == "low"
    assert determine_severity(34, cfg) == "low"
    assert determine_severity(35, cfg) == "moderate"
    assert determine_severity(59, cfg) == "moderate"
    assert determine_severity(60, cfg) == "high"
    assert determine_severity(79, cfg) == "high"
    assert determine_severity(80, cfg) == "critical"
    assert determine_severity(100, cfg) == "critical"

    # Incorrect class mapping (non-garbage class list) marks incompatible_classes
    det = GarbageDetector(model_path=None, garbage_classes={"nonexistent_class"})
    assert det.map_class_id(999) == "unknown_999"


def test_gps_missing_and_invalid_coordinates():
    ok_bad, _ = validate_telemetry_point({"latitude": 120.0, "longitude": 77.5, "telemetry_timestamp": "2026-12-10T10:00:00Z"})
    assert ok_bad is False
    unloc = associate_frame_location(2.0, [])
    assert unloc["location_source"] == "unlocated"
    assert unloc["latitude"] is None and unloc["longitude"] is None


def test_video_job_persists_original_annotated_and_density_breakdown(tmp_path):
    vpath = tmp_path / "test.avi"
    w = cv2.VideoWriter(str(vpath), cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (320, 240))
    for _ in range(4):
        w.write(np.full((240, 320, 3), 110, dtype=np.uint8))
    w.release()

    store = CameraStore()
    now = datetime.now(timezone.utc)
    store.save_job({
        "job_id": "JOB-TRUTH-1", "source_type": "uploaded_video", "camera_id": None,
        "uploaded_video_id": "VID-T1", "submitted_by": None,
        "status": "queued", "progress_percentage": 0.0, "total_frames": 4,
        "processed_frames": 0, "detections_count": 0, "incidents_created": 0,
        "sampling_strategy": "fixed_time", "sample_interval_sec": 1.0,
        "error_message": None, "created_at": now, "started_at": None, "completed_at": None,
    })

    roi = get_roi_for_source("bus_camera")
    det_box = DetectionBox(x1=0, y1=0, x2=320, y2=240, confidence=0.80, class_id=4, class_name="plastic")
    density = estimate_garbage_density([(0, 0, 320, 240, 0.80, "plastic")], roi, 320, 240)
    fake_out = InferenceOutput(
        status="completed", model_id="yolov8s-garbage-detection", model_type="ultralytics_yolo",
        model_path=None, detected_classes=["plastic"], valid_garbage_detections=[det_box],
        other_detections=[], density=density, annotated_image_rel_path=None, inference_time_ms=10.0,
    )
    res = execute_video_job(
        store=store, job_id="JOB-TRUTH-1", video_path=vpath, evidence_output_dir=tmp_path,
        detector=SimpleNamespace(detect_and_estimate=lambda **kwargs: fake_out),
    )
    assert res["status"] == "completed"
    obs = store.get_observations("JOB-TRUTH-1")[0]
    assert obs["density_score"] == 64
    assert obs["density_breakdown"]["count_ratio"] == 0.1
    assert obs["density_breakdown"]["area_ratio"] == 1.0
    assert (tmp_path / Path(obs["evidence_rel_path"]).name).is_file()
    assert (tmp_path / Path(obs["original_evidence_rel_path"]).name).is_file()
