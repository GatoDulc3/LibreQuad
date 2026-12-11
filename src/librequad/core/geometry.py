"""Metric calibration, planar area/length mathematics, and 4-corner perspective homography."""

from __future__ import annotations

import math

import numpy as np

from librequad.core.models import QuadratAnnotation, ShapeAnnotation, ShapeType


def calibrate_pixels_per_cm(
    p1_px: tuple[float, float],
    p2_px: tuple[float, float],
    known_length_cm: float,
) -> float:
    """Compute `pixels_per_cm` from a measured pixel segment and known physical length in cm."""
    if known_length_cm <= 0.0:
        raise ValueError("known_length_cm must be > 0.")
    dist_px = math.hypot(p2_px[0] - p1_px[0], p2_px[1] - p1_px[1])
    if dist_px <= 1e-6:
        raise ValueError("Calibration points cannot be identical.")
    return dist_px / known_length_cm


def polygon_area_px2(vertices: list[tuple[float, float]]) -> float:
    """Compute exact planar polygon area in square pixels using the Shoelace formula."""
    n = len(vertices)
    if n < 3:
        return 0.0
    acc = 0.0
    for i in range(n):
        x1, y1 = vertices[i]
        x2, y2 = vertices[(i + 1) % n]
        acc += (x1 * y2) - (x2 * y1)
    return abs(acc) * 0.5


def polygon_perimeter_px(vertices: list[tuple[float, float]]) -> float:
    """Compute closed perimeter of a polygon in pixels."""
    n = len(vertices)
    if n < 2:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = vertices[i]
        x2, y2 = vertices[(i + 1) % n]
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def polyline_length_px(vertices: list[tuple[float, float]]) -> float:
    """Compute open polyline length in pixels."""
    n = len(vertices)
    if n < 2:
        return 0.0
    total = 0.0
    for i in range(n - 1):
        x1, y1 = vertices[i]
        x2, y2 = vertices[i + 1]
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def ellipse_area_and_perimeter_px(vertices: list[tuple[float, float]]) -> tuple[float, float]:
    """Compute exact area and Ramanujan II perimeter for an axis-aligned ellipse bounding box."""
    if len(vertices) < 2:
        return 0.0, 0.0
    xs = [v[0] for v in vertices]
    ys = [v[1] for v in vertices]
    a = (max(xs) - min(xs)) * 0.5
    b = (max(ys) - min(ys)) * 0.5
    if a <= 0.0 or b <= 0.0:
        return 0.0, 0.0

    area = math.pi * a * b
    h = ((a - b) ** 2) / ((a + b) ** 2)
    perimeter = math.pi * (a + b) * (1.0 + (3.0 * h) / (10.0 + math.sqrt(max(0.0, 4.0 - 3.0 * h))))
    return area, perimeter


def shape_centroid_px(shape: ShapeAnnotation) -> tuple[float, float]:
    """Return an anchor point `(x_px, y_px)` suitable for rendering labels or hit-testing."""
    if not shape.vertices_px:
        return 0.0, 0.0
    xs = [v[0] for v in shape.vertices_px]
    ys = [v[1] for v in shape.vertices_px]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def point_in_shape(x_px: float, y_px: float, shape: ShapeAnnotation, tolerance_px: float = 8.0) -> bool:
    """Hit-test whether `(x_px, y_px)` lies inside a planar shape or within `tolerance_px` of a polyline."""
    verts = shape.vertices_px
    if not verts:
        return False

    if shape.shape_type == ShapeType.ELLIPSE and len(verts) >= 2:
        xs = [v[0] for v in verts]
        ys = [v[1] for v in verts]
        cx = (min(xs) + max(xs)) * 0.5
        cy = (min(ys) + max(ys)) * 0.5
        rx = max((max(xs) - min(xs)) * 0.5, tolerance_px)
        ry = max((max(ys) - min(ys)) * 0.5, tolerance_px)
        return (((x_px - cx) / rx) ** 2 + ((y_px - cy) / ry) ** 2) <= 1.05

    if shape.shape_type in (ShapeType.POLYGON, ShapeType.FREEHAND) and len(verts) >= 3:
        # Standard ray-casting point-in-polygon test
        inside = False
        n = len(verts)
        j = n - 1
        for i in range(n):
            xi, yi = verts[i]
            xj, yj = verts[j]
            intersects = ((yi > y_px) != (yj > y_px)) and (
                x_px < (xj - xi) * (y_px - yi) / ((yj - yi) or 1e-12) + xi
            )
            if intersects:
                inside = not inside
            j = i
        if inside:
            return True

    # Fallback: distance to any segment <= tolerance_px
    for i in range(len(verts) - 1):
        if _point_to_segment_dist(x_px, y_px, verts[i], verts[i + 1]) <= tolerance_px:
            return True
    return False


def _point_to_segment_dist(
    px: float,
    py: float,
    a: tuple[float, float],
    b: tuple[float, float],
) -> float:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-12:
        return math.hypot(px - a[0], py - a[1])
    t = max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / len_sq))
    proj_x = a[0] + t * dx
    proj_y = a[1] + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def decimate_freehand_vertices(
    vertices: list[tuple[float, float]],
    min_step_px: float = 4.0,
) -> list[tuple[float, float]]:
    """Downsample dense mouse-drag freehand points while preserving contour fidelity."""
    if len(vertices) <= 3:
        return list(vertices)
    kept: list[tuple[float, float]] = [vertices[0]]
    min_sq = min_step_px * min_step_px
    for pt in vertices[1:-1]:
        dx = pt[0] - kept[-1][0]
        dy = pt[1] - kept[-1][1]
        if dx * dx + dy * dy >= min_sq:
            kept.append(pt)
    kept.append(vertices[-1])
    return kept


def compute_shape_metrics(
    shape: ShapeAnnotation,
    pixels_per_cm: float | None,
) -> ShapeAnnotation:
    """Populate metric `area_cm2`, `perimeter_cm`, and `length_cm` on `shape` in-place."""
    if pixels_per_cm is None or pixels_per_cm <= 0.0:
        shape.area_cm2 = None
        shape.perimeter_cm = None
        shape.length_cm = None
        return shape

    scale = float(pixels_per_cm)
    scale_sq = scale * scale

    if shape.shape_type in (ShapeType.POLYGON, ShapeType.FREEHAND):
        area_px2 = polygon_area_px2(shape.vertices_px)
        perim_px = polygon_perimeter_px(shape.vertices_px)
        shape.area_cm2 = round(area_px2 / scale_sq, 6)
        shape.perimeter_cm = round(perim_px / scale, 6)
        shape.length_cm = None
    elif shape.shape_type == ShapeType.ELLIPSE:
        area_px2, perim_px = ellipse_area_and_perimeter_px(shape.vertices_px)
        shape.area_cm2 = round(area_px2 / scale_sq, 6)
        shape.perimeter_cm = round(perim_px / scale, 6)
        shape.length_cm = None
    elif shape.shape_type == ShapeType.POLYLINE:
        len_px = polyline_length_px(shape.vertices_px)
        shape.area_cm2 = None
        shape.perimeter_cm = None
        shape.length_cm = round(len_px / scale, 6)

    return shape


def recompute_all_shape_metrics(annotation: QuadratAnnotation) -> None:
    """Recompute metric dimensions for all shapes in `annotation` using `annotation.pixels_per_cm`."""
    for shp in annotation.shapes:
        compute_shape_metrics(shp, annotation.pixels_per_cm)


def order_quad_corners(
    corners: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Order 4 arbitrary quadrilateral corners into canonical `[top_left, top_right, bottom_right, bottom_left]`."""
    if len(corners) != 4:
        raise ValueError(f"Expected exactly 4 corners, got {len(corners)}.")

    pts = np.asarray(corners, dtype=np.float64)
    # Sort by Y first to separate top pair from bottom pair reliably even under strong tilt
    y_sorted = pts[np.argsort(pts[:, 1])]
    top_two = y_sorted[:2]
    bot_two = y_sorted[2:]

    tl, tr_pt = top_two[np.argsort(top_two[:, 0])]
    bl, br = bot_two[np.argsort(bot_two[:, 0])]
    return [
        (float(tl[0]), float(tl[1])),
        (float(tr_pt[0]), float(tr_pt[1])),
        (float(br[0]), float(br[1])),
        (float(bl[0]), float(bl[1])),
    ]


def compute_homography_3x3(
    src_corners: list[tuple[float, float]],
    dst_corners: list[tuple[float, float]],
) -> np.ndarray:
    """Solve exact 3x3 projective homography `H` mapping `src_corners` -> `dst_corners`."""
    if len(src_corners) != 4 or len(dst_corners) != 4:
        raise ValueError("Homography requires 4 source and 4 destination points.")

    a_rows: list[list[float]] = []
    b_vals: list[float] = []
    for (x, y), (u, v) in zip(src_corners, dst_corners):
        a_rows.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        b_vals.append(u)
        a_rows.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        b_vals.append(v)

    a_mat = np.asarray(a_rows, dtype=np.float64)
    b_vec = np.asarray(b_vals, dtype=np.float64)
    try:
        h8 = np.linalg.solve(a_mat, b_vec)
    except np.linalg.LinAlgError as exc:
        raise ValueError("Degenerate/collinear corners: cannot compute perspective homography.") from exc

    h_mat = np.array(
        [
            [h8[0], h8[1], h8[2]],
            [h8[3], h8[4], h8[5]],
            [h8[6], h8[7], 1.0],
        ],
        dtype=np.float64,
    )
    return h_mat


def warp_perspective_rgb(
    rgb: np.ndarray,
    h_src_to_dst: np.ndarray,
    out_width: int,
    out_height: int,
) -> np.ndarray:
    """Vectorized bilinear perspective rectification in pure NumPy."""
    if out_width <= 0 or out_height <= 0:
        raise ValueError("Output dimensions must be positive.")

    h_inv = np.linalg.inv(h_src_to_dst)
    src_h, src_w = rgb.shape[:2]

    # Build destination pixel grid
    yy, xx = np.mgrid[0:out_height, 0:out_width].astype(np.float32)
    denom = h_inv[2, 0] * xx + h_inv[2, 1] * yy + h_inv[2, 2]
    denom = np.where(np.abs(denom) < 1e-8, 1e-8, denom)

    src_x = (h_inv[0, 0] * xx + h_inv[0, 1] * yy + h_inv[0, 2]) / denom
    src_y = (h_inv[1, 0] * xx + h_inv[1, 1] * yy + h_inv[1, 2]) / denom

    valid = (src_x >= 0.0) & (src_x <= (src_w - 1.0)) & (src_y >= 0.0) & (src_y <= (src_h - 1.0))

    x0 = np.clip(np.floor(src_x).astype(np.int32), 0, src_w - 1)
    y0 = np.clip(np.floor(src_y).astype(np.int32), 0, src_h - 1)
    x1 = np.clip(x0 + 1, 0, src_w - 1)
    y1 = np.clip(y0 + 1, 0, src_h - 1)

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


def rectify_quadrat_perspective(
    rgb: np.ndarray,
    corners_px: list[tuple[float, float]],
    frame_width_cm: float,
    frame_height_cm: float,
    output_long_edge_px: int | None = None,
) -> tuple[np.ndarray, float, list[list[float]], list[tuple[float, float]]]:
    """Rectify an angled quadrat frame into a frontal orthogonal image and auto-calibrate `pixels_per_cm`.

    Returns `(rectified_rgb, pixels_per_cm, homography_3x3_list, ordered_corners_px)`.
    """
    if frame_width_cm <= 0.0 or frame_height_cm <= 0.0:
        raise ValueError("Physical quadrat frame dimensions (cm) must be positive.")

    ordered = order_quad_corners(corners_px)
    tl, tr_pt, br, bl = ordered

    top_edge_px = math.hypot(tr_pt[0] - tl[0], tr_pt[1] - tl[1])
    bot_edge_px = math.hypot(br[0] - bl[0], br[1] - bl[1])
    left_edge_px = math.hypot(bl[0] - tl[0], bl[1] - tl[1])
    right_edge_px = math.hypot(br[0] - tr_pt[0], br[1] - tr_pt[1])

    est_long_px = max(top_edge_px, bot_edge_px, left_edge_px, right_edge_px, 64.0)
    long_px = float(output_long_edge_px) if output_long_edge_px is not None else est_long_px
    long_cm = max(frame_width_cm, frame_height_cm)
    pixels_per_cm = long_px / long_cm

    out_w = max(16, int(round(frame_width_cm * pixels_per_cm)))
    out_h = max(16, int(round(frame_height_cm * pixels_per_cm)))
    # Recompute exact isotropic pixels_per_cm from final integer width
    exact_px_per_cm = out_w / frame_width_cm

    dst_corners = [
        (0.0, 0.0),
        (float(out_w - 1), 0.0),
        (float(out_w - 1), float(out_h - 1)),
        (0.0, float(out_h - 1)),
    ]
    h_mat = compute_homography_3x3(ordered, dst_corners)
    warped = warp_perspective_rgb(rgb, h_mat, out_w, out_h)
    return warped, exact_px_per_cm, h_mat.tolist(), ordered
