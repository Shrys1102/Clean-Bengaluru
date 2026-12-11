from __future__ import annotations
from pathlib import Path
import sys
import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.main import app, hash_password, memory_reports, memory_sessions, memory_users
from app.seeds import seed_memory_data
from app.cv.model_registry import model_registry
from app.rate_limit import rate_limiter

scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(scripts_dir))
from extract_dataset_frames import extract_frames_from_video
from prepare_dataset import split_grouped_dataset

client = TestClient(app)


def _admin_headers() -> dict[str, str]:
    rate_limiter.reset()
    memory_users.clear()
    memory_sessions.clear()
    memory_reports.clear()
    seed_memory_data(memory_users, memory_reports, hash_password)
    res = client.post("/api/v1/auth/admin-login", json={
        "email": "admin@cleanbengaluru.in",
        "password": "Admin@CleanBlr2026",
    })
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_build12_frame_extraction_and_source_grouped_split(tmp_path):
    # Create 4 distinct synthetic source videos with crisp edges (passes blur filter)
    frames_dir = tmp_path / "extracted"
    all_items = []
    for vid_idx in range(4):
        vpath = tmp_path / f"bus_vid_{vid_idx}.avi"
        w = cv2.VideoWriter(str(vpath), cv2.VideoWriter_fourcc(*"MJPG"), 4.0, (640, 360))
        for f_i in range(4):
            img = np.full((360, 640, 3), 60 + vid_idx * 30, dtype=np.uint8)
            cv2.rectangle(img, (50 + f_i * 40, 80), (220 + f_i * 40, 260), (255, 255, 255), 3)
            cv2.putText(img, f"V{vid_idx}-F{f_i}", (100, 180), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (240, 240, 240), 3)
            w.write(img)
        w.release()

        res = extract_frames_from_video(
            video_path=vpath,
            output_dir=frames_dir,
            source_id=f"vid_{vid_idx}",
            interval_sec=0.5,
            min_blur_var=5.0,
        )
        assert res["saved_frames"] >= 1
        all_items.extend(res["items"])

    ds_root = tmp_path / "bengaluru_garbage"
    report = split_grouped_dataset(frames_dir, ds_root, all_items, seed=42)
    assert report["total_images"] == len(all_items)
    assert report["leakage_free_by_source"] is True
    assert report["split_counts"]["train"] >= 1
    assert report["split_counts"]["val"] >= 1
    assert report["split_counts"]["test"] >= 1


def test_build15_versioned_model_registry_activate_and_rollback():
    headers = _admin_headers()

    # List models
    ls_res = client.get("/api/v1/ai/models", headers=headers)
    assert ls_res.status_code == 200
    assert ls_res.json()["active_version"] == "v1.0.0-baseline"

    # Register a candidate version pointing to the verified baseline file for test
    model_registry.register_model(
        version="v1.0.1-test",
        name="yolov8s-garbage-detection-test",
        checkpoint_path="backend/models/yolov8s-garbage-detection.pt",
        dataset_version="bengaluru_test",
    )

    act_res = client.post("/api/v1/ai/models/activate", headers=headers, json={"version": "v1.0.1-test"})
    assert act_res.status_code == 200
    assert act_res.json()["active_version"] == "v1.0.1-test"

    rb_res = client.post("/api/v1/ai/models/rollback", headers=headers)
    assert rb_res.status_code == 200
    assert rb_res.json()["active_version"] == "v1.0.0-baseline"

    diag = client.get("/api/v1/ai/diagnostics", headers=headers)
    assert diag.status_code == 200
    assert diag.json()["active_version"] == "v1.0.0-baseline"
    assert "runtime" in diag.json()
