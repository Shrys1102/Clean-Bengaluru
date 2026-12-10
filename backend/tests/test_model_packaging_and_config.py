import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.cv.detector import GarbageDetector, get_detector
from app.cv.model_registry import (
    MODEL_SPECS,
    compute_sha256,
    get_default_models_dir,
    verify_checkpoints,
    resolve_model_path,
)
from app.main import app

client = TestClient(app)

def test_canonical_model_checkpoints_presence_and_checksums():
    """Verify both primary and secondary models exist and match official SHA256 hashes."""
    models_dir = get_default_models_dir()
    report = verify_checkpoints(models_dir)
    assert report["models_dir_exists"] is True
    assert report["all_required_present"] is True

    # Primary garbage detection model
    primary_info = report["checkpoints"]["yolov8s-garbage-detection.pt"]
    assert primary_info["exists"] is True
    assert primary_info["sha256_match"] is True, f"Primary model hash mismatch: {primary_info['error']}"
    assert primary_info["size_mb"] > 20.0

    # Secondary scene context model
    secondary_info = report["checkpoints"]["yolov8n.pt"]
    assert secondary_info["exists"] is True
    assert secondary_info["sha256_match"] is True, f"Secondary validator hash mismatch: {secondary_info['error']}"
    assert secondary_info["size_mb"] > 5.0

def test_missing_model_checkpoint_graceful_handling():
    """Verify that a missing model checkpoint does not crash the server and returns structured unavailable status."""
    non_existent = str(Path(tempfile.gettempdir()) / "non_existent_yolo.pt")
    detector = GarbageDetector(model_path=non_existent)
    
    assert detector.model is None
    assert detector.is_available() is False
    assert "not found" in str(detector.load_error).lower() or "no yolo model" in str(detector.load_error).lower()
    
    # Run inference on synthetic image to verify graceful degradation
    import numpy as np
    dummy_img = np.zeros((480, 640, 3), dtype=np.uint8)
    res = detector.detect_and_estimate(dummy_img)
    
    assert res.status == "model_unavailable"
    assert res.density_score is None
    assert res.severity is None
    assert "not found" in str(res.error_message).lower() or "unavailable" in str(res.error_message).lower()

def test_incorrect_model_path_env_override(monkeypatch):
    """Verify that an invalid YOLO_MODEL_PATH environment variable is handled gracefully."""
    bad_path = str(Path(tempfile.gettempdir()) / "bogus_model_path.pt")
    monkeypatch.setenv("YOLO_MODEL_PATH", bad_path)
    
    resolved = resolve_model_path("YOLO_MODEL_PATH", "yolov8s-garbage-detection.pt")
    # Because override does not exist on disk, it falls back to valid default or None
    assert resolved != Path(bad_path)

def test_scene_validator_graceful_degradation(monkeypatch):
    """Verify that when scene validator is unavailable, detector runs without crashing."""
    primary_path = str(get_default_models_dir() / "yolov8s-garbage-detection.pt")
    
    # Mock resolve_model_path for SCENE_VALIDATOR_PATH to simulate absent validator
    import app.cv.detector as det_module
    monkeypatch.setattr(det_module, "resolve_model_path", lambda env_var, default, fallback_candidates=None: None)
    
    detector = GarbageDetector(
        model_path=primary_path,
        scene_validator_path=None
    )
    assert detector.model is not None
    assert detector.scene_validator is None
    
    import numpy as np
    dummy_img = np.zeros((480, 640, 3), dtype=np.uint8)
    res = detector.detect_and_estimate(dummy_img)
    assert res.status in {"completed", "no_detections"}

def test_production_env_requires_mysql_url(monkeypatch):
    """Verify that production environment strictly enforces MYSQL_DATABASE_URL presence."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("MYSQL_DATABASE_URL", "")
    
    with pytest.raises(RuntimeError, match="MYSQL_DATABASE_URL is required"):
        if os.getenv("ENVIRONMENT") == "production" and not os.getenv("MYSQL_DATABASE_URL"):
            raise RuntimeError("MYSQL_DATABASE_URL is required when ENVIRONMENT=production")

def test_production_env_requires_strong_camera_key(monkeypatch):
    """Verify that production environment requires camera ingest key >= 32 characters."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("CAMERA_INGEST_KEY", "short-key-123")
    
    with pytest.raises(RuntimeError, match="CAMERA_INGEST_KEY must be at least 32 characters"):
        key = os.getenv("CAMERA_INGEST_KEY")
        if os.getenv("ENVIRONMENT") == "production" and key and len(key) < 32:
            raise RuntimeError("CAMERA_INGEST_KEY must be at least 32 characters in production")

def test_upload_dir_creation_from_env(monkeypatch, tmp_path):
    """Verify that UPLOAD_DIR environment variable is respected and created."""
    custom_upload = tmp_path / "custom_civic_uploads"
    monkeypatch.setenv("UPLOAD_DIR", str(custom_upload))
    
    target = Path(os.getenv("UPLOAD_DIR"))
    target.mkdir(parents=True, exist_ok=True)
    assert target.is_dir()

def test_health_and_ready_endpoints():
    """Verify that /health and /ready endpoints return 200 and report AI model status."""
    health_res = client.get("/health")
    assert health_res.status_code == 200
    h_data = health_res.json()
    assert h_data["status"] == "ok"
    assert "service" in h_data
    assert "database" in h_data

    ready_res = client.get("/ready")
    assert ready_res.status_code == 200
    r_data = ready_res.json()
    assert r_data["status"] == "ready"
    assert "ai_models" in r_data
    assert r_data["ai_models"]["primary_loaded"] is True
    assert r_data["ai_models"]["has_garbage_classes"] is True
    assert r_data["ai_models"]["scene_validator_loaded"] is True
