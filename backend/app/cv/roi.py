from __future__ import annotations
from typing import Sequence
import cv2
import numpy as np

class ROIPolygon:
    """Configurable Region of Interest (ROI) defined by normalized coordinates (0.0 to 1.0)."""

    def __init__(self, points: Sequence[tuple[float, float]], name: str = "custom"):
        if len(points) < 3:
            raise ValueError("ROI polygon must contain at least 3 vertices")
        for idx, (x, y) in enumerate(points):
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError(f"Vertex {idx} ({x}, {y}) out of normalized range [0.0, 1.0]")
        self.points = [tuple(p) for p in points]
        self.name = name

    def to_pixel_coords(self, width: int, height: int) -> np.ndarray:
        """Convert normalized coordinates to integer pixel coordinates (N, 2)."""
        pts = np.array([[int(round(x * width)), int(round(y * height))] for x, y in self.points], dtype=np.int32)
        return pts

    def compute_area(self, width: int, height: int) -> float:
        """Calculate polygon area in square pixels using Green's theorem / cv2.contourArea."""
        pts = self.to_pixel_coords(width, height)
        area = float(cv2.contourArea(pts))
        return max(area, 1.0)

    def to_dict(self) -> dict:
        return {"name": self.name, "points": self.points}

    @classmethod
    def from_dict(cls, data: dict) -> ROIPolygon:
        return cls(points=data["points"], name=data.get("name", "custom"))


# Camera and capture profile library
DEFAULT_PROFILES: dict[str, ROIPolygon] = {
    # Full capture for citizen roadside reports
    "citizen_photo": ROIPolygon(
        [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        name="citizen_photo"
    ),
    # Roadside perspective for bus-mounted left camera (curb-facing)
    "bus_left_curb": ROIPolygon(
        [(0.0, 0.35), (0.85, 0.35), (1.0, 1.0), (0.0, 1.0)],
        name="bus_left_curb"
    ),
    # Roadside perspective for bus-mounted front camera (road + shoulder)
    "bus_front_roadside": ROIPolygon(
        [(0.1, 0.40), (0.9, 0.40), (1.0, 1.0), (0.0, 1.0)],
        name="bus_front_roadside"
    ),
}

def get_roi_for_source(source: str, custom_polygon: Sequence[tuple[float, float]] | None = None) -> ROIPolygon:
    """Retrieve appropriate ROI polygon for citizen or camera profile."""
    if custom_polygon:
        return ROIPolygon(custom_polygon, name="custom")
    if source == "bus_camera":
        return DEFAULT_PROFILES["bus_front_roadside"]
    return DEFAULT_PROFILES["citizen_photo"]


def box_intersects_roi(box: tuple[int, int, int, int], roi: ROIPolygon, width: int, height: int) -> tuple[bool, float]:
    """Check if bounding box (x1, y1, x2, y2) intersects ROI and return intersection area in pixels."""
    x1, y1, x2, y2 = box
    x1 = max(0, min(width - 1, x1))
    y1 = max(0, min(height - 1, y1))
    x2 = max(x1 + 1, min(width, x2))
    y2 = max(y1 + 1, min(height, y2))

    # Mask of the ROI
    roi_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(roi_mask, [roi.to_pixel_coords(width, height)], 255)

    # Box mask
    box_mask = np.zeros((height, width), dtype=np.uint8)
    box_mask[y1:y2, x1:x2] = 255

    intersection = cv2.bitwise_and(roi_mask, box_mask)
    inter_area = float(np.count_nonzero(intersection))
    return (inter_area > 0), inter_area


def calculate_union_garbage_area(
    boxes: Sequence[tuple[int, int, int, int]],
    roi: ROIPolygon,
    width: int,
    height: int
) -> float:
    """Calculate total unique visible garbage area clipped within ROI without double counting."""
    if not boxes or width <= 0 or height <= 0:
        return 0.0

    # 1. Base ROI polygon mask
    roi_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(roi_mask, [roi.to_pixel_coords(width, height)], 255)

    # 2. Cumulative union mask of all bounding boxes
    boxes_mask = np.zeros((height, width), dtype=np.uint8)
    for b in boxes:
        x1, y1, x2, y2 = b
        x1 = max(0, min(width - 1, int(x1)))
        y1 = max(0, min(height - 1, int(y1)))
        x2 = max(x1 + 1, min(width, int(x2)))
        y2 = max(y1 + 1, min(height, int(y2)))
        boxes_mask[y1:y2, x1:x2] = 255

    # 3. Intersection of union boxes with ROI
    clipped_union = cv2.bitwise_and(roi_mask, boxes_mask)
    total_area = float(np.count_nonzero(clipped_union))
    return total_area


def calculate_union_garbage_masks(
    masks: Sequence[np.ndarray],
    roi: ROIPolygon,
    width: int,
    height: int
) -> tuple[float, np.ndarray]:
    """
    Calculate exact unique visible garbage area from instance segmentation masks
    clipped strictly within the ROI without double counting overlapping pixels.
    Returns (union_area, clipped_union_mask).
    """
    if not masks or width <= 0 or height <= 0:
        return 0.0, np.zeros((max(0, height), max(0, width)), dtype=np.uint8)

    roi_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(roi_mask, [roi.to_pixel_coords(width, height)], 255)

    cumulative_mask = np.zeros((height, width), dtype=np.uint8)
    for m in masks:
        if m is None or m.size == 0:
            continue
        # Resize mask to target image dimensions if needed
        if m.shape[:2] != (height, width):
            m_resized = cv2.resize((m > 0).astype(np.uint8), (width, height), interpolation=cv2.INTER_NEAREST)
        else:
            m_resized = (m > 0).astype(np.uint8)
        cumulative_mask = cv2.bitwise_or(cumulative_mask, m_resized)

    clipped_union = cv2.bitwise_and(roi_mask, cumulative_mask * 255)
    return float(np.count_nonzero(clipped_union)), clipped_union


CLASS_COLORS: dict[str, tuple[int, int, int]] = {
    "plastic": (255, 178, 50),     # Azure / Cyan (BGR)
    "cardboard": (0, 140, 255),    # Orange
    "metal": (0, 215, 255),        # Gold / Yellow
    "paper": (230, 216, 173),      # Soft light blue
    "biological": (50, 180, 50),   # Green
    "other": (180, 50, 200),       # Magenta / Violet
    "garbage": (0, 165, 255),      # Fallback Amber
    "litter": (0, 165, 255),
    "waste": (0, 165, 255),
}


def draw_roi_visualization(
    image: np.ndarray,
    roi: ROIPolygon,
    boxes: Sequence[tuple[int, int, int, int, float, str]] = (),
    masks: Sequence[np.ndarray | None] | None = None,
    line_color: tuple[int, int, int] = (0, 220, 255),
    fill_alpha: float = 0.12,
    mask_alpha: float = 0.35
) -> np.ndarray:
    """Draw ROI polygon overlay, detection boxes, and optional segmentation masks onto an image."""
    vis = image.copy()
    h, w = vis.shape[:2]
    roi_pts = roi.to_pixel_coords(w, h)

    # 1. Semi-transparent polygon fill for ROI
    overlay = vis.copy()
    cv2.fillPoly(overlay, [roi_pts], line_color)
    cv2.addWeighted(overlay, fill_alpha, vis, 1 - fill_alpha, 0, vis)

    # 2. ROI boundary lines
    cv2.polylines(vis, [roi_pts], isClosed=True, color=line_color, thickness=2, lineType=cv2.LINE_AA)
    cv2.putText(
        vis,
        f"ROI: {roi.name}",
        (roi_pts[0][0] + 5, max(20, roi_pts[0][1] - 8)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        line_color,
        1,
        cv2.LINE_AA
    )

    # 3. Optional segmentation mask rendering
    if masks:
        mask_overlay = vis.copy()
        for idx, m in enumerate(masks):
            if m is None or m.size == 0:
                continue
            item = boxes[idx] if idx < len(boxes) else None
            cls_name = str(item[5]) if item and len(item) > 5 else "garbage"
            color = CLASS_COLORS.get(cls_name.lower(), (0, 165, 255))

            if m.shape[:2] != (h, w):
                m_bin = cv2.resize((m > 0).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
            else:
                m_bin = (m > 0).astype(np.uint8)

            mask_overlay[m_bin > 0] = color
        cv2.addWeighted(mask_overlay, mask_alpha, vis, 1 - mask_alpha, 0, vis)

    # 4. Detection boxes: (x1, y1, x2, y2, conf, label)
    for item in boxes:
        x1, y1, x2, y2 = map(int, item[:4])
        conf = float(item[4]) if len(item) > 4 else 0.0
        label = str(item[5]) if len(item) > 5 else "garbage"

        box_color = CLASS_COLORS.get(label.lower(), (0, 165, 255))
        cv2.rectangle(vis, (x1, y1), (x2, y2), box_color, 2)
        tag = f"{label} {conf:.2f}"
        (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        cv2.rectangle(vis, (x1, max(0, y1 - th - 6)), (x1 + tw + 4, max(th + 6, y1)), box_color, -1)
        cv2.putText(vis, tag, (x1 + 2, max(th + 2, y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

    return vis
