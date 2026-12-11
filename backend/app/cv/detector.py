from __future__ import annotations
from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
import time
from typing import Sequence
import cv2
import numpy as np

from app.cv.roi import (
    ROIPolygon,
    box_intersects_roi,
    draw_roi_visualization,
    get_roi_for_source,
    calculate_union_garbage_area,
    calculate_union_garbage_masks
)
from app.cv.density import DensityAssessment, DensityConfig, estimate_garbage_density
from app.cv.model_registry import resolve_model_path, verify_checkpoints

logger = logging.getLogger("clean_bengaluru.cv")

# Standard taxonomy of roadside garbage / litter classes in municipal waste datasets (TACO, RoLID, TrashCan)
DEFAULT_GARBAGE_CLASSES: set[str] = {
    "garbage", "trash", "litter", "waste", "debris", "dumping", "refuse",
    "plastic", "plastic_bag", "plastic_bottle", "cardboard", "can", "bottle",
    "overflowing_bin", "rubbish", "construction_waste", "roadside_waste",
    "bio_waste", "hazardous_waste", "dry_waste", "wet_waste",
    "biological", "metal", "paper", "other"
}

# COCO context classes used to suppress false positive waste detections
COCO_VEHICLE_CLASSES: set[str] = {"bicycle", "car", "motorcycle", "bus", "train", "truck"}
COCO_ANIMAL_CLASSES: set[str] = {"bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe"}

@dataclass
class DetectionBox:
    """Individual object detection bounding box with validation metadata and optional mask."""
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float
    class_id: int
    class_name: str
    in_roi: bool = True
    roi_intersection_area: float = 0.0
    validation_status: str = "accepted"       # "accepted", "rejected_clothing_overlap", "rejected_vehicle_overlap", "rejected_outside_roi", "rejected_low_confidence"
    person_overlap_ratio: float = 0.0
    vehicle_overlap_ratio: float = 0.0
    mask: np.ndarray | None = None            # 2D binary numpy array if instance segmentation is available

    @property
    def has_mask(self) -> bool:
        return self.mask is not None and self.mask.size > 0

    def to_dict(self) -> dict:
        return {
            "x1": self.x1,
            "y1": self.y1,
            "x2": self.x2,
            "y2": self.y2,
            "confidence": round(self.confidence, 4),
            "class_id": self.class_id,
            "class_name": self.class_name,
            "in_roi": self.in_roi,
            "roi_intersection_area": round(self.roi_intersection_area, 2),
            "validation_status": self.validation_status,
            "person_overlap_ratio": round(self.person_overlap_ratio, 4),
            "vehicle_overlap_ratio": round(self.vehicle_overlap_ratio, 4),
            "has_mask": self.has_mask
        }


@dataclass
class InferenceOutput:
    """Complete structured output from AI garbage detection and density estimation."""
    status: str                         # "completed", "no_detections", "model_unavailable", "incompatible_classes", "failed"
    model_id: str
    model_type: str                     # "ultralytics_yolo", "custom", "none"
    model_path: str | None
    detected_classes: list[str]
    valid_garbage_detections: list[DetectionBox]
    other_detections: list[DetectionBox]
    density: DensityAssessment
    annotated_image_rel_path: str | None
    inference_time_ms: float
    model_task: str = "detect"          # "detect" or "segment"
    estimation_mode: str = "bounding_box_union" # "instance_segmentation" or "bounding_box_union"
    class_counts: dict[str, int] = field(default_factory=dict)
    warning_messages: list[str] = field(default_factory=list)
    error_message: str | None = None

    @property
    def density_score(self) -> int | None:
        return self.density.density_score

    @property
    def severity(self) -> str | None:
        return self.density.severity

    @property
    def valid_detection_count(self) -> int:
        return len(self.valid_garbage_detections)

    @property
    def total_raw_detections(self) -> int:
        return len(self.valid_garbage_detections) + len(self.other_detections)

    @property
    def annotated_image(self) -> str | None:
        return self.annotated_image_rel_path

    @property
    def visible_garbage_percentage(self) -> float:
        return getattr(self.density, "visible_garbage_percentage", 0.0)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "model_id": self.model_id,
            "model_type": self.model_type,
            "model_task": self.model_task,
            "estimation_mode": self.estimation_mode,
            "model_path": self.model_path,
            "detected_classes": self.detected_classes,
            "class_counts": self.class_counts,
            "valid_detection_count": len(self.valid_garbage_detections),
            "valid_garbage_detections": [d.to_dict() for d in self.valid_garbage_detections],
            "other_detections": [d.to_dict() for d in self.other_detections],
            "density_score": self.density.density_score,
            "severity": self.density.severity,
            "count_ratio": self.density.count_ratio,
            "area_ratio": self.density.area_ratio,
            "visible_garbage_area_px": self.density.visible_garbage_area_px,
            "visible_garbage_percentage": self.visible_garbage_percentage,
            "roi_area_px": self.density.roi_area_px,
            "annotated_image_url": self.annotated_image_rel_path,
            "inference_time_ms": round(self.inference_time_ms, 2),
            "warning_messages": self.warning_messages,
            "error_message": self.error_message
        }


class GarbageDetector:
    """
    Modular Computer Vision Roadside Garbage Detector & Density Pipeline.
    Loads YOLO checkpoints (Ultralytics detection or instance segmentation) with class validation.
    Integrates multi-class context scene validation to suppress human clothing, vehicle, and clutter false positives.
    """

    def __init__(
        self,
        model_path: str | None = None,
        conf_threshold: float | None = None,
        iou_threshold: float | None = None,
        garbage_classes: set[str] | None = None,
        confidence_threshold: float | None = None,
        scene_validator_path: str | None = None,
        max_person_overlap: float = 0.70,
        max_vehicle_overlap: float = 0.60,
        class_conf_thresholds: dict[str, float] | None = None,
        imgsz: int | None = None,
        device: str | None = None,
    ):
        env_conf = float(os.getenv("YOLO_CONF_THRESHOLD", os.getenv("DENSITY_MIN_CONF", "0.25")))
        env_iou = float(os.getenv("YOLO_IOU_THRESHOLD", "0.45"))
        self.conf_threshold = confidence_threshold if confidence_threshold is not None else (conf_threshold if conf_threshold is not None else env_conf)
        self.iou_threshold = iou_threshold if iou_threshold is not None else env_iou
        self.imgsz = imgsz if imgsz is not None else int(os.getenv("YOLO_IMGSZ", "640"))
        self.device = device or os.getenv("YOLO_DEVICE", "cpu")
        self.target_garbage_classes = garbage_classes or DEFAULT_GARBAGE_CLASSES
        self.max_person_overlap = max_person_overlap
        self.max_vehicle_overlap = max_vehicle_overlap
        
        # Per-class confidence thresholds (e.g. 'other' requires higher confidence)
        self.class_conf_thresholds: dict[str, float] = class_conf_thresholds or {
            "other": max(self.conf_threshold, 0.35)
        }
        
        configured_path = model_path or os.getenv("YOLO_MODEL_PATH")
        self.model = None
        self.model_id = "unconfigured"
        self.model_task = "detect"         # "detect" or "segment"
        self.model_classes: dict[int, str] = {}
        self.has_garbage_classes = False
        self.load_error: str | None = None

        if configured_path:
            p_cfg = Path(configured_path)
            if not p_cfg.is_file() and not p_cfg.is_absolute():
                repo_root = Path(__file__).resolve().parents[3]
                if (repo_root / p_cfg).is_file():
                    configured_path = str(repo_root / p_cfg)
            self.model_path = configured_path
            self._load_model(configured_path)
        else:
            resolved = resolve_model_path(
                "YOLO_MODEL_PATH",
                "yolov8s-garbage-detection.pt",
                fallback_candidates=["roadside_garbage_yolov8s.pt", "roadside_garbage_yolov8n.pt"]
            )
            if resolved:
                self.model_path = str(resolved)
                self._load_model(str(resolved))
            else:
                self.model_path = None
                self.load_error = "No YOLO model checkpoint configured or found in models/ directory."
                logger.info(self.load_error)

        # Scene context / human & vehicle false-positive validator
        self.scene_validator = None
        self.scene_validator_path = None
        self._load_scene_validator(scene_validator_path)

    def _load_scene_validator(self, path_str: str | None = None) -> bool:
        """Attempt loading secondary scene/person/vehicle validator model."""
        if path_str:
            p = Path(path_str)
            if not p.is_file() and not p.is_absolute():
                repo_root = Path(__file__).resolve().parents[3]
                if (repo_root / p).is_file():
                    p = repo_root / p
            if p.is_file():
                try:
                    from ultralytics import YOLO
                    self.scene_validator = YOLO(str(p))
                    self.scene_validator_path = str(p)
                    logger.info(f"Loaded scene validator from {p.name}")
                    return True
                except Exception as exc:
                    logger.warning(f"Failed to load scene validator from {p.name}: {exc}")
                    return False

        resolved = resolve_model_path(
            "SCENE_VALIDATOR_PATH",
            "yolov8n.pt",
            fallback_candidates=["scene_validator.pt"]
        )
        if resolved:
            try:
                from ultralytics import YOLO
                self.scene_validator = YOLO(str(resolved))
                self.scene_validator_path = str(resolved)
                logger.info(f"Loaded scene validator from default checkpoint {resolved.name}")
                return True
            except Exception as exc:
                logger.warning(f"Failed to load scene validator from {resolved.name}: {exc}")
        return False

    def _load_model(self, path_str: str) -> bool:
        """Attempt loading Ultralytics model and inspect its class vocabulary and task type."""
        p = Path(path_str)
        if not p.is_file():
            self.load_error = f"Model checkpoint file not found: {path_str}"
            self.model = None
            return False

        try:
            from ultralytics import YOLO
            self.model = YOLO(str(p))
            self.model_id = p.stem
            self.model_path = str(p)

            # Determine model task: "segment" or "detect"
            task_attr = getattr(self.model, "task", None)
            if task_attr:
                self.model_task = str(task_attr).lower()
            elif hasattr(self.model, "overrides") and isinstance(self.model.overrides, dict):
                self.model_task = self.model.overrides.get("task", "detect").lower()
            else:
                self.model_task = "detect"

            # Validate classes
            if hasattr(self.model, "names") and isinstance(self.model.names, dict):
                self.model_classes = {int(k): str(v).lower().strip() for k, v in self.model.names.items()}
            elif hasattr(self.model, "names") and isinstance(self.model.names, list):
                self.model_classes = {idx: str(v).lower().strip() for idx, v in enumerate(self.model.names)}

            # Check if any model class corresponds to roadside garbage/litter
            matched = set(self.model_classes.values()).intersection(self.target_garbage_classes)
            if matched:
                self.has_garbage_classes = True
                self.load_error = None
                logger.info(f"Loaded garbage model '{self.model_id}' (task={self.model_task}) with classes: {matched}")
            else:
                self.has_garbage_classes = False
                self.load_error = (
                    f"Model '{self.model_id}' does not contain recognized roadside garbage classes. "
                    f"Available classes: {list(self.model_classes.values())[:10]}... "
                    f"Please provide a model trained on TACO, RoLID, or municipal waste."
                )
                logger.warning(self.load_error)
            return True
        except Exception as exc:
            self.model = None
            self.load_error = f"Failed to load YOLO model: {exc}"
            logger.error(self.load_error)
            return False

    def get_diagnostics(self) -> dict:
        """Return structured runtime diagnostics for administrators and readiness checks."""
        return {
            "primary_loaded": self.model is not None,
            "has_garbage_classes": self.has_garbage_classes,
            "scene_validator_loaded": self.scene_validator is not None,
            "model_id": self.model_id,
            "model_task": self.model_task,
            "model_path": Path(self.model_path).name if self.model_path else None,
            "classes": list(self.model_classes.values()),
            "conf_threshold": self.conf_threshold,
            "iou_threshold": self.iou_threshold,
            "imgsz": self.imgsz,
            "device": self.device,
            "load_error": self.load_error,
        }

    def is_available(self) -> bool:
        """True if a valid model is loaded with compatible garbage classes."""
        return self.model is not None and self.has_garbage_classes

    def map_class_id(self, class_id: int) -> str:
        """Map raw integer class ID to checkpoint class label truthfully."""
        if hasattr(self, "model_classes") and self.model_classes and class_id in self.model_classes:
            return self.model_classes[class_id]
        return f"unknown_{class_id}"

    @staticmethod
    def _compute_box_overlap(
        box1: tuple[float, float, float, float] | list[float],
        box2: tuple[float, float, float, float] | list[float],
    ) -> float:
        """Compute the fraction of box1 covered by box2 (intersection / box1_area)."""
        x1_a, y1_a, x2_a, y2_a = box1
        x1_b, y1_b, x2_b, y2_b = box2

        ix1 = max(x1_a, x1_b)
        iy1 = max(y1_a, y1_b)
        ix2 = min(x2_a, x2_b)
        iy2 = min(y2_a, y2_b)

        inter_w = max(0.0, ix2 - ix1)
        inter_h = max(0.0, iy2 - iy1)
        inter_area = inter_w * inter_h

        box1_area = max(1e-6, (x2_a - x1_a) * (y2_a - y1_a))
        return float(inter_area / box1_area)

    def detect_and_estimate(
        self,
        image_path: str | Path | np.ndarray,
        source: str = "citizen",
        roi: ROIPolygon | None = None,
        output_dir: Path | None = None,
        density_config: DensityConfig | None = None
    ) -> InferenceOutput:
        """
        Execute full detection and density estimation pipeline on an evidence image:
        1. Preprocess & validate image.
        2. Verify model availability and compatibility.
        3. Run YOLO inference (detection or instance segmentation).
        4. Apply scene context validation (person clothing and vehicle overlap suppression).
        5. Filter and intersect with roadside ROI.
        6. Calculate density score, severity, and visible area coverage.
        7. Draw annotated evidence image with bounding boxes, optional masks, and ROI overlay.
        """
        start_time = time.perf_counter()
        effective_roi = roi or get_roi_for_source(source)
        warnings: list[str] = []

        if isinstance(image_path, np.ndarray):
            img_bgr = image_path
            img_p = Path("in_memory_image.jpg")
        else:
            try:
                img_p = Path(image_path)
            except Exception:
                elapsed = (time.perf_counter() - start_time) * 1000
                assessment = estimate_garbage_density([], effective_roi, 0, 0, density_config, inference_status="failed", error_message="Invalid image input")
                return InferenceOutput(
                    status="failed",
                    model_id=self.model_id,
                    model_type="none",
                    model_path=self.model_path,
                    detected_classes=[],
                    valid_garbage_detections=[],
                    other_detections=[],
                    density=assessment,
                    annotated_image_rel_path=None,
                    inference_time_ms=elapsed,
                    error_message="Invalid image input type"
                )

            if not img_p.is_file():
                elapsed = (time.perf_counter() - start_time) * 1000
                assessment = estimate_garbage_density([], effective_roi, 0, 0, density_config, inference_status="failed", error_message="Image file not found")
                return InferenceOutput(
                    status="failed",
                    model_id=self.model_id,
                    model_type="none",
                    model_path=self.model_path,
                    detected_classes=[],
                    valid_garbage_detections=[],
                    other_detections=[],
                    density=assessment,
                    annotated_image_rel_path=None,
                    inference_time_ms=elapsed,
                    error_message=f"Image file does not exist: {img_p.name}"
                )

            # 1. Image Preprocessing & Validation
            img_bgr = cv2.imread(str(img_p))
            if img_bgr is None:
                elapsed = (time.perf_counter() - start_time) * 1000
                assessment = estimate_garbage_density([], effective_roi, 0, 0, density_config, inference_status="failed", error_message="Corrupted or unreadable image")
                return InferenceOutput(
                    status="failed",
                    model_id=self.model_id,
                    model_type="none",
                    model_path=self.model_path,
                    detected_classes=[],
                    valid_garbage_detections=[],
                    other_detections=[],
                    density=assessment,
                    annotated_image_rel_path=None,
                    inference_time_ms=elapsed,
                    error_message="Image could not be decoded by OpenCV"
                )

        h, w = img_bgr.shape[:2]

        # 2. Check model availability
        if self.model is None:
            elapsed = (time.perf_counter() - start_time) * 1000
            assessment = estimate_garbage_density([], effective_roi, w, h, density_config, inference_status="model_unavailable", error_message=self.load_error or "Model not configured")
            return InferenceOutput(
                status="model_unavailable",
                model_id=self.model_id,
                model_type="none",
                model_path=self.model_path,
                detected_classes=[],
                valid_garbage_detections=[],
                other_detections=[],
                density=assessment,
                annotated_image_rel_path=None,
                inference_time_ms=elapsed,
                error_message=self.load_error or "AI analysis unavailable — model not configured"
            )

        if not self.has_garbage_classes:
            elapsed = (time.perf_counter() - start_time) * 1000
            assessment = estimate_garbage_density([], effective_roi, w, h, density_config, inference_status="incompatible_classes", error_message=self.load_error)
            return InferenceOutput(
                status="incompatible_classes",
                model_id=self.model_id,
                model_type="ultralytics_yolo",
                model_path=self.model_path,
                detected_classes=list(self.model_classes.values()),
                valid_garbage_detections=[],
                other_detections=[],
                density=assessment,
                annotated_image_rel_path=None,
                inference_time_ms=elapsed,
                error_message=self.load_error
            )

        # 3. Real YOLO Inference
        try:
            results = self.model.predict(
                source=img_bgr,
                conf=self.conf_threshold,
                iou=self.iou_threshold,
                imgsz=self.imgsz,
                device=self.device,
                verbose=False
            )
        except Exception as exc:
            elapsed = (time.perf_counter() - start_time) * 1000
            assessment = estimate_garbage_density([], effective_roi, w, h, density_config, inference_status="failed", error_message=str(exc))
            return InferenceOutput(
                status="failed",
                model_id=self.model_id,
                model_type="ultralytics_yolo",
                model_path=self.model_path,
                detected_classes=[],
                valid_garbage_detections=[],
                other_detections=[],
                density=assessment,
                annotated_image_rel_path=None,
                inference_time_ms=elapsed,
                error_message=f"Inference execution failed: {exc}"
            )

        # 4. Context Scene Validation (Humans & Vehicles)
        person_mask = None
        has_persons = False
        vehicle_mask = None
        has_vehicles = False

        if self.scene_validator is not None:
            try:
                ctx_results = self.scene_validator.predict(
                    source=img_bgr,
                    conf=0.25,
                    verbose=False
                )
                person_mask = np.zeros((h, w), dtype=np.uint8)
                vehicle_mask = np.zeros((h, w), dtype=np.uint8)

                for cr in ctx_results:
                    if cr.boxes is not None and len(cr.boxes) > 0:
                        for cb in cr.boxes:
                            cls_idx = int(cb.cls[0].cpu().numpy())
                            cls_title = (
                                self.scene_validator.names.get(cls_idx, "").lower()
                                if hasattr(self.scene_validator, "names") and isinstance(self.scene_validator.names, dict)
                                else ("person" if cls_idx == 0 else "")
                            )
                            px1, py1, px2, py2 = map(int, cb.xyxy[0].cpu().numpy()[:4])
                            px1, py1 = max(0, px1), max(0, py1)
                            px2, py2 = min(w, px2), min(h, py2)

                            if cls_idx == 0 or cls_title == "person":
                                has_persons = True
                                person_mask[py1:py2, px1:px2] = 1
                            elif cls_title in COCO_VEHICLE_CLASSES:
                                has_vehicles = True
                                vehicle_mask[py1:py2, px1:px2] = 1
            except Exception as ctx_exc:
                logger.warning(f"Scene validator execution error: {ctx_exc}")
                person_mask = None
                has_persons = False
                vehicle_mask = None
                has_vehicles = False

        valid_garbage: list[DetectionBox] = []
        other_detections: list[DetectionBox] = []
        detected_class_names: set[str] = set()
        class_counts: dict[str, int] = {}
        has_segmentation_masks = False

        for res in results:
            if res.boxes is None or len(res.boxes) == 0:
                continue

            # Check if instance segmentation masks are available
            raw_masks = None
            if hasattr(res, "masks") and res.masks is not None and len(res.masks) > 0:
                has_segmentation_masks = True
                try:
                    # masks.data is (N, H, W) tensor
                    raw_masks = res.masks.data.cpu().numpy()
                except Exception:
                    raw_masks = None

            for idx, b in enumerate(res.boxes):
                coords = b.xyxy[0].cpu().numpy()
                x1, y1, x2, y2 = map(int, coords[:4])
                conf = float(b.conf[0].cpu().numpy())
                cls_id = int(b.cls[0].cpu().numpy())
                cls_name = self.model_classes.get(cls_id, f"class_{cls_id}")
                detected_class_names.add(cls_name)

                # Check ROI intersection
                intersects, inter_area = box_intersects_roi((x1, y1, x2, y2), effective_roi, w, h)

                # Check human / clothing overlap ratio
                person_overlap_ratio = 0.0
                box_area = max(1, (x2 - x1) * (y2 - y1))
                if has_persons and person_mask is not None:
                    overlap_px = person_mask[max(0, y1):min(h, y2), max(0, x1):min(w, x2)].sum()
                    person_overlap_ratio = float(overlap_px) / float(box_area)

                # Check vehicle overlap ratio
                vehicle_overlap_ratio = 0.0
                if has_vehicles and vehicle_mask is not None:
                    v_overlap_px = vehicle_mask[max(0, y1):min(h, y2), max(0, x1):min(w, x2)].sum()
                    vehicle_overlap_ratio = float(v_overlap_px) / float(box_area)

                # Process segmentation mask if available
                box_mask = None
                if raw_masks is not None and idx < len(raw_masks):
                    rm = raw_masks[idx]
                    if rm.shape[:2] != (h, w):
                        box_mask = cv2.resize((rm > 0.5).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
                    else:
                        box_mask = (rm > 0.5).astype(np.uint8)

                # Class-specific confidence check
                min_class_conf = self.class_conf_thresholds.get(cls_name, self.conf_threshold)
                passes_conf = (conf >= min_class_conf)

                is_clothing_fp = (person_overlap_ratio >= self.max_person_overlap and has_persons)
                is_vehicle_fp = (vehicle_overlap_ratio >= self.max_vehicle_overlap and has_vehicles)

                if is_clothing_fp:
                    val_status = "rejected_clothing_overlap"
                    warnings.append(f"Suppressed {cls_name} false-positive overlapping human subject ({person_overlap_ratio:.1%}).")
                elif is_vehicle_fp:
                    val_status = "rejected_vehicle_overlap"
                    warnings.append(f"Suppressed {cls_name} false-positive overlapping vehicle ({vehicle_overlap_ratio:.1%}).")
                elif not intersects:
                    val_status = "rejected_outside_roi"
                elif not passes_conf:
                    val_status = "rejected_low_confidence"
                else:
                    val_status = "accepted"

                det = DetectionBox(
                    x1=x1, y1=y1, x2=x2, y2=y2,
                    confidence=conf,
                    class_id=cls_id,
                    class_name=cls_name,
                    in_roi=intersects,
                    roi_intersection_area=inter_area,
                    validation_status=val_status,
                    person_overlap_ratio=person_overlap_ratio,
                    vehicle_overlap_ratio=vehicle_overlap_ratio,
                    mask=box_mask
                )

                if val_status == "accepted" and cls_name in self.target_garbage_classes:
                    valid_garbage.append(det)
                    class_counts[cls_name] = class_counts.get(cls_name, 0) + 1
                else:
                    other_detections.append(det)

        # 5. Determine estimation mode and calculate density
        estimation_mode = "instance_segmentation" if has_segmentation_masks else "bounding_box_union"
        raw_box_tuples = [(d.x1, d.y1, d.x2, d.y2, d.confidence, d.class_name) for d in valid_garbage]
        valid_masks = [d.mask for d in valid_garbage if d.has_mask] if has_segmentation_masks else None

        assessment = estimate_garbage_density(
            boxes=raw_box_tuples,
            roi=effective_roi,
            image_width=w,
            image_height=h,
            config=density_config,
            inference_status="completed",
            masks=valid_masks,
            estimation_mode=estimation_mode
        )

        # 6. Generate Annotated Evidence Image
        annotated_rel_path = None
        if output_dir:
            out_d = Path(output_dir)
            out_d.mkdir(parents=True, exist_ok=True)
            annotated_filename = f"annotated_{img_p.name}"
            annotated_full_path = out_d / annotated_filename
            vis_img = draw_roi_visualization(
                image=img_bgr,
                roi=effective_roi,
                boxes=raw_box_tuples,
                masks=valid_masks
            )
            cv2.imwrite(str(annotated_full_path), vis_img)
            annotated_rel_path = f"/uploads/{annotated_filename}"

        elapsed = (time.perf_counter() - start_time) * 1000
        status_result = "completed" if valid_garbage else "no_detections"

        return InferenceOutput(
            status=status_result,
            model_id=self.model_id,
            model_type="ultralytics_yolo",
            model_task=self.model_task,
            estimation_mode=estimation_mode,
            model_path=self.model_path,
            detected_classes=sorted(detected_class_names),
            class_counts=class_counts,
            valid_garbage_detections=valid_garbage,
            other_detections=other_detections,
            density=assessment,
            annotated_image_rel_path=annotated_rel_path,
            inference_time_ms=elapsed,
            warning_messages=warnings
        )

    detect = detect_and_estimate


# Global singleton detector instance (thread-safe reload for model activation/rollback)
import threading as _threading
_detector_lock = _threading.RLock()
_detector_instance: GarbageDetector | None = None

def get_detector() -> GarbageDetector:
    global _detector_instance
    with _detector_lock:
        if _detector_instance is None:
            _detector_instance = GarbageDetector()
        return _detector_instance

def reload_detector(model_path: str | None = None) -> GarbageDetector:
    global _detector_instance
    with _detector_lock:
        _detector_instance = GarbageDetector(model_path=model_path)
        return _detector_instance
