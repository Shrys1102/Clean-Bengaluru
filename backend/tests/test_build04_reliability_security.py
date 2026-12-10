from __future__ import annotations
import io
from pathlib import Path
from types import SimpleNamespace
from fractions import Fraction
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app, memory_reports, memory_sessions, memory_users
from app.rate_limit import rate_limiter

client = TestClient(app)


def _make_jpeg_with_exif_gps() -> bytes:
    """Create a valid JPEG containing EXIF Make, Model, and GPSInfo tags."""
    img = Image.new("RGB", (64, 64), color=(120, 140, 160))
    exif = Image.Exif()
    exif[271] = "TestPhoneMaker"   # Make
    exif[272] = "PixelTest99"      # Model
    # GPSInfo IFD (tag 34853)
    exif[34853] = {
        1: "N",
        2: (Fraction(12, 1), Fraction(58, 1), Fraction(1776, 100)),   # 12.9716 N
        3: "E",
        4: (Fraction(77, 1), Fraction(35, 1), Fraction(4056, 100)),   # 77.5946 E
    }
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_mysql_migrations_are_mysql84_compatible_and_have_parity():
    repo_root = Path(__file__).resolve().parents[2]
    mysql_dir = repo_root / "database" / "mysql"
    sql_002 = (mysql_dir / "002_ai_inference_metadata.sql").read_text(encoding="utf-8")
    sql_003 = (mysql_dir / "003_geospatial_metadata.sql").read_text(encoding="utf-8")
    sql_004 = (mysql_dir / "004_ai_diagnostics_and_schema_parity.sql").read_text(encoding="utf-8")

    for name, content in [("002", sql_002), ("003", sql_003), ("004", sql_004)]:
        assert "ADD COLUMN IF NOT EXISTS" not in content.upper(), f"{name} contains MariaDB-only ADD COLUMN IF NOT EXISTS"
        assert "CREATE INDEX IF NOT EXISTS" not in content.upper(), f"{name} contains MariaDB-only CREATE INDEX IF NOT EXISTS"
        assert "INFORMATION_SCHEMA" in content.upper(), f"{name} must use INFORMATION_SCHEMA conditional DDL"

    for col in ["ai_estimation_mode", "ai_class_counts", "ai_visible_area_pct", "ai_warning"]:
        assert col in sql_004, f"Missing AI parity column {col} in 004 migration"


def test_nginx_csp_allows_osm_tiles_and_blob_evidence():
    repo_root = Path(__file__).resolve().parents[2]
    nginx_conf = (repo_root / "infra" / "nginx.conf").read_text(encoding="utf-8")
    assert "https://*.tile.openstreetmap.org" in nginx_conf
    assert "blob:" in nginx_conf


def test_exif_gps_extracted_then_stripped_from_stored_evidence(monkeypatch, tmp_path):
    rate_limiter.reset()
    memory_users.clear()
    memory_sessions.clear()
    memory_reports.clear()

    # Ensure upload goes to tmp_path and detector is mocked cleanly
    import app.main as main_mod
    monkeypatch.setattr(main_mod, "UPLOAD_ROOT", tmp_path)
    fake_density = SimpleNamespace(density_score=15, severity="low")
    fake_out = SimpleNamespace(
        density=fake_density,
        status="completed",
        model_id="mock-yolo",
        valid_garbage_detections=[],
        error_message=None,
        estimation_mode="bounding_box_union",
        class_counts={},
        visible_garbage_percentage=1.2,
        warning_messages=[],
    )
    fake_detector = SimpleNamespace(
        model=object(),
        has_garbage_classes=True,
        scene_validator=None,
        model_id="mock-yolo",
        detect_and_estimate=lambda **kwargs: fake_out,
    )
    monkeypatch.setattr(main_mod, "get_detector", lambda: fake_detector)

    reg = client.post("/api/v1/auth/register", json={
        "full_name": "Privacy Tester",
        "email": "privacy.test@example.com",
        "password": "StrongPassword123!",
    })
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    raw_jpeg = _make_jpeg_with_exif_gps()
    res = client.post(
        "/api/v1/reports",
        headers={"Authorization": f"Bearer {token}"},
        data={"location": "MG Road, Bengaluru", "category": "roadside_garbage"},
        files={"photo": ("street.jpg", raw_jpeg, "image/jpeg")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["location_source"] == "image_exif"
    assert abs(body["latitude"] - 12.9716) < 0.01
    assert abs(body["longitude"] - 77.5946) < 0.01

    ev = client.get(
        f"/api/v1/reports/{body['case_id']}/evidence",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ev.status_code == 200
    with Image.open(io.BytesIO(ev.content)) as saved_img:
        saved_exif = saved_img.getexif()
        assert len(saved_exif) == 0, f"Expected EXIF to be stripped, found keys: {list(saved_exif.keys())}"
        assert 34853 not in saved_exif
        assert 271 not in saved_exif
        assert 272 not in saved_exif


def test_httponly_cookie_auth_and_logout():
    rate_limiter.reset()
    memory_users.clear()
    memory_sessions.clear()

    reg = client.post("/api/v1/auth/register", json={
        "full_name": "Cookie User",
        "email": "cookie.user@example.com",
        "password": "StrongPassword123!",
    })
    assert reg.status_code == 201
    assert "cb_session" in reg.cookies

    me_res = client.get("/api/v1/me")
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "cookie.user@example.com"

    out_res = client.post("/api/v1/auth/logout")
    assert out_res.status_code == 200

    me_after = client.get("/api/v1/me")
    assert me_after.status_code == 401


def test_upload_rate_limiting_enforced(monkeypatch):
    rate_limiter.reset()
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_PUBLIC_REPORT", "2")
    try:
        for _ in range(2):
            r = client.post(
                "/api/v1/reports",
                data={"location": "Indiranagar 100ft Rd", "category": "roadside_garbage"},
            )
            assert r.status_code == 201
        r3 = client.post(
            "/api/v1/reports",
            data={"location": "Indiranagar 100ft Rd", "category": "roadside_garbage"},
        )
        assert r3.status_code == 429
    finally:
        rate_limiter.reset()


def test_ready_returns_503_when_primary_model_unavailable(monkeypatch):
    import app.main as main_mod
    unavailable_detector = SimpleNamespace(
        model=None,
        has_garbage_classes=False,
        scene_validator=None,
        model_id="unconfigured",
    )
    monkeypatch.setattr(main_mod, "get_detector", lambda: unavailable_detector)
    res = client.get("/ready")
    assert res.status_code == 503
    data = res.json()
    assert data["status"] == "not_ready"
    assert data["ai_models"]["primary_loaded"] is False
