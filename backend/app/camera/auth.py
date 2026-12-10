"""
Per-camera HMAC-SHA256 authentication with timestamp tolerance and nonce replay protection.
"""

from __future__ import annotations
import base64
import hashlib
import hmac
import os
import secrets
import time
from fastapi import HTTPException

from app.camera.store import CameraStore

TIMESTAMP_TOLERANCE_SEC = int(os.getenv("CAMERA_HMAC_TOLERANCE_SEC", "300"))


def _master_key() -> bytes:
    raw_key = os.getenv("CAMERA_SECRET_MASTER_KEY", "")
    seed = raw_key.encode("utf-8") if raw_key else b"clean-bengaluru-dev-camera-master-key"
    return hashlib.sha256(seed).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def generate_camera_secret() -> tuple[str, str, str]:
    """Generate (plaintext_secret, sha256_hash, authenticated_encrypted_secret)."""
    plaintext = secrets.token_hex(32)
    secret_hash = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
    key = _master_key()
    nonce = secrets.token_bytes(16)
    pt_bytes = plaintext.encode("utf-8")
    stream = _keystream(key, nonce, len(pt_bytes))
    ct = bytes(a ^ b for a, b in zip(pt_bytes, stream))
    tag = hmac.new(key, b"enc_v1" + nonce + ct, hashlib.sha256).digest()
    encrypted = "enc_v1:" + ":".join([
        base64.urlsafe_b64encode(nonce).decode("ascii"),
        base64.urlsafe_b64encode(ct).decode("ascii"),
        base64.urlsafe_b64encode(tag).decode("ascii"),
    ])
    return plaintext, secret_hash, encrypted


def decrypt_camera_secret(encrypted: str) -> str:
    prefix, nonce_b64, ct_b64, tag_b64 = encrypted.split(":", 3)
    if prefix != "enc_v1":
        raise ValueError("Unsupported secret envelope version")
    key = _master_key()
    nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
    ct = base64.urlsafe_b64decode(ct_b64.encode("ascii"))
    tag = base64.urlsafe_b64decode(tag_b64.encode("ascii"))
    expected_tag = hmac.new(key, b"enc_v1" + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_tag, tag):
        raise ValueError("Camera secret integrity check failed")
    stream = _keystream(key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, stream)).decode("utf-8")


def compute_body_sha256(body: bytes) -> str:
    return hashlib.sha256(body or b"").hexdigest()


def sign_camera_request(
    secret: str,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    body: bytes = b"",
) -> str:
    body_hash = compute_body_sha256(body)
    canonical = f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{body_hash}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def verify_camera_hmac(
    store: CameraStore,
    camera_id: str | None,
    timestamp: str | None,
    nonce: str | None,
    signature: str | None,
    method: str,
    path: str,
    body: bytes = b"",
) -> dict:
    if not (camera_id and timestamp and nonce and signature):
        raise HTTPException(status_code=401, detail="Missing camera HMAC authentication headers")

    cam = store.get_camera(camera_id)
    if not cam:
        raise HTTPException(status_code=401, detail="Unknown camera identifier")
    if cam.get("status") not in {"active", "simulated"}:
        raise HTTPException(status_code=403, detail=f"Camera is not active (status={cam.get('status')})")

    try:
        ts_val = int(float(timestamp))
    except (ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid camera timestamp")

    now_ts = int(time.time())
    if abs(now_ts - ts_val) > TIMESTAMP_TOLERANCE_SEC:
        raise HTTPException(status_code=401, detail="Camera request timestamp expired")

    if not store.check_and_store_nonce(camera_id, nonce):
        raise HTTPException(status_code=401, detail="Replay detected: nonce already used")

    try:
        secret = decrypt_camera_secret(cam["secret_encrypted"])
    except Exception:
        raise HTTPException(status_code=500, detail="Camera credential verification unavailable")

    expected_sig = sign_camera_request(secret, method, path, str(timestamp), nonce, body)
    if not hmac.compare_digest(expected_sig, signature.strip().lower()):
        raise HTTPException(status_code=401, detail="Invalid camera HMAC signature")

    return cam


def sanitize_camera_public(cam: dict) -> dict:
    """Return camera metadata without ever exposing secret_hash or secret_encrypted."""
    return {k: v for k, v in cam.items() if k not in {"secret_hash", "secret_encrypted"}}
