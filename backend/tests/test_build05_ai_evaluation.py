from __future__ import annotations
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app, memory_users, memory_sessions
from app.cv.dataset_tools import find_duplicate_images, validate_yolo_annotations, check_split_leakage
from app.cv.evaluate import evaluate_ground_truth_dataset
from app.cv.detector import DetectionBox, InferenceOutput
from app.cv.density import estimate_garbage_density
from app.cv.roi import get_roi_for_source
from app.seeds import seed_memory_data
from app.main import hash_password, memory_reports

client = TestClient(app)


def test_dataset_tools_validation_duplicates_and_splits(tmp_path):
    ds = tmp_path / "eval"
    ds.mkdir()
    img1 = ds / "img1.jpg"
    img2 = ds / "img2.jpg"
    Image.new("RGB", (100, 100), color=(10, 20, 30)).save(img1, format="JPEG")
    img2.write_bytes(img1.read_bytes())  # exact duplicate

    (ds / "img1.txt").write_text("4 0.5 0.5 0.2 0.2\n1 0.2 0.2 0.1 0.1\n", encoding="utf-8")
    (ds / "img2.txt").write_text("9 0.5 0.5 0.2 0.2\n", encoding="utf-8")  # invalid class 9

    dups = find_duplicate_images(ds)
    assert len(dups) == 1

    val = validate_yolo_annotations(ds, num_classes=6)
    assert val["total_images"] == 2
    assert val["labeled_images"] == 2
    assert val["total_annotations"] == 2
    assert val["class_distribution"] == {"plastic": 1, "cardboard": 1}
    assert val["valid"] is False
    assert len(val["errors"]) == 1

    splits = tmp_path / "splits"
    splits.mkdir()
    (splits / "train.txt").write_text("a.jpg\nb.jpg\n", encoding="utf-8")
    (splits / "val.txt").write_text("b.jpg\nc.jpg\n", encoding="utf-8")
    (splits / "test.txt").write_text("d.jpg\n", encoding="utf-8")
    leak = check_split_leakage(splits)
    assert leak["leakage_free"] is False
    assert leak["overlaps"]["train_val"] == ["b.jpg"]


def test_ground_truth_evaluation_metrics_on_labeled_fixture(tmp_path):
    ds = tmp_path / "gt"
    ds.mkdir()
    img_p = ds / "road_01.jpg"
    Image.new("RGB", (100, 100), color=(90, 90, 90)).save(img_p, format="JPEG")
    # Ground truth: plastic (class 4) at center (50,50) size 40x40 -> box (30,30,70,70)
    (ds / "road_01.txt").write_text("4 0.5 0.5 0.4 0.4\n", encoding="utf-8")

    roi = get_roi_for_source("citizen")
    det_box = DetectionBox(x1=30, y1=30, x2=70, y2=70, confidence=0.88, class_id=4, class_name="plastic")
    density = estimate_garbage_density([(30, 30, 70, 70, 0.88, "plastic")], roi, 100, 100)
    fake_out = InferenceOutput(
        status="completed",
        model_id="test-yolo",
        model_type="ultralytics_yolo",
        model_path=None,
        detected_classes=["plastic"],
        valid_garbage_detections=[det_box],
        other_detections=[],
        density=density,
        annotated_image_rel_path=None,
        inference_time_ms=12.5,
    )
    fake_detector = SimpleNamespace(
        model_id="test-yolo",
        model_task="detect",
        model_classes={0: "biological", 1: "cardboard", 2: "metal", 3: "paper", 4: "plastic", 5: "other"},
        detect_and_estimate=lambda *args, **kwargs: fake_out,
    )

    report = evaluate_ground_truth_dataset(ds, detector=fake_detector)
    assert report.total_images_evaluated == 1
    assert report.is_benchmark_suite is False
    assert report.per_class_metrics["plastic"].true_positives == 1
    assert report.per_class_metrics["plastic"].precision == 1.0
    assert report.per_class_metrics["plastic"].recall == 1.0
    assert report.map50 > 0.0


def test_admin_ai_diagnostics_endpoint_requires_admin():
    memory_users.clear()
    memory_sessions.clear()
    memory_reports.clear()
    seed_memory_data(memory_users, memory_reports, hash_password)

    # Unauthenticated -> 401
    assert client.get("/api/v1/ai/diagnostics").status_code == 401

    # Citizen -> 403
    cit = client.post("/api/v1/auth/login", json={"email": "saksham@example.com", "password": "StrongPassword123!"})
    assert cit.status_code == 200
    assert client.get("/api/v1/ai/diagnostics", headers={"Authorization": f"Bearer {cit.json()['access_token']}"}).status_code == 403

    # Admin -> 200
    adm = client.post("/api/v1/auth/admin-login", json={"email": "admin@cleanbengaluru.in", "password": "Admin@CleanBlr2026"})
    assert adm.status_code == 200
    diag = client.get("/api/v1/ai/diagnostics", headers={"Authorization": f"Bearer {adm.json()['access_token']}"})
    assert diag.status_code == 200
    body = diag.json()
    assert "detector" in body
    assert "checkpoints" in body
    assert "imgsz" in body["detector"]
