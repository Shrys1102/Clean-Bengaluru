from __future__ import annotations
from dataclasses import dataclass, field
import logging
from pathlib import Path
import tempfile
import time
from typing import Sequence
import cv2
import numpy as np

from app.cv.detector import GarbageDetector, InferenceOutput, get_detector
from app.cv.roi import ROIPolygon, get_roi_for_source

logger = logging.getLogger("clean_bengaluru.video")

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

@dataclass
class VideoFrameObservation:
    """Detection result for a single sampled video frame."""
    frame_index: int
    timestamp_sec: float
    detection_count: int
    density_score: int | None
    severity: str | None
    frame_evidence_rel_path: str | None
    detections: list[dict]

@dataclass
class ConsolidatedIncident:
    """Consolidated civic cleanliness incident across consecutive video frames."""
    incident_id: str
    start_sec: float
    end_sec: float
    peak_density_score: int
    peak_severity: str
    total_sightings: int
    best_evidence_rel_path: str | None
    category: str = "roadside_garbage"
    description: str = "Automated video camera vision trigger"

@dataclass
class VideoProcessingSummary:
    """Summary of complete video analysis run."""
    status: str                         # "completed", "failed", "no_detections"
    video_filename: str
    duration_sec: float
    total_frames: int
    sampled_frames_count: int
    total_observations_count: int
    consolidated_incidents: list[ConsolidatedIncident]
    frame_observations: list[VideoFrameObservation]
    processing_time_sec: float
    error_message: str | None = None

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "video_filename": self.video_filename,
            "duration_sec": round(self.duration_sec, 2),
            "total_frames": self.total_frames,
            "sampled_frames_count": self.sampled_frames_count,
            "consolidated_incident_count": len(self.consolidated_incidents),
            "consolidated_incidents": [
                {
                    "incident_id": inc.incident_id,
                    "start_sec": round(inc.start_sec, 2),
                    "end_sec": round(inc.end_sec, 2),
                    "peak_density_score": inc.peak_density_score,
                    "peak_severity": inc.peak_severity,
                    "total_sightings": inc.total_sightings,
                    "best_evidence_url": inc.best_evidence_rel_path
                } for inc in self.consolidated_incidents
            ],
            "processing_time_sec": round(self.processing_time_sec, 2),
            "error_message": self.error_message
        }


def process_roadside_video(
    video_path: str | Path,
    output_dir: Path | None = None,
    sample_interval_sec: float = 1.0,
    detector: GarbageDetector | None = None,
    roi: ROIPolygon | None = None,
    consolidation_window_sec: float = 4.0,
    sample_fps: float | None = None
) -> VideoProcessingSummary:
    """
    Process recorded camera footage using OpenCV with frame sampling and incident consolidation.
    1. Validates video container & codec.
    2. Samples frames at fixed intervals (timestamp-driven).
    3. Runs YOLO inference & ROI density estimation.
    4. Saves annotated keyframe evidence for significant detections.
    5. Consolidates multi-frame sightings of the same waste pile within a time window.
    6. Ensures strict resource cleanup (cap.release()).
    """
    start_wall = time.perf_counter()
    v_path = Path(video_path)
    if sample_fps and sample_fps > 0:
        sample_interval_sec = 1.0 / sample_fps

    if not v_path.is_file():
        return VideoProcessingSummary(
            status="failed",
            video_filename=v_path.name,
            duration_sec=0.0,
            total_frames=0,
            sampled_frames_count=0,
            total_observations_count=0,
            consolidated_incidents=[],
            frame_observations=[],
            processing_time_sec=time.perf_counter() - start_wall,
            error_message="Video file not found"
        )

    if v_path.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
        return VideoProcessingSummary(
            status="failed",
            video_filename=v_path.name,
            duration_sec=0.0,
            total_frames=0,
            sampled_frames_count=0,
            total_observations_count=0,
            consolidated_incidents=[],
            frame_observations=[],
            processing_time_sec=time.perf_counter() - start_wall,
            error_message=f"Unsupported video format: {v_path.suffix}. Allowed: {ALLOWED_VIDEO_EXTENSIONS}"
        )

    cap = cv2.VideoCapture(str(v_path))
    if not cap.isOpened():
        return VideoProcessingSummary(
            status="failed",
            video_filename=v_path.name,
            duration_sec=0.0,
            total_frames=0,
            sampled_frames_count=0,
            total_observations_count=0,
            consolidated_incidents=[],
            frame_observations=[],
            processing_time_sec=time.perf_counter() - start_wall,
            error_message="Unable to open video stream or codec unsupported"
        )

    active_detector = detector or get_detector()
    effective_roi = roi or get_roi_for_source("bus_camera")
    out_dir = Path(output_dir) if output_dir else Path(tempfile.gettempdir())
    out_dir.mkdir(parents=True, exist_ok=True)

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration_sec = total_frames / fps if total_frames > 0 else 0.0

    frame_interval = max(1, int(round(fps * sample_interval_sec)))
    current_frame_idx = 0
    sampled_count = 0
    raw_observations: list[VideoFrameObservation] = []

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if current_frame_idx % frame_interval == 0:
                sampled_count += 1
                pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
                timestamp_sec = (pos_msec / 1000.0) if pos_msec > 0 else (current_frame_idx / fps)

                # Save temporary frame image for inference
                temp_frame_path = out_dir / f"temp_frame_{current_frame_idx}.jpg"
                cv2.imwrite(str(temp_frame_path), frame)

                try:
                    output: InferenceOutput = active_detector.detect_and_estimate(
                        image_path=temp_frame_path,
                        source="bus_camera",
                        roi=effective_roi,
                        output_dir=out_dir if (active_detector.is_available() and output_dir) else None
                    )

                    score = output.density.density_score
                    severity = output.density.severity
                    valid_dets = [d.to_dict() for d in output.valid_garbage_detections]

                    # Save evidence frame if garbage is detected
                    evidence_rel_path = None
                    if score and score > 0 and output_dir:
                        ev_name = f"video_ev_{v_path.stem}_frame_{current_frame_idx}.jpg"
                        ev_dest = out_dir / ev_name
                        cv2.imwrite(str(ev_dest), frame)
                        evidence_rel_path = f"/uploads/{ev_name}"

                    raw_observations.append(VideoFrameObservation(
                        frame_index=current_frame_idx,
                        timestamp_sec=round(timestamp_sec, 2),
                        detection_count=len(valid_dets),
                        density_score=score,
                        severity=severity,
                        frame_evidence_rel_path=evidence_rel_path,
                        detections=valid_dets
                    ))
                finally:
                    temp_frame_path.unlink(missing_ok=True)

            current_frame_idx += 1
    finally:
        cap.release()

    # Consolidate sequential frame sightings of the same garbage spot
    consolidated: list[ConsolidatedIncident] = []
    current_cluster: list[VideoFrameObservation] = []

    for obs in raw_observations:
        if obs.density_score and obs.density_score > 0:
            if not current_cluster:
                current_cluster.append(obs)
            else:
                last_obs = current_cluster[-1]
                if (obs.timestamp_sec - last_obs.timestamp_sec) <= consolidation_window_sec:
                    current_cluster.append(obs)
                else:
                    # Flush finished cluster
                    consolidated.append(_cluster_to_incident(current_cluster, len(consolidated) + 1))
                    current_cluster = [obs]
        else:
            if current_cluster:
                consolidated.append(_cluster_to_incident(current_cluster, len(consolidated) + 1))
                current_cluster = []

    if current_cluster:
        consolidated.append(_cluster_to_incident(current_cluster, len(consolidated) + 1))

    status = "completed" if raw_observations else "failed"

    return VideoProcessingSummary(
        status=status,
        video_filename=v_path.name,
        duration_sec=duration_sec,
        total_frames=total_frames,
        sampled_frames_count=sampled_count,
        total_observations_count=len(raw_observations),
        consolidated_incidents=consolidated,
        frame_observations=raw_observations,
        processing_time_sec=time.perf_counter() - start_wall
    )


def _cluster_to_incident(cluster: list[VideoFrameObservation], idx: int) -> ConsolidatedIncident:
    """Consolidate a cluster of consecutive observations into a single civic incident."""
    start_sec = cluster[0].timestamp_sec
    end_sec = cluster[-1].timestamp_sec
    peak_obs = max(cluster, key=lambda o: (o.density_score or 0))

    return ConsolidatedIncident(
        incident_id=f"INC-VID-{idx:03d}",
        start_sec=start_sec,
        end_sec=end_sec,
        peak_density_score=peak_obs.density_score or 0,
        peak_severity=peak_obs.severity or "low",
        total_sightings=len(cluster),
        best_evidence_rel_path=peak_obs.frame_evidence_rel_path
    )
