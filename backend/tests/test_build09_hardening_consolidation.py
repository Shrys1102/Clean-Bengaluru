from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import time
from types import SimpleNamespace
import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.main import app, hash_password, memory_reports, memory_sessions, memory_users
from app.seeds import seed_memory_data
from app.camera.store import CameraStore, camera_store
from app.camera.auth import sign_camera_request, verify_camera_hmac
from app.camera.consolidation import consolidate_observations
from app.camera.video_service import execute_video_job
from app.cv.detector import DetectionBox, InferenceOutput
from app.cv.density import estimate_garbage_density
from app.cv.roi import get_roi_for_source
from app.rate_limit import rate_limiter

client = TestClient(app)


def _admin_headers() -> dict[str, str]:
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


def _make_avi(tmp_path: Path) -> Path:
    p = tmp_path / "hardening.avi"
    writer = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (160, 120))
    for i in range(8):
        frame = np.full((120, 160, 3), 90 + i * 5, dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return p


def test_phase2_atomic_claim_restart_recovery_timeout_and_retry(monkeypatch, tmp_path):
    headers = _admin_headers()
    store = CameraStore()
    now = datetime.now(timezone.utc)
    store.save_job({
        "job_id": "JOB-REC-1", "source_type": "uploaded_video", "camera_id": None,
        "uploaded_video_id": "VID-1", "submitted_by": None,
        "status": "processing", "progress_percentage": 45.0, "total_frames": 10,
        "processed_frames": 4, "detections_count": 1, "incidents_created": 0,
        "sampling_strategy": "fixed_time", "sample_interval_sec": 1.0,
        "retry_count": 0, "error_message": None, "created_at": now, "started_at": now, "completed_at": None,
    })

    # Restart recovery re-queues interrupted processing job
    recovered = store.recover_interrupted_jobs(max_retries=2)
    assert len(recovered) == 1
    assert store.get_job("JOB-REC-1")["status"] == "queued"
    assert store.get_job("JOB-REC-1")["retry_count"] == 1

    # Atomic claim: first succeeds, second duplicate worker fails
    assert store.claim_job("JOB-REC-1") is True
    assert store.claim_job("JOB-REC-1") is False

    # Timeout enforcement during execution
    vid_path = _make_avi(tmp_path)
    camera_store.save_job({
        "job_id": "JOB-TO-1", "source_type": "uploaded_video", "camera_id": None,
        "uploaded_video_id": "VID-TO", "submitted_by": None,
        "status": "queued", "progress_percentage": 0.0, "total_frames": 8,
        "processed_frames": 0, "detections_count": 0, "incidents_created": 0,
        "sampling_strategy": "fixed_time", "sample_interval_sec": 1.0,
        "retry_count": 0, "error_message": None, "created_at": now, "started_at": None, "completed_at": None,
    })
    res_to = execute_video_job(
        store=camera_store, job_id="JOB-TO-1", video_path=vid_path,
        evidence_output_dir=tmp_path, timeout_sec=0.0,
    )
    assert res_to["status"] == "failed"
    assert "timeout" in (res_to["error_message"] or "").lower()


def test_phase3_secret_rotation_body_integrity_concurrent_replay_and_restart(monkeypatch):
    headers = _admin_headers()
    reg = client.post("/api/v1/cameras", headers=headers, json={
        "camera_name": "BMTC Security Test Cam",
        "transport_operator": "BMTC",
        "bus_registration_number": "KA-01-SEC-01",
        "bus_identifier": "SEC-BUS-1",
        "camera_identifier": "SEC-CAM-1",
        "route_id": "500C",
        "status": "active",
    })
    assert reg.status_code == 201
    cam_id = reg.json()["camera_id"]
    old_secret = reg.json()["api_secret"]

    # 1. Body integrity: tampered body rejected
    tel_path = f"/api/v1/cameras/{cam_id}/telemetry"
    ts = str(int(time.time()))
    good_body = json.dumps({"points": [{"latitude": 12.97, "longitude": 77.59, "timestamp": "2026-12-10T10:00:00Z"}]}).encode()
    tampered_body = json.dumps({"points": [{"latitude": 13.00, "longitude": 77.59, "timestamp": "2026-12-10T10:00:00Z"}]}).encode()
    sig_good = sign_camera_request(old_secret, "POST", tel_path, ts, "nonce-body-1", good_body)
    bad_res = client.post(tel_path, content=tampered_body, headers={
        "Content-Type": "application/json",
        "X-Camera-Id": cam_id, "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": "nonce-body-1", "X-Camera-Signature": sig_good,
    })
    assert bad_res.status_code == 401

    # 2. Concurrent replay: 5 threads send identical nonce -> 1 succeeds (200), 4 fail (401)
    hb_path = f"/api/v1/cameras/{cam_id}/heartbeat"
    hb_sig = sign_camera_request(old_secret, "POST", hb_path, ts, "nonce-race-1", b"")
    def _send_hb():
        return client.post(hb_path, headers={
            "X-Camera-Id": cam_id, "X-Camera-Timestamp": ts,
            "X-Camera-Nonce": "nonce-race-1", "X-Camera-Signature": hb_sig,
        }).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(pool.map(lambda _: _send_hb(), range(5)))
    assert codes.count(200) == 1
    assert codes.count(401) == 4

    # 3. Secret rotation: old secret rejected, new secret accepted
    rot = client.post(f"/api/v1/cameras/{cam_id}/rotate-secret", headers=headers)
    assert rot.status_code == 200
    new_secret = rot.json()["api_secret"]
    assert new_secret != old_secret

    old_sig = sign_camera_request(old_secret, "POST", hb_path, ts, "nonce-old-sec", b"")
    assert client.post(hb_path, headers={
        "X-Camera-Id": cam_id, "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": "nonce-old-sec", "X-Camera-Signature": old_sig,
    }).status_code == 401

    new_sig = sign_camera_request(new_secret, "POST", hb_path, ts, "nonce-new-sec", b"")
    assert client.post(hb_path, headers={
        "X-Camera-Id": cam_id, "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": "nonce-new-sec", "X-Camera-Signature": new_sig,
    }).status_code == 200

    # 4. Disabled camera rejected (403)
    client.patch(f"/api/v1/cameras/{cam_id}", headers=headers, json={"status": "disabled"})
    dis_sig = sign_camera_request(new_secret, "POST", hb_path, ts, "nonce-dis-sec", b"")
    assert client.post(hb_path, headers={
        "X-Camera-Id": cam_id, "X-Camera-Timestamp": ts,
        "X-Camera-Nonce": "nonce-dis-sec", "X-Camera-Signature": dis_sig,
    }).status_code == 403


def test_phase5_consolidation_edge_cases():
    # Overlapping classes + noisy GPS within 15m -> merged (1 incident)
    obs_merge = [
        {"timestamp_sec": 1.0, "latitude": 12.93500, "longitude": 77.62400, "location_source": "bus_telemetry", "detected_classes_json": '["plastic","paper"]', "density_score": 40, "severity": "moderate", "evidence_rel_path": "/a.jpg"},
        {"timestamp_sec": 3.0, "latitude": 12.93505, "longitude": 77.62405, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 48, "severity": "moderate", "evidence_rel_path": "/b.jpg"},
    ]
    assert len(consolidate_observations(obs_merge, "J1", "C1", "Koramangala")) == 1

    # Conflicting classes at same spot -> kept separate (2 incidents)
    obs_conflict = [
        {"timestamp_sec": 1.0, "latitude": 12.9350, "longitude": 77.6240, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 40, "severity": "moderate", "evidence_rel_path": "/a.jpg"},
        {"timestamp_sec": 2.0, "latitude": 12.9350, "longitude": 77.6240, "location_source": "bus_telemetry", "detected_classes_json": '["biological"]', "density_score": 45, "severity": "moderate", "evidence_rel_path": "/b.jpg"},
    ]
    assert len(consolidate_observations(obs_conflict, "J2", "C1", "Koramangala")) == 2

    # Longer time gap (> 6s) -> kept separate (2 incidents)
    obs_gap = [
        {"timestamp_sec": 1.0, "latitude": 12.9350, "longitude": 77.6240, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 40, "severity": "moderate", "evidence_rel_path": "/a.jpg"},
        {"timestamp_sec": 12.0, "latitude": 12.9350, "longitude": 77.6240, "location_source": "bus_telemetry", "detected_classes_json": '["plastic"]', "density_score": 50, "severity": "moderate", "evidence_rel_path": "/b.jpg"},
    ]
    assert len(consolidate_observations(obs_gap, "J3", "C1", "Koramangala")) == 2

    # Missing GPS -> preserved as unlocated incident
    obs_unloc = [
        {"timestamp_sec": 1.0, "latitude": None, "longitude": None, "location_source": "unlocated", "detected_classes_json": '["metal"]', "density_score": 30, "severity": "low", "evidence_rel_path": "/u.jpg"},
    ]
    res_unloc = consolidate_observations(obs_unloc, "J4", "C1", "Unlocated Corridor")
    assert len(res_unloc) == 1
    assert res_unloc[0]["location_source"] == "unlocated"
    assert res_unloc[0]["latitude"] is None
