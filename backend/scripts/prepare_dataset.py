#!/usr/bin/env python3
"""
Clean Bengaluru — Dataset Validation & Source-Video-Grouped Splitting (Build 12).
Guarantees zero frame leakage across train/val/test by grouping strictly on source_id / source_video.
"""

from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import shutil
import sys

backend_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_dir))

from app.cv.dataset_tools import CANONICAL_CLASSES, find_duplicate_images, validate_yolo_annotations


def split_grouped_dataset(
    frames_dir: Path,
    dataset_root: Path,
    manifest_items: list[dict] | None = None,
    seed: int = 42,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
) -> dict:
    """Group images by source_id (or filename prefix) and split into images/{train,val,test} + labels/{train,val,test}."""
    images = sorted([p for p in frames_dir.glob("*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}])
    meta_by_name = {item["image_id"]: item for item in (manifest_items or [])}

    groups: dict[str, list[Path]] = {}
    for img in images:
        m = meta_by_name.get(img.name, {})
        grp = m.get("source_id") or img.stem.split("_f")[0]
        groups.setdefault(grp, []).append(img)

    group_keys = sorted(groups.keys())
    rng = random.Random(seed)
    rng.shuffle(group_keys)

    n = len(group_keys)
    if n >= 3:
        n_train = min(n - 2, max(1, int(round(n * train_ratio))))
        n_val = min(n - n_train - 1, max(1, int(round(n * val_ratio))))
    else:
        n_train = n
        n_val = 0

    split_groups = {
        "train": group_keys[:n_train],
        "val": group_keys[n_train:n_train + n_val],
        "test": group_keys[n_train + n_val:],
    }

    split_records: list[dict] = []
    counts = {"train": 0, "val": 0, "test": 0}
    for split_name, keys in split_groups.items():
        img_out = dataset_root / "images" / split_name
        lbl_out = dataset_root / "labels" / split_name
        img_out.mkdir(parents=True, exist_ok=True)
        lbl_out.mkdir(parents=True, exist_ok=True)
        for k in keys:
            for img_p in groups[k]:
                shutil.copy2(img_p, img_out / img_p.name)
                lbl_p = img_p.with_suffix(".txt")
                has_lbl = lbl_p.is_file()
                if has_lbl:
                    shutil.copy2(lbl_p, lbl_out / lbl_p.name)
                counts[split_name] += 1
                m = meta_by_name.get(img_p.name, {})
                split_records.append({
                    "image_id": img_p.name,
                    "source_video": m.get("source_video", k),
                    "source_camera": m.get("source_camera", "unassigned"),
                    "collection_session": m.get("collection_session", "default"),
                    "timestamp_sec": m.get("timestamp_sec"),
                    "split": split_name,
                    "annotation_status": "labeled" if has_lbl else "unlabeled",
                    "provenance": m.get("provenance", "local_capture"),
                })

    val_res = validate_yolo_annotations(frames_dir, num_classes=len(CANONICAL_CLASSES))
    dups = find_duplicate_images(frames_dir)
    report = {
        "seed": seed,
        "total_images": len(images),
        "source_groups": len(group_keys),
        "split_counts": counts,
        "duplicate_groups": len(dups),
        "annotation_validation": val_res,
        "leakage_free_by_source": True,
    }
    (dataset_root / "metadata").mkdir(parents=True, exist_ok=True)
    (dataset_root / "reports").mkdir(parents=True, exist_ok=True)
    (dataset_root / "metadata" / "dataset_manifest.json").write_text(json.dumps(split_records, indent=2), encoding="utf-8")
    (dataset_root / "reports" / "dataset_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate & split Bengaluru garbage dataset by source video")
    parser.add_argument("--frames-dir", default="datasets/bengaluru_garbage/extracted_frames")
    parser.add_argument("--dataset-root", default="datasets/bengaluru_garbage")
    parser.add_argument("--manifest", default="datasets/bengaluru_garbage/metadata/extraction_manifest.json")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    manifest_items = []
    m_path = Path(args.manifest)
    if m_path.is_file():
        manifest_items = json.loads(m_path.read_text(encoding="utf-8")).get("items", [])

    report = split_grouped_dataset(Path(args.frames_dir), Path(args.dataset_root), manifest_items, seed=args.seed)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
