"""Bidirectional CPCe 4.1 (.cpc) parser and writer with DPI-immune twips conversion and strict VB6 compatibility."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from pathlib import Path

from librequad.core.geometry import recompute_all_shape_metrics
from librequad.core.models import (
    ActiveBounds,
    PointAnnotation,
    QuadratAnnotation,
    SamplingMethod,
    ShapeAnnotation,
    ShapeType,
    TaxonomyCatalog,
)
from librequad.core.taxonomy_io import write_cpce_codefile

STANDARD_TWIPS_PER_PIXEL: float = 15.0
CPCE_MAX_DISPLAY_WIDTH_TWIPS: float = 15000.0
CPCE_MAX_DISPLAY_HEIGHT_TWIPS: float = 11250.0
CPCE_ARCHIVE_FIELD_COUNT: int = 28

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:[/\\]?")


def make_cpce_point_label(index_1based: int) -> str:
    """Return native CPCe 4.1 point label (`A..Z`, `a..z`, `A'..Z'`, `a'..z'`, ...)."""
    idx0 = max(0, int(index_1based) - 1)
    cycle = idx0 // 52
    rem = idx0 % 52
    base_ord = ord("a") if rem >= 26 else ord("A")
    letter = chr(base_ord + (rem % 26))
    return f"{letter}{chr(39) * cycle}"


def _read_text_with_fallback(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _parse_csv_line(line: str) -> list[str]:
    reader = csv.reader(io.StringIO(line), delimiter=",", quotechar='"', skipinitialspace=True)
    for row in reader:
        return [cell.strip() for cell in row]
    return []


def _quote_cpce_str(value: str) -> str:
    escaped = value.replace('"', "'").replace("\r", " ").replace("\n", " ")
    return f'"{escaped}"'


def _format_num(val: float) -> str:
    rounded = round(val)
    if abs(val - rounded) < 1e-4:
        return str(int(rounded))
    return f"{val:.4f}".rstrip("0").rstrip(".")


def _to_cpce_windows_path(raw_path: str, *, fallback_name: str) -> str:
    """Normalize a path for CPCe 4.1 VB6 header so `InStrRev(path, '\\')` always extracts the filename on Windows."""
    cleaned = raw_path.strip().strip('"')
    if not cleaned:
        return fallback_name
    if _WINDOWS_DRIVE_RE.match(cleaned):
        return cleaned.replace("/", "\\")
    if cleaned.startswith("/"):
        return "C:" + cleaned.replace("/", "\\")
    return cleaned.replace("/", "\\")


def _compute_cpce_display_twips(w_twips: float, h_twips: float) -> tuple[float, float]:
    """Compute VB6 PictureBox-safe display dimensions in twips preserving aspect ratio."""
    if w_twips <= 0.0 or h_twips <= 0.0:
        return CPCE_MAX_DISPLAY_WIDTH_TWIPS, CPCE_MAX_DISPLAY_HEIGHT_TWIPS
    scale = min(
        1.0,
        CPCE_MAX_DISPLAY_WIDTH_TWIPS / w_twips,
        CPCE_MAX_DISPLAY_HEIGHT_TWIPS / h_twips,
    )
    return float(round(w_twips * scale)), float(round(h_twips * scale))


def _build_cpce_archive_fields(annotation: QuadratAnnotation) -> list[str]:
    """Build the 28 CPCe 4.1 trailing archive metadata strings (`' '` when blank, matching VB6 output)."""
    fields = [" "] * CPCE_ARCHIVE_FIELD_COUNT
    trk = annotation.tracking
    ex = annotation.exif

    def _set_if(idx: int, val: str) -> None:
        clean = val.strip()
        if clean:
            fields[idx] = clean

    _set_if(6, trk.site_id)  # Site ID
    if ex.gps_lat is not None:
        _set_if(8, f"{ex.gps_lat:.6f}")  # Latitude
    if ex.gps_lon is not None:
        _set_if(9, f"{ex.gps_lon:.6f}")  # Longitude
    _set_if(14, trk.transect_id)  # Transect
    if ex.depth_m is not None:
        _set_if(17, f"{ex.depth_m:.2f}")  # Depth
    _set_if(18, trk.replicate or trk.permanent_plot_id)  # Quad
    if ex.datetime.strip():
        parts = ex.datetime.strip().split()
        _set_if(21, parts[0])  # Photo date
        if len(parts) > 1:
            _set_if(22, parts[1])  # Photo time
    _set_if(24, ex.camera_model)  # Camera
    return fields


def _apply_parsed_archive_fields(annotation: QuadratAnnotation, archive_values: list[str]) -> None:
    """Populate empty tracking/EXIF metadata on `annotation` from non-blank CPCe 28-line archive fields."""
    if len(archive_values) < 25:
        return
    if not annotation.tracking.site_id and archive_values[6]:
        annotation.tracking.site_id = archive_values[6]
    if annotation.exif.gps_lat is None and archive_values[8]:
        try:
            annotation.exif.gps_lat = float(archive_values[8])
        except ValueError:
            pass
    if annotation.exif.gps_lon is None and archive_values[9]:
        try:
            annotation.exif.gps_lon = float(archive_values[9])
        except ValueError:
            pass
    if not annotation.tracking.transect_id and archive_values[14]:
        annotation.tracking.transect_id = archive_values[14]
    if annotation.exif.depth_m is None and archive_values[17]:
        try:
            annotation.exif.depth_m = float(archive_values[17])
        except ValueError:
            pass
    if not annotation.tracking.replicate and archive_values[18]:
        annotation.tracking.replicate = archive_values[18]
    if not annotation.exif.datetime and archive_values[21]:
        dt = archive_values[21]
        if len(archive_values) > 22 and archive_values[22]:
            dt = f"{dt} {archive_values[22]}"
        annotation.exif.datetime = dt
    if not annotation.exif.camera_model and archive_values[24]:
        annotation.exif.camera_model = archive_values[24]


def _extract_legacy_segments(raw_path: str) -> list[str]:
    cleaned = raw_path.strip().strip('"')
    cleaned = _WINDOWS_DRIVE_RE.sub("", cleaned)
    cleaned = cleaned.replace("\\", "/").lstrip("/")
    return [seg for seg in cleaned.split("/") if seg and seg != "."]


def _match_case_insensitive_subpath(root: Path, segments: list[str]) -> Path | None:
    if not root.is_dir() or not segments:
        return None
    current = root.resolve()
    for seg in segments:
        seg_lower = seg.lower()
        exact_match: Path | None = None
        ci_match: Path | None = None
        try:
            for child in current.iterdir():
                if child.name == seg:
                    exact_match = child
                    break
                if ci_match is None and child.name.lower() == seg_lower:
                    ci_match = child
        except OSError:
            return None
        chosen = exact_match or ci_match
        if chosen is None:
            return None
        current = chosen
    return current.resolve() if current.is_file() else None


def resolve_legacy_media_path(
    raw_path: str,
    base_dir: Path | None = None,
    extra_search_dirs: list[Path] | None = None,
) -> Path | None:
    """Resolve a Windows/POSIX path stored inside a `.cpc` file onto the local filesystem."""
    if not raw_path or not raw_path.strip():
        return None

    direct = Path(raw_path.strip())
    if not _WINDOWS_DRIVE_RE.match(raw_path.strip()) and "\\" not in raw_path and direct.is_file():
        return direct.resolve()

    segments = _extract_legacy_segments(raw_path)
    if not segments:
        return None

    roots: list[Path] = []
    if base_dir is not None:
        roots.append(base_dir)
        if base_dir.parent != base_dir:
            roots.append(base_dir.parent)
    if extra_search_dirs:
        roots.extend(extra_search_dirs)

    # 1. Try suffix segments from shortest (filename only) and full relative suffixes
    suffix_candidates = [segments[-1:]] + [segments[i:] for i in range(len(segments) - 2, -1, -1)]
    for root in roots:
        for suffix in suffix_candidates:
            hit = _match_case_insensitive_subpath(root, suffix)
            if hit is not None:
                return hit.resolve()

    # 2. Shallow directory search (depth <= 2) for filename case-insensitively
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for sub in root.iterdir():
                if sub.is_dir():
                    hit = _match_case_insensitive_subpath(sub, [segments[-1]])
                    if hit is not None:
                        return hit.resolve()
                    for sub2 in sub.iterdir():
                        if sub2.is_dir() and sub2.name.lower() != ".git":
                            hit2 = _match_case_insensitive_subpath(sub2, [segments[-1]])
                            if hit2 is not None:
                                return hit2.resolve()
        except OSError:
            continue

    return None


def _probe_image_dimensions(image_path: Path | None) -> tuple[int, int] | None:
    """Read actual `(width_px, height_px)` from image header without decoding full pixel buffer."""
    if image_path is None or not image_path.is_file():
        return None
    try:
        from PIL import Image

        with Image.open(image_path) as img:
            w, h = img.size
            if w > 0 and h > 0:
                return int(w), int(h)
    except Exception:
        return None
    return None


def parse_cpc_text(
    text: str,
    *,
    base_dir: Path | None = None,
    actual_image_size: tuple[int, int] | None = None,
    extra_search_dirs: list[Path] | None = None,
) -> QuadratAnnotation:
    """Parse CPCe 4.1 `.cpc` text content into a `QuadratAnnotation` in pixel coordinates."""
    lines = [ln.strip() for ln in text.lstrip("\ufeff").splitlines() if ln.strip()]
    if len(lines) < 6:
        raise ValueError(f"Invalid .cpc file: expected at least 6 header lines, got {len(lines)}.")

    header = _parse_csv_line(lines[0])
    if len(header) < 4:
        raise ValueError(f"Malformed .cpc line 1 header: '{lines[0]}'")

    raw_code_path = header[0]
    raw_image_path = header[1]
    try:
        w_twips = float(header[2])
        h_twips = float(header[3])
    except ValueError as exc:
        raise ValueError(f"Invalid twip dimensions in .cpc header: '{lines[0]}'") from exc

    if w_twips <= 0.0 or h_twips <= 0.0:
        raise ValueError(f".cpc header dimensions must be positive, got ({w_twips}, {h_twips}).")

    resolved_img = resolve_legacy_media_path(raw_image_path, base_dir=base_dir, extra_search_dirs=extra_search_dirs)
    resolved_code = resolve_legacy_media_path(raw_code_path, base_dir=base_dir, extra_search_dirs=extra_search_dirs)

    probed_size = actual_image_size or _probe_image_dimensions(resolved_img)
    if probed_size is not None:
        width_px, height_px = probed_size
    else:
        width_px = max(1, int(round(w_twips / STANDARD_TWIPS_PER_PIXEL)))
        height_px = max(1, int(round(h_twips / STANDARD_TWIPS_PER_PIXEL)))

    factor_x = width_px / w_twips
    factor_y = height_px / h_twips

    # Lines 2..5 (indices 1..4): 4 corners of active sampling border in twips
    corner_xs: list[float] = []
    corner_ys: list[float] = []
    for corner_idx in range(1, 5):
        c_fields = _parse_csv_line(lines[corner_idx])
        if len(c_fields) < 2:
            raise ValueError(f"Malformed .cpc border corner on line {corner_idx + 1}: '{lines[corner_idx]}'")
        corner_xs.append(float(c_fields[0]) * factor_x)
        corner_ys.append(float(c_fields[1]) * factor_y)

    bounds = ActiveBounds(
        x_min=min(corner_xs),
        y_min=min(corner_ys),
        x_max=max(corner_xs),
        y_max=max(corner_ys),
    )

    # Line 6 (index 5): point count P
    p_fields = _parse_csv_line(lines[5])
    try:
        point_count = int(float(p_fields[0]))
    except (IndexError, ValueError) as exc:
        raise ValueError(f"Invalid .cpc point count on line 6: '{lines[5]}'") from exc

    if point_count < 0:
        raise ValueError(f".cpc point count cannot be negative ({point_count}).")
    expected_min_lines = 6 + 2 * point_count
    if len(lines) < expected_min_lines:
        raise ValueError(
            f".cpc declares {point_count} points (needs >= {expected_min_lines} lines), but file has {len(lines)} lines."
        )

    coords_px: list[tuple[float, float]] = []
    for idx in range(6, 6 + point_count):
        pt_fields = _parse_csv_line(lines[idx])
        if len(pt_fields) < 2:
            raise ValueError(f"Malformed .cpc point coordinate on line {idx + 1}: '{lines[idx]}'")
        coords_px.append((float(pt_fields[0]) * factor_x, float(pt_fields[1]) * factor_y))

    points: list[PointAnnotation] = []
    for pt_num in range(point_count):
        cls_line = lines[6 + point_count + pt_num]
        cls_fields = _parse_csv_line(cls_line)
        label = cls_fields[0] if len(cls_fields) >= 1 and cls_fields[0] else make_cpce_point_label(pt_num + 1)
        code = cls_fields[1] if len(cls_fields) >= 2 else ""

        # CPCe 4.1 writes literal "Notes" in field 3 and note code(s) in field 4 ("A","Gel","Notes","BL");
        # older LibreQuad files wrote note code(s) directly in field 3 ("A","ACR","BL","").
        notes: list[str] = []
        for cell in cls_fields[2:]:
            if not cell or cell.strip().upper() == "NOTES":
                continue
            for part in cell.split(";"):
                clean_note = part.strip()
                if clean_note and clean_note.upper() != "NOTES" and clean_note not in notes:
                    notes.append(clean_note)

        x_px, y_px = coords_px[pt_num]
        points.append(
            PointAnnotation(
                id=pt_num + 1,
                label=label,
                x_px=x_px,
                y_px=y_px,
                code=code,
                notes=notes,
            )
        )

    # Trailing 28 CPCe archive lines and/or optional LibreQuad calibration & shapes block
    pixels_per_cm: float | None = None
    shapes: list[ShapeAnnotation] = []
    archive_candidates: list[str] = []
    tail_idx = 6 + 2 * point_count
    while tail_idx < len(lines):
        t_fields = _parse_csv_line(lines[tail_idx])
        tail_idx += 1
        if not t_fields:
            archive_candidates.append("")
            continue
        tag = t_fields[0].upper()
        if tag == "CALIBRATION_TWIPS_PER_CM" and len(t_fields) >= 2:
            twips_per_cm = float(t_fields[1])
            if twips_per_cm > 0:
                pixels_per_cm = twips_per_cm * ((factor_x + factor_y) * 0.5)
        elif tag == "SHAPE" and len(t_fields) >= 5:
            stype_raw = t_fields[1].lower()
            try:
                stype = ShapeType(stype_raw)
            except ValueError:
                stype = ShapeType.POLYGON
            scode = t_fields[2]
            snotes = [n.strip() for n in t_fields[3].split(";") if n.strip()]
            n_verts = int(t_fields[4])
            verts: list[tuple[float, float]] = []
            coord_cells = t_fields[5 : 5 + 2 * n_verts]
            for vi in range(0, len(coord_cells) - 1, 2):
                verts.append((float(coord_cells[vi]) * factor_x, float(coord_cells[vi + 1]) * factor_y))
            shapes.append(
                ShapeAnnotation(
                    id=len(shapes) + 1,
                    shape_type=stype,
                    vertices_px=verts,
                    code=scode,
                    notes=snotes,
                )
            )
        elif len(t_fields) == 1 and len(archive_candidates) < CPCE_ARCHIVE_FIELD_COUNT:
            archive_candidates.append(t_fields[0].strip())

    final_img_str = str(resolved_img) if resolved_img is not None else raw_image_path
    final_code_str = str(resolved_code) if resolved_code is not None else raw_code_path

    ann = QuadratAnnotation(
        image_path=final_img_str,
        image_width_px=width_px,
        image_height_px=height_px,
        code_file_path=final_code_str,
        active_bounds=bounds,
        sampling_method=SamplingMethod.IMPORTED_CPC,
        pixels_per_cm=pixels_per_cm,
        points=points,
        shapes=shapes,
        cpc_header_twips=(w_twips, h_twips),
    )
    if len(archive_candidates) >= 25:
        _apply_parsed_archive_fields(ann, archive_candidates)
    recompute_all_shape_metrics(ann)
    return ann


def rebind_cpc_image_dimensions(
    annotation: QuadratAnnotation,
    actual_width_px: int,
    actual_height_px: int,
) -> QuadratAnnotation:
    """Rescale an offline-loaded `.cpc` annotation once its actual high-res image is linked."""
    if actual_width_px <= 0 or actual_height_px <= 0:
        raise ValueError("Actual image dimensions must be positive.")
    if annotation.image_width_px == actual_width_px and annotation.image_height_px == actual_height_px:
        return annotation

    sx = actual_width_px / float(annotation.image_width_px)
    sy = actual_height_px / float(annotation.image_height_px)

    if annotation.active_bounds is not None:
        b = annotation.active_bounds
        annotation.active_bounds = ActiveBounds(
            x_min=b.x_min * sx,
            y_min=b.y_min * sy,
            x_max=b.x_max * sx,
            y_max=b.y_max * sy,
            grid_rows=b.grid_rows,
            grid_cols=b.grid_cols,
        )

    for pt in annotation.points:
        pt.x_px *= sx
        pt.y_px *= sy

    for shp in annotation.shapes:
        shp.vertices_px = [(vx * sx, vy * sy) for vx, vy in shp.vertices_px]

    if annotation.pixels_per_cm is not None:
        annotation.pixels_per_cm *= (sx + sy) * 0.5

    annotation.image_width_px = actual_width_px
    annotation.image_height_px = actual_height_px
    recompute_all_shape_metrics(annotation)
    return annotation


def read_cpc_file(
    path: str | Path,
    *,
    actual_image_size: tuple[int, int] | None = None,
    extra_search_dirs: list[Path] | None = None,
) -> QuadratAnnotation:
    """Read a CPCe 4.1 `.cpc` file from disk."""
    cpc_path = Path(path).resolve()
    text = _read_text_with_fallback(cpc_path)
    return parse_cpc_text(
        text,
        base_dir=cpc_path.parent,
        actual_image_size=actual_image_size,
        extra_search_dirs=extra_search_dirs,
    )


def format_cpc_text(
    annotation: QuadratAnnotation,
    *,
    twips_per_pixel: float = STANDARD_TWIPS_PER_PIXEL,
    include_extended_shapes: bool = True,
    line_ending: str = "\r\n",
    code_file_override: str | None = None,
    image_file_override: str | None = None,
) -> str:
    """Format a `QuadratAnnotation` into a strict CPCe 4.1 VB6-compatible `.cpc` string (15 twips/px)."""
    if annotation.image_width_px <= 0 or annotation.image_height_px <= 0:
        raise ValueError("Image pixel dimensions must be positive to export .cpc.")

    w_tw = annotation.image_width_px * twips_per_pixel
    h_tw = annotation.image_height_px * twips_per_pixel
    disp_w_tw, disp_h_tw = _compute_cpce_display_twips(w_tw, h_tw)

    raw_code_ref = code_file_override if code_file_override is not None else annotation.code_file_path
    if raw_code_ref.lower().endswith(".json"):
        raw_code_ref = Path(raw_code_ref).stem.replace(".lqcodes", "") + ".txt"
    code_hdr = _to_cpce_windows_path(raw_code_ref, fallback_name="cpce_codes.txt")

    raw_img_ref = image_file_override if image_file_override is not None else annotation.image_path
    img_hdr = _to_cpce_windows_path(raw_img_ref, fallback_name="quadrat.jpg")

    lines: list[str] = [
        f"{_quote_cpce_str(code_hdr)},{_quote_cpce_str(img_hdr)},"
        f"{_format_num(w_tw)},{_format_num(h_tw)},{_format_num(disp_w_tw)},{_format_num(disp_h_tw)}"
    ]

    bounds = annotation.effective_bounds()
    x0 = _format_num(bounds.x_min * twips_per_pixel)
    y0 = _format_num(bounds.y_min * twips_per_pixel)
    x1 = _format_num(bounds.x_max * twips_per_pixel)
    y1 = _format_num(bounds.y_max * twips_per_pixel)

    # Exact CPCe 4.1 4-corner order: bottom-left, bottom-right, top-right, top-left
    lines.append(f"{x0},{y1}")
    lines.append(f"{x1},{y1}")
    lines.append(f"{x1},{y0}")
    lines.append(f"{x0},{y0}")

    lines.append(str(len(annotation.points)))

    for pt in annotation.points:
        px_tw = _format_num(pt.x_px * twips_per_pixel)
        py_tw = _format_num(pt.y_px * twips_per_pixel)
        lines.append(f"{px_tw},{py_tw}")

    for idx, pt in enumerate(annotation.points, start=1):
        raw_lbl = pt.label.strip()
        lbl = make_cpce_point_label(idx) if (not raw_lbl or raw_lbl.isdigit()) else raw_lbl
        clean_notes = [n.strip() for n in pt.notes if n.strip() and n.strip().upper() != "NOTES"]
        notes_joined = ";".join(clean_notes)
        lines.append(
            f"{_quote_cpce_str(lbl)},{_quote_cpce_str(pt.code)},{_quote_cpce_str('Notes')},{_quote_cpce_str(notes_joined)}"
        )

    # Mandatory 28 CPCe 4.1 archive lines required by VB6 `For i = 1 To 28: Input #1`
    for arch_val in _build_cpce_archive_fields(annotation):
        lines.append(_quote_cpce_str(arch_val))

    if include_extended_shapes and (
        (annotation.pixels_per_cm is not None and annotation.pixels_per_cm > 0) or bool(annotation.shapes)
    ):
        # Leading '0' tells VB6 CPCe 4.1 there are 0 legacy VB6 area records so it closes the file cleanly
        lines.append("0")
        if annotation.pixels_per_cm is not None and annotation.pixels_per_cm > 0:
            twips_per_cm = annotation.pixels_per_cm * twips_per_pixel
            lines.append(f"{_quote_cpce_str('CALIBRATION_TWIPS_PER_CM')},{_format_num(twips_per_cm)}")
        for shp in annotation.shapes:
            notes_joined = ";".join(n for n in shp.notes if n.strip() and n.strip().upper() != "NOTES")
            coords_flat = ",".join(
                f"{_format_num(vx * twips_per_pixel)},{_format_num(vy * twips_per_pixel)}"
                for vx, vy in shp.vertices_px
            )
            row = (
                f"{_quote_cpce_str('SHAPE')},{_quote_cpce_str(shp.shape_type.value)},"
                f"{_quote_cpce_str(shp.code)},{_quote_cpce_str(notes_joined)},{len(shp.vertices_px)}"
            )
            if coords_flat:
                row += f",{coords_flat}"
            lines.append(row)

    return line_ending.join(lines) + line_ending


def write_cpc_file(
    annotation: QuadratAnnotation,
    path: str | Path,
    *,
    encoding: str = "cp1252",
    include_extended_shapes: bool = True,
    line_ending: str = "\r\n",
    code_file_override: str | None = None,
    image_file_override: str | None = None,
) -> None:
    """Write a CPCe 4.1 VB6-compatible `.cpc` file to disk (defaults to Windows-1252 + CRLF)."""
    content = format_cpc_text(
        annotation,
        include_extended_shapes=include_extended_shapes,
        line_ending=line_ending,
        code_file_override=code_file_override,
        image_file_override=image_file_override,
    )
    try:
        raw = content.encode(encoding)
    except UnicodeEncodeError:
        raw = content.encode(encoding, errors="replace")
    Path(path).write_bytes(raw)


def export_cpc_bundle(
    annotations: Sequence[QuadratAnnotation],
    catalog: TaxonomyCatalog,
    output_dir: str | Path,
    *,
    codefile_name: str | None = None,
    strict_cpce: bool = True,
) -> tuple[Path, list[Path]]:
    """Export one or many `QuadratAnnotation` items as strict CPCe 4.1 `.cpc` files + companion `.txt` codefile.

    Returns `(codefile_path, list_of_cpc_paths)`.
    """
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", catalog.name.strip()).strip("_") or "cpce_codes"
    txt_filename = codefile_name if codefile_name else f"{slug}.txt"
    if not txt_filename.lower().endswith(".txt"):
        txt_filename = f"{txt_filename}.txt"
    txt_path = out_dir / txt_filename
    write_cpce_codefile(catalog, txt_path, encoding="cp1252", line_ending="\r\n")

    cpc_paths: list[Path] = []
    seen_stems: dict[str, int] = {}
    for idx, ann in enumerate(annotations, start=1):
        norm_img = ann.image_path.replace("\\", "/").rstrip("/").split("/")[-1]
        base_stem = Path(norm_img).stem or f"quadrat_{idx:02d}"
        if base_stem.lower() in seen_stems:
            seen_stems[base_stem.lower()] += 1
            stem = f"{base_stem}_{seen_stems[base_stem.lower()]}"
        else:
            seen_stems[base_stem.lower()] = 1
            stem = base_stem

        cpc_out = out_dir / f"{stem}.cpc"
        img_name = norm_img or f"{stem}.jpg"
        # Use co-located Windows-style paths so CPCe 4.1 resolves both image and codefile immediately
        win_code = _to_cpce_windows_path(str(txt_path), fallback_name=txt_filename)
        img_p = Path(ann.image_path)
        win_img = _to_cpce_windows_path(
            str(img_p) if img_p.is_file() else str(out_dir / img_name),
            fallback_name=img_name,
        )
        write_cpc_file(
            ann,
            cpc_out,
            encoding="cp1252",
            include_extended_shapes=not strict_cpce,
            line_ending="\r\n",
            code_file_override=win_code,
            image_file_override=win_img,
        )
        cpc_paths.append(cpc_out)

    return txt_path, cpc_paths
