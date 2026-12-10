from __future__ import annotations
from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import time
from types import SimpleNamespace
import cv2
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app, hash_password, memory_reports, memory_sessions, memory_users
from app.seeds import seed_memory_data
from app.camera.store import camera_store
from app.camera.auth import sign_camera_request
from app.camera.telemetry import associate_frame_location, validate_telemetry_point
from app.camera.consolidation import consolidate_observations
from app.camera.video_service import execute_video_job, validate_video_container
from app.cv.detector import DetectionBox, InferenceOutput
from app.cv.density import estimate_garbage_density
from app.cv.roi import get_roi_for_source
from app.rate_limit import rate_limiter

client = TestClient(app)


def _setup_admin() -> dict[str, str]:
    rate_limiter.reset()
    memory_users.clear()
    memory_sessions.clear()
    memory_reports.clear()
    camera_store.reset_memory()
    seed_memory_data(memory_users, memory_reports, hash_password)
    res = client.post("/api/v1/auth/admin-login", json={
        "email": "admin@cleanbengaluru.in",
        "password": "Admin@CleanBlr2026",
    })
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _make_avi_video_bytes(tmp_path: Path, num_frames: int = 12, fps: float = 4.0) -> bytes:
    p = tmp_path / "sample_bus.avi"
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(p), fourcc, fps, (160, 120))
    for i in range(num_frames):
        frame = np.full((120, 160, 3), 80 + (i * 5) % 100, dtype=np.uint8)
        cv2.rectangle(frame, (40, 50), (110, 100), (30, 180, 220), -1)
        writer.write(frame)
    writer.release()
    return p.read_bytes()


def test_camera_registry_rbac_and_secret_non_exposure():
    headers = _setup_admin()

    # Unauthenticated blocked (use fresh client without admin cookie)
    anon_client = TestClient(app)
    assert anon_client.get("/api/v1/cameras").status_code == 401

    # Citizen blocked
    cit = anon_client.post("/api/v1/auth/login", json={"email": "saksham@example.com", "password": "StrongPassword123!"})
    cit_h = {"Authorization": f"Bearer {cit.json()['access_token']}"}
    assert anon_client.get("/api/v1/cameras", headers=cit_h).status_code == 403

    # Admin registers BMTC camera
    reg = client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "camera_name": "BMTC 500D Curb Cam",
            "transport_operator": "BMTC",
            "bus_registration_number": "KA-01-F-9988",
            "bus_identifier": "BUS-500D-12",
            "camera_identifier": "CAM-LEFT-01",
            "route_id": "500D",
            "route_name": "Silk Board - Hebbal",
            "status": "active",
        },
    )
    assert reg.status_code == 201
    cam = reg.json()
    assert cam["camera_id"].startswith("CAM-")
    assert "api_secret" in cam and len(cam["api_secret"]) >= 32
    assert "secret_hash" not in cam and "secret_encrypted" not in cam

    # Subsequent GET never exposes secret
    detail = client.get(f"/api/v1/cameras/{cam['camera_id']}", headers=headers)
    assert detail.status_code == 200
    assert "api_secret" not in detail.json()["camera"]
    assert "secret_encrypted" not in detail.json()["camera"]

    # Disable camera
    upd = client.patch(f"/api/v1/cameras/{cam['camera_id']}", headers=headers, json={"status": "disabled"})
    assert upd.status_code == 200
    assert upd.json()["camera"]["status"] == "disabled"


def test_camera_hmac_auth_timestamp_and_replay_protection():
    headers = _setup_admin()
    reg = client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "camera_name": "KSRTC Airport Cam",
            "transport_operator": "KSRTC",
            "bus_registration_number": "KA-57-F-1122",
            "bus_identifier": "KSRTC-09",
            "camera_identifier": "CAM-FRONT-02",
            "route_id": "KIA-7",
            "status": "active",
        },
    )
    cam_id = reg.json()["camera_id"]
    secret = reg.json()["api_secret"]
    path = f"/api/v1/cameras/{cam_id}/heartbeat"
    ts = str(int(time.time()))
    nonce = "nonce-unique-001"
    sig = sign_camera_request(secret, "POST", path, ts, nonce, b"")

    # 1. Valid HMAC succeeds
    ok_res = client.post(path, headers={
        "X-Camera-Id": cam_id,
        "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": nonce,
        "X-Camera-Signature": sig,
    })
    assert ok_res.status_code == 200

    # 2. Replay same nonce fails
    replay_res = client.post(path, headers={
        "X-Camera-Id": cam_id,
        "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": nonce,
        "X-Camera-Signature": sig,
    })
    assert replay_res.status_code == 401

    # 3. Invalid signature fails
    bad_sig = client.post(path, headers={
        "X-Camera-Id": cam_id,
        "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": "nonce-002",
        "X-Camera-Signature": "0" * 64,
    })
    assert bad_sig.status_code == 401

    # 4. Expired timestamp fails
    old_ts = str(int(time.time()) - 900)
    old_sig = sign_camera_request(secret, "POST", path, old_ts, "nonce-003", b"")
    exp_res = client.post(path, headers={
        "X-Camera-Id": cam_id,
        "X-Camera-Timestamp": old_ts,
        "X-Camera-Nonce": "nonce-003",
        "X-Camera-Signature": old_sig,
    })
    assert exp_res.status_code == 401


def test_gps_telemetry_validation_interpolation_and_unlocated_safety():
    ok, _ = validate_telemetry_point({
        "latitude": 12.9716, "longitude": 77.5946, "accuracy": 8.0, "speed": 25.0,
        "heading": 90.0, "telemetry_timestamp": "2026-12-10T10:00:00Z",
    })
    assert ok is True

    bad_acc, _ = validate_telemetry_point({
        "latitude": 12.9716, "longitude": 77.5946, "accuracy": 350.0,
        "telemetry_timestamp": "2026-12-10T10:00:00Z",
    })
    assert bad_acc is False

    bad_coord, _ = validate_telemetry_point({
        "latitude": 99.0, "longitude": 77.5946,
        "telemetry_timestamp": "2026-12-10T10:00:00Z",
    })
    assert bad_coord is False

    # Linear interpolation between t=0 and t=10
    pts = [
        {"latitude": 12.9300, "longitude": 77.6200, "accuracy": 5.0, "telemetry_timestamp": 1000.0},
        {"latitude": 12.9310, "longitude": 77.6220, "accuracy": 5.0, "telemetry_timestamp": 1010.0},
    ]
    loc = associate_frame_location(frame_timestamp_sec=5.0, telemetry_points=pts, video_start_epoch=1000.0)
    assert loc["location_source"] == "bus_telemetry"
    assert loc["interpolation_method"] == "linear"
    assert abs(loc["latitude"] - 12.9305) < 1e-5
    assert abs(loc["longitude"] - 77.6210) < 1e-5

    # Missing telemetry & no manual coords -> strictly unlocated (never Bengaluru center!)
    unloc = associate_frame_location(frame_timestamp_sec=5.0, telemetry_points=[])
    assert unloc["location_source"] == "unlocated"
    assert unloc["latitude"] is None and unloc["longitude"] is None


def test_conservative_incident_consolidation_merges_same_pile_and_separates_distinct():
    obs = [
        # Cluster 1: 2 sightings 1s apart at same location
        {"timestamp_sec": 1.0, "latitude": 12.9350, "longitude": 77.6240, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 40, "severity": "moderate", "evidence_rel_path": "/ev1.jpg"},
        {"timestamp_sec": 2.0, "latitude": 12.9351, "longitude": 77.6240, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 52, "severity": "moderate", "evidence_rel_path": "/ev2.jpg"},
        # Cluster 2: > 100m away (same timestamp window, different location -> must NOT merge!)
        {"timestamp_sec": 3.0, "latitude": 12.9370, "longitude": 77.6260, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 65, "severity": "high", "evidence_rel_path": "/ev3.jpg"},
    ]
    incidents = consolidate_observations(obs, job_id="JOB-1", camera_id="CAM-1", location_label="Koramangala")
    assert len(incidents) == 2
    assert incidents[0]["observation_count"] == 2
    assert incidents[0]["max_density"] == 52
    assert incidents[1]["observation_count"] == 1
    assert incidents[1]["max_density"] == 65


def test_video_validation_and_end_to_end_job_to_report_and_hotspot(monkeypatch, tmp_path):
    headers = _setup_admin()

    # Invalid signature rejected
    ok_bad, _ = validate_video_container(b"NOT_A_VIDEO_FILE_DATA", "fake.mp4")
    assert ok_bad is False

    # Register simulated camera
    cam_res = client.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "camera_name": "Simulated Test Bus Cam",
            "transport_operator": "TEST_DEMO",
            "bus_registration_number": "KA-01-SIM-01",
            "bus_identifier": "SIM-BUS-1",
            "camera_identifier": "SIM-CAM-1",
            "route_id": "SIM-500",
            "status": "simulated",
        },
    )
    cam_id = cam_res.json()["camera_id"]

    # Mock detector inside video_service so test works even if host blocks torch_python.dll
    import app.camera.video_service as vs_mod
    roi = get_roi_for_source("bus_camera")
    det_box = DetectionBox(x1=20, y1=60, x2=100, y2=110, confidence=0.82, class_id=4, class_name="plastic")
    density = estimate_garbage_density([(20, 60, 100, 110, 0.82, "plastic")], roi, 160, 120)
    fake_out = InferenceOutput(
        status="completed",
        model_id="yolov8s-garbage-detection",
        model_type="ultralytics_yolo",
        model_path=None,
        detected_classes=["plastic"],
        valid_garbage_detections=[det_box],
        other_detections=[],
        density=density,
        annotated_image_rel_path=None,
        inference_time_ms=15.0,
    )
    fake_det = SimpleNamespace(detect_and_estimate=lambda **kwargs: fake_out)
    monkeypatch.setattr(vs_mod, "get_detector", lambda: fake_det)

    avi_bytes = _make_avi_video_bytes(tmp_path, num_frames=8, fps=4.0)
    upload_res = client.post(
        "/api/v1/videos/upload",
        headers=headers,
        data={
            "camera_id": cam_id,
            "sampling_strategy": "fixed_time",
            "sample_interval_sec": "1.0",
            "location_label": "Silk Board Flyover Corridor",
            "latitude": "12.9177",
            "longitude": "77.6238",
            "run_sync": "true",
        },
        files={"video": ("corridor.avi", io.BytesIO(avi_bytes), "video/x-msvideo")},
    )
    assert upload_res.status_code == 202
    job = upload_res.json()["job"]
    assert job["status"] == "completed"
    assert job["progress_percentage"] == 100.0
    assert job["processed_frames"] >= 2
    assert job["incidents_created"] >= 1

    # Verify job details + observations + incidents
    job_detail = client.get(f"/api/v1/videos/jobs/{job['job_id']}", headers=headers)
    assert job_detail.status_code == 200
    assert len(job_detail.json()["observations"]) >= 2
    inc = job_detail.json()["incidents"][0]
    assert inc["case_id"].startswith("CB-CAM-")

    # Verify bus_camera report exists and is NOT citizen
    rep_res = client.get(f"/api/v1/reports/{inc['case_id']}", headers=headers)
    assert rep_res.status_code == 200
    assert rep_res.json()["report"]["source"] == "bus_camera"

    # Verify located incident appears in hotspots
    hsp_res = client.get("/api/v1/hotspots")
    assert hsp_res.status_code == 200
    all_case_ids = [r["case_id"] for spot in hsp_res.json()["items"] for r in spot["reports"]]
    assert inc["case_id"] in all_case_ids

    # Verify fleet overview reflects real data
    ov_res = client.get("/api/v1/cameras/overview", headers=headers)
    assert ov_res.status_code == 200
    assert ov_res.json()["total_cameras"] == 1
    assert ov_res.json()["simulated_cameras"] == 1
    assert ov_res.json()["total_videos_processed"] == 1
    assert ov_res.json()["incidents_generated"] >= 1
