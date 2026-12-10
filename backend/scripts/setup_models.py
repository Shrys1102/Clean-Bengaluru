#!/usr/bin/env python3
"""
Clean Bengaluru - Model Checkpoint Verification & Setup Utility
Verifies the presence and SHA-256 checksums of the required YOLO model checkpoints:
1. yolov8s-garbage-detection.pt (Primary fine-tuned municipal garbage detector)
2. yolov8n.pt (Secondary COCO scene context & false-positive validator)

Usage:
    python backend/scripts/setup_models.py --verify
    python backend/scripts/setup_models.py --download-scene-validator
"""

import argparse
import sys
import urllib.request
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))

from app.cv.model_registry import (
    MODEL_SPECS,
    compute_sha256,
    get_default_models_dir,
    verify_checkpoints,
)

def download_file(url: str, dest_path: Path):
    print(f"Downloading from {url} to {dest_path.name}...")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = dest_path.with_suffix(".tmp")
    
    def report_progress(block_num, block_size, total_size):
        if total_size > 0:
            percent = min(100, block_num * block_size * 100 // total_size)
            sys.stdout.write(f"\r  Progress: {percent}% ({block_num * block_size // 1024} KB / {total_size // 1024} KB)")
            sys.stdout.flush()

    urllib.request.urlretrieve(url, temp_path, reporthook=report_progress)
    sys.stdout.write("\n")
    temp_path.replace(dest_path)
    print(f"Downloaded successfully: {dest_path.name}")

def main():
    parser = argparse.ArgumentParser(description="Clean Bengaluru Model Setup & Verification")
    parser.add_argument("--verify", action="store_true", help="Verify model presence and checksums")
    parser.add_argument("--download-scene-validator", action="store_true", help="Download official yolov8n.pt if missing")
    args = parser.parse_args()

    models_dir = get_default_models_dir()
    models_dir.mkdir(parents=True, exist_ok=True)
    
    print("==================================================")
    print("CLEAN BENGALURU - MODEL CHECKPOINT VERIFICATION")
    print(f"Models Directory: {models_dir}")
    print("==================================================")

    if args.download_scene_validator:
        scene_spec = MODEL_SPECS.get("yolov8n.pt")
        target_path = models_dir / "yolov8n.pt"
        if not target_path.is_file() and scene_spec and scene_spec.download_url:
            download_file(scene_spec.download_url, target_path)

    report = verify_checkpoints(models_dir)

    all_ok = True
    for fname, info in report["checkpoints"].items():
        print(f"\nModel: {fname}")
        print(f"  Role: {info['role']}")
        print(f"  Path: {info['path']}")
        print(f"  Required: {info['is_required']}")
        
        if info["exists"]:
            print(f"  Status: PRESENT ({info['size_mb']} MB)")
            print(f"  SHA256: {info['sha256']}")
            if info["sha256_match"]:
                print("  Checksum: MATCH [OK]")
            else:
                print(f"  Checksum: MISMATCH [WARNING] - {info['error']}")
                all_ok = False
        else:
            print("  Status: MISSING")
            if info["is_required"]:
                print("  [ERROR] This is the primary garbage detection checkpoint required for AI inference.")
                print(f"          Please ensure '{fname}' is placed into {models_dir}.")
                all_ok = False
            else:
                print("  [NOTE] Optional secondary validator missing. Context suppression will gracefully degrade.")
                print("         Run with --download-scene-validator to fetch it automatically.")

    print("\n--------------------------------------------------")
    if all_ok and report["all_required_present"]:
        print("RESULT: ALL REQUIRED MODEL CHECKPOINTS VERIFIED AND READY.")
        return 0
    else:
        print("RESULT: VERIFICATION FAILED. Review warnings/errors above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
