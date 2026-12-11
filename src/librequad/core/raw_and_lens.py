"""Non-destructive Camera RAW reader (.ORF, .DNG, .CR2/.CR3, .NEF, .ARW, 16-bit TIFF) and Brown-Conrady lens undistortion."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from librequad.core.models import LensCorrectionSettings

RAW_EXTENSIONS: frozenset[str] = frozenset(
    {".orf", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".rw2", ".pef", ".srw"}
)


@dataclass(frozen=True, slots=True)
class LensPreset:
    preset_id: str
    name_es: str
    name_en: str
    k1: float
    k2: float = 0.0
    k3: float = 0.0
    p1: float = 0.0
    p2: float = 0.0


LENS_PRESETS: tuple[LensPreset, ...] = (
    LensPreset("none", "Sin corrección de lente", "No lens correction", 0.0, 0.0, 0.0),
    LensPreset(
        "gopro_wide_flatport",
        "GoPro Gran Angular (Puerto plano submarino)",
        "GoPro Wide (Underwater Flat Port)",
        -0.24,
        0.06,
        0.0,
    ),
    LensPreset(
        "gopro_linear_dome",
        "GoPro Lineal / Cúpula submarina",
        "GoPro Linear / Underwater Dome",
        -0.07,
        0.01,
        0.0,
    ),
    LensPreset(
        "olympus_tg_wide",
        "Olympus / OM System TG-6 / TG-7 (25 mm submarino)",
        "Olympus / OM System TG-6 / TG-7 (25 mm Underwater)",
        -0.09,
        0.015,
        0.0,
    ),
    LensPreset(
        "fisheye_wet_lens",
        "Lente húmedo Ojo de Pez / Gran Angular extremo",
        "Wet Wide-Angle / Fisheye Conversion Lens",
        -0.34,
        0.11,
        -0.015,
    ),
    LensPreset(
        "pincushion_fix",
        "Corrección de cojín (Pincushion +)",
        "Pincushion Distortion Fix (+)",
        0.10,
        -0.01,
        0.0,
    ),
)


def get_lens_preset(preset_id: str) -> LensPreset | None:
    target = preset_id.strip().lower()
    for p in LENS_PRESETS:
        if p.preset_id == target:
            return p
    return None


def lens_settings_from_preset(preset_id: str) -> LensCorrectionSettings:
    p = get_lens_preset(preset_id)
    if p is None or p.preset_id == "none":
        return LensCorrectionSettings(enabled=False, profile_name="none")
    return LensCorrectionSettings(
        enabled=True,
        profile_name=p.preset_id,
        k1=p.k1,
        k2=p.k2,
        k3=p.k3,
        p1=p.p1,
        p2=p.p2,
    )


def is_raw_extension(path: str | Path) -> bool:
    return Path(path).suffix.lower() in RAW_EXTENSIONS


def develop_high_bit_array_to_uint8(arr: np.ndarray, *, apply_srgb_gamma: bool = True) -> np.ndarray:
    """Tone-map 12/14/16-bit or float sensor arrays non-destructively into (H, W, 3) uint8 RGB."""
    work = arr.astype(np.float32)
    if work.ndim == 2:
        work = np.stack([work, work, work], axis=-1)
    elif work.ndim == 3 and work.shape[2] == 1:
        work = np.repeat(work, 3, axis=2)
    elif work.ndim == 3 and work.shape[2] > 3:
        work = work[:, :, :3]

    # Percentile black/white normalization (immune to hot/dead sensor pixels)
    step = max(1, min(work.shape[0], work.shape[1]) // 256)
    sample = work[::step, ::step, :]
    low = float(np.percentile(sample, 0.5))
    high = float(np.percentile(sample, 99.7))
    if high <= low + 1e-6:
        low = float(work.min())
        high = max(low + 1.0, float(work.max()))

    norm = np.clip((work - low) / (high - low), 0.0, 1.0)
    if apply_srgb_gamma:
        norm = np.power(norm, 1.0 / 2.2)
    return np.ascontiguousarray(np.clip(np.rint(norm * 255.0), 0, 255).astype(np.uint8))


def extract_embedded_jpeg_streams(raw_bytes: bytes) -> list[bytes]:
    """Scan a binary RAW container (.ORF/.NEF/.CR2/.CR3/.ARW/.DNG) for embedded JPEG preview streams."""
    streams: list[bytes] = []
    pos = 0
    n = len(raw_bytes)
    while pos < n - 4:
        soi = raw_bytes.find(b"\xff\xd8\xff", pos)
        if soi < 0:
            break
        # Find matching EOI marker; scan forward past internal thumbnails if valid JPEG decodes
        search_from = soi + 4
        found_valid = False
        while search_from < n - 1:
            eoi = raw_bytes.find(b"\xff\xd9", search_from)
            if eoi < 0:
                break
            candidate = raw_bytes[soi : eoi + 2]
            if len(candidate) >= 512:
                try:
                    with Image.open(io.BytesIO(candidate)) as probe:
                        w, h = probe.size
                        if w >= 32 and h >= 32:
                            streams.append(candidate)
                            pos = eoi + 2
                            found_valid = True
                            break
                except Exception:
                    pass
            search_from = eoi + 2
        if not found_valid:
            pos = soi + 3
    return streams


def decode_raw_image(path: str | Path) -> np.ndarray:
    """3-tier resilient RAW loader:
    1) `rawpy` (LibRaw full 16-bit sensor demosaicing) when installed;
    2) Direct 16-bit/uncompressed TIFF/DNG raster decoding via Pillow + NumPy tone-mapping;
    3) Highest-resolution embedded sensor JPEG preview stream inside `.ORF`/`.CR2`/`.CR3`/`.NEF`/`.ARW`/`.DNG`.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"RAW file not found: '{file_path}'")

    # Tier 1: Optional LibRaw (`rawpy`) full sensor demosaicing
    try:
        import rawpy  # type: ignore[import-not-found]

        with rawpy.imread(str(file_path)) as raw_obj:
            rgb = raw_obj.postprocess(use_camera_wb=True, no_auto_bright=False, output_bps=8)
            return np.ascontiguousarray(rgb, dtype=np.uint8)
    except ImportError:
        pass
    except Exception:
        pass

    # Tier 2 & Tier 3: Compare direct TIFF/DNG IFD raster vs largest embedded JPEG preview
    best_rgb: np.ndarray | None = None
    best_pixels = 0

    try:
        with Image.open(file_path) as img:
            oriented = ImageOps.exif_transpose(img)
            arr = np.asarray(oriented)
            if arr.dtype in (np.uint16, np.int32, np.float32, np.float64) or oriented.mode.startswith("I"):
                developed = develop_high_bit_array_to_uint8(arr, apply_srgb_gamma=True)
            else:
                developed = np.ascontiguousarray(np.asarray(oriented.convert("RGB"), dtype=np.uint8))
            best_rgb = developed
            best_pixels = developed.shape[0] * developed.shape[1]
    except Exception:
        pass

    # Scan embedded JPEG previews (in .ORF/.NEF/.ARW/.CR2 the main IFD is often a 160x120 thumbnail while embedded JPEG is 4000x3000!)
    raw_bytes = file_path.read_bytes()
    for jpg_bytes in extract_embedded_jpeg_streams(raw_bytes):
        try:
            with Image.open(io.BytesIO(jpg_bytes)) as jimg:
                w, h = jimg.size
                if w * h > best_pixels:
                    oriented_j = ImageOps.exif_transpose(jimg)
                    best_rgb = np.ascontiguousarray(np.asarray(oriented_j.convert("RGB"), dtype=np.uint8))
                    best_pixels = best_rgb.shape[0] * best_rgb.shape[1]
        except Exception:
            continue

    if best_rgb is not None:
        return best_rgb

    raise ValueError(
        f"Could not decode RAW file '{file_path.name}'. Install optional 'rawpy' package (`pip install librequad[raw]`) for proprietary compressed RAW formats."
    )


def is_identity_lens(settings: LensCorrectionSettings) -> bool:
    if not settings.enabled:
        return True
    return (
        abs(settings.k1) < 1e-6
        and abs(settings.k2) < 1e-6
        and abs(settings.k3) < 1e-6
        and abs(settings.p1) < 1e-6
        and abs(settings.p2) < 1e-6
    )


def undistort_rgb_image(rgb: np.ndarray, settings: LensCorrectionSettings) -> np.ndarray:
    """Apply non-destructive Brown-Conrady radial/tangential lens undistortion in pure NumPy."""
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError(f"Expected (H, W, 3) RGB image, got shape {rgb.shape}.")
    if is_identity_lens(settings):
        return np.ascontiguousarray(rgb)

    h, w = rgb.shape[:2]
    cx = (w - 1.0) * 0.5
    cy = (h - 1.0) * 0.5
    f = float(max(w, h))

    k1 = float(settings.k1)
    k2 = float(settings.k2)
    k3 = float(settings.k3)
    p1 = float(settings.p1)
    p2 = float(settings.p2)

    # Compute gentle zoom compensation at cardinal mid-edge so barrel undistortion avoids black borders
    r_mid_x = (cx / f) ** 2
    r_mid_y = (cy / f) ** 2
    r_ref2 = max(r_mid_x, r_mid_y)
    edge_radial = 1.0 + k1 * r_ref2 + k2 * (r_ref2**2) + k3 * (r_ref2**3)
    zoom_scale = min(1.0, max(0.55, edge_radial)) if edge_radial < 1.0 else 1.0

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = ((xx - cx) / f) * zoom_scale
    yn = ((yy - cy) / f) * zoom_scale

    r2 = xn * xn + yn * yn
    r4 = r2 * r2
    r6 = r4 * r2
    radial = 1.0 + k1 * r2 + k2 * r4 + k3 * r6

    xd = xn * radial + 2.0 * p1 * xn * yn + p2 * (r2 + 2.0 * xn * xn)
    yd = yn * radial + p1 * (r2 + 2.0 * yn * yn) + 2.0 * p2 * xn * yn

    src_x = xd * f + cx
    src_y = yd * f + cy

    valid = (src_x >= 0.0) & (src_x <= (w - 1.0)) & (src_y >= 0.0) & (src_y <= (h - 1.0))

    x0 = np.clip(np.floor(src_x).astype(np.int32), 0, w - 1)
    y0 = np.clip(np.floor(src_y).astype(np.int32), 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)

    wx = np.clip(src_x - x0, 0.0, 1.0)[..., np.newaxis]
    wy = np.clip(src_y - y0, 0.0, 1.0)[..., np.newaxis]

    ia = rgb[y0, x0].astype(np.float32)
    ib = rgb[y0, x1].astype(np.float32)
    ic = rgb[y1, x0].astype(np.float32)
    id_px = rgb[y1, x1].astype(np.float32)

    top = ia * (1.0 - wx) + ib * wx
    bot = ic * (1.0 - wx) + id_px * wx
    interp = top * (1.0 - wy) + bot * wy

    out = np.where(valid[..., np.newaxis], np.clip(np.rint(interp), 0, 255), 0).astype(np.uint8)
    return np.ascontiguousarray(out)
