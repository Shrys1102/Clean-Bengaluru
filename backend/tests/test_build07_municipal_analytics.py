from __future__ import annotations
import io
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app, hash_password, memory_reports, memory_sessions, memory_users
from app.seeds import seed_memory_data
from app.municipal.router import municipal_store
from app.rate_limit import rate_limiter

client = TestClient(app)


def _admin_headers() -> dict[str, str]:
    rate_limiter.reset()
    memory_users.clear()
    memory_sessions.clear()
    memory_reports.clear()
    municipal_store.reset_memory()
    seed_memory_data(memory_users, memory_reports, hash_password)
    res = client.post("/api/v1/auth/admin-login", json={
        "email": "admin@cleanbengaluru.in",
        "password": "Admin@CleanBlr2026",
    })
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_ward_team_assignment_cleanup_verification_and_analytics():
    headers = _admin_headers()

    # Create ward & team
    w = client.post("/api/v1/municipal/wards", headers=headers, json={
        "ward_id": "WARD-151", "ward_name": "Koramangala", "zone_name": "South",
    })
    assert w.status_code == 201

    t = client.post("/api/v1/municipal/teams", headers=headers, json={
        "team_name": "Koramangala Rapid Squad", "ward_id": "WARD-151", "supervisor_name": "Ramesh K",
    })
    assert t.status_code == 201
    team_id = t.json()["team_id"]

    # Assign seeded report CB-2026-01482
    asn = client.post("/api/v1/municipal/reports/CB-2026-01482/assign", headers=headers, json={
        "team_id": team_id, "priority": "high", "officer_notes": "Dispatch morning truck",
    })
    assert asn.status_code == 200
    assert asn.json()["status"] == "assigned"

    # Upload after-cleanup photo -> MUST NOT auto-resolve
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(40, 180, 90)).save(buf, format="JPEG")
    cl = client.post(
        "/api/v1/municipal/reports/CB-2026-01482/cleanup-evidence",
        headers=headers,
        data={"cleanup_notes": "Swept and bagged"},
        files={"after_photo": ("after.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert cl.status_code == 201
    assert cl.json()["report_status"] == "in_progress"
    assert cl.json()["verification"]["verified_status"] == "awaiting_verification"

    # Authorized verification approves -> now resolved
    ver = client.post("/api/v1/municipal/reports/CB-2026-01482/verify-cleanup", headers=headers, json={
        "decision": "approve", "note": "Verified clean",
    })
    assert ver.status_code == 200
    assert ver.json()["status"] == "resolved"

    # Live stats & analytics
    st = client.get("/api/v1/stats")
    assert st.status_code == 200
    assert st.json()["total_reports"] >= 1

    an = client.get("/api/v1/analytics/summary", headers=headers)
    assert an.status_code == 200
    assert "by_severity" in an.json()
    assert "by_team" in an.json()
    assert team_id in an.json()["by_team"]

    # CSV export
    csv_res = client.get("/api/v1/analytics/export.csv", headers=headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "CB-2026-01482" in csv_res.text
