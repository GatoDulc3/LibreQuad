"""Publication-grade annotated photoquadrat figure exporter (PNG, TIFF, PDF) with metric scale bar and legend."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from librequad.core.geometry import recompute_all_shape_metrics, shape_centroid_px
from librequad.core.image_pipeline import apply_visual_filters, load_rgb_image
from librequad.core.raw_and_lens import undistort_rgb_image
from librequad.core.models import (
    EcologicalDomain,
    QuadratAnnotation,
    ShapeType,
    TaxonomyCatalog,
)
from librequad.core.stats import analyze_quadrat

_NICE_SCALE_CM: tuple[float, ...] = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 25.0, 50.0, 100.0)


def _hex_to_rgb(hex_str: str, fallback: tuple[int, int, int] = (255, 209, 102)) -> tuple[int, int, int]:
    h = hex_str.strip().lstrip("#")
    if len(h) == 6:
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except ValueError:
            return fallback
    return fallback


def choose_nice_scale_bar_cm(image_width_px: int, pixels_per_cm: float) -> tuple[float, int]:
    """Select an aesthetic round metric bar length (`cm`) occupying ~12%-28% of image width."""
    target_px = image_width_px * 0.20
    target_cm = target_px / pixels_per_cm
    best_cm = min(_NICE_SCALE_CM, key=lambda c: abs(c - target_cm))
    bar_px = max(12, int(round(best_cm * pixels_per_cm)))
    return best_cm, bar_px


def _load_font(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ):
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=max(10, size_px))
            except Exception:
                continue
    return ImageFont.load_default()


def render_annotated_quadrat_plate(
    annotation: QuadratAnnotation,
    catalog: TaxonomyCatalog,
    *,
    source_rgb: np.ndarray | None = None,
    include_legend: bool = True,
    include_scale_bar: bool = True,
    include_grid: bool = True,
    lang: str = "es",
) -> Image.Image:
    """Render a publication plate combining filtered photo, points, shapes, scale bar, and 3-domain legend."""
    es = lang.strip().lower() == "es"
    recompute_all_shape_metrics(annotation)
    qstats = analyze_quadrat(annotation, catalog)

    if source_rgb is not None:
        base_arr = apply_visual_filters(source_rgb, annotation.visual_filters)
    elif Path(annotation.image_path).is_file():
        raw = load_rgb_image(annotation.image_path)
        undist = undistort_rgb_image(raw, annotation.lens_correction)
        base_arr = apply_visual_filters(undist, annotation.visual_filters)
    else:
        w = max(200, annotation.image_width_px)
        h = max(200, annotation.image_height_px)
        base_arr = np.full((h, w, 3), 28, dtype=np.uint8)

    img_h, img_w = base_arr.shape[:2]
    photo_rgba = Image.fromarray(base_arr, mode="RGB").convert("RGBA")
    overlay = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    unit = max(6, min(img_w, img_h) // 160)
    font_pt = _load_font(int(max(12, unit * 1.4)))
    font_sm = _load_font(int(max(11, unit * 1.15)))

    # 1. Active sampling border & virtual grid
    if include_grid and annotation.active_bounds is not None:
        b = annotation.active_bounds
        if b.width > 0 and b.height > 0:
            odraw.rectangle(
                [b.x_min, b.y_min, b.x_max, b.y_max],
                outline=(0, 229, 255, 220),
                width=max(2, unit // 3),
            )
            for r in range(1, b.grid_rows):
                y = b.y_min + r * (b.height / b.grid_rows)
                odraw.line([(b.x_min, y), (b.x_max, y)], fill=(0, 229, 255, 110), width=1)
            for c in range(1, b.grid_cols):
                x = b.x_min + c * (b.width / b.grid_cols)
                odraw.line([(x, b.y_min), (x, b.y_max)], fill=(0, 229, 255, 110), width=1)

    # 2. Vector shapes (polygons, freehand, ellipses, polylines)
    for shp in annotation.shapes:
        if not shp.vertices_px:
            continue
        rgb_col = _hex_to_rgb(catalog.effective_color(shp.code, "#06D6A0"))
        fill_rgba = (*rgb_col, 72)
        stroke_rgba = (*rgb_col, 240)
        sw = max(2, unit // 3)

        if shp.shape_type == ShapeType.ELLIPSE and len(shp.vertices_px) >= 2:
            xs = [v[0] for v in shp.vertices_px]
            ys = [v[1] for v in shp.vertices_px]
            odraw.ellipse([min(xs), min(ys), max(xs), max(ys)], fill=fill_rgba, outline=stroke_rgba, width=sw)
        elif shp.shape_type in (ShapeType.POLYGON, ShapeType.FREEHAND) and len(shp.vertices_px) >= 3:
            odraw.polygon(shp.vertices_px, fill=fill_rgba)
            closed = [*shp.vertices_px, shp.vertices_px[0]]
            odraw.line(closed, fill=stroke_rgba, width=sw)
        elif shp.shape_type == ShapeType.POLYLINE and len(shp.vertices_px) >= 2:
            odraw.line(shp.vertices_px, fill=stroke_rgba, width=sw + 1)

        cx, cy = shape_centroid_px(shp)
        tag = shp.code or f"S{shp.id}"
        if shp.area_cm2 is not None:
            tag = f"{tag} ({shp.area_cm2:.1f} cm²)"
        elif shp.length_cm is not None:
            tag = f"{tag} ({shp.length_cm:.1f} cm)"
        odraw.text((cx + 2, cy + 2), tag, fill=(0, 0, 0, 220), font=font_sm)
        odraw.text((cx, cy), tag, fill=(255, 255, 255, 245), font=font_sm)

    # 3. Point markers with high-contrast halo
    arm = max(6, unit)
    for pt in annotation.points:
        rgb_col = _hex_to_rgb(catalog.effective_color(pt.code, "#FFD166")) if pt.code else (255, 209, 102)
        px, py = pt.x_px, pt.y_px
        odraw.line([(px - arm, py), (px + arm, py)], fill=(0, 0, 0, 215), width=4)
        odraw.line([(px, py - arm), (px, py + arm)], fill=(0, 0, 0, 215), width=4)
        odraw.line([(px - arm, py), (px + arm, py)], fill=(*rgb_col, 255), width=2)
        odraw.line([(px, py - arm), (px, py + arm)], fill=(*rgb_col, 255), width=2)

        lbl = f"{pt.label}:{pt.code}" if pt.code else pt.label
        odraw.text((px + arm * 0.55 + 1, py - arm * 1.4 + 1), lbl, fill=(0, 0, 0, 220), font=font_pt)
        odraw.text((px + arm * 0.55, py - arm * 1.4), lbl, fill=(*rgb_col, 255), font=font_pt)

    # 4. Metric Scale Bar (bottom-left corner)
    if include_scale_bar and annotation.pixels_per_cm is not None and annotation.pixels_per_cm > 0:
        bar_cm, bar_px = choose_nice_scale_bar_cm(img_w, annotation.pixels_per_cm)
        pad = max(16, int(img_min := min(img_w, img_h) * 0.03))
        bar_h = max(8, int(img_min * 0.014))
        bx0 = pad
        by1 = img_h - pad
        by0 = by1 - bar_h
        box_pad = max(8, pad // 2)

        label_cm = f"{int(bar_cm)} cm" if bar_cm == int(bar_cm) else f"{bar_cm:.1f} cm"
        odraw.rectangle(
            [bx0 - box_pad, by0 - int(unit * 2.2) - box_pad, bx0 + bar_px + box_pad, by1 + box_pad],
            fill=(15, 20, 28, 195),
            outline=(255, 255, 255, 160),
            width=1,
        )
        # Alternating black/white halves for classic scientific photogrammetry legibility
        half_px = bar_px // 2
        odraw.rectangle([bx0, by0, bx0 + half_px, by1], fill=(255, 255, 255, 255), outline=(255, 255, 255, 255))
        odraw.rectangle([bx0 + half_px, by0, bx0 + bar_px, by1], fill=(30, 30, 30, 255), outline=(255, 255, 255, 255))
        odraw.text((bx0, by0 - int(unit * 2.0)), label_cm, fill=(255, 255, 255, 255), font=font_pt)

    composited = Image.alpha_composite(photo_rgba, overlay).convert("RGB")
    if not include_legend:
        return composited

    # 5. Scientific Right Sidebar Legend (3-Domain breakdown + observed categories)
    sidebar_w = max(310, int(img_w * 0.28))
    plate_w = img_w + sidebar_w
    plate_h = max(img_h, 480)
    plate = Image.new("RGB", (plate_w, plate_h), color=(20, 25, 34))
    plate.paste(composited, (0, 0))

    sdraw = ImageDraw.Draw(plate)
    f_title = _load_font(max(15, sidebar_w // 20))
    f_body = _load_font(max(12, sidebar_w // 26))
    f_small = _load_font(max(11, sidebar_w // 29))

    sx = img_w + 16
    sy = 16
    line_step = max(20, sidebar_w // 17)

    sdraw.text((sx, sy), f"LibreQuad — {qstats.quadrat_id}", fill=(255, 255, 255), font=f_title)
    sy += int(line_step * 1.45)

    # Summary block
    summary_lines = [
        (
            f"Puntos válidos: {qstats.valid_bottom_points} / {qstats.total_points} (TWS: {qstats.excluded_tws_total_pct:.1f}%)"
            if es
            else f"Valid points: {qstats.valid_bottom_points} / {qstats.total_points} (TWS: {qstats.excluded_tws_total_pct:.1f}%)"
        ),
        (
            f"Biota: {qstats.biotic_cover_valid_pct:.1f}%  |  Sustrato: {qstats.substrate_cover_valid_pct:.1f}%"
            if es
            else f"Biota: {qstats.biotic_cover_valid_pct:.1f}%  |  Substrate: {qstats.substrate_cover_valid_pct:.1f}%"
        ),
        f"S = {qstats.richness_s}  |  H'(ln) = {qstats.shannon_ln:.3f}  |  1-D = {qstats.simpson_1_minus_d:.3f}",
    ]
    if qstats.gps_lat is not None and qstats.gps_lon is not None:
        summary_lines.append(f"GPS: {qstats.gps_lat:.5f}, {qstats.gps_lon:.5f}")
    if qstats.datetime:
        summary_lines.append(qstats.datetime)

    for ln in summary_lines:
        sdraw.text((sx, sy), ln, fill=(195, 206, 220), font=f_small)
        sy += int(line_step * 0.95)

    sy += 8
    sdraw.line([(sx, sy), (plate_w - 16, sy)], fill=(65, 78, 96), width=1)
    sy += 12

    hdr_txt = "Categorías Observadas (% Fondo)" if es else "Observed Categories (% Bottom)"
    sdraw.text((sx, sy), hdr_txt, fill=(0, 229, 255), font=f_body)
    sy += int(line_step * 1.2)

    present_rows = [r for r in qstats.subcategory_rows if r.count > 0]
    present_rows.sort(key=lambda r: (r.domain.value, -r.count))

    swatch_sz = max(12, line_step - 7)
    for row in present_rows:
        if sy + line_step > plate_h - 14:
            break
        sw_rgb = _hex_to_rgb(catalog.effective_color(row.code, "#CCCCCC"))
        sdraw.rectangle([sx, sy + 2, sx + swatch_sz, sy + 2 + swatch_sz], fill=sw_rgb, outline=(255, 255, 255))
        dom_tag = (
            "BIO"
            if row.domain == EcologicalDomain.BIOTIC
            else ("SUB" if row.domain == EcologicalDomain.SUBSTRATE else "TWS")
        )
        pct_disp = (
            f"{row.pct_valid_bottom:.1f}%"
            if row.domain != EcologicalDomain.EXCLUDED
            else f"({row.pct_total_points:.1f}% tot)"
        )
        short_name = row.name if len(row.name) <= 22 else f"{row.name[:20]}…"
        entry_txt = f"[{dom_tag}] {row.code} — {short_name}: {pct_disp}"
        sdraw.text((sx + swatch_sz + 8, sy), entry_txt, fill=(235, 240, 246), font=f_small)
        sy += line_step

    if qstats.shape_rows and sy + line_step * 2 < plate_h - 14:
        sy += 6
        sdraw.line([(sx, sy), (plate_w - 16, sy)], fill=(65, 78, 96), width=1)
        sy += 10
        sh_hdr = "Áreas y Longitudes Medidas" if es else "Measured Areas & Lengths"
        sdraw.text((sx, sy), sh_hdr, fill=(6, 214, 160), font=f_body)
        sy += int(line_step * 1.15)
        for sr in qstats.shape_rows:
            if sy + line_step > plate_h - 12:
                break
            sw_rgb = _hex_to_rgb(catalog.effective_color(sr.code, "#06D6A0"))
            sdraw.rectangle([sx, sy + 2, sx + swatch_sz, sy + 2 + swatch_sz], fill=sw_rgb, outline=(255, 255, 255))
            parts: list[str] = []
            if sr.area_shape_count > 0:
                parts.append(f"{sr.total_area_cm2:.1f} cm²")
            if sr.line_shape_count > 0:
                parts.append(f"{sr.total_length_cm:.1f} cm")
            sdraw.text(
                (sx + swatch_sz + 8, sy),
                f"{sr.code}: {' | '.join(parts)}",
                fill=(235, 240, 246),
                font=f_small,
            )
            sy += line_step

    return plate


def export_annotated_figure(
    annotation: QuadratAnnotation,
    catalog: TaxonomyCatalog,
    output_path: str | Path,
    *,
    source_rgb: np.ndarray | None = None,
    include_legend: bool = True,
    include_scale_bar: bool = True,
    include_grid: bool = True,
    dpi: float = 300.0,
    lang: str = "es",
) -> Path:
    """Export an annotated publication plate to `.png`, `.tif`/`.tiff`, or `.pdf` at `dpi`."""
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    plate = render_annotated_quadrat_plate(
        annotation,
        catalog,
        source_rgb=source_rgb,
        include_legend=include_legend,
        include_scale_bar=include_scale_bar,
        include_grid=include_grid,
        lang=lang,
    )

    ext = out.suffix.lower()
    if ext == ".pdf":
        plate.save(out, format="PDF", resolution=float(dpi))
    elif ext in (".tif", ".tiff"):
        plate.save(out, format="TIFF", dpi=(dpi, dpi))
    else:
        plate.save(out, format="PNG", dpi=(dpi, dpi))
    return out
