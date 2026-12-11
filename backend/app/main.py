from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Literal
import hashlib, hmac, json, logging, math, os, secrets, sys
from uuid import uuid4

logger = logging.getLogger("clean_bengaluru")
DEV_STORE_PATH = Path(__file__).resolve().parents[2] / "storage" / "dev_store.json"

def _serialize_val(v):
    if isinstance(v, datetime):
        return v.isoformat()
    return v

def _deserialize_report(r: dict) -> dict:
    res = dict(r)
    for field in ("created_at", "updated_at", "ai_processed_at"):
        val = res.get(field)
        if isinstance(val, str):
            try:
                res[field] = datetime.fromisoformat(val)
            except Exception:
                pass
    if "events" in res and isinstance(res["events"], list):
        evs = []
        for ev in res["events"]:
            if isinstance(ev, dict):
                ev_copy = dict(ev)
                cat = ev_copy.get("created_at")
                if isinstance(cat, str):
                    try:
                        ev_copy["created_at"] = datetime.fromisoformat(cat)
                    except Exception:
                        pass
                evs.append(ev_copy)
            else:
                evs.append(ev)
        res["events"] = evs
    return res

def _deserialize_user(u: dict) -> dict:
    res = dict(u)
    for field in ("created_at", "updated_at"):
        val = res.get(field)
        if isinstance(val, str):
            try:
                res[field] = datetime.fromisoformat(val)
            except Exception:
                pass
    return res

def save_dev_store():
    if engine or "pytest" in sys.modules:
        return
    try:
        DEV_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        serializable_reports = {}
        for k, v in memory_reports.items():
            rep = {rk: _serialize_val(rv) for rk, rv in v.items()}
            if "events" in v:
                rep["events"] = [
                    {ek: _serialize_val(ev) for ek, ev in event.items()} if isinstance(event, dict) else event
                    for event in v["events"]
                ]
            serializable_reports[k] = rep
        
        serializable_users = {}
        for k, v in memory_users.items():
            serializable_users[k] = {uk: _serialize_val(uv) for uk, uv in v.items()}
            
        data = {
            "users": serializable_users,
            "reports": serializable_reports
        }
        temp_path = DEV_STORE_PATH.with_suffix(".tmp")
        temp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp_path.replace(DEV_STORE_PATH)
    except Exception as err:
        logger.warning(f"Failed to save dev store: {err}")

def load_dev_store():
    if engine or "pytest" in sys.modules:
        return
    if not DEV_STORE_PATH.is_file():
        return
    try:
        content = DEV_STORE_PATH.read_text(encoding="utf-8")
        data = json.loads(content)
        loaded_users = data.get("users", {})
        loaded_reports = data.get("reports", {})
        for k, u in loaded_users.items():
            memory_users[k] = _deserialize_user(u)
        for k, r in loaded_reports.items():
            memory_reports[k] = _deserialize_report(r)
    except Exception as err:
        logger.warning(f"Failed to load dev store: {err}")

from app.cv.detector import get_detector
from app.cv.video import process_roadside_video, ALLOWED_VIDEO_EXTENSIONS
from app.cv.exif_extractor import extract_image_exif_gps, sanitize_image_bytes
from app.geo.hotspots import cluster_geospatial_reports, is_valid_coordinate
from app.rate_limit import enforce_rate_limit

from fastapi import Cookie, Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, text

try:
    import sys
    from dotenv import load_dotenv
    if "pytest" not in sys.modules:
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        load_dotenv()
except ImportError:
    pass

app = FastAPI(title="Clean Bengaluru API", version="1.0.0")
origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

MYSQL_DATABASE_URL = os.getenv("MYSQL_DATABASE_URL", "")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
CAMERA_INGEST_KEY = os.getenv("CAMERA_INGEST_KEY", "")
if ENVIRONMENT == "production" and not MYSQL_DATABASE_URL:
    raise RuntimeError("MYSQL_DATABASE_URL is required when ENVIRONMENT=production")
if ENVIRONMENT == "production" and CAMERA_INGEST_KEY and len(CAMERA_INGEST_KEY) < 32:
    raise RuntimeError("CAMERA_INGEST_KEY must be at least 32 characters in production")
engine = create_engine(MYSQL_DATABASE_URL, pool_pre_ping=True, pool_recycle=1800) if MYSQL_DATABASE_URL else None
memory_users: dict[str, dict] = {}
memory_sessions: dict[str, dict] = {}
memory_reports: dict[str, dict] = {}
UPLOAD_DIR_ENV = os.getenv("UPLOAD_DIR")
if UPLOAD_DIR_ENV:
    UPLOAD_ROOT = Path(UPLOAD_DIR_ENV)
else:
    UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "storage" / "uploads"
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
IMAGE_SIGNATURES = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/webp": (b"RIFF", b"WEBP")}

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        check = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p))
        return scheme == "scrypt" and hmac.compare_digest(check.hex(), digest_hex)
    except (ValueError, TypeError):
        return False

if not engine and "pytest" not in sys.modules:
    try:
        from app.seeds import seed_memory_data
        seed_memory_data(memory_users, memory_reports, hash_password)
    except Exception:
        pass
    load_dev_store()
    save_dev_store()

def public_user(user: dict) -> dict:
    return {"id": str(user["id"]), "full_name": user["full_name"], "email": user["email"], "role": user["role"]}

def public_report(report: dict) -> dict:
    result = {key: (str(value) if key in {"id", "user_id"} and value is not None else value) for key, value in report.items()}
    if result.get("evidence_url"):
        result["evidence_url"] = f"/api/v1/reports/{result['case_id']}/evidence"
        result["annotated_evidence_url"] = f"/api/v1/reports/{result['case_id']}/annotated-evidence"
    return result

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=24)
    password: str = Field(min_length=8, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class StatusRequest(BaseModel):
    status: Literal["submitted", "assigned", "in_progress", "resolved", "rejected"]

class CameraSignal(BaseModel):
    route_id: str = Field(min_length=2, max_length=80)
    location: str = Field(min_length=3, max_length=240)
    category: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    density_score: int = Field(ge=0, le=100)
    severity: Literal["low", "moderate", "high", "critical"]

def _extract_session_token(
    authorization: str | None = Header(default=None),
    cb_admin_session: str | None = Cookie(default=None),
    cb_session: str | None = Cookie(default=None),
) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return cb_admin_session or cb_session


def _set_session_cookie(response: Response, role: str, token: str) -> None:
    cookie_name = "cb_admin_session" if role == "admin" else "cb_session"
    response.set_cookie(
        key=cookie_name,
        value=token,
        max_age=8 * 3600,
        httponly=True,
        samesite="lax",
        secure=(ENVIRONMENT == "production"),
        path="/",
    )


def create_session(user: dict, response: Response | None = None) -> dict:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=8)
    if engine:
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO sessions (id, user_id, expires_at) VALUES (:token, :user_id, :expires_at)"), {"token": token, "user_id": user["id"], "expires_at": expires})
    else:
        memory_sessions[token] = {"user_id": user["id"], "expires_at": expires, "user": user}
    if response is not None:
        _set_session_cookie(response, user.get("role", "user"), token)
    return {"access_token": token, "token_type": "bearer", "expires_at": expires, "user": public_user(user)}

def current_user(token: str | None = Depends(_extract_session_token)) -> dict:
    if not token:
        raise HTTPException(status_code=401, detail="Authentication is required")
    if engine:
        with engine.begin() as conn:
            row = conn.execute(text("SELECT u.id, u.full_name, u.email, u.phone, u.role FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.id = :token AND s.expires_at > UTC_TIMESTAMP() AND u.is_active = TRUE"), {"token": token}).mappings().first()
            user = dict(row) if row else None
    else:
        session = memory_sessions.get(token)
        user = session.get("user") if session and session["expires_at"] > datetime.now(timezone.utc) else None
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    return user

def current_user_or_guest(token: str | None = Depends(_extract_session_token)) -> dict:
    if not token:
        return {"id": None, "full_name": "Public Citizen", "email": None, "role": "resident"}
    return current_user(token)

def admin_user(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required")
    return user

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "clean-bengaluru-api",
        "database": "mysql" if engine else ("development_persistent_store" if DEV_STORE_PATH.exists() else "development_memory_store")
    }

@app.get("/ready")
def ready():
    db_ready = True
    db_error = None
    if engine:
        try:
            with engine.begin() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            logger.error("Readiness database check failed: %s", exc)
            db_ready = False
            db_error = "Database is not ready"

    detector = get_detector()
    ai_ready = bool(detector.model is not None and detector.has_garbage_classes)
    overall_ready = db_ready and ai_ready
    payload = {
        "status": "ready" if overall_ready else "not_ready",
        "service": "clean-bengaluru-api",
        "database": "mysql" if engine else ("development_persistent_store" if DEV_STORE_PATH.exists() else "development_memory_store"),
        "database_ready": db_ready,
        "ai_models": {
            "primary_loaded": detector.model is not None,
            "has_garbage_classes": detector.has_garbage_classes,
            "scene_validator_loaded": detector.scene_validator is not None,
            "model_id": detector.model_id,
            "error": None if ai_ready else "Primary garbage detection model is unavailable",
        },
    }
    if not overall_ready:
        payload["detail"] = db_error or "Primary AI model is unavailable"
        return JSONResponse(status_code=503, content=payload)
    return payload

@app.post("/api/v1/auth/register", status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response):
    enforce_rate_limit(request, "auth_register", "RATE_LIMIT_AUTH_REGISTER", 10, 60)
    email = str(payload.email).lower().strip()
    user = {"id": str(uuid4()), "full_name": payload.full_name.strip(), "email": email, "phone": payload.phone, "password_hash": hash_password(payload.password), "role": "user"}
    if engine:
        try:
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO users (id, full_name, email, phone, password_hash, role) VALUES (:id, :full_name, :email, :phone, :password_hash, 'user')"), user)
        except Exception as exc:
            if "Duplicate" in str(exc) or "duplicate" in str(exc):
                raise HTTPException(status_code=409, detail="An account with this email already exists")
            logger.error("User registration DB failure: %s", exc)
            raise HTTPException(status_code=503, detail="Database is unavailable")
    else:
        if email in memory_users:
            raise HTTPException(status_code=409, detail="An account with this email already exists")
        memory_users[email] = user
        save_dev_store()
    return create_session(user, response)

def find_user(email: str) -> dict | None:
    if engine:
        with engine.begin() as conn:
            row = conn.execute(text("SELECT id, full_name, email, phone, password_hash, role FROM users WHERE email = :email AND is_active = TRUE"), {"email": email}).mappings().first()
            return dict(row) if row else None
    return memory_users.get(email)

@app.post("/api/v1/auth/login")
def login(payload: LoginRequest, request: Request, response: Response):
    enforce_rate_limit(request, "auth_login", "RATE_LIMIT_AUTH_LOGIN", 15, 60)
    user = find_user(str(payload.email).lower().strip())
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    return create_session(user, response)

@app.post("/api/v1/auth/admin-login")
def admin_login(payload: LoginRequest, request: Request, response: Response):
    enforce_rate_limit(request, "auth_admin_login", "RATE_LIMIT_AUTH_LOGIN", 10, 60)
    user = find_user(str(payload.email).lower().strip())
    if not user or user["role"] != "admin" or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Administrator email or password is incorrect")
    return create_session(user, response)

@app.post("/api/v1/auth/logout")
def logout(response: Response, token: str | None = Depends(_extract_session_token), user: dict = Depends(current_user)):
    if token:
        if engine:
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM sessions WHERE id = :token"), {"token": token})
        else:
            memory_sessions.pop(token, None)
    response.delete_cookie("cb_session", path="/")
    response.delete_cookie("cb_admin_session", path="/")
    return {"ok": True}

@app.get("/api/v1/me")
def me(user: dict = Depends(current_user)):
    return {"user": public_user(user)}


@app.get("/api/v1/ai/diagnostics")
def ai_diagnostics(user: dict = Depends(admin_user)):
    from app.cv.model_registry import model_registry, verify_checkpoints
    detector = get_detector()
    runtime = {}
    try:
        import torch, ultralytics
        runtime = {
            "pytorch_version": torch.__version__,
            "ultralytics_version": ultralytics.__version__,
            "cuda_available": bool(torch.cuda.is_available()),
        }
    except Exception:
        runtime = {"pytorch_version": "unavailable", "ultralytics_version": "unavailable", "cuda_available": False}
    return {
        "active_version": model_registry.active_version,
        "detector": detector.get_diagnostics(),
        "runtime": runtime,
        "checkpoints": verify_checkpoints(),
    }


@app.get("/api/v1/ai/models")
def list_registered_models(user: dict = Depends(admin_user)):
    from app.cv.model_registry import model_registry
    return {
        "active_version": model_registry.active_version,
        "models": list(model_registry.models.values()),
        "history": model_registry.history,
    }


class ModelActivateRequest(BaseModel):
    version: str = Field(min_length=1, max_length=64)


@app.post("/api/v1/ai/models/activate")
def activate_registered_model(payload: ModelActivateRequest, user: dict = Depends(admin_user)):
    from app.cv.detector import reload_detector
    from app.cv.model_registry import model_registry
    try:
        spec = model_registry.activate(payload.version, actor=user.get("email", "admin"))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown model version: {payload.version}")
    det = reload_detector(spec["checkpoint_path"])
    return {"active_version": model_registry.active_version, "model": spec, "detector": det.get_diagnostics()}


@app.post("/api/v1/ai/models/rollback")
def rollback_registered_model(user: dict = Depends(admin_user)):
    from app.cv.detector import reload_detector
    from app.cv.model_registry import model_registry
    spec = model_registry.rollback(actor=user.get("email", "admin"))
    det = reload_detector(spec["checkpoint_path"])
    return {"active_version": model_registry.active_version, "model": spec, "detector": det.get_diagnostics()}

@app.post("/api/v1/ingest/camera", status_code=201)
def ingest_camera_signal(payload: CameraSignal, request: Request, camera_key: str | None = Header(default=None, alias="X-Camera-Key")):
    enforce_rate_limit(request, "camera_ingest", "RATE_LIMIT_CAMERA_INGEST", 60, 60)
    configured_key = CAMERA_INGEST_KEY
    if not configured_key:
        raise HTTPException(status_code=503, detail="Camera ingestion is not configured")
    if not camera_key or not hmac.compare_digest(camera_key, configured_key):
        raise HTTPException(status_code=401, detail="Invalid camera credential")
    now = datetime.now(timezone.utc)
    report = {
        "id": str(uuid4()),
        "case_id": f"CB-CAM-{now.year}-{secrets.token_hex(3).upper()}",
        "user_id": None,
        "source": "bus_camera",
        "category": payload.category,
        "description": f"Route {payload.route_id}: {payload.description or 'Camera-detected roadside waste signal'}",
        "location_label": payload.location.strip(),
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "location_accuracy": 10.0 if is_valid_coordinate(payload.latitude, payload.longitude) else None,
        "location_source": "bus_camera" if is_valid_coordinate(payload.latitude, payload.longitude) else "unspecified",
        "evidence_url": None,
        "density_score": payload.density_score,
        "severity": payload.severity,
        "ai_status": "completed",
        "ai_model_id": f"bus_camera_{payload.route_id}",
        "ai_detection_count": max(1, int(round(payload.density_score / 10))),
        "ai_detections_json": None,
        "ai_error_message": None,
        "ai_processed_at": now,
        "status": "submitted",
        "created_at": now,
        "updated_at": now,
        "sender_name": f"Camera route {payload.route_id}",
        "sender_email": None
    }
    if engine:
        try:
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO reports (id, case_id, source, category, description, location_label, latitude, longitude, location_accuracy, location_source, density_score, severity, ai_status, ai_model_id, ai_detection_count, ai_detections_json, ai_error_message, ai_processed_at, status) VALUES (:id, :case_id, :source, :category, :description, :location_label, :latitude, :longitude, :location_accuracy, :location_source, :density_score, :severity, :ai_status, :ai_model_id, :ai_detection_count, :ai_detections_json, :ai_error_message, :ai_processed_at, :status)"), report)
                conn.execute(text("INSERT INTO report_events (report_id, previous_status, new_status, note) VALUES (:report_id, NULL, 'submitted', :note)"), {"report_id": report["id"], "note": f"Camera signal received from route {payload.route_id}"})
        except Exception as exc:
            logger.error("Camera signal MySQL persistence failed for case_id=%s: %s", report["case_id"], exc)
            raise HTTPException(status_code=503, detail="Camera signal storage is temporarily unavailable")
    else:
        report["events"] = [{"previous_status": None, "new_status": "submitted", "note": f"Camera signal received from route {payload.route_id}", "created_at": now}]
        memory_reports[report["case_id"]] = report
        save_dev_store()
    return {"case_id": report["case_id"], "source": report["source"], "status": report["status"], "density_score": report["density_score"], "severity": report["severity"], "received_at": now}

@app.get("/api/v1/hotspots")
def hotspots(
    min_severity: str | None = None,
    since_hours: int | None = None,
    status: str | None = None,
    category: str | None = None,
    radius_meters: float = 300.0
):
    all_reps = report_rows()
    return cluster_geospatial_reports(
        all_reps,
        cluster_radius_meters=radius_meters,
        min_severity=min_severity,
        since_hours=since_hours,
        status_filter=status,
        category_filter=category
    )

@app.get("/api/v1/hotspots/{hotspot_id}")
def hotspot_detail(
    hotspot_id: str,
    radius_meters: float = 300.0
):
    all_reps = report_rows()
    result = cluster_geospatial_reports(all_reps, cluster_radius_meters=radius_meters)
    for spot in result["items"]:
        if spot["id"] == hotspot_id:
            return {"hotspot": spot}
    raise HTTPException(status_code=404, detail="Hotspot cluster not found")

@app.post("/api/v1/reports", status_code=201)
async def create_report(
    request: Request,
    location: str = Form(..., min_length=3, max_length=240),
    category: str = Form(..., min_length=2, max_length=80),
    description: str | None = Form(default=None, max_length=1000),
    latitude: float | None = Form(default=None, ge=-90, le=90),
    longitude: float | None = Form(default=None, ge=-180, le=180),
    location_accuracy: float | None = Form(default=None, ge=0),
    location_source: str | None = Form(default=None, max_length=50),
    photo: UploadFile | None = File(default=None),
    user: dict = Depends(current_user_or_guest)
):
    if user.get("id"):
        enforce_rate_limit(request, "report_upload_auth", "RATE_LIMIT_AUTH_REPORT", 30, 60, subject=str(user["id"]))
    else:
        enforce_rate_limit(request, "report_upload_public", "RATE_LIMIT_PUBLIC_REPORT", 10, 60)
    location = location.strip()
    category = category.strip()
    if len(location) < 3 or len(category) < 2:
        raise HTTPException(status_code=422, detail="Location and category cannot be blank")
    
    # 1. Location coordinate priority resolution:
    # Citizen explicitly provided coordinates (e.g. from browser GPS or interactive map picker) take highest priority
    has_user_coords = is_valid_coordinate(latitude, longitude)
    resolved_lat = float(latitude) if has_user_coords else None
    resolved_lng = float(longitude) if has_user_coords else None
    resolved_accuracy = float(location_accuracy) if (has_user_coords and location_accuracy is not None) else None
    resolved_source = (location_source or "gps") if has_user_coords else None

    evidence_url = None
    density_score = None
    severity = None
    ai_status = "no_evidence"
    ai_model_id = None
    ai_detection_count = 0
    ai_detections_json = None
    ai_error_message = None
    ai_processed_at = None
    ai_estimation_mode = None
    ai_class_counts = None
    ai_visible_area_pct = None
    ai_warning = None

    if photo and photo.filename:
        if photo.content_type not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=415, detail="Only JPG, PNG, and WebP images are accepted")
        content = await photo.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Image must be 10 MB or smaller")
        if photo.content_type == "image/webp":
            valid_signature = len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP"
        else:
            valid_signature = any(content.startswith(signature) for signature in IMAGE_SIGNATURES[photo.content_type])
        if not valid_signature:
            raise HTTPException(status_code=415, detail="The uploaded file is not a valid image")

        # 2. EXIF GPS Fallback: If user did NOT provide coordinates, attempt EXIF GPS extraction before stripping EXIF
        if not has_user_coords:
            exif_lat, exif_lng = extract_image_exif_gps(content)
            if is_valid_coordinate(exif_lat, exif_lng):
                resolved_lat = float(exif_lat)
                resolved_lng = float(exif_lng)
                resolved_accuracy = 15.0
                resolved_source = "image_exif"

        # 3. Strip all EXIF GPS, device, and embedded metadata before storing on disk
        try:
            sanitized_content = sanitize_image_bytes(content, photo.content_type)
        except Exception as exc:
            logger.warning("Failed to sanitize uploaded image: %s", exc)
            raise HTTPException(status_code=415, detail="The uploaded file could not be decoded as a valid image")

        safe_name = f"{uuid4().hex}{ALLOWED_IMAGE_TYPES[photo.content_type]}"
        saved_file_path = UPLOAD_ROOT / safe_name
        saved_file_path.write_bytes(sanitized_content)
        evidence_url = f"/uploads/{safe_name}"

        # Real AI garbage detection & roadside density estimation
        detector = get_detector()
        cv_out = detector.detect_and_estimate(
            image_path=saved_file_path,
            source="citizen",
            output_dir=UPLOAD_ROOT
        )
        density_score = cv_out.density.density_score
        severity = cv_out.density.severity
        ai_status = cv_out.status
        ai_model_id = cv_out.model_id
        ai_detection_count = len(cv_out.valid_garbage_detections)
        ai_detections_json = json.dumps([d.to_dict() for d in cv_out.valid_garbage_detections])
        ai_error_message = cv_out.error_message
        ai_processed_at = datetime.now(timezone.utc)
        ai_estimation_mode = cv_out.estimation_mode
        ai_class_counts = cv_out.class_counts
        ai_visible_area_pct = cv_out.visible_garbage_percentage
        ai_warning = cv_out.warning_messages[0] if cv_out.warning_messages else None

    if resolved_source is None:
        resolved_source = "unspecified"

    report = {
        "id": str(uuid4()),
        "case_id": f"CB-{datetime.now(timezone.utc).year}-{secrets.token_hex(3).upper()}",
        "user_id": user.get("id"),
        "source": "citizen",
        "category": category,
        "description": description,
        "location_label": location.strip(),
        "latitude": resolved_lat,
        "longitude": resolved_lng,
        "location_accuracy": resolved_accuracy,
        "location_source": resolved_source,
        "evidence_url": evidence_url,
        "density_score": density_score,
        "severity": severity,
        "ai_status": ai_status,
        "ai_model_id": ai_model_id,
        "ai_detection_count": ai_detection_count,
        "ai_detections_json": ai_detections_json,
        "ai_error_message": ai_error_message,
        "ai_processed_at": ai_processed_at,
        "ai_estimation_mode": ai_estimation_mode if photo and photo.filename else None,
        "ai_class_counts": json.dumps(ai_class_counts) if photo and photo.filename else None,
        "ai_visible_area_pct": ai_visible_area_pct if photo and photo.filename else None,
        "ai_warning": ai_warning if photo and photo.filename else None,
        "status": "submitted",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "sender_name": user.get("full_name") or "Public Citizen",
        "sender_email": user.get("email")
    }
    private_evidence_url = f"/api/v1/reports/{report['case_id']}/evidence" if evidence_url else None
    if engine:
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO reports (id, case_id, user_id, source, category, description, location_label, latitude, longitude, location_accuracy, location_source, evidence_url, density_score, severity, ai_status, ai_model_id, ai_detection_count, ai_detections_json, ai_estimation_mode, ai_class_counts, ai_visible_area_pct, ai_warning, ai_error_message, ai_processed_at, status) "
                        "VALUES (:id, :case_id, :user_id, :source, :category, :description, :location_label, :latitude, :longitude, :location_accuracy, :location_source, :evidence_url, :density_score, :severity, :ai_status, :ai_model_id, :ai_detection_count, :ai_detections_json, :ai_estimation_mode, :ai_class_counts, :ai_visible_area_pct, :ai_warning, :ai_error_message, :ai_processed_at, :status)"
                    ),
                    report,
                )
                conn.execute(text("INSERT INTO report_events (report_id, previous_status, new_status, note) VALUES (:report_id, NULL, 'submitted', 'Resident report submitted')"), {"report_id": report["id"]})
        except Exception as exc:
            logger.error("Report MySQL persistence failed for case_id=%s: %s", report["case_id"], exc)
            if evidence_url:
                (UPLOAD_ROOT / Path(evidence_url).name).unlink(missing_ok=True)
            raise HTTPException(status_code=503, detail="Report storage is temporarily unavailable")
    else:
        report["events"] = [{"previous_status": None, "new_status": "submitted", "note": "Resident report submitted", "created_at": report["created_at"]}]
        memory_reports[report["case_id"]] = report
        save_dev_store()
    return {
        "case_id": report["case_id"],
        "status": report["status"],
        "density_score": density_score,
        "severity": severity,
        "ai_status": ai_status,
        "latitude": report["latitude"],
        "longitude": report["longitude"],
        "location_accuracy": report["location_accuracy"],
        "location_source": report["location_source"],
        "received_at": report["created_at"],
        "evidence_url": private_evidence_url,
        "annotated_evidence_url": f"/api/v1/reports/{report['case_id']}/annotated-evidence" if evidence_url else None,
        "ai_estimation_mode": report.get("ai_estimation_mode"),
        "ai_visible_area_pct": report.get("ai_visible_area_pct"),
        "ai_detection_count": report.get("ai_detection_count")
    }

@app.get("/api/v1/reports/{case_id}/evidence")
def report_evidence(case_id: str, user: dict = Depends(current_user)):
    if engine:
        with engine.begin() as conn:
            row = conn.execute(text("SELECT evidence_url, user_id FROM reports WHERE case_id = :case_id"), {"case_id": case_id}).mappings().first()
            report = dict(row) if row else None
    else:
        report = memory_reports.get(case_id)
    if not report or not report.get("evidence_url"):
        raise HTTPException(status_code=404, detail="Evidence not found")
    if user["role"] != "admin" and str(report.get("user_id")) != str(user["id"]):
        raise HTTPException(status_code=403, detail="You cannot view this evidence")
    filename = Path(report["evidence_url"]).name
    file_path = UPLOAD_ROOT / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Evidence file is unavailable")
    return FileResponse(file_path)

@app.get("/api/v1/reports/{case_id}/annotated-evidence")
def report_annotated_evidence(case_id: str, user: dict = Depends(current_user)):
    if engine:
        with engine.begin() as conn:
            row = conn.execute(text("SELECT evidence_url, user_id FROM reports WHERE case_id = :case_id"), {"case_id": case_id}).mappings().first()
            report = dict(row) if row else None
    else:
        report = memory_reports.get(case_id)
    if not report or not report.get("evidence_url"):
        raise HTTPException(status_code=404, detail="Evidence not found")
    if user["role"] != "admin" and str(report.get("user_id")) != str(user["id"]):
        raise HTTPException(status_code=403, detail="You cannot view this evidence")
    filename = Path(report["evidence_url"]).name
    annotated_filename = f"annotated_{filename}"
    annotated_path = UPLOAD_ROOT / annotated_filename
    if annotated_path.is_file():
        return FileResponse(annotated_path)
    file_path = UPLOAD_ROOT / filename
    if file_path.is_file():
        return FileResponse(file_path)
    raise HTTPException(status_code=404, detail="Evidence file is unavailable")

def report_rows(user: dict | None = None) -> list[dict]:
    if engine:
        query = "SELECT r.*, u.full_name AS sender_name, u.email AS sender_email, u.phone AS sender_phone FROM reports r LEFT JOIN users u ON u.id = r.user_id"
        params = {}
        if user and user["role"] != "admin":
            query += " WHERE r.user_id = :user_id"
            params["user_id"] = user["id"]
        query += " ORDER BY r.created_at DESC"
        with engine.begin() as conn:
            return [dict(row) for row in conn.execute(text(query), params).mappings().all()]
    rows = list(memory_reports.values())
    if user and user["role"] != "admin":
        rows = [row for row in rows if row["user_id"] == user["id"]]
    return sorted(rows, key=lambda item: item["created_at"], reverse=True)

@app.get("/api/v1/reports")
def reports(user: dict = Depends(admin_user)):
    return {"items": [public_report(row) for row in report_rows(user)]}

@app.get("/api/v1/reports/mine")
def my_reports(user: dict = Depends(current_user)):
    return {"items": [public_report(row) for row in report_rows(user)]}

@app.get("/api/v1/reports/{case_id}")
def report_detail(case_id: str, user: dict = Depends(current_user)):
    rows = report_rows(user)
    report = next((item for item in rows if item["case_id"] == case_id), None)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if engine:
        with engine.begin() as conn:
            events = [dict(row) for row in conn.execute(text("SELECT previous_status, new_status, note, created_at FROM report_events WHERE report_id = :report_id ORDER BY created_at ASC, id ASC"), {"report_id": report["id"]}).mappings().all()]
    else:
        events = report.get("events", [])
    return {"report": public_report(report), "events": events}

@app.patch("/api/v1/reports/{case_id}/status")
def update_report_status(case_id: str, payload: StatusRequest, user: dict = Depends(admin_user)):
    if engine:
        with engine.begin() as conn:
            current = conn.execute(text("SELECT id, status FROM reports WHERE case_id = :case_id"), {"case_id": case_id}).mappings().first()
            if not current:
                raise HTTPException(status_code=404, detail="Report not found")
            conn.execute(text("UPDATE reports SET status = :status WHERE case_id = :case_id"), {"status": payload.status, "case_id": case_id})
            conn.execute(text("INSERT INTO report_events (report_id, previous_status, new_status, actor_user_id, note) VALUES (:report_id, :previous_status, :new_status, :actor_user_id, :note)"), {"report_id": current["id"], "previous_status": current["status"], "new_status": payload.status, "actor_user_id": user["id"], "note": f"Status changed by {user['full_name']}"})
    elif case_id in memory_reports:
        previous = memory_reports[case_id]["status"]
        memory_reports[case_id]["status"] = payload.status
        memory_reports[case_id].setdefault("events", []).append({"previous_status": previous, "new_status": payload.status, "note": f"Status changed by {user['full_name']}", "created_at": datetime.now(timezone.utc)})
        save_dev_store()
    else:
        raise HTTPException(status_code=404, detail="Report not found")
    return {"case_id": case_id, "status": payload.status, "updated_by": public_user(user)}

@app.post("/api/v1/video/process")
async def process_video_endpoint(
    request: Request,
    video: UploadFile = File(...),
    sample_interval_sec: float = Form(default=1.0),
    user: dict = Depends(current_user)
):
    enforce_rate_limit(request, "video_upload", "RATE_LIMIT_VIDEO_UPLOAD", 5, 60, subject=str(user["id"]))
    if not video.filename or not any(video.filename.lower().endswith(ext) for ext in ALLOWED_VIDEO_EXTENSIONS):
        raise HTTPException(status_code=415, detail=f"Unsupported video format. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}")
    content = await video.read(50 * 1024 * 1024 + 1)
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Video exceeds 50 MB limit")
    v_name = f"{uuid4().hex}_{Path(video.filename).name}"
    v_path = UPLOAD_ROOT / v_name
    v_path.write_bytes(content)
    try:
        summary = process_roadside_video(
            video_path=v_path,
            output_dir=UPLOAD_ROOT,
            sample_interval_sec=sample_interval_sec
        )
        return summary.to_dict()
    finally:
        v_path.unlink(missing_ok=True)

@app.post("/api/v1/reports/{case_id}/reanalyze")
def reanalyze_report(case_id: str, request: Request, user: dict = Depends(admin_user)):
    enforce_rate_limit(request, "report_reanalyze", "RATE_LIMIT_REANALYZE", 15, 60, subject=str(user["id"]))
    rows = report_rows(user)
    report = next((item for item in rows if item["case_id"] == case_id), None)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if not report.get("evidence_url"):
        raise HTTPException(status_code=400, detail="Report has no evidence image to analyze")
    
    filename = Path(report["evidence_url"]).name
    file_path = UPLOAD_ROOT / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Evidence photo file unavailable on disk")
    
    detector = get_detector()
    cv_res = detector.detect_and_estimate(
        image_path=file_path,
        source=report.get("source", "citizen"),
        output_dir=UPLOAD_ROOT
    )
    
    score = cv_res.density.density_score
    sev = cv_res.density.severity
    now = datetime.now(timezone.utc)
    
    if engine:
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("UPDATE reports SET density_score = :score, severity = :sev, ai_status = :status, ai_model_id = :model, ai_detection_count = :count, ai_detections_json = :det_json, ai_estimation_mode = :est_mode, ai_class_counts = :cls_counts, ai_visible_area_pct = :vis_pct, ai_warning = :warn, ai_error_message = :err, ai_processed_at = :ts WHERE case_id = :case_id"),
                    {
                        "score": score,
                        "sev": sev,
                        "status": cv_res.status,
                        "model": cv_res.model_id,
                        "count": len(cv_res.valid_garbage_detections),
                        "det_json": json.dumps([d.to_dict() for d in cv_res.valid_garbage_detections]),
                        "est_mode": cv_res.estimation_mode,
                        "cls_counts": json.dumps(cv_res.class_counts),
                        "vis_pct": cv_res.visible_garbage_percentage,
                        "warn": cv_res.warning_messages[0] if cv_res.warning_messages else None,
                        "err": cv_res.error_message,
                        "ts": now,
                        "case_id": case_id,
                    },
                )
        except Exception as exc:
            logger.error("Reanalyze MySQL update failed for case_id=%s: %s", case_id, exc)
            raise HTTPException(status_code=503, detail="Failed to persist re-analysis results")
    elif case_id in memory_reports:
        rep = memory_reports[case_id]
        rep["density_score"] = score
        rep["severity"] = sev
        rep["ai_status"] = cv_res.status
        rep["ai_model_id"] = cv_res.model_id
        rep["ai_detection_count"] = len(cv_res.valid_garbage_detections)
        rep["ai_detections_json"] = json.dumps([d.to_dict() for d in cv_res.valid_garbage_detections])
        rep["ai_estimation_mode"] = cv_res.estimation_mode
        rep["ai_class_counts"] = json.dumps(cv_res.class_counts)
        rep["ai_visible_area_pct"] = cv_res.visible_garbage_percentage
        rep["ai_warning"] = cv_res.warning_messages[0] if cv_res.warning_messages else None
        rep["ai_error_message"] = cv_res.error_message
        rep["ai_processed_at"] = now
        save_dev_store()
        
    return {
        "case_id": case_id,
        "ai_status": cv_res.status,
        "density_score": score,
        "severity": sev,
        "detections_count": len(cv_res.valid_garbage_detections),
        "ai_estimation_mode": cv_res.estimation_mode,
        "ai_class_counts": cv_res.class_counts,
        "ai_visible_area_pct": cv_res.visible_garbage_percentage,
        "ai_warnings": cv_res.warning_messages,
        "annotated_evidence_url": f"/api/v1/reports/{case_id}/annotated-evidence",
        "ai_result": cv_res.to_dict()
    }


def create_report_from_camera_incident(inc: dict) -> str:
    """Persist a consolidated bus_camera incident into the main reports store."""
    now = datetime.now(timezone.utc)
    case_id = f"CB-CAM-{now.year}-{secrets.token_hex(3).upper()}"
    cam_id = inc.get("camera_id") or "video"
    ev_path = inc.get("best_evidence_rel_path")
    report = {
        "id": str(uuid4()),
        "case_id": case_id,
        "user_id": None,
        "source": "bus_camera",
        "camera_id": inc.get("camera_id"),
        "video_job_id": inc.get("job_id"),
        "incident_id": inc.get("incident_id"),
        "category": inc.get("dominant_waste_category") or "roadside_garbage",
        "description": f"Consolidated camera observation ({inc.get('observation_count', 1)} sightings, window {inc.get('first_seen_at', 0)}s-{inc.get('last_seen_at', 0)}s)",
        "location_label": inc.get("location_label") or "Bengaluru Bus Corridor",
        "latitude": inc.get("latitude"),
        "longitude": inc.get("longitude"),
        "location_accuracy": 10.0 if is_valid_coordinate(inc.get("latitude"), inc.get("longitude")) else None,
        "location_source": inc.get("location_source") or "unlocated",
        "evidence_url": ev_path,
        "density_score": inc.get("max_density"),
        "severity": inc.get("severity") or "low",
        "ai_status": "completed",
        "ai_model_id": f"bus_camera_{cam_id}",
        "ai_detection_count": inc.get("observation_count", 1),
        "ai_detections_json": None,
        "ai_estimation_mode": "bounding_box_union",
        "ai_class_counts": None,
        "ai_visible_area_pct": None,
        "ai_warning": None,
        "ai_error_message": None,
        "ai_processed_at": now,
        "status": "submitted",
        "created_at": now,
        "updated_at": now,
        "sender_name": f"Bus Camera {cam_id}",
        "sender_email": None,
    }
    if engine:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO reports (id, case_id, source, camera_id, video_job_id, incident_id, category, description, location_label, latitude, longitude, location_accuracy, location_source, evidence_url, density_score, severity, ai_status, ai_model_id, ai_detection_count, ai_estimation_mode, ai_processed_at, status) "
                    "VALUES (:id, :case_id, :source, :camera_id, :video_job_id, :incident_id, :category, :description, :location_label, :latitude, :longitude, :location_accuracy, :location_source, :evidence_url, :density_score, :severity, :ai_status, :ai_model_id, :ai_detection_count, :ai_estimation_mode, :ai_processed_at, :status)"
                ),
                report,
            )
            conn.execute(
                text("INSERT INTO report_events (report_id, previous_status, new_status, note) VALUES (:report_id, NULL, 'submitted', :note)"),
                {"report_id": report["id"], "note": f"Bus camera incident {inc.get('incident_id')} created"},
            )
    else:
        report["events"] = [
            {
                "previous_status": None,
                "new_status": "submitted",
                "note": f"Bus camera incident {inc.get('incident_id')} created",
                "created_at": now,
            }
        ]
        memory_reports[case_id] = report
        save_dev_store()
    return case_id


from app.camera.store import camera_store
from app.camera.router import build_camera_router
from app.municipal.router import municipal_store, build_municipal_router

camera_store.set_engine(engine)
municipal_store.set_engine(engine)
app.include_router(
    build_camera_router(
        store=camera_store,
        admin_dep=admin_user,
        upload_root_getter=lambda: UPLOAD_ROOT,
        report_creator=create_report_from_camera_incident,
    )
)


def _update_report_fields_for_municipal(case_id: str, fields: dict, note: str) -> bool:
    now = datetime.now(timezone.utc)
    if engine:
        with engine.begin() as conn:
            cur = conn.execute(text("SELECT id, status FROM reports WHERE case_id = :cid"), {"cid": case_id}).mappings().first()
            if not cur:
                return False
            sets = ", ".join(f"{k} = :{k}" for k in fields.keys())
            params = dict(fields)
            params["cid"] = case_id
            conn.execute(text(f"UPDATE reports SET {sets} WHERE case_id = :cid"), params)
            conn.execute(
                text("INSERT INTO report_events (report_id, previous_status, new_status, note) VALUES (:rid, :prev, :nxt, :note)"),
                {"rid": cur["id"], "prev": cur["status"], "nxt": fields.get("status", cur["status"]), "note": note},
            )
            return True
    if case_id in memory_reports:
        prev = memory_reports[case_id].get("status")
        memory_reports[case_id].update(fields)
        memory_reports[case_id]["updated_at"] = now
        memory_reports[case_id].setdefault("events", []).append({
            "previous_status": prev,
            "new_status": fields.get("status", prev),
            "note": note,
            "created_at": now,
        })
        save_dev_store()
        return True
    return False


app.include_router(
    build_municipal_router(
        store=municipal_store,
        admin_dep=admin_user,
        report_rows_fn=lambda: report_rows(None),
        update_report_fn=_update_report_fields_for_municipal,
        upload_root_getter=lambda: UPLOAD_ROOT,
        camera_count_fn=lambda: len(camera_store.list_cameras()),
    )
)

from app.intelligence.router import intelligence_store, build_intelligence_router

app.include_router(
    build_intelligence_router(
        store=intelligence_store,
        admin_dep=admin_user,
        report_rows_fn=lambda: report_rows(None),
    )
)
