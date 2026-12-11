from __future__ import annotations
import hashlib
import logging
import os
from pathlib import Path
from typing import NamedTuple

logger = logging.getLogger("clean_bengaluru.models")

class ModelSpec(NamedTuple):
    filename: str
    role: str
    expected_size: int
    expected_sha256: str
    download_url: str | None
    is_required: bool

# Official canonical model specifications for Clean Bengaluru
MODEL_SPECS: dict[str, ModelSpec] = {
    "yolov8s-garbage-detection.pt": ModelSpec(
        filename="yolov8s-garbage-detection.pt",
        role="Primary Garbage & Roadside Litter Detector (YOLOv8s)",
        expected_size=22584035,
        expected_sha256="ffe470066dba636741f3f62af94689673e45ef3d90917b981f4ea3ff7fe8bb8e",
        download_url=None, # Proprietary fine-tuned municipal weights
        is_required=True
    ),
    "yolov8n.pt": ModelSpec(
        filename="yolov8n.pt",
        role="Secondary Scene Context & False-Positive Suppressor (COCO)",
        expected_size=6549796,
        expected_sha256="f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36",
        download_url="https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt",
        is_required=False
    )
}

def get_default_models_dir() -> Path:
    """Resolve the default backend/models directory relative to this package."""
    configured = os.getenv("MODELS_DIR")
    if configured:
        p = Path(configured)
        if p.exists() or p.parent.exists():
            return p
    return Path(__file__).resolve().parents[2] / "models"

def compute_sha256(file_path: Path | str, chunk_size: int = 65536) -> str:
    """Compute SHA-256 hash of a file efficiently in binary chunks."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"Cannot hash non-existent file: {p}")
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()

def resolve_model_path(env_var: str, default_filename: str, fallback_candidates: list[str] | None = None) -> Path | None:
    """
    Resolve model checkpoint path in priority order:
    1. Explicit environment variable override.
    2. backend/models/{default_filename}.
    3. Alternate candidate names in backend/models or repo root.
    """
    configured = os.getenv(env_var)
    if configured:
        p = Path(configured)
        if p.is_file():
            return p
        if not p.is_absolute():
            repo_root = Path(__file__).resolve().parents[3]
            if (repo_root / p).is_file():
                return repo_root / p
        logger.warning(f"Configured {env_var}={configured} does not exist on disk.")

    models_dir = get_default_models_dir()
    primary = models_dir / default_filename
    if primary.is_file():
        return primary

    if fallback_candidates:
        root_dir = Path(__file__).resolve().parents[3]
        for name in fallback_candidates:
            c1 = models_dir / name
            if c1.is_file():
                return c1
            c2 = root_dir / name
            if c2.is_file():
                return c2

    return None

def verify_checkpoints(models_dir: Path | None = None) -> dict:
    """
    Inspect model directory and verify all specifications.
    Returns structured verification report with file existence, sizes, and checksums.
    """
    target_dir = models_dir or get_default_models_dir()
    report = {
        "models_dir": str(target_dir),
        "models_dir_exists": target_dir.is_dir(),
        "checkpoints": {},
        "all_required_present": True,
        "all_checksums_valid": True,
    }

    for filename, spec in MODEL_SPECS.items():
        # Check explicit environment override first
        env_var = "YOLO_MODEL_PATH" if "garbage" in filename else "SCENE_VALIDATOR_PATH"
        override = os.getenv(env_var)
        file_path = Path(override) if override and Path(override).is_file() else (target_dir / filename)
        
        info = {
            "filename": filename,
            "role": spec.role,
            "path": str(file_path),
            "is_required": spec.is_required,
            "exists": file_path.is_file(),
            "size_bytes": None,
            "size_mb": None,
            "sha256": None,
            "sha256_match": False,
            "error": None
        }

        if file_path.is_file():
            try:
                sz = file_path.stat().st_size
                info["size_bytes"] = sz
                info["size_mb"] = round(sz / (1024 * 1024), 2)
                h = compute_sha256(file_path)
                info["sha256"] = h
                info["sha256_match"] = (h.lower() == spec.expected_sha256.lower())
                if not info["sha256_match"]:
                    report["all_checksums_valid"] = False
                    info["error"] = f"Checksum mismatch. Expected: {spec.expected_sha256[:12]}..., Got: {h[:12]}..."
            except Exception as e:
                info["error"] = str(e)
                report["all_checksums_valid"] = False
        else:
            if spec.is_required:
                report["all_required_present"] = False
            info["error"] = "File not found"

        report["checkpoints"][filename] = info

    return report


import json
import sys
import threading
from datetime import datetime, timezone

REGISTRY_STATE_PATH = Path(__file__).resolve().parents[3] / "storage" / "model_registry.json"


class VersionedModelRegistry:
    """Manages versioned YOLO garbage detection models, activation, and safe rollback."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.active_version = "v1.0.0-baseline"
        self.models: dict[str, dict] = {
            "v1.0.0-baseline": {
                "version": "v1.0.0-baseline",
                "name": "yolov8s-garbage-detection",
                "checkpoint_path": "backend/models/yolov8s-garbage-detection.pt",
                "sha256": MODEL_SPECS["yolov8s-garbage-detection.pt"].expected_sha256,
                "classes": ["biological", "cardboard", "metal", "paper", "plastic", "other"],
                "dataset_version": "initial_pretrained_municipal",
                "created_at": "2026-10-13T00:00:00+00:00",
            }
        }
        self.history: list[dict] = []
        if "pytest" not in sys.modules:
            self._load()

    def _save(self) -> None:
        if "pytest" in sys.modules:
            return
        try:
            REGISTRY_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = REGISTRY_STATE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps({
                "active_version": self.active_version,
                "models": self.models,
                "history": self.history,
            }, indent=2), encoding="utf-8")
            tmp.replace(REGISTRY_STATE_PATH)
        except Exception as exc:
            logger.warning("Failed to save model_registry.json: %s", exc)

    def _load(self) -> None:
        if not REGISTRY_STATE_PATH.is_file():
            return
        try:
            d = json.loads(REGISTRY_STATE_PATH.read_text(encoding="utf-8"))
            self.active_version = d.get("active_version", self.active_version)
            self.models.update(d.get("models", {}))
            self.history = d.get("history", [])
        except Exception as exc:
            logger.warning("Failed to load model_registry.json: %s", exc)

    def register_model(self, version: str, name: str, checkpoint_path: str, dataset_version: str = "bengaluru_garbage") -> dict:
        p = Path(checkpoint_path)
        if not p.is_file():
            repo_root = Path(__file__).resolve().parents[3]
            if (repo_root / p).is_file():
                p = repo_root / p
            else:
                raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")
        sha = compute_sha256(p)
        rec = {
            "version": version,
            "name": name,
            "checkpoint_path": str(checkpoint_path),
            "sha256": sha,
            "classes": ["biological", "cardboard", "metal", "paper", "plastic", "other"],
            "dataset_version": dataset_version,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.models[version] = rec
            self._save()
        return rec

    def activate(self, version: str, actor: str = "admin") -> dict:
        with self._lock:
            if version not in self.models:
                raise KeyError(f"Unknown model version: {version}")
            prev = self.active_version
            self.active_version = version
            self.history.append({
                "action": "activate",
                "from_version": prev,
                "to_version": version,
                "actor": actor,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            self._save()
            return self.models[version]

    def rollback(self, actor: str = "admin") -> dict:
        with self._lock:
            target = "v1.0.0-baseline"
            for ev in reversed(self.history):
                if ev.get("action") == "activate" and ev.get("from_version") in self.models and ev.get("from_version") != self.active_version:
                    target = ev["from_version"]
                    break
            prev = self.active_version
            self.active_version = target
            self.history.append({
                "action": "rollback",
                "from_version": prev,
                "to_version": target,
                "actor": actor,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            self._save()
            return self.models[target]


model_registry = VersionedModelRegistry()
