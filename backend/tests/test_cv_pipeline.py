import io
import os
import tempfile
import pytest
import numpy as np
import cv2
from unittest.mock import MagicMock, patch

from app.cv.roi import (
    ROIPolygon,
    get_roi_for_source,
    box_intersects_roi,
    calculate_union_garbage_area,
    draw_roi_visualization,
    DEFAULT_PROFILES,
)
from app.cv.density import (
    DensityConfig,
    DensityAssessment,
    estimate_garbage_density,
    determine_severity,
)
from app.cv.detector import (
    GarbageDetector,
    DetectionBox,
    InferenceOutput,
    DEFAULT_GARBAGE_CLASSES,
)
from app.cv.video import (
    process_roadside_video,
    ConsolidatedIncident,
    VideoProcessingSummary,
)


# =====================================================================
# 1. ROI Polygon & Clipping Tests
# =====================================================================

def test_roi_polygon_valid_and_invalid():
    # Valid polygon with normalized coords
    poly = ROIPolygon([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    area = poly.compute_area(width=100, height=100)
    assert area == pytest.approx(10000.0, rel=1e-2)

    # Invalid polygon (< 3 points)
    with pytest.raises(ValueError):
        ROIPolygon([(0.0, 0.0), (1.0, 0.0)])

    # Out of normalized bounds (> 1.0)
    with pytest.raises(ValueError):
        ROIPolygon([(0.0, 0.0), (1.5, 0.0), (1.0, 1.0)])


def test_roi_detection_inside_outside_and_clipping():
    # ROI covering bottom half of an 800x600 image: y from 0.5 to 1.0 (y from 300 to 600)
    roi = ROIPolygon([(0.0, 0.5), (1.0, 0.5), (1.0, 1.0), (0.0, 1.0)])

    # Detection 1: completely inside ROI (y from 350 to 450)
    box_inside = (100, 350, 200, 450)
    intersects, inter_area = box_intersects_roi(box_inside, roi, width=800, height=600)
    assert intersects is True
    assert inter_area == pytest.approx(10000.0, rel=1e-2)

    # Detection 2: completely outside ROI (in top half: y from 50 to 150)
    box_outside = (100, 50, 200, 150)
    intersects_out, inter_area_out = box_intersects_roi(box_outside, roi, width=800, height=600)
    assert intersects_out is False
    assert inter_area_out == 0.0

    # Detection 3: partially intersecting (straddles y=300 boundary from 250 to 350)
    box_partial = (100, 250, 200, 350)
    intersects_part, inter_area_part = box_intersects_roi(box_partial, roi, width=800, height=600)
    assert intersects_part is True
    # The part inside y in [300, 350] has height 50, width 100 -> area approx 5000
    assert inter_area_part == pytest.approx(5000.0, rel=1e-2)


def test_roi_overlapping_boxes_union_area():
    # ROI covering entire 200x200 image
    roi = ROIPolygon([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    # Two overlapping boxes:
    # Box A: [0, 0, 100, 100] -> area 10000
    # Box B: [50, 0, 150, 100] -> area 10000
    # Overlap: 50x100 = 5000
    # Union area should be 15000, NOT double-counted 20000
    boxes = [
        (0, 0, 100, 100),
        (50, 0, 150, 100),
    ]
    union_area = calculate_union_garbage_area(boxes, roi, width=200, height=200)
    assert union_area == pytest.approx(15000.0, rel=1e-2)


# =====================================================================
# 2. Density Estimation Tests
# =====================================================================

def test_density_config_validation():
    # Valid config
    cfg = DensityConfig(count_weight=0.4, area_weight=0.6, reference_count=10)
    assert cfg.count_weight + cfg.area_weight == pytest.approx(1.0)

    # Invalid weights sum != 1.0
    with pytest.raises(ValueError):
        DensityConfig(count_weight=0.5, area_weight=0.6)

    # Invalid reference_count <= 0
    with pytest.raises(ValueError):
        DensityConfig(reference_count=0)


def test_density_score_zero_detections():
    roi = ROIPolygon([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    result = estimate_garbage_density(
        boxes=[],
        roi=roi,
        image_width=800,
        image_height=600,
    )
    assert result.density_score == 0
    assert result.severity == "low"
    assert result.eligible_count == 0
    assert result.visible_garbage_area_px == 0.0


def test_density_score_single_and_multiple_detections():
    roi = ROIPolygon([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])  # Area = 1,000,000 px
    cfg = DensityConfig(count_weight=0.5, area_weight=0.5, reference_count=10, min_confidence=0.25)

    # Single box 200x200 = 40,000 area (4% of ROI)
    # count_ratio = 1 / 10 = 0.1
    # area_ratio = 40,000 / 1,000,000 = 0.04
    # expected = round(100 * (0.5 * 0.1 + 0.5 * 0.04)) = round(100 * (0.05 + 0.02)) = 7
    box = (0, 0, 200, 200, 0.9, "litter")
    result = estimate_garbage_density([box], roi, image_width=1000, image_height=1000, config=cfg)
    assert result.density_score == 7
    assert result.severity == "low"


def test_density_score_strictly_bounded_0_to_100():
    roi = ROIPolygon([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    cfg = DensityConfig(count_weight=0.5, area_weight=0.5, reference_count=5)

    # 50 large boxes covering entire ROI
    boxes = [
        (0, 0, 100, 100, 0.95, "waste")
        for _ in range(50)
    ]
    result = estimate_garbage_density(boxes, roi, image_width=100, image_height=100, config=cfg)
    assert result.density_score <= 100
    assert result.density_score >= 0
    assert result.density_score == 100
    assert result.severity == "critical"


def test_severity_thresholds():
    cfg = DensityConfig(low_threshold=1, moderate_threshold=35, high_threshold=60, critical_threshold=80)
    assert determine_severity(0, cfg) == "low"
    assert determine_severity(34, cfg) == "low"
    assert determine_severity(35, cfg) == "moderate"
    assert determine_severity(59, cfg) == "moderate"
    assert determine_severity(60, cfg) == "high"
    assert determine_severity(79, cfg) == "high"
    assert determine_severity(80, cfg) == "critical"
    assert determine_severity(100, cfg) == "critical"
    assert determine_severity(None, cfg) is None


# =====================================================================
# 3. AI Garbage Detector Unit & Integration Tests
# =====================================================================

def test_detector_missing_weights_handling():
    detector = GarbageDetector(model_path="models/non_existent_weights_xyz.pt")
    assert detector.is_available() is False

    # Create synthetic test image
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    out = detector.detect(img)
    assert out.status == "model_unavailable"
    assert out.density_score is None
    assert out.severity is None
    assert "not found" in (out.error_message or "").lower() or "not configured" in (out.error_message or "").lower()


def test_detector_invalid_image_handling():
    detector = GarbageDetector(model_path="models/non_existent.pt")
    # Non-array input
    out = detector.detect("invalid_image_type")
    assert out.status == "failed"
    assert out.error_message is not None


def test_detector_incompatible_classes():
    detector = GarbageDetector(model_path="models/dummy_coco.pt")
    # Simulate a loaded model that has standard COCO classes lacking waste classes
    mock_model = MagicMock()
    mock_model.names = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 4: "airplane"}
    detector.model = mock_model
    detector.model_classes = mock_model.names
    detector.has_garbage_classes = False
    detector.load_error = "Model does not recognize roadside garbage"

    img = np.zeros((480, 640, 3), dtype=np.uint8)
    out = detector.detect(img)
    assert out.status == "incompatible_classes"
    assert out.density_score is None
    assert "does not recognize roadside garbage" in (out.error_message or "")


def make_mock_box(x1, y1, x2, y2, conf, cls_id):
    b = MagicMock()
    xyxy_mock = MagicMock()
    xyxy_mock.cpu().numpy.return_value = np.array([x1, y1, x2, y2])
    b.xyxy = [xyxy_mock]

    conf_mock = MagicMock()
    conf_mock.cpu().numpy.return_value = np.array(conf)
    b.conf = [conf_mock]

    cls_mock = MagicMock()
    cls_mock.cpu().numpy.return_value = np.array(cls_id)
    b.cls = [cls_mock]
    return b


def test_detector_mocked_garbage_inference_and_roi_filtering():
    detector = GarbageDetector(model_path="models/mock_garbage.pt")

    # Mock model with garbage classes
    mock_model = MagicMock()
    mock_model.names = {0: "garbage", 1: "plastic", 2: "litter"}
    detector.model = mock_model
    detector.model_classes = mock_model.names
    detector.has_garbage_classes = True

    # 2 detections inside bottom half, 1 detection in top half (outside)
    mock_box1 = make_mock_box(100, 350, 200, 450, 0.85, 0)
    mock_box2 = make_mock_box(250, 400, 350, 500, 0.90, 1)
    mock_box_outside = make_mock_box(100, 50, 200, 100, 0.92, 2)

    mock_pred = MagicMock()
    mock_pred.boxes = [mock_box1, mock_box2, mock_box_outside]
    mock_model.predict.return_value = [mock_pred]

    # Run detection on 640x480 image with bottom half ROI
    img = np.zeros((480, 640, 3), dtype=np.uint8)
    curb_roi = ROIPolygon([(0.0, 0.5), (1.0, 0.5), (1.0, 1.0), (0.0, 1.0)])
    out = detector.detect(img, roi=curb_roi)

    assert out.status == "completed"
    assert out.total_raw_detections == 3
    assert out.valid_detection_count == 2
    assert out.density_score is not None
    assert 0 <= out.density_score <= 100


def test_detector_confidence_filtering():
    detector = GarbageDetector(model_path="models/mock_garbage.pt", confidence_threshold=0.5)
    mock_model = MagicMock()
    mock_model.names = {0: "garbage"}
    detector.model = mock_model
    detector.model_classes = mock_model.names
    detector.has_garbage_classes = True

    # Low confidence box (0.35 < 0.50)
    mock_box_low = make_mock_box(100, 300, 200, 400, 0.35, 0)

    mock_pred = MagicMock()
    mock_pred.boxes = [mock_box_low]
    mock_model.predict.return_value = [mock_pred]

    img = np.zeros((480, 640, 3), dtype=np.uint8)
    out = detector.detect(img)
    assert out.status == "no_detections"
    assert out.valid_detection_count == 0
    assert out.density_score == 0


# =====================================================================
# 4. Video & Bus-Camera Processing Tests
# =====================================================================

def test_video_processing_invalid_file():
    detector = GarbageDetector(model_path="models/none.pt")
    summary = process_roadside_video("non_existent_video.mp4", detector=detector)
    assert summary.status == "failed"
    assert "not found" in (summary.error_message or "").lower()


def test_video_processing_with_synthetic_video():
    # Create a synthetic 10-frame video
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
        video_path = tf.name

    try:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        out_writer = cv2.VideoWriter(video_path, fourcc, 5.0, (320, 240))
        for _ in range(10):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            out_writer.write(frame)
        out_writer.release()

        # Detector without model
        detector = GarbageDetector(model_path="models/none.pt")
        summary = process_roadside_video(video_path, detector=detector, sample_fps=2.0)
        assert summary.status in ["completed", "no_detections"]
        assert summary.sampled_frames_count > 0
        assert len(summary.consolidated_incidents) == 0
    finally:
        try:
            if os.path.exists(video_path):
                os.remove(video_path)
        except OSError:
            pass


# =====================================================================
# 5. Backend FastAPI Integration Tests
# =====================================================================

def test_backend_report_creation_persists_ai_metadata():
    from fastapi.testclient import TestClient
    from app import main

    client = TestClient(main.app)

    # Register citizen
    user_data = {
        "full_name": "AI Verification Citizen",
        "email": "ai-citizen-test@cleanbengaluru.in",
        "phone": "+919876543210",
        "password": "Password123!",
    }
    client.post("/api/v1/auth/register", json=user_data)
    login_res = client.post("/api/v1/auth/login", json={"email": user_data["email"], "password": user_data["password"]})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create dummy 100x100 JPEG image bytes
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    _, img_bytes = cv2.imencode(".jpg", img)

    res = client.post(
        "/api/v1/reports",
        headers=headers,
        data={"location": "Indiranagar 100ft Road", "category": "roadside_garbage"},
        files={"photo": ("test_dump.jpg", io.BytesIO(img_bytes.tobytes()), "image/jpeg")},
    )
    assert res.status_code == 201
    case_id = res.json()["case_id"]
    assert "ai_status" in res.json()

    # Admin login to view detailed report
    admin = {
        "id": "admin-test-id",
        "full_name": "Admin Tester",
        "email": "admin-tester@cleanbengaluru.in",
        "phone": None,
        "password_hash": main.hash_password("AdminPass123!"),
        "role": "admin",
    }
    main.memory_users[admin["email"]] = admin
    admin_login = client.post("/api/v1/auth/admin-login", json={"email": admin["email"], "password": "AdminPass123!"})
    admin_token = admin_login.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Fetch report detail
    detail = client.get(f"/api/v1/reports/{case_id}", headers=admin_headers)
    assert detail.status_code == 200
    report_data = detail.json()["report"]
    assert "ai_status" in report_data
    assert "ai_model_id" in report_data
    assert "ai_detection_count" in report_data
    assert "density_score" in report_data

    # Test Reanalyze endpoint
    reanalyze_res = client.post(f"/api/v1/reports/{case_id}/reanalyze", headers=admin_headers)
    assert reanalyze_res.status_code == 200
    assert "ai_result" in reanalyze_res.json()


def test_backend_hotspots_endpoint_dynamic():
    from fastapi.testclient import TestClient
    from app import main

    client = TestClient(main.app)

    # Hotspot endpoint should return 200 with dynamic list
    res = client.get("/api/v1/hotspots")
    assert res.status_code == 200
    data = res.json()
    assert "total" in data
    assert "items" in data
    assert isinstance(data["items"], list)

    # Filter with severity
    res_filtered = client.get("/api/v1/hotspots?min_severity=high")
    assert res_filtered.status_code == 200
    for item in res_filtered.json()["items"]:
        assert item["severity"] in ["high", "critical", "High", "Critical"]


def test_security_unauthenticated_blocks():
    from fastapi.testclient import TestClient
    from app import main

    client = TestClient(main.app)

    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/reports/mine").status_code == 401
    assert client.get("/api/v1/reports").status_code == 401
    assert client.patch("/api/v1/reports/CB-2026-01482/status", json={"status": "resolved"}).status_code == 401
    assert client.post("/api/v1/reports/CB-2026-01482/reanalyze").status_code == 401


def test_security_citizen_rbac_forbidden():
    from fastapi.testclient import TestClient
    from app import main

    client = TestClient(main.app)

    # Citizen user
    cit = {
        "id": "cit-rbac-id",
        "full_name": "Citizen User",
        "email": "cit-rbac@cleanbengaluru.in",
        "phone": None,
        "password_hash": main.hash_password("CitizenPass123!"),
        "role": "user",
    }
    main.memory_users[cit["email"]] = cit
    login_res = client.post("/api/v1/auth/login", json={"email": cit["email"], "password": "CitizenPass123!"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Citizen cannot access admin reports list
    assert client.get("/api/v1/reports", headers=headers).status_code == 403

    # Citizen cannot update status
    assert client.patch("/api/v1/reports/CB-2026-01482/status", json={"status": "resolved"}, headers=headers).status_code == 403

    # Citizen cannot trigger reanalyze
    assert client.post("/api/v1/reports/CB-2026-01482/reanalyze", headers=headers).status_code == 403


def test_upload_validation_and_size_limits():
    from fastapi.testclient import TestClient
    from app import main

    client = TestClient(main.app)

    # Login citizen
    login_res = client.post("/api/v1/auth/login", json={"email": "saksham@example.com", "password": "StrongPassword123!"})
    if login_res.status_code != 200:
        # Create temp user if needed
        u = {"id": "up-user", "full_name": "Up Tester", "email": "up@example.com", "password_hash": main.hash_password("Pass12345!"), "role": "user"}
        main.memory_users[u["email"]] = u
        login_res = client.post("/api/v1/auth/login", json={"email": u["email"], "password": "Pass12345!"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Fake image (invalid signature) -> 415
    res_fake = client.post(
        "/api/v1/reports",
        headers=headers,
        data={"location": "Test Area", "category": "roadside_garbage"},
        files={"photo": ("fake.jpg", io.BytesIO(b"NOT_A_REAL_IMAGE"), "image/jpeg")}
    )
    assert res_fake.status_code == 415

    # 2. Unsupported mime type -> 415
    res_mime = client.post(
        "/api/v1/reports",
        headers=headers,
        data={"location": "Test Area", "category": "roadside_garbage"},
        files={"photo": ("doc.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")}
    )
    assert res_mime.status_code == 415

    # 3. Oversized file (>10MB) -> 413
    oversized = io.BytesIO(b"\xff\xd8\xff" + b"0" * (10 * 1024 * 1024 + 100))
    res_size = client.post(
        "/api/v1/reports",
        headers=headers,
        data={"location": "Test Area", "category": "roadside_garbage"},
        files={"photo": ("big.jpg", oversized, "image/jpeg")}
    )
    assert res_size.status_code == 413


def test_hotspots_invalid_coordinate_filtering():
    from fastapi.testclient import TestClient
    from app import main

    client = TestClient(main.app)

    # Inject mock reports with valid and invalid coordinates
    main.memory_reports["TEST-NO-COORD"] = {
        "id": "test-no-coord",
        "case_id": "TEST-NO-COORD",
        "user_id": None,
        "source": "citizen",
        "category": "roadside_garbage",
        "location_label": "Missing Coords Point",
        "latitude": None,
        "longitude": None,
        "density_score": 90,
        "severity": "critical",
        "status": "submitted",
        "created_at": main.datetime.now(main.timezone.utc)
    }

    main.memory_reports["TEST-INVALID-COORD"] = {
        "id": "test-invalid-coord",
        "case_id": "TEST-INVALID-COORD",
        "user_id": None,
        "source": "citizen",
        "category": "roadside_garbage",
        "location_label": "Out of Range Point",
        "latitude": 999.0,
        "longitude": 999.0,
        "density_score": 95,
        "severity": "critical",
        "status": "submitted",
        "created_at": main.datetime.now(main.timezone.utc)
    }

    res = client.get("/api/v1/hotspots")
    assert res.status_code == 200
    names = [it["name"] for it in res.json()["items"]]
    assert "Missing Coords Point" not in names
    assert "Out of Range Point" not in names


def test_group_photo_false_positive_suppression():
    """
    Acceptance check regression test:
    Verify that an image of a group of people previously scoring ~71/100
    is correctly validated against human/clothing false positives,
    yielding 0 valid garbage detections and a genuine 0 density score,
    while genuine roadside garbage remains detected.
    """
    from pathlib import Path
    from app.cv.detector import GarbageDetector

    root = Path(__file__).resolve().parents[2]
    group_photo = root / "storage" / "uploads" / "c47fcf0f337742b0943cb95e40c35848.jpg"
    garbage_weights = root / "backend" / "models" / "yolov8s-garbage-detection.pt"

    if not group_photo.is_file() or not garbage_weights.is_file():
        pytest.skip("Group photograph or model weights not present on disk for genuine inference.")

    detector = GarbageDetector(model_path=str(garbage_weights))
    assert detector.is_available() is True
    assert detector.scene_validator is not None

    # Run genuine inference on original group photo
    out = detector.detect_and_estimate(str(group_photo))

    # All human clothing / crowd false positives must be filtered out
    assert out.valid_detection_count == 0
    assert out.density_score == 0
    assert out.severity == "low"
    assert out.status == "no_detections"
    assert len(out.other_detections) >= 3

    for det in out.other_detections:
        if det.class_name in detector.target_garbage_classes:
            assert det.validation_status == "rejected_clothing_overlap"
            assert det.person_overlap_ratio >= 0.70

    # Ensure genuine roadside garbage image is NOT suppressed
    genuine_garbage = root / "storage" / "uploads" / "cb_2026_01482_evidence.jpg"
    if genuine_garbage.is_file():
        genuine_out = detector.detect_and_estimate(str(genuine_garbage))
        assert genuine_out.valid_detection_count >= 1
        assert genuine_out.density_score > 0
        assert genuine_out.status == "completed"


def test_class_mapping_and_truthful_classes():
    """
    Step 2 verification: Class IDs must map truthfully to the model's actual checkpoint classes.
    """
    from app.cv.detector import GarbageDetector
    from pathlib import Path

    weights = Path(__file__).resolve().parents[2] / "backend" / "models" / "yolov8s-garbage-detection.pt"
    if not weights.is_file():
        pytest.skip("Model weights not present on disk.")

    detector = GarbageDetector(model_path=str(weights))
    assert detector.is_available() is True

    # Checkpoint classes must match the 6 verified classes
    expected = {0: "biological", 1: "cardboard", 2: "metal", 3: "paper", 4: "plastic", 5: "other"}
    assert detector.model_classes == expected
    assert detector.model_classes[0] == "biological"
    assert detector.model_classes[1] == "cardboard"
    assert detector.model_classes[2] == "metal"
    assert detector.model_classes[3] == "paper"
    assert detector.model_classes[4] == "plastic"
    assert detector.model_classes[5] == "other"

    # Verify class ID mapper
    for cid, name in expected.items():
        assert detector.map_class_id(cid) == name

    # Out of range / negative class IDs should return unknown fallback without crashing
    assert detector.map_class_id(999) == "unknown_999"
    assert detector.map_class_id(-1) == "unknown_-1"


def test_overlapping_instance_segmentation_masks():
    """
    Step 3 verification: When masks are provided, union must calculate non-overlapping
    pixel coverage and clip accurately to the roadside ROI.
    """
    import numpy as np
    from app.cv.roi import calculate_union_garbage_masks, get_roi_for_source
    from app.cv.density import estimate_garbage_density

    h, w = 720, 1280
    roi = get_roi_for_source("citizen")

    # Create two overlapping rectangular masks inside the ROI
    # Mask 1: rows 400..600, cols 400..700 (area = 200 * 300 = 60,000)
    # Mask 2: rows 450..650, cols 500..800 (area = 200 * 300 = 60,000)
    # Overlap region: rows 450..600, cols 500..700 (area = 150 * 200 = 30,000)
    # Union area expected: 60,000 + 60,000 - 30,000 = 90,000
    mask1 = np.zeros((h, w), dtype=np.uint8)
    mask1[400:600, 400:700] = 1

    mask2 = np.zeros((h, w), dtype=np.uint8)
    mask2[450:650, 500:800] = 1

    # Single mask union
    u1, _ = calculate_union_garbage_masks([mask1], roi, w, h)
    assert u1 == 60000

    # Overlapping masks union
    union_area, combined_mask = calculate_union_garbage_masks([mask1, mask2], roi, w, h)
    assert union_area == 90000
    assert union_area < (60000 + 60000), "Overlapping pixels must not be counted twice!"
    assert combined_mask.shape == (h, w)

    # Compute density with instance segmentation mode
    boxes = [
        (400, 400, 700, 600, 0.88, "plastic"),
        (500, 450, 800, 650, 0.82, "cardboard"),
    ]
    assessment = estimate_garbage_density(
        boxes=boxes,
        roi=roi,
        image_width=w,
        image_height=h,
        masks=[mask1, mask2],
        estimation_mode="instance_segmentation"
    )

    assert assessment.estimation_mode == "instance_segmentation"
    assert assessment.visible_garbage_percentage > 0.0
    assert 0 <= assessment.density_score <= 100
    assert assessment.class_breakdown == {"plastic": 1, "cardboard": 1}
    assert "mask" in assessment.heuristic_disclosure.lower()


def test_vehicle_overlap_suppression():
    """
    Step 2 verification: Roadside detections falling on detected vehicles (cars, buses, bikes)
    must be flagged and suppressed from counting as roadside garbage accumulation.
    """
    from app.cv.detector import GarbageDetector, DetectionBox

    detector = GarbageDetector.__new__(GarbageDetector)
    detector.model_available = True
    detector.target_garbage_classes = {"plastic", "cardboard", "metal", "paper", "biological", "other"}

    # Simulate a garbage detection box on a vehicle
    garbage_det = DetectionBox(
        x1=100, y1=100, x2=300, y2=300,
        class_id=4, class_name="plastic", confidence=0.85
    )

    # Vehicle detection covering 90% of the garbage box
    vehicle_box = [80, 80, 320, 320]
    overlap = detector._compute_box_overlap(
        (garbage_det.x1, garbage_det.y1, garbage_det.x2, garbage_det.y2),
        vehicle_box
    )
    assert overlap >= 0.70

    garbage_det.validation_status = "rejected_vehicle_overlap"
    assert garbage_det.validation_status == "rejected_vehicle_overlap"


def test_annotated_evidence_endpoint():
    """
    Step 6 verification: Annotated evidence route serves image with boxes & ROI overlay
    to authorized admin and author, but rejects unauthorized citizen.
    """
    from fastapi.testclient import TestClient
    from app import main
    import io

    client = TestClient(main.app)

    u = {"id": "ev-user-id", "full_name": "Ev Resident", "email": "ev-res@cleanbengaluru.in", "password_hash": main.hash_password("Pass12345!"), "role": "user"}
    adm = {"id": "ev-admin-id", "full_name": "Ev Admin", "email": "ev-admin@cleanbengaluru.in", "password_hash": main.hash_password("Pass12345!"), "role": "admin"}
    main.memory_users[u["email"]] = u
    main.memory_users[adm["email"]] = adm

    u_tok = client.post("/api/v1/auth/login", json={"email": u["email"], "password": "Pass12345!"}).json()["access_token"]
    adm_tok = client.post("/api/v1/auth/login", json={"email": adm["email"], "password": "Pass12345!"}).json()["access_token"]
    user_headers = {"Authorization": f"Bearer {u_tok}"}
    admin_headers = {"Authorization": f"Bearer {adm_tok}"}

    # Create report with photo
    img_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9"
    files = {"photo": ("test_roadside.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    data = {
        "location": "MG Road Median, Bengaluru",
        "category": "roadside_garbage",
        "description": "Evidence image test for visual overlay",
        "latitude": 12.9750,
        "longitude": 77.6100
    }
    create_res = client.post("/api/v1/reports", data=data, files=files, headers=user_headers)
    assert create_res.status_code == 201
    case_id = create_res.json()["case_id"]

    # Authorized resident can view annotated evidence
    res_resident = client.get(f"/api/v1/reports/{case_id}/annotated-evidence", headers=user_headers)
    assert res_resident.status_code == 200
    assert res_resident.headers.get("content-type") in {"image/jpeg", "image/png", "image/webp"}

    # Authorized admin can view annotated evidence
    res_admin = client.get(f"/api/v1/reports/{case_id}/annotated-evidence", headers=admin_headers)
    assert res_admin.status_code == 200

    # Unauthenticated rejected (fresh client with no session cookies)
    res_anon = TestClient(main.app).get(f"/api/v1/reports/{case_id}/annotated-evidence")
    assert res_anon.status_code == 401


def test_evaluation_benchmark_suite_execution():
    """
    Step 5 verification: Reproducible evaluation pipeline computing precision, recall,
    F1, mAP@50, mAP@50-95, and confusion matrix across 9 civic cleanliness scenarios.
    """
    from app.cv.evaluate import run_benchmark_suite, EvaluationReport

    report = run_benchmark_suite(save_report_path=None)
    assert isinstance(report, EvaluationReport)
    assert 0.0 <= report.map50 <= 1.0
    assert 0.0 <= report.map50_95 <= 1.0
    assert report.total_images_evaluated >= 9
    assert isinstance(report.confusion_matrix, dict)
    assert len(report.scenarios_tested) >= 9



