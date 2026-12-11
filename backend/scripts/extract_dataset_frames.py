#!/usr/bin/env python3
"""
Clean Bengaluru — Reproducible Video Frame Extraction for Dataset Engineering (Build 12).
Features:
- Configurable sampling interval
- Minimum resolution & Laplacian blur quality filtering
- Exact SHA-256 & perceptual average-hash near-duplicate rejection
- EXIF-free JPEG output + extraction manifest JSON
"""

from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import cv2
import numpy as np


def _dhash(gray_img: np.ndarray, hash_size: int = 8) -> int:
    resized = cv2.resize(gray_img, (hash_size + 1, hash_size))
    diff = resized[:, 1:] > resized[:, :-1]
    val = 0
    for bit in diff.flatten():
        val = (val << 1) | int(bool(bit))
    return val


def _hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def extract_frames_from_video(
    video_path: Path,
    output_dir: Path,
    source_id: str,
    camera_id: str = "unassigned",
    session_id: str = "session_01",
    interval_sec: float = 1.0,
    min_width: int = 640,
    min_height: int = 360,
    min_blur_var: float = 25.0,
    near_dup_hamming: int = 4,
) -> dict:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open video: {video_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    step = max(1, int(round(fps * interval_sec)))

    seen_sha: set[str] = set()
    seen_hashes: list[int] = []
    manifest: list[dict] = []
    rejected = {"resolution": 0, "blur": 0, "exact_dup": 0, "near_dup": 0}

    frame_idx = 0
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            if frame_idx % step == 0:
                h, w = frame.shape[:2]
                if w < min_width or h < min_height:
                    rejected["resolution"] += 1
                    frame_idx += 1
                    continue

                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                blur_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                if blur_var < min_blur_var:
                    rejected["blur"] += 1
                    frame_idx += 1
                    continue

                ph = _dhash(gray)
                if any(_hamming(ph, prev) <= near_dup_hamming for prev in seen_hashes):
                    rejected["near_dup"] += 1
                    frame_idx += 1
                    continue

                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                if not ok:
                    frame_idx += 1
                    continue
                jpg_bytes = buf.tobytes()
                sha = hashlib.sha256(jpg_bytes).hexdigest()
                if sha in seen_sha:
                    rejected["exact_dup"] += 1
                    frame_idx += 1
                    continue

                seen_sha.add(sha)
                seen_hashes.append(ph)
                ts_sec = round(frame_idx / fps, 2)
                fname = f"{source_id}_f{frame_idx:05d}.jpg"
                (output_dir / fname).write_bytes(jpg_bytes)
                manifest.append({
                    "image_id": fname,
                    "source_video": video_path.name,
                    "source_id": source_id,
                    "source_camera": camera_id,
                    "collection_session": session_id,
                    "frame_index": frame_idx,
                    "timestamp_sec": ts_sec,
                    "width": w,
                    "height": h,
                    "blur_var": round(blur_var, 2),
                    "sha256": sha,
                })
            frame_idx += 1
    finally:
        cap.release()

    return {
        "video": video_path.name,
        "total_frames_read": frame_idx,
        "saved_frames": len(manifest),
        "rejected": rejected,
        "items": manifest,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract quality-filtered dataset frames from roadside video")
    parser.add_argument("--video", required=True, help="Path to input video")
    parser.add_argument("--out-dir", default="datasets/bengaluru_garbage/extracted_frames", help="Output frame directory")
    parser.add_argument("--manifest", default="datasets/bengaluru_garbage/metadata/extraction_manifest.json", help="Manifest JSON path")
    parser.add_argument("--source-id", default="vid_01", help="Source video identifier")
    parser.add_argument("--camera-id", default="unassigned", help="Camera ID")
    parser.add_argument("--session-id", default="session_01", help="Collection session ID")
    parser.add_argument("--interval-sec", type=float, default=1.0, help="Sampling interval in seconds")
    parser.add_argument("--min-blur-var", type=float, default=25.0, help="Minimum Laplacian blur variance")
    args = parser.parse_args()

    res = extract_frames_from_video(
        video_path=Path(args.video),
        output_dir=Path(args.out_dir),
        source_id=args.source_id,
        camera_id=args.camera_id,
        session_id=args.session_id,
        interval_sec=args.interval_sec,
        min_blur_var=args.min_blur_var,
    )
    m_path = Path(args.manifest)
    m_path.parent.mkdir(parents=True, exist_ok=True)
    m_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"Extracted {res['saved_frames']} frames (rejected={res['rejected']}) -> {m_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
