"""
Dataset validation, duplicate-image detection, split-leakage verification,
and class distribution reporting for Clean Bengaluru CV evaluation.
"""

from __future__ import annotations
from collections import Counter
import hashlib
from pathlib import Path

CANONICAL_CLASSES = ["biological", "cardboard", "metal", "paper", "plastic", "other"]
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def find_duplicate_images(image_dir: str | Path) -> dict[str, list[str]]:
    """Return mapping of SHA-256 digest -> list of duplicate image filenames."""
    root = Path(image_dir)
    if not root.is_dir():
        return {}
    by_hash: dict[str, list[str]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            by_hash.setdefault(digest, []).append(str(p.relative_to(root)))
    return {h: files for h, files in by_hash.items() if len(files) > 1}


def validate_yolo_annotations(dataset_dir: str | Path, num_classes: int = 6) -> dict:
    """Validate YOLO .txt label files paired with images in dataset_dir."""
    root = Path(dataset_dir)
    images = sorted([p for p in root.glob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS])
    errors: list[str] = []
    class_counts: Counter[str] = Counter()
    labeled_images = 0

    for img_p in images:
        lbl_p = img_p.with_suffix(".txt")
        if not lbl_p.is_file():
            continue
        labeled_images += 1
        lines = lbl_p.read_text(encoding="utf-8").splitlines()
        for line_no, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            parts = stripped.split()
            if len(parts) < 5:
                errors.append(f"{lbl_p.name}:{line_no} expected >= 5 fields, got {len(parts)}")
                continue
            try:
                cls_id = int(parts[0])
                xc, yc, w, h = map(float, parts[1:5])
            except ValueError:
                errors.append(f"{lbl_p.name}:{line_no} non-numeric annotation values")
                continue

            if not (0 <= cls_id < num_classes):
                errors.append(f"{lbl_p.name}:{line_no} class_id {cls_id} out of range [0, {num_classes - 1}]")
                continue
            if not (0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
                errors.append(f"{lbl_p.name}:{line_no} normalized bbox out of bounds")
                continue

            cls_name = CANONICAL_CLASSES[cls_id] if cls_id < len(CANONICAL_CLASSES) else f"class_{cls_id}"
            class_counts[cls_name] += 1

    return {
        "dataset_dir": str(root),
        "total_images": len(images),
        "labeled_images": labeled_images,
        "unlabeled_images": len(images) - labeled_images,
        "total_annotations": sum(class_counts.values()),
        "class_distribution": dict(class_counts),
        "errors": errors,
        "valid": len(errors) == 0,
    }


def check_split_leakage(splits_dir: str | Path) -> dict:
    """Verify train/val/test split manifests have zero overlapping filenames."""
    root = Path(splits_dir)
    sets: dict[str, set[str]] = {}
    for split_name in ("train", "val", "test"):
        p = root / f"{split_name}.txt"
        if p.is_file():
            sets[split_name] = {line.strip() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()}
        else:
            sets[split_name] = set()

    overlaps = {
        "train_val": sorted(sets["train"] & sets["val"]),
        "train_test": sorted(sets["train"] & sets["test"]),
        "val_test": sorted(sets["val"] & sets["test"]),
    }
    has_leakage = any(bool(v) for v in overlaps.values())
    return {
        "counts": {k: len(v) for k, v in sets.items()},
        "overlaps": overlaps,
        "leakage_free": not has_leakage,
    }
