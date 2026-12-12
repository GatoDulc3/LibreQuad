"""Lossless native JSON I/O for LibreQuad (.lquad.json per quadrat and .lqproj per project)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from librequad.core.cpc_io import read_cpc_file, write_cpc_file
from librequad.core.models import (
    ActiveBounds,
    ExifMetadata,
    LensCorrectionSettings,
    PerspectiveCalibration,
    PointAnnotation,
    PointSource,
    ProjectManifest,
    QuadratAnnotation,
    QuadratTracking,
    SamplingMethod,
    ShapeAnnotation,
    ShapeType,
    VisualFilterSettings,
)


def _to_portable_path(target_path: str, anchor_dir: Path | None) -> str:
    if not target_path or anchor_dir is None:
        return target_path
    try:
        t_path = Path(target_path)
        if t_path.is_absolute():
            rel = os.path.relpath(t_path.resolve(), anchor_dir.resolve())
            if not rel.startswith(".."):
                return Path(rel).as_posix()
    except (OSError, ValueError):
        pass
    return target_path


def _resolve_portable_path(stored_path: str, anchor_dir: Path | None) -> str:
    if not stored_path or anchor_dir is None:
        return stored_path
    candidate = Path(stored_path)
    if not candidate.is_absolute():
        joined = (anchor_dir / candidate).resolve()
        if joined.exists():
            return str(joined)
    return stored_path


def quadrat_to_dict(
    annotation: QuadratAnnotation,
    *,
    anchor_dir: Path | None = None,
) -> dict[str, object]:
    """Serialize QuadratAnnotation to the .lquad.json v1.0 dictionary schema."""
    bounds = annotation.active_bounds
    vf = annotation.visual_filters
    lc = annotation.lens_correction
    persp = annotation.perspective
    exif = annotation.exif
    trk = annotation.tracking

    return {
        "schema_version": "1.0",
        "image": {
            "path": _to_portable_path(annotation.image_path, anchor_dir),
            "width_px": annotation.image_width_px,
            "height_px": annotation.image_height_px,
            "code_file_path": _to_portable_path(annotation.code_file_path, anchor_dir),
            "exif": {
                "datetime": exif.datetime,
                "gps_lat": exif.gps_lat,
                "gps_lon": exif.gps_lon,
                "camera_model": exif.camera_model,
                "depth_m": exif.depth_m,
            },
        },
        "preprocessing": {
            "lens_correction": {
                "enabled": lc.enabled,
                "profile_name": lc.profile_name,
                "k1": lc.k1,
                "k2": lc.k2,
                "k3": lc.k3,
                "p1": lc.p1,
                "p2": lc.p2,
            },
            "perspective_homography": {
                "enabled": persp.enabled,
                "corners_px": [[float(x), float(y)] for x, y in persp.corners_px],
                "frame_width_cm": persp.frame_width_cm,
                "frame_height_cm": persp.frame_height_cm,
                "homography_3x3": persp.homography_3x3,
            },
            "visual_filters": {
                "brightness": vf.brightness,
                "contrast": vf.contrast,
                "gamma": vf.gamma,
                "deblue_degreen": vf.deblue_degreen,
                "clahe_clip": vf.clahe_clip,
                "sharpen": vf.sharpen,
            },
        },
        "sampling": {
            "method": annotation.sampling_method.value,
            "random_seed": annotation.random_seed,
            "pixels_per_cm": annotation.pixels_per_cm,
            "active_bounds_px": (
                {
                    "x_min": bounds.x_min,
                    "y_min": bounds.y_min,
                    "x_max": bounds.x_max,
                    "y_max": bounds.y_max,
                    "grid_rows": bounds.grid_rows,
                    "grid_cols": bounds.grid_cols,
                }
                if bounds is not None
                else None
            ),
        },
        "points": [
            {
                "id": pt.id,
                "label": pt.label,
                "x_px": pt.x_px,
                "y_px": pt.y_px,
                "code": pt.code,
                "notes": list(pt.notes),
                "observer": pt.observer,
                "timestamp": pt.timestamp,
                "source": pt.source.value,
                "confidence": pt.confidence,
            }
            for pt in annotation.points
        ],
        "shapes": [
            {
                "id": shp.id,
                "type": shp.shape_type.value,
                "vertices_px": [[float(vx), float(vy)] for vx, vy in shp.vertices_px],
                "code": shp.code,
                "notes": list(shp.notes),
                "area_cm2": shp.area_cm2,
                "perimeter_cm": shp.perimeter_cm,
                "length_cm": shp.length_cm,
            }
            for shp in annotation.shapes
        ],
        "quadrat_tracking": {
            "site_id": trk.site_id,
            "transect_id": trk.transect_id,
            "replicate": trk.replicate,
            "permanent_plot_id": trk.permanent_plot_id,
            "campaign_timepoint": trk.campaign_timepoint,
        },
    }


def quadrat_from_dict(
    data: dict[str, object],
    *,
    anchor_dir: Path | None = None,
) -> QuadratAnnotation:
    """Deserialize a .lquad.json v1.0 dictionary into a QuadratAnnotation."""
    img_blk = data.get("image")
    if not isinstance(img_blk, dict):
        raise ValueError("Invalid .lquad.json: missing 'image' object.")

    exif_blk = img_blk.get("exif") if isinstance(img_blk.get("exif"), dict) else {}
    assert isinstance(exif_blk, dict)
    exif = ExifMetadata(
        datetime=str(exif_blk.get("datetime", "")),
        gps_lat=float(exif_blk["gps_lat"]) if exif_blk.get("gps_lat") is not None else None,
        gps_lon=float(exif_blk["gps_lon"]) if exif_blk.get("gps_lon") is not None else None,
        camera_model=str(exif_blk.get("camera_model", "")),
        depth_m=float(exif_blk["depth_m"]) if exif_blk.get("depth_m") is not None else None,
    )

    prep_blk = data.get("preprocessing") if isinstance(data.get("preprocessing"), dict) else {}
    assert isinstance(prep_blk, dict)
    lc_blk = prep_blk.get("lens_correction") if isinstance(prep_blk.get("lens_correction"), dict) else {}
    assert isinstance(lc_blk, dict)
    lens_corr = LensCorrectionSettings(
        enabled=bool(lc_blk.get("enabled", False)),
        profile_name=str(lc_blk.get("profile_name", "")),
        k1=float(lc_blk.get("k1", 0.0)),
        k2=float(lc_blk.get("k2", 0.0)),
        k3=float(lc_blk.get("k3", 0.0)),
        p1=float(lc_blk.get("p1", 0.0)),
        p2=float(lc_blk.get("p2", 0.0)),
    )

    persp_blk = (
        prep_blk.get("perspective_homography")
        if isinstance(prep_blk.get("perspective_homography"), dict)
        else {}
    )
    assert isinstance(persp_blk, dict)
    raw_corners = persp_blk.get("corners_px", [])
    corners_px = [
        (float(pair[0]), float(pair[1]))
        for pair in (raw_corners if isinstance(raw_corners, list) else [])
        if isinstance(pair, list) and len(pair) >= 2
    ]
    raw_h = persp_blk.get("homography_3x3", [])
    h_mat = [
        [float(v) for v in row]
        for row in (raw_h if isinstance(raw_h, list) else [])
        if isinstance(row, list)
    ]
    persp = PerspectiveCalibration(
        enabled=bool(persp_blk.get("enabled", False)),
        corners_px=corners_px,
        frame_width_cm=(
            float(persp_blk["frame_width_cm"]) if persp_blk.get("frame_width_cm") is not None else None
        ),
        frame_height_cm=(
            float(persp_blk["frame_height_cm"]) if persp_blk.get("frame_height_cm") is not None else None
        ),
        homography_3x3=h_mat,
    )

    vf_blk = prep_blk.get("visual_filters") if isinstance(prep_blk.get("visual_filters"), dict) else {}
    assert isinstance(vf_blk, dict)
    visual_filters = VisualFilterSettings(
        brightness=float(vf_blk.get("brightness", 0.0)),
        contrast=float(vf_blk.get("contrast", 1.0)),
        gamma=float(vf_blk.get("gamma", 1.0)),
        deblue_degreen=float(vf_blk.get("deblue_degreen", 0.0)),
        clahe_clip=float(vf_blk.get("clahe_clip", 0.0)),
        sharpen=float(vf_blk.get("sharpen", 0.0)),
    )

    samp_blk = data.get("sampling") if isinstance(data.get("sampling"), dict) else {}
    assert isinstance(samp_blk, dict)
    ab_blk = samp_blk.get("active_bounds_px")
    active_bounds: ActiveBounds | None = None
    if isinstance(ab_blk, dict):
        active_bounds = ActiveBounds(
            x_min=float(ab_blk["x_min"]),
            y_min=float(ab_blk["y_min"]),
            x_max=float(ab_blk["x_max"]),
            y_max=float(ab_blk["y_max"]),
            grid_rows=int(ab_blk.get("grid_rows", 1)),
            grid_cols=int(ab_blk.get("grid_cols", 1)),
        )

    raw_points = data.get("points", [])
    points: list[PointAnnotation] = []
    if isinstance(raw_points, list):
        for idx, p in enumerate(raw_points, start=1):
            if not isinstance(p, dict):
                continue
            raw_notes = p.get("notes", [])
            points.append(
                PointAnnotation(
                    id=int(p.get("id", idx)),
                    label=str(p.get("label", idx)),
                    x_px=float(p["x_px"]),
                    y_px=float(p["y_px"]),
                    code=str(p.get("code", "")),
                    notes=[str(n) for n in raw_notes] if isinstance(raw_notes, list) else [],
                    observer=str(p.get("observer", "")),
                    timestamp=str(p.get("timestamp", "")),
                    source=PointSource(str(p.get("source", "manual"))),
                    confidence=float(p["confidence"]) if p.get("confidence") is not None else None,
                )
            )

    raw_shapes = data.get("shapes", [])
    shapes: list[ShapeAnnotation] = []
    if isinstance(raw_shapes, list):
        for idx, s in enumerate(raw_shapes, start=1):
            if not isinstance(s, dict):
                continue
            raw_verts = s.get("vertices_px", [])
            verts = [
                (float(v[0]), float(v[1]))
                for v in (raw_verts if isinstance(raw_verts, list) else [])
                if isinstance(v, list) and len(v) >= 2
            ]
            raw_snotes = s.get("notes", [])
            shapes.append(
                ShapeAnnotation(
                    id=int(s.get("id", idx)),
                    shape_type=ShapeType(str(s.get("type", "polygon"))),
                    vertices_px=verts,
                    code=str(s.get("code", "")),
                    notes=[str(n) for n in raw_snotes] if isinstance(raw_snotes, list) else [],
                    area_cm2=float(s["area_cm2"]) if s.get("area_cm2") is not None else None,
                    perimeter_cm=float(s["perimeter_cm"]) if s.get("perimeter_cm") is not None else None,
                    length_cm=float(s["length_cm"]) if s.get("length_cm") is not None else None,
                )
            )

    trk_blk = data.get("quadrat_tracking") if isinstance(data.get("quadrat_tracking"), dict) else {}
    assert isinstance(trk_blk, dict)
    tracking = QuadratTracking(
        site_id=str(trk_blk.get("site_id", "")),
        transect_id=str(trk_blk.get("transect_id", "")),
        replicate=str(trk_blk.get("replicate", "")),
        permanent_plot_id=str(trk_blk.get("permanent_plot_id", "")),
        campaign_timepoint=str(trk_blk.get("campaign_timepoint", "")),
    )

    return QuadratAnnotation(
        image_path=_resolve_portable_path(str(img_blk.get("path", "")), anchor_dir),
        image_width_px=int(img_blk["width_px"]),
        image_height_px=int(img_blk["height_px"]),
        code_file_path=_resolve_portable_path(str(img_blk.get("code_file_path", "")), anchor_dir),
        active_bounds=active_bounds,
        sampling_method=SamplingMethod(str(samp_blk.get("method", "stratified_random"))),
        random_seed=int(samp_blk["random_seed"]) if samp_blk.get("random_seed") is not None else None,
        pixels_per_cm=(
            float(samp_blk["pixels_per_cm"]) if samp_blk.get("pixels_per_cm") is not None else None
        ),
        points=points,
        shapes=shapes,
        visual_filters=visual_filters,
        lens_correction=lens_corr,
        perspective=persp,
        exif=exif,
        tracking=tracking,
    )


def write_native_quadrat(annotation: QuadratAnnotation, path: str | Path) -> None:
    """Write a lossless .lquad.json annotation file."""
    file_path = Path(path).resolve()
    payload = quadrat_to_dict(annotation, anchor_dir=file_path.parent)
    file_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_native_quadrat(path: str | Path) -> QuadratAnnotation:
    """Read a lossless .lquad.json annotation file."""
    file_path = Path(path).resolve()
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid .lquad.json root: expected JSON object.")
    return quadrat_from_dict(data, anchor_dir=file_path.parent)


def write_project_manifest(project: ProjectManifest, path: str | Path) -> None:
    """Save a campaign/batch project manifest (.lqproj)."""
    file_path = Path(path).resolve()
    anchor = file_path.parent
    payload = {
        "schema_version": "1.0",
        "name": project.name,
        "taxonomy_path": _to_portable_path(project.taxonomy_path, anchor),
        "quadrat_files": [_to_portable_path(qf, anchor) for qf in project.quadrat_files],
        "observers": list(project.observers),
        "default_language": project.default_language,
        "notes": project.notes,
    }
    file_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_project_manifest(path: str | Path) -> ProjectManifest:
    """Load a campaign/batch project manifest (.lqproj)."""
    file_path = Path(path).resolve()
    anchor = file_path.parent
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid .lqproj root: expected JSON object.")
    raw_qfiles = data.get("quadrat_files", [])
    raw_obs = data.get("observers", [])
    return ProjectManifest(
        name=str(data.get("name", file_path.stem)),
        taxonomy_path=_resolve_portable_path(str(data.get("taxonomy_path", "")), anchor),
        quadrat_files=[
            _resolve_portable_path(str(q), anchor)
            for q in (raw_qfiles if isinstance(raw_qfiles, list) else [])
        ],
        observers=[str(o) for o in (raw_obs if isinstance(raw_obs, list) else [])],
        default_language=str(data.get("default_language", "es")),
        notes=str(data.get("notes", "")),
    )


def load_quadrat(path: str | Path) -> QuadratAnnotation:
    """Auto-detect .cpc vs .lquad.json/.json and load QuadratAnnotation."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".cpc":
        return read_cpc_file(file_path)
    return read_native_quadrat(file_path)


def save_quadrat(annotation: QuadratAnnotation, path: str | Path) -> None:
    """Auto-detect .cpc vs .lquad.json/.json and save QuadratAnnotation."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".cpc":
        write_cpc_file(annotation, file_path)
    else:
        write_native_quadrat(annotation, file_path)
