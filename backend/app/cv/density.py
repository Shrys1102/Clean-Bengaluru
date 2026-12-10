from __future__ import annotations
from dataclasses import dataclass, field
import os
from typing import Sequence
from app.cv.roi import ROIPolygon, calculate_union_garbage_area, calculate_union_garbage_masks

@dataclass(frozen=True)
class DensityConfig:
    """Configurable heuristics for roadside garbage density estimation."""
    reference_count: int = 10
    count_weight: float = 0.4
    area_weight: float = 0.6
    min_confidence: float = 0.25
    low_threshold: int = 1
    moderate_threshold: int = 35
    high_threshold: int = 60
    critical_threshold: int = 80

    def __post_init__(self):
        if not (0.999 <= (self.count_weight + self.area_weight) <= 1.001):
            raise ValueError(f"Weights must sum to 1.0 (got {self.count_weight + self.area_weight})")
        if self.reference_count <= 0:
            raise ValueError("reference_count must be > 0")

    @classmethod
    def from_env(cls) -> DensityConfig:
        return cls(
            reference_count=int(os.getenv("DENSITY_REF_COUNT", "10")),
            count_weight=float(os.getenv("DENSITY_COUNT_WEIGHT", "0.4")),
            area_weight=float(os.getenv("DENSITY_AREA_WEIGHT", "0.6")),
            min_confidence=float(os.getenv("DENSITY_MIN_CONF", "0.25")),
            low_threshold=int(os.getenv("DENSITY_LOW_THRESH", "1")),
            moderate_threshold=int(os.getenv("DENSITY_MOD_THRESH", "35")),
            high_threshold=int(os.getenv("DENSITY_HIGH_THRESH", "60")),
            critical_threshold=int(os.getenv("DENSITY_CRIT_THRESH", "80")),
        )


@dataclass
class DensityAssessment:
    """Structured assessment of visible roadside garbage density."""
    status: str                         # "completed", "no_detections", "model_unavailable", "failed"
    density_score: int | None           # 0 to 100, or None if unanalyzed/failed
    severity: str | None                # "low", "moderate", "high", "critical", or None
    eligible_count: int                 # Count of valid garbage detections inside ROI
    visible_garbage_area_px: float      # Union area of clipped boxes or masks in pixels
    roi_area_px: float                  # Area of the ROI in pixels
    count_ratio: float                  # min(count / ref_count, 1.0)
    area_ratio: float                   # min(area / roi_area, 1.0)
    estimation_mode: str = "bounding_box_union"  # "instance_segmentation" or "bounding_box_union"
    visible_garbage_percentage: float = 0.0      # Visible surface area as % of ROI
    class_breakdown: dict[str, int] = field(default_factory=dict)
    heuristic_disclosure: str = "Image-based visual surface coverage heuristic; does not measure physical mass or volume."
    error_message: str | None = None
    config: DensityConfig = field(default_factory=DensityConfig)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "density_score": self.density_score,
            "severity": self.severity,
            "eligible_count": self.eligible_count,
            "visible_garbage_area_px": self.visible_garbage_area_px,
            "roi_area_px": self.roi_area_px,
            "count_ratio": self.count_ratio,
            "area_ratio": self.area_ratio,
            "estimation_mode": self.estimation_mode,
            "visible_garbage_percentage": self.visible_garbage_percentage,
            "class_breakdown": self.class_breakdown,
            "heuristic_disclosure": self.heuristic_disclosure,
            "error_message": self.error_message
        }


def determine_severity(score: int | None, cfg: DensityConfig) -> str | None:
    """Map density score to civic triage severity level."""
    if score is None:
        return None
    if score >= cfg.critical_threshold:
        return "critical"
    if score >= cfg.high_threshold:
        return "high"
    if score >= cfg.moderate_threshold:
        return "moderate"
    return "low"


def estimate_garbage_density(
    boxes: Sequence[tuple[int, int, int, int, float, str]],
    roi: ROIPolygon,
    image_width: int,
    image_height: int,
    config: DensityConfig | None = None,
    inference_status: str = "completed",
    error_message: str | None = None,
    masks: Sequence[any] | None = None,
    estimation_mode: str = "bounding_box_union"
) -> DensityAssessment:
    """
    Calculate roadside garbage density using the verified baseline formula:
      count_ratio = min(valid_garbage_detection_count / reference_count, 1.0)
      area_ratio = min(estimated_visible_garbage_area / valid_roi_area, 1.0)
      density_score = round(100 * (count_weight * count_ratio + area_weight * area_ratio))

    Supports both:
    1. Exact instance segmentation mask union (when segmentation checkpoint is configured).
    2. Overlapping bounding box union area clipped to ROI (standard fallback mode).
    """
    cfg = config or DensityConfig.from_env()

    # Handle model unavailable or failed state explicitly
    if inference_status in {"model_unavailable", "failed", "incompatible_classes"}:
        return DensityAssessment(
            status=inference_status,
            density_score=None,
            severity=None,
            eligible_count=0,
            visible_garbage_area_px=0.0,
            roi_area_px=0.0,
            count_ratio=0.0,
            area_ratio=0.0,
            estimation_mode=estimation_mode,
            visible_garbage_percentage=0.0,
            class_breakdown={},
            error_message=error_message or f"Inference state: {inference_status}",
            config=cfg
        )

    if image_width <= 0 or image_height <= 0:
        return DensityAssessment(
            status="failed",
            density_score=None,
            severity=None,
            eligible_count=0,
            visible_garbage_area_px=0.0,
            roi_area_px=0.0,
            count_ratio=0.0,
            area_ratio=0.0,
            estimation_mode=estimation_mode,
            visible_garbage_percentage=0.0,
            class_breakdown={},
            error_message="Invalid image dimensions",
            config=cfg
        )

    roi_area = roi.compute_area(image_width, image_height)

    # Filter detections matching confidence threshold and record class breakdown
    valid_boxes: list[tuple[int, int, int, int]] = []
    class_breakdown: dict[str, int] = {}
    valid_mask_indices: list[int] = []

    for idx, item in enumerate(boxes):
        x1, y1, x2, y2 = item[:4]
        conf = float(item[4]) if len(item) > 4 else 1.0
        label = str(item[5]) if len(item) > 5 else "garbage"
        if conf >= cfg.min_confidence:
            valid_boxes.append((int(x1), int(y1), int(x2), int(y2)))
            class_breakdown[label] = class_breakdown.get(label, 0) + 1
            valid_mask_indices.append(idx)

    eligible_count = len(valid_boxes)

    # If zero valid detections, return genuine zero score
    if eligible_count == 0:
        return DensityAssessment(
            status="completed",
            density_score=0,
            severity="low",
            eligible_count=0,
            visible_garbage_area_px=0.0,
            roi_area_px=roi_area,
            count_ratio=0.0,
            area_ratio=0.0,
            estimation_mode=estimation_mode,
            visible_garbage_percentage=0.0,
            class_breakdown={},
            config=cfg
        )

    # Calculate union area inside ROI
    if masks and len(masks) > 0 and any(m is not None for m in masks):
        selected_masks = [masks[i] for i in valid_mask_indices if i < len(masks) and masks[i] is not None]
        if selected_masks:
            mask_res = calculate_union_garbage_masks(selected_masks, roi, image_width, image_height)
            union_area = mask_res[0] if isinstance(mask_res, tuple) else float(mask_res)
            mode_used = "instance_segmentation"
        else:
            union_area = calculate_union_garbage_area(valid_boxes, roi, image_width, image_height)
            mode_used = estimation_mode
    else:
        union_area = calculate_union_garbage_area(valid_boxes, roi, image_width, image_height)
        mode_used = estimation_mode

    count_ratio = min(eligible_count / cfg.reference_count, 1.0)
    area_ratio = min(union_area / roi_area, 1.0) if roi_area > 0 else 0.0
    vis_pct = round((union_area / roi_area * 100.0), 2) if roi_area > 0 else 0.0

    raw_score = 100.0 * (cfg.count_weight * count_ratio + cfg.area_weight * area_ratio)
    density_score = max(0, min(100, int(round(raw_score))))
    severity = determine_severity(density_score, cfg)

    disclosure = (
        "Instance segmentation mask surface coverage heuristic; does not measure physical mass or volume."
        if mode_used == "instance_segmentation"
        else "Image-based visual surface coverage heuristic; does not measure physical mass or volume."
    )

    return DensityAssessment(
        status="completed",
        density_score=density_score,
        severity=severity,
        eligible_count=eligible_count,
        visible_garbage_area_px=round(union_area, 2),
        roi_area_px=round(roi_area, 2),
        count_ratio=round(count_ratio, 4),
        area_ratio=round(area_ratio, 4),
        estimation_mode=mode_used,
        visible_garbage_percentage=vis_pct,
        class_breakdown=class_breakdown,
        heuristic_disclosure=disclosure,
        config=cfg
    )
