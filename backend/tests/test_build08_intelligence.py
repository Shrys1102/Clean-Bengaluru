from __future__ import annotations
from fastapi.testclient import TestClient

from app.main import app, hash_password, memory_reports, memory_sessions, memory_users
from app.seeds import seed_memory_data
from app.intelligence.router import intelligence_store
from app.rate_limit import rate_limiter

client = TestClient(app)


def _admin_headers() -> dict[str, str]:
    rate_limiter.reset()
    memory_users.clear()
    memory_sessions.clear()
    memory_reports.clear()
    intelligence_store.reset_memory()
    seed_memory_data(memory_users, memory_reports, hash_password)
    res = client.post("/api/v1/auth/admin-login", json={
        "email": "admin@cleanbengaluru.in",
        "password": "Admin@CleanBlr2026",
    })
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_calibration_dedup_prediction_and_active_learning():
    headers = _admin_headers()

    # 1. Camera calibration (valid homography vs singular rejected)
    bad_cal = client.post("/api/v1/intelligence/calibrations", headers=headers, json={
        "camera_id": "CAM-1",
        "mounting_height_m": 2.4,
        "tilt_deg": 18.0,
        "homography_matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 0]],  # singular
    })
    assert bad_cal.status_code == 422

    ok_cal = client.post("/api/v1/intelligence/calibrations", headers=headers, json={
        "camera_id": "CAM-1",
        "mounting_height_m": 2.4,
        "tilt_deg": 18.0,
        "homography_matrix": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
    })
    assert ok_cal.status_code == 201
    assert ok_cal.json()["is_calibrated"] is True
    assert ok_cal.json()["version"] == 1

    # 2. Explainable duplicate check on two seeded reports
    dup = client.post("/api/v1/intelligence/dedup/explain", headers=headers, json={
        "case_id_a": "CB-2026-01482",
        "case_id_b": "CB-2026-01477",
    })
    assert dup.status_code == 200
    assert dup.json()["is_duplicate"] is False
    assert len(dup.json()["reasons"]) >= 1

    # 3. Experimental accumulation prediction
    pred = client.get("/api/v1/intelligence/predictions/accumulation", headers=headers)
    assert pred.status_code == 200
    assert pred.json()["experimental"] is True
    assert pred.json()["total_reports_analyzed"] >= 1

    # 4. Active learning human-in-the-loop review & export
    ann = client.post("/api/v1/intelligence/annotations/CB-2026-01482", headers=headers, json={
        "decision": "correct_class",
        "corrected_class": "plastic",
        "validated_severity": "moderate",
        "notes": "Confirmed roadside plastic bags",
    })
    assert ann.status_code == 201

    exp = client.get("/api/v1/intelligence/annotations/export", headers=headers)
    assert exp.status_code == 200
    assert exp.json()["count"] == 1
    assert exp.json()["items"][0]["corrected_class"] == "plastic"
