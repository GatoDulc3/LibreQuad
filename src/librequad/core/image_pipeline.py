"""Non-destructive underwater image filter pipeline, EXIF/GPS extractor, and loupe patch cropper."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import ExifTags, Image

from librequad.core.models import ExifMetadata, VisualFilterSettings

_TAG_BY_NAME: dict[str, int] = {v: k for k, v in ExifTags.TAGS.items()}
_GPS_TAG_BY_NAME: dict[str, int] = {v: k for k, v in ExifTags.GPSTAGS.items()}


def _to_float(val: object) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    # PIL IFDRational or tuple (num, den)
    if isinstance(val, tuple) and len(val) == 2:
        den = float(val[1])
        return float(val[0]) / den if den != 0.0 else None
    try:
        return float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _dms_to_decimal(dms: object, ref: object) -> float | None:
    if not isinstance(dms, (tuple, list)) or len(dms) < 3:
        return None
    deg = _to_float(dms[0])
    minutes = _to_float(dms[1])
    seconds = _to_float(dms[2])
    if deg is None or minutes is None or seconds is None:
        return None
    dec = deg + (minutes / 60.0) + (seconds / 3600.0)
    ref_str = (
        ref.decode("ascii", errors="ignore").strip().upper()
        if isinstance(ref, (bytes, bytearray))
        else str(ref or "").strip().upper()
    )
    if ref_str in ("S", "W"):
        dec = -dec
    return round(dec, 7)


def extract_exif_metadata(image_path: str | Path) -> ExifMetadata:
    """Extract DateTime, Camera Make/Model, GPS Lat/Lon, and underwater depth from image EXIF."""
    meta = ExifMetadata()
    path = Path(image_path)
    if not path.is_file():
        return meta

    try:
        with Image.open(path) as img:
            exif_obj = img.getexif()
            if not exif_obj:
                return meta

            dt_orig_id = _TAG_BY_NAME.get("DateTimeOriginal")
            dt_id = _TAG_BY_NAME.get("DateTime")
            raw_dt = (exif_obj.get(dt_orig_id) if dt_orig_id else None) or (
                exif_obj.get(dt_id) if dt_id else None
            )
            if raw_dt:
                meta.datetime = str(raw_dt).strip()

            make_id = _TAG_BY_NAME.get("Make")
            model_id = _TAG_BY_NAME.get("Model")
            make = str(exif_obj.get(make_id, "")).strip() if make_id else ""
            model = str(exif_obj.get(model_id, "")).strip() if model_id else ""
            if make and model and not model.lower().startswith(make.lower()):
                meta.camera_model = f"{make} {model}".strip()
            else:
                meta.camera_model = (model or make).strip()

            gps_ifd_id = _TAG_BY_NAME.get("GPSInfo")
            gps_info: dict[int, object] | None = None
            if gps_ifd_id is not None:
                try:
                    gps_info = exif_obj.get_ifd(gps_ifd_id)
                except Exception:
                    raw_gps = exif_obj.get(gps_ifd_id)
                    if isinstance(raw_gps, dict):
                        gps_info = raw_gps

            if isinstance(gps_info, dict) and gps_info:
                lat_id = _GPS_TAG_BY_NAME.get("GPSLatitude")
                lat_ref_id = _GPS_TAG_BY_NAME.get("GPSLatitudeRef")
                lon_id = _GPS_TAG_BY_NAME.get("GPSLongitude")
                lon_ref_id = _GPS_TAG_BY_NAME.get("GPSLongitudeRef")
                alt_id = _GPS_TAG_BY_NAME.get("GPSAltitude")
                alt_ref_id = _GPS_TAG_BY_NAME.get("GPSAltitudeRef")

                if lat_id in gps_info:
                    meta.gps_lat = _dms_to_decimal(gps_info.get(lat_id), gps_info.get(lat_ref_id))
                if lon_id in gps_info:
                    meta.gps_lon = _dms_to_decimal(gps_info.get(lon_id), gps_info.get(lon_ref_id))
                if alt_id in gps_info:
                    alt_val = _to_float(gps_info.get(alt_id))
                    raw_alt_ref = gps_info.get(alt_ref_id, 0)
                    is_below_sea = raw_alt_ref in (1, b"\x01", "1")
                    if alt_val is not None and (is_below_sea or alt_val < 0):
                        meta.depth_m = round(abs(alt_val), 2)
    except Exception:
        return meta

    return meta


def load_rgb_image(image_path: str | Path) -> np.ndarray:
    """Load standard or Camera RAW / 16-bit scientific image into an (H, W, 3) uint8 RGB array."""
    from PIL import ImageOps

    from librequad.core.raw_and_lens import (
        decode_raw_image,
        develop_high_bit_array_to_uint8,
        is_raw_extension,
    )

    file_path = Path(image_path)
    if is_raw_extension(file_path):
        return decode_raw_image(file_path)

    with Image.open(file_path) as img:
        oriented = ImageOps.exif_transpose(img)
        arr = np.asarray(oriented)
        if arr.dtype in (np.uint16, np.int32, np.float32, np.float64) or oriented.mode.startswith("I"):
            return develop_high_bit_array_to_uint8(arr, apply_srgb_gamma=True)
        rgb = oriented.convert("RGB")
        return np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8))


def is_identity_filter(settings: VisualFilterSettings) -> bool:
    return (
        abs(settings.brightness) < 1e-4
        and abs(settings.contrast - 1.0) < 1e-4
        and abs(settings.gamma - 1.0) < 1e-4
        and abs(settings.deblue_degreen) < 1e-4
        and abs(settings.clahe_clip) < 1e-4
        and abs(settings.sharpen) < 1e-4
    )


def apply_visual_filters(rgb: np.ndarray, settings: VisualFilterSettings) -> np.ndarray:
    """Apply non-destructive underwater visual enhancements to an (H, W, 3) uint8 RGB array."""
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError(f"Expected (H, W, 3) RGB array, got shape {rgb.shape}.")
    if is_identity_filter(settings):
        return np.ascontiguousarray(rgb)

    work = rgb.astype(np.float32)

    # 1. Underwater Blue/Green cast compensation (restores attenuated red channel proportionally)
    if abs(settings.deblue_degreen) >= 1e-4:
        strength = float(np.clip(settings.deblue_degreen, -1.0, 1.0))
        r = work[:, :, 0]
        g = work[:, :, 1]
        b = work[:, :, 2]
        gb_mean = 0.5 * (g + b)
        # Attenuate highlight clipping using headroom factor (1 - R/255)
        headroom = np.clip(1.0 - (r / 255.0), 0.0, 1.0)
        work[:, :, 0] = r + strength * (gb_mean - r) * (0.65 + 0.35 * headroom)
        work[:, :, 1] = g - strength * 0.12 * (g - 128.0)
        work[:, :, 2] = b - strength * 0.25 * (b - r) * 0.5

    # 2. Adaptive percentile contrast / dehaze stretch (clahe_clip in [0.0, 1.0])
    if settings.clahe_clip > 1e-4:
        amt = float(np.clip(settings.clahe_clip, 0.0, 1.0))
        # Subsample for instant percentile estimation even on 50 MP images
        step = max(1, min(work.shape[0], work.shape[1]) // 256)
        sample = work[::step, ::step, :]
        low = np.percentile(sample, 1.0 + 3.0 * amt, axis=(0, 1))
        high = np.percentile(sample, 99.0 - 3.0 * amt, axis=(0, 1))
        span = np.maximum(high - low, 10.0)
        stretched = (work - low) * (255.0 / span)
        work = (1.0 - amt) * work + amt * stretched

    # 3. Brightness, Contrast, and Gamma
    if (
        abs(settings.brightness) >= 1e-4
        or abs(settings.contrast - 1.0) >= 1e-4
        or abs(settings.gamma - 1.0) >= 1e-4
    ):
        contrast = float(np.clip(settings.contrast, 0.1, 4.0))
        brightness_shift = float(np.clip(settings.brightness, -1.0, 1.0)) * 128.0
        gamma = float(np.clip(settings.gamma, 0.2, 4.0))

        work = (work - 128.0) * contrast + 128.0 + brightness_shift
        work = np.clip(work, 0.0, 255.0)
        if abs(gamma - 1.0) >= 1e-4:
            inv_gamma = 1.0 / gamma
            # Apply via 256-entry LUT for speed after rounding, or vectorized normalized power
            lut_in = np.arange(256, dtype=np.float32) / 255.0
            lut = np.clip((lut_in ** inv_gamma) * 255.0, 0.0, 255.0)
            idx = np.clip(np.rint(work), 0, 255).astype(np.int32)
            work = lut[idx]

    # 4. Fast 3x3 unsharp mask sharpening
    if settings.sharpen > 1e-4 and work.shape[0] >= 3 and work.shape[1] >= 3:
        s = float(np.clip(settings.sharpen, 0.0, 2.0)) * 0.5
        padded = np.pad(work, ((1, 1), (1, 1), (0, 0)), mode="edge")
        neighbors = (
            padded[:-2, 1:-1, :]
            + padded[2:, 1:-1, :]
            + padded[1:-1, :-2, :]
            + padded[1:-1, 2:, :]
        ) * 0.25
        work = work + (work - neighbors) * (s * 2.5)

    out = np.clip(np.rint(work), 0, 255).astype(np.uint8)
    return np.ascontiguousarray(out)


def extract_loupe_patch(
    rgb: np.ndarray,
    center_x_px: float,
    center_y_px: float,
    radius_px: int = 64,
    pad_value: int = 24,
) -> np.ndarray:
    """Extract a square `(2*radius_px, 2*radius_px, 3)` RGB patch centered at `(center_x_px, center_y_px)`."""
    if radius_px < 4:
        radius_px = 4
    h, w, _ = rgb.shape
    cx = int(round(center_x_px))
    cy = int(round(center_y_px))
    size = 2 * radius_px

    patch = np.full((size, size, 3), pad_value, dtype=np.uint8)

    src_x0 = max(0, cx - radius_px)
    src_y0 = max(0, cy - radius_px)
    src_x1 = min(w, cx + radius_px)
    src_y1 = min(h, cy + radius_px)

    if src_x1 <= src_x0 or src_y1 <= src_y0:
        return patch

    dst_x0 = src_x0 - (cx - radius_px)
    dst_y0 = src_y0 - (cy - radius_px)
    dst_x1 = dst_x0 + (src_x1 - src_x0)
    dst_y1 = dst_y0 + (src_y1 - src_y0)

    patch[dst_y0:dst_y1, dst_x0:dst_x1, :] = rgb[src_y0:src_y1, src_x0:src_x1, :]
    return np.ascontiguousarray(patch)
