from __future__ import annotations
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import sys
import threading
from typing import Any
from sqlalchemy import text

logger = logging.getLogger("clean_bengaluru.camera.store")

CAMERA_STORE_PATH = Path(__file__).resolve().parents[3] / "storage" / "camera_store.json"
VIDEO_UPLOAD_ROOT = Path(
    os.getenv("VIDEO_UPLOAD_DIR")
    or str(Path(__file__).resolve().parents[3] / "storage" / "videos")
)
VIDEO_UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)


def _iso(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def _parse_dt(v: Any) -> Any:
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v)
        except Exception:
            return v
    return v


class CameraStore:
    """Thread-safe dual-mode persistence for camera fleet, telemetry, video jobs, observations, and incidents."""

    def __init__(self, engine=None) -> None:
        self.engine = engine
        self._lock = threading.RLock()
        self.cameras: dict[str, dict[str, Any]] = {}
        self.nonces: dict[str, dict[str, float]] = {}
        self.telemetry: dict[str, list[dict[str, Any]]] = {}
        self.videos: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.observations: dict[str, list[dict[str, Any]]] = {}
        self.incidents: dict[str, dict[str, Any]] = {}

        if not self.engine and "pytest" not in sys.modules:
            self._load_json()

    def set_engine(self, engine) -> None:
        self.engine = engine

    def reset_memory(self) -> None:
        with self._lock:
            self.cameras.clear()
            self.nonces.clear()
            self.telemetry.clear()
            self.videos.clear()
            self.jobs.clear()
            self.observations.clear()
            self.incidents.clear()

    def _save_json(self) -> None:
        if self.engine or "pytest" in sys.modules:
            return
        try:
            CAMERA_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "cameras": {k: {ck: _iso(cv) for ck, cv in v.items()} for k, v in self.cameras.items()},
                "nonces": self.nonces,
                "telemetry": {
                    cid: [{tk: _iso(tv) for tk, tv in item.items()} for item in items]
                    for cid, items in self.telemetry.items()
                },
                "videos": {k: {vk: _iso(vv) for vk, vv in v.items()} for k, v in self.videos.items()},
                "jobs": {k: {jk: _iso(jv) for jk, jv in v.items()} for k, jv in self.jobs.items()},
                "observations": {
                    jid: [{ok: _iso(ov) for ok, ov in obs.items()} for obs in obs_list]
                    for jid, obs_list in self.observations.items()
                },
                "incidents": {k: {ik: _iso(iv) for ik, iv in v.items()} for k, v in self.incidents.items()},
            }
            tmp = CAMERA_STORE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(CAMERA_STORE_PATH)
        except Exception as exc:
            logger.warning("Failed to save camera_store.json: %s", exc)

    def _load_json(self) -> None:
        if not CAMERA_STORE_PATH.is_file():
            return
        try:
            data = json.loads(CAMERA_STORE_PATH.read_text(encoding="utf-8"))
            for k, v in data.get("cameras", {}).items():
                for f in ("last_heartbeat", "created_at", "updated_at"):
                    v[f] = _parse_dt(v.get(f))
                self.cameras[k] = v
            raw_nonces = data.get("nonces", {})
            for cid, nmap in raw_nonces.items():
                if isinstance(nmap, dict):
                    self.nonces[cid] = {str(nk): float(nv) for nk, nv in nmap.items()}
            for cid, items in data.get("telemetry", {}).items():
                for item in items:
                    item["telemetry_timestamp"] = _parse_dt(item.get("telemetry_timestamp"))
                self.telemetry[cid] = items
            for k, v in data.get("videos", {}).items():
                v["created_at"] = _parse_dt(v.get("created_at"))
                self.videos[k] = v
            for k, v in data.get("jobs", {}).items():
                for f in ("created_at", "started_at", "completed_at"):
                    v[f] = _parse_dt(v.get(f))
                self.jobs[k] = v
            self.observations = data.get("observations", {})
            for k, v in data.get("incidents", {}).items():
                for f in ("created_at", "updated_at"):
                    v[f] = _parse_dt(v.get(f))
                self.incidents[k] = v
        except Exception as exc:
            logger.warning("Failed to load camera_store.json: %s", exc)

    # ---- Cameras ----
    def upsert_camera(self, cam: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO cameras (camera_id, camera_name, transport_operator, bus_registration_number, bus_identifier, camera_identifier, camera_type, mounting_position, route_id, route_name, ward_id, status, secret_hash, secret_encrypted, last_heartbeat) "
                            "VALUES (:camera_id, :camera_name, :transport_operator, :bus_registration_number, :bus_identifier, :camera_identifier, :camera_type, :mounting_position, :route_id, :route_name, :ward_id, :status, :secret_hash, :secret_encrypted, :last_heartbeat) "
                            "ON DUPLICATE KEY UPDATE camera_name=VALUES(camera_name), transport_operator=VALUES(transport_operator), bus_registration_number=VALUES(bus_registration_number), route_id=VALUES(route_id), route_name=VALUES(route_name), ward_id=VALUES(ward_id), status=VALUES(status), last_heartbeat=VALUES(last_heartbeat)"
                        ),
                        cam,
                    )
            else:
                self.cameras[cam["camera_id"]] = dict(cam)
                self._save_json()
            return dict(cam)

    def get_camera(self, camera_id: str) -> dict[str, Any] | None:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    row = conn.execute(text("SELECT * FROM cameras WHERE camera_id = :cid"), {"cid": camera_id}).mappings().first()
                    return dict(row) if row else None
            cam = self.cameras.get(camera_id)
            return dict(cam) if cam else None

    def list_cameras(self) -> list[dict[str, Any]]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    return [dict(r) for r in conn.execute(text("SELECT * FROM cameras ORDER BY created_at DESC")).mappings().all()]
            return sorted([dict(c) for c in self.cameras.values()], key=lambda x: str(x.get("created_at", "")), reverse=True)

    def update_camera_fields(self, camera_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            cam = self.get_camera(camera_id)
            if not cam:
                return None
            cam.update(updates)
            cam["updated_at"] = datetime.now(timezone.utc)
            if self.engine:
                sets = ", ".join(f"{k} = :{k}" for k in updates.keys())
                params = dict(updates)
                params["cid"] = camera_id
                with self.engine.begin() as conn:
                    conn.execute(text(f"UPDATE cameras SET {sets} WHERE camera_id = :cid"), params)
            else:
                self.cameras[camera_id] = cam
                self._save_json()
            return dict(cam)

    # ---- Nonces ----
    def check_and_store_nonce(self, camera_id: str, nonce: str, ttl_sec: int = 600) -> bool:
        """Atomically verify nonce freshness and persist it (prevents concurrent & post-restart replays)."""
        import time as _time
        now_ts = _time.time()
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    exists = conn.execute(
                        text("SELECT 1 FROM camera_nonces WHERE camera_id = :cid AND nonce = :nonce"),
                        {"cid": camera_id, "nonce": nonce},
                    ).first()
                    if exists:
                        return False
                    conn.execute(
                        text("INSERT INTO camera_nonces (camera_id, nonce) VALUES (:cid, :nonce)"),
                        {"cid": camera_id, "nonce": nonce},
                    )
                    return True
            seen = self.nonces.setdefault(camera_id, {})
            # Prune expired nonces older than ttl_sec
            expired = [k for k, ts in seen.items() if (now_ts - ts) > ttl_sec]
            for k in expired:
                seen.pop(k, None)
            if nonce in seen:
                return False
            seen[nonce] = now_ts
            self._save_json()
            return True

    # ---- Telemetry ----
    def add_telemetry_points(self, camera_id: str, points: list[dict[str, Any]]) -> int:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    for p in points:
                        conn.execute(
                            text(
                                "INSERT INTO camera_telemetry (camera_id, latitude, longitude, accuracy, speed, heading, telemetry_timestamp) "
                                "VALUES (:camera_id, :latitude, :longitude, :accuracy, :speed, :heading, :telemetry_timestamp)"
                            ),
                            p,
                        )
            else:
                buf = self.telemetry.setdefault(camera_id, [])
                buf.extend(points)
                buf.sort(key=lambda x: str(x.get("telemetry_timestamp", "")))
                self._save_json()
            return len(points)

    def get_telemetry(self, camera_id: str) -> list[dict[str, Any]]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    return [
                        dict(r)
                        for r in conn.execute(
                            text("SELECT * FROM camera_telemetry WHERE camera_id = :cid ORDER BY telemetry_timestamp ASC"),
                            {"cid": camera_id},
                        ).mappings().all()
                    ]
            return list(self.telemetry.get(camera_id, []))

    # ---- Videos & Jobs ----
    def save_video(self, video: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO uploaded_videos (video_id, camera_id, original_filename, stored_filename, content_type, size_bytes, duration_sec, width, height, fps, frame_count, location_source, manual_location_label, manual_latitude, manual_longitude, route_id, submitted_by) "
                            "VALUES (:video_id, :camera_id, :original_filename, :stored_filename, :content_type, :size_bytes, :duration_sec, :width, :height, :fps, :frame_count, :location_source, :manual_location_label, :manual_latitude, :manual_longitude, :route_id, :submitted_by)"
                        ),
                        video,
                    )
            else:
                self.videos[video["video_id"]] = dict(video)
                self._save_json()
            return dict(video)

    def get_video(self, video_id: str) -> dict[str, Any] | None:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    row = conn.execute(text("SELECT * FROM uploaded_videos WHERE video_id = :vid"), {"vid": video_id}).mappings().first()
                    return dict(row) if row else None
            v = self.videos.get(video_id)
            return dict(v) if v else None

    def save_job(self, job: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO video_processing_jobs (job_id, source_type, camera_id, uploaded_video_id, submitted_by, status, progress_percentage, total_frames, processed_frames, detections_count, incidents_created, sampling_strategy, sample_interval_sec, error_message, started_at, completed_at) "
                            "VALUES (:job_id, :source_type, :camera_id, :uploaded_video_id, :submitted_by, :status, :progress_percentage, :total_frames, :processed_frames, :detections_count, :incidents_created, :sampling_strategy, :sample_interval_sec, :error_message, :started_at, :completed_at)"
                        ),
                        job,
                    )
            else:
                self.jobs[job["job_id"]] = dict(job)
                self._save_json()
            return dict(job)

    def update_job(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            job = self.get_job(job_id)
            if not job:
                return None
            job.update(updates)
            if self.engine:
                sets = ", ".join(f"{k} = :{k}" for k in updates.keys())
                params = dict(updates)
                params["jid"] = job_id
                with self.engine.begin() as conn:
                    conn.execute(text(f"UPDATE video_processing_jobs SET {sets} WHERE job_id = :jid"), params)
            else:
                self.jobs[job_id] = job
                self._save_json()
            return dict(job)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    row = conn.execute(text("SELECT * FROM video_processing_jobs WHERE job_id = :jid"), {"jid": job_id}).mappings().first()
                    return dict(row) if row else None
            j = self.jobs.get(job_id)
            return dict(j) if j else None

    def claim_job(self, job_id: str) -> bool:
        """Atomically transition a queued job to validating; returns False if already claimed."""
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    res = conn.execute(
                        text("UPDATE video_processing_jobs SET status = 'validating', started_at = :ts WHERE job_id = :jid AND status = 'queued'"),
                        {"jid": job_id, "ts": datetime.now(timezone.utc)},
                    )
                    return res.rowcount == 1
            job = self.jobs.get(job_id)
            if not job or job.get("status") != "queued":
                return False
            job["status"] = "validating"
            job["started_at"] = datetime.now(timezone.utc)
            self._save_json()
            return True

    def recover_interrupted_jobs(self, max_retries: int = 2) -> list[dict[str, Any]]:
        """Recover jobs interrupted in-flight by a backend restart."""
        recovered: list[dict[str, Any]] = []
        with self._lock:
            in_flight = {"validating", "processing", "consolidating"}
            for jid, job in list(self.jobs.items()):
                if job.get("status") in in_flight:
                    retries = int(job.get("retry_count") or 0)
                    if retries < max_retries:
                        job["status"] = "queued"
                        job["retry_count"] = retries + 1
                        job["error_message"] = f"Recovered after restart (attempt {retries + 1}/{max_retries})"
                        recovered.append(dict(job))
                    else:
                        job["status"] = "failed"
                        job["error_message"] = "Exceeded maximum recovery retries after restart"
                        job["completed_at"] = datetime.now(timezone.utc)
                elif job.get("status") == "queued":
                    recovered.append(dict(job))
            if recovered:
                self._save_json()
        return recovered

    def list_jobs(self, camera_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if self.engine:
                q = "SELECT * FROM video_processing_jobs"
                params: dict[str, Any] = {}
                if camera_id:
                    q += " WHERE camera_id = :cid"
                    params["cid"] = camera_id
                q += " ORDER BY created_at DESC"
                with self.engine.begin() as conn:
                    return [dict(r) for r in conn.execute(text(q), params).mappings().all()]
            items = [dict(j) for j in self.jobs.values() if not camera_id or j.get("camera_id") == camera_id]
            return sorted(items, key=lambda x: str(x.get("created_at", "")), reverse=True)

    # ---- Observations & Incidents ----
    def add_observation(self, obs: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO video_observations (observation_id, job_id, camera_id, frame_index, timestamp_sec, latitude, longitude, location_accuracy, location_source, telemetry_timestamp, interpolation_method, detected_classes_json, confidence_values_json, density_score, severity, evidence_rel_path) "
                            "VALUES (:observation_id, :job_id, :camera_id, :frame_index, :timestamp_sec, :latitude, :longitude, :location_accuracy, :location_source, :telemetry_timestamp, :interpolation_method, :detected_classes_json, :confidence_values_json, :density_score, :severity, :evidence_rel_path)"
                        ),
                        obs,
                    )
            else:
                self.observations.setdefault(obs["job_id"], []).append(dict(obs))
                self._save_json()
            return dict(obs)

    def get_observations(self, job_id: str) -> list[dict[str, Any]]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    return [
                        dict(r)
                        for r in conn.execute(
                            text("SELECT * FROM video_observations WHERE job_id = :jid ORDER BY frame_index ASC"),
                            {"jid": job_id},
                        ).mappings().all()
                    ]
            return list(self.observations.get(job_id, []))

    def save_incident(self, inc: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self.engine:
                with self.engine.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO camera_incidents (incident_id, case_id, job_id, camera_id, first_seen_at, last_seen_at, observation_count, location_label, latitude, longitude, location_source, dominant_waste_category, max_density, average_density, severity, status, best_evidence_rel_path) "
                            "VALUES (:incident_id, :case_id, :job_id, :camera_id, :first_seen_at, :last_seen_at, :observation_count, :location_label, :latitude, :longitude, :location_source, :dominant_waste_category, :max_density, :average_density, :severity, :status, :best_evidence_rel_path)"
                        ),
                        inc,
                    )
            else:
                self.incidents[inc["incident_id"]] = dict(inc)
                self._save_json()
            return dict(inc)

    def list_incidents(self, camera_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if self.engine:
                q = "SELECT * FROM camera_incidents"
                params: dict[str, Any] = {}
                if camera_id:
                    q += " WHERE camera_id = :cid"
                    params["cid"] = camera_id
                q += " ORDER BY created_at DESC"
                with self.engine.begin() as conn:
                    return [dict(r) for r in conn.execute(text(q), params).mappings().all()]
            items = [dict(i) for i in self.incidents.values() if not camera_id or i.get("camera_id") == camera_id]
            return sorted(items, key=lambda x: str(x.get("created_at", "")), reverse=True)


camera_store = CameraStore()
