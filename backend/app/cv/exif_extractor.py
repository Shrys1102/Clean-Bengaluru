from __future__ import annotations
import io
import logging
from typing import Any
from PIL import Image, ExifTags, ImageOps

logger = logging.getLogger("clean_bengaluru.exif")

def _convert_dms_to_decimal(dms: Any, ref: str) -> float | None:
    """
    Convert degrees, minutes, seconds tuple/list to signed decimal degrees.
    dms: sequence of 3 elements (deg, min, sec), where elements can be float, int, or IFDRational.
    ref: hemisphere direction string ('N', 'S', 'E', 'W').
    """
    try:
        if not isinstance(dms, (tuple, list)) or len(dms) < 3:
            return None
        deg = float(dms[0])
        min_ = float(dms[1])
        sec = float(dms[2])
        dec = deg + (min_ / 60.0) + (sec / 3600.0)
        ref_clean = str(ref).strip().upper()
        if ref_clean in {"S", "W"}:
            dec = -dec
        elif ref_clean not in {"N", "E"}:
            # Invalid reference
            return None
        return dec
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        logger.debug(f"Failed to convert DMS {dms} {ref}: {exc}")
        return None

def extract_image_exif_gps(image_bytes: bytes) -> tuple[float | None, float | None]:
    """
    Extract GPS latitude and longitude from raw image bytes if valid EXIF GPS metadata exists.
    Returns (latitude, longitude) rounded to 6 decimal places, or (None, None).
    Never modifies the original image bytes.
    Validates that latitude is within [-90.0, 90.0] and longitude is within [-180.0, 180.0].
    """
    if not image_bytes or len(image_bytes) < 32:
        return None, None

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            exif = img.getexif()
            if not exif:
                return None, None

            # GPSInfo IFD tag = 34853 (0x8825)
            gps_ifd_tag = getattr(ExifTags.IFD, "GPSInfo", 34853)
            gps_info = exif.get_ifd(gps_ifd_tag)
            if not gps_info:
                return None, None

            # Tag 1: GPSLatitudeRef ('N' or 'S')
            # Tag 2: GPSLatitude ((deg, min, sec))
            # Tag 3: GPSLongitudeRef ('E' or 'W')
            # Tag 4: GPSLongitude ((deg, min, sec))
            lat_ref = gps_info.get(1)
            lat_dms = gps_info.get(2)
            lng_ref = gps_info.get(3)
            lng_dms = gps_info.get(4)

            if not (lat_ref and lat_dms and lng_ref and lng_dms):
                return None, None

            lat = _convert_dms_to_decimal(lat_dms, lat_ref)
            lng = _convert_dms_to_decimal(lng_dms, lng_ref)

            if lat is None or lng is None:
                return None, None

            if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
                logger.warning(f"Extracted out-of-bounds GPS coordinates: lat={lat}, lng={lng}")
                return None, None

            return round(lat, 6), round(lng, 6)
    except Exception as exc:
        logger.debug(f"EXIF parsing skipped: {exc}")
        return None, None



def sanitize_image_bytes(image_bytes: bytes, content_type: str) -> bytes:
    """
    Re-encode image bytes to strip all EXIF GPS, device, and embedded metadata
    while preserving visual orientation (via EXIF transpose) and image quality.
    """
    fmt_map = {
        "image/jpeg": "JPEG",
        "image/png": "PNG",
        "image/webp": "WEBP",
    }
    target_fmt = fmt_map.get(content_type)
    if not target_fmt:
        raise ValueError(f"Unsupported image content type for sanitization: {content_type}")

    with Image.open(io.BytesIO(image_bytes)) as raw_img:
        transposed = ImageOps.exif_transpose(raw_img)
        if target_fmt == "JPEG" and transposed.mode not in ("RGB", "L"):
            clean_img = transposed.convert("RGB")
        elif target_fmt in ("PNG", "WEBP") and transposed.mode == "P":
            clean_img = transposed.convert("RGBA")
        else:
            clean_img = transposed.copy()

        # Strip all info/EXIF/ICC metadata by saving into a fresh buffer without exif/icc_profile
        out_buf = io.BytesIO()
        save_kwargs: dict[str, Any] = {}
        if target_fmt == "JPEG":
            save_kwargs = {"quality": 92, "optimize": True}
        elif target_fmt == "WEBP":
            save_kwargs = {"quality": 90}
        elif target_fmt == "PNG":
            save_kwargs = {"optimize": True}

        clean_img.save(out_buf, format=target_fmt, **save_kwargs)
        return out_buf.getvalue()
