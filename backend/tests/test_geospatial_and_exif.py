import io
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from PIL import Image, ExifTags

from app import main
from app.cv.exif_extractor import extract_image_exif_gps, _convert_dms_to_decimal
from app.geo.hotspots import (
    haversine_distance_meters,
    is_valid_coordinate,
    cluster_geospatial_reports
)

client = TestClient(main.app)

def create_synthetic_jpeg_with_exif(lat: float, lng: float) -> bytes:
    """Helper to create a minimal in-memory JPEG with EXIF GPS tags."""
    img = Image.new("RGB", (64, 64), color=(34, 139, 34))
    exif = img.getexif()
    gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)

    # Convert decimal lat to DMS
    lat_deg = int(abs(lat))
    lat_min = int((abs(lat) - lat_deg) * 60)
    lat_sec = round(((abs(lat) - lat_deg) * 60 - lat_min) * 60, 4)
    gps_ifd[1] = "N" if lat >= 0 else "S"
    gps_ifd[2] = (lat_deg, lat_min, lat_sec)

    # Convert decimal lng to DMS
    lng_deg = int(abs(lng))
    lng_min = int((abs(lng) - lng_deg) * 60)
    lng_sec = round(((abs(lng) - lng_deg) * 60 - lng_min) * 60, 4)
    gps_ifd[3] = "E" if lng >= 0 else "W"
    gps_ifd[4] = (lng_deg, lng_min, lng_sec)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_haversine_distance_calculation():
    # MG Road (12.9756, 77.6066) to Brigade Road (12.9716, 77.6070) ~ 445m
    dist = haversine_distance_meters(12.9756, 77.6066, 12.9716, 77.6070)
    assert 400 < dist < 500

    # Same location distance should be 0
    assert haversine_distance_meters(12.9716, 77.6070, 12.9716, 77.6070) == 0.0


def test_coordinate_validation():
    # Valid Bengaluru coordinates
    assert is_valid_coordinate(12.9716, 77.5946) is True
    assert is_valid_coordinate("12.9716", "77.5946") is True

    # Boundary coordinates
    assert is_valid_coordinate(90.0, 180.0) is True
    assert is_valid_coordinate(-90.0, -180.0) is True

    # Invalid coordinates
    assert is_valid_coordinate(91.0, 77.0) is False
    assert is_valid_coordinate(-91.0, 77.0) is False
    assert is_valid_coordinate(12.0, 181.0) is False
    assert is_valid_coordinate(None, 77.0) is False
    assert is_valid_coordinate(12.0, None) is False
    assert is_valid_coordinate("invalid", "coords") is False
    assert is_valid_coordinate(float("nan"), 77.0) is False
    assert is_valid_coordinate(12.0, float("inf")) is False


def test_exif_gps_extraction():
    # 1. Image with valid Bengaluru EXIF GPS
    target_lat = 12.9279
    target_lng = 77.6271
    jpeg_bytes = create_synthetic_jpeg_with_exif(target_lat, target_lng)
    
    extracted_lat, extracted_lng = extract_image_exif_gps(jpeg_bytes)
    assert extracted_lat is not None and extracted_lng is not None
    assert abs(extracted_lat - target_lat) < 0.001
    assert abs(extracted_lng - target_lng) < 0.001

    # 2. Image without EXIF GPS
    img_plain = Image.new("RGB", (32, 32), color=(255, 0, 0))
    buf = io.BytesIO()
    img_plain.save(buf, format="JPEG")
    no_exif_lat, no_exif_lng = extract_image_exif_gps(buf.getvalue())
    assert no_exif_lat is None and no_exif_lng is None

    # 3. Corrupt or non-image bytes
    c_lat, c_lng = extract_image_exif_gps(b"not-an-image-content")
    assert c_lat is None and c_lng is None


def test_location_priority_hierarchy_in_report_creation():
    # Clean memory store for controlled test
    main.memory_reports.clear()

    # Case A: User coordinates provided -> takes precedence over EXIF
    exif_jpeg = create_synthetic_jpeg_with_exif(12.9279, 77.6271)
    res_a = client.post(
        "/api/v1/reports",
        data={
            "location": "Koramangala 4th Block",
            "category": "roadside_garbage",
            "latitude": 12.9340,
            "longitude": 77.6220,
            "location_accuracy": 5.0,
            "location_source": "map_picker"
        },
        files={"photo": ("with_exif.jpg", io.BytesIO(exif_jpeg), "image/jpeg")}
    )
    assert res_a.status_code == 201
    body_a = res_a.json()
    assert body_a["latitude"] == 12.9340
    assert body_a["longitude"] == 77.6220
    assert body_a["location_source"] == "map_picker"
    assert body_a["location_accuracy"] == 5.0

    # Case B: User coordinates NOT provided -> fallback to EXIF GPS
    res_b = client.post(
        "/api/v1/reports",
        data={
            "location": "Bellandur Junction",
            "category": "illegal_dumping"
        },
        files={"photo": ("with_exif.jpg", io.BytesIO(exif_jpeg), "image/jpeg")}
    )
    assert res_b.status_code == 201
    body_b = res_b.json()
    assert body_b["latitude"] is not None
    assert abs(body_b["latitude"] - 12.9279) < 0.001
    assert abs(body_b["longitude"] - 77.6271) < 0.001
    assert body_b["location_source"] == "image_exif"

    # Case C: Neither coordinates nor EXIF -> unspecified
    plain_buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(80, 80, 80)).save(plain_buf, format="JPEG")
    plain_jpeg = io.BytesIO(plain_buf.getvalue())
    res_c = client.post(
        "/api/v1/reports",
        data={
            "location": "Indiranagar 100ft Rd",
            "category": "overflowing_bin"
        },
        files={"photo": ("plain.jpg", plain_jpeg, "image/jpeg")}
    )
    assert res_c.status_code == 201
    body_c = res_c.json()
    assert body_c["latitude"] is None
    assert body_c["longitude"] is None
    assert body_c["location_source"] == "unspecified"


def test_spatial_clustering_and_isolated_reports():
    now = datetime.now(timezone.utc)
    reports = [
        # Cluster 1: Two reports ~80m apart in Koramangala
        {
            "case_id": "CB-2026-KM1",
            "location_label": "Koramangala 5th Block",
            "category": "roadside_garbage",
            "latitude": 12.9350,
            "longitude": 77.6240,
            "density_score": 75,
            "severity": "high",
            "status": "submitted",
            "created_at": now
        },
        {
            "case_id": "CB-2026-KM2",
            "location_label": "Koramangala 5th Block North",
            "category": "illegal_dumping",
            "latitude": 12.9355,
            "longitude": 77.6245,
            "density_score": 85,
            "severity": "critical",
            "status": "in_progress",
            "created_at": now
        },
        # Cluster 2: Isolated report ~4.5km away in Indiranagar
        {
            "case_id": "CB-2026-IND1",
            "location_label": "Indiranagar 12th Main",
            "category": "commercial_waste",
            "latitude": 12.9719,
            "longitude": 77.6412,
            "density_score": 40,
            "severity": "moderate",
            "status": "submitted",
            "created_at": now
        },
        # Report without coordinates: must be excluded
        {
            "case_id": "CB-2026-NO-GEO",
            "location_label": "Unknown Area",
            "category": "overflowing_bin",
            "latitude": None,
            "longitude": None,
            "density_score": 90,
            "severity": "critical",
            "status": "submitted",
            "created_at": now
        }
    ]

    res = cluster_geospatial_reports(reports, cluster_radius_meters=300.0)
    assert res["total"] == 2
    assert res["summary"]["total_geolocated_reports"] == 3
    assert res["summary"]["active_hotspots"] == 2

    # Verify Cluster 1 properties
    km_cluster = next(h for h in res["items"] if "Koramangala" in h["name"])
    assert km_cluster["report_count"] == 2
    assert km_cluster["severity"] == "critical" # Peak severity
    assert km_cluster["max_density"] == 85
    assert km_cluster["average_density"] == 80.0
    assert abs(km_cluster["latitude"] - 12.93525) < 0.0001
    assert len(km_cluster["reports"]) == 2

    # Verify Isolated report is preserved as a single-item cluster
    ind_cluster = next(h for h in res["items"] if "Indiranagar" in h["name"])
    assert ind_cluster["report_count"] == 1
    assert ind_cluster["severity"] == "moderate"
    assert ind_cluster["max_density"] == 40


def test_hotspot_filtering_and_detail_endpoints():
    now = datetime.now(timezone.utc)
    main.memory_reports.clear()

    main.memory_reports["CB-KM-1"] = {
        "id": "km1", "case_id": "CB-KM-1", "user_id": None, "source": "citizen",
        "category": "roadside_garbage", "location_label": "Koramangala 80ft Road",
        "latitude": 12.9350, "longitude": 77.6240, "density_score": 88,
        "severity": "critical", "status": "submitted", "created_at": now
    }
    main.memory_reports["CB-BL-1"] = {
        "id": "bl1", "case_id": "CB-BL-1", "user_id": None, "source": "citizen",
        "category": "plastic_waste", "location_label": "Bellandur EcoSpace",
        "latitude": 12.9304, "longitude": 77.6784, "density_score": 30,
        "severity": "low", "status": "resolved", "created_at": now
    }

    # 1. Fetch all hotspots
    res = client.get("/api/v1/hotspots")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    hotspot_id = data["items"][0]["id"]

    # 2. Filter by min_severity=critical
    res_crit = client.get("/api/v1/hotspots?min_severity=critical")
    assert res_crit.status_code == 200
    crit_items = res_crit.json()["items"]
    assert len(crit_items) == 1
    assert crit_items[0]["severity"] == "critical"

    # 3. Filter by status=open / unresolved
    res_open = client.get("/api/v1/hotspots?status=open")
    assert res_open.status_code == 200
    open_items = res_open.json()["items"]
    assert len(open_items) == 1
    assert "Koramangala" in open_items[0]["name"]

    # 4. Fetch hotspot detail by ID
    res_det = client.get(f"/api/v1/hotspots/{hotspot_id}")
    assert res_det.status_code == 200
    assert res_det.json()["hotspot"]["id"] == hotspot_id
    assert len(res_det.json()["hotspot"]["reports"]) >= 1

    # 5. Fetch non-existent hotspot ID returns 404
    res_404 = client.get("/api/v1/hotspots/HSP-NONEXISTENT")
    assert res_404.status_code == 404
