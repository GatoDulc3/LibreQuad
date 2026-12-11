"""Reproducible point-sampling generators for LibreQuad (Simple, Stratified, Grid, Fixed Matrix)."""

from __future__ import annotations

import json
import math
import random
import secrets
from dataclasses import dataclass
from pathlib import Path

from librequad.core.models import (
    ActiveBounds,
    PointAnnotation,
    QuadratAnnotation,
    SamplingMethod,
)


def make_point_label(index_1based: int, style: str = "numeric") -> str:
    """Generate 1-based numeric ('1', '2', ...) or spreadsheet alphabetic ('A'..'Z', 'AA'..) label."""
    if index_1based < 1:
        raise ValueError("index_1based must be >= 1")
    if style == "numeric":
        return str(index_1based)
    if style == "alpha":
        n = index_1based
        chars: list[str] = []
        while n > 0:
            n, rem = divmod(n - 1, 26)
            chars.append(chr(ord("A") + rem))
        return "".join(reversed(chars))
    raise ValueError(f"Unsupported label style '{style}'. Expected 'numeric' or 'alpha'.")


def _resolve_seed(seed: int | None) -> int:
    return int(seed) if seed is not None else secrets.randbelow(2**31 - 1)


def _validate_bounds(bounds: ActiveBounds) -> None:
    if bounds.width <= 0.0 or bounds.height <= 0.0:
        raise ValueError(
            f"ActiveBounds must have positive width and height, got ({bounds.x_min}, {bounds.y_min}) -> ({bounds.x_max}, {bounds.y_max})."
        )


def generate_simple_random_points(
    bounds: ActiveBounds,
    count: int,
    seed: int | None = None,
    min_distance_px: float = 0.0,
    label_style: str = "numeric",
) -> tuple[list[PointAnnotation], int]:
    """Generate `count` uniform random points within `bounds`, returning `(points, used_seed)`."""
    _validate_bounds(bounds)
    if count < 0:
        raise ValueError("Point count cannot be negative.")

    used_seed = _resolve_seed(seed)
    rng = random.Random(used_seed)
    points: list[PointAnnotation] = []
    min_dist_sq = max(0.0, min_distance_px) ** 2
    max_attempts = max(100, count * 50)

    attempts = 0
    while len(points) < count and attempts < max_attempts:
        attempts += 1
        x = rng.uniform(bounds.x_min, bounds.x_max)
        y = rng.uniform(bounds.y_min, bounds.y_max)
        if min_dist_sq > 0.0 and any((p.x_px - x) ** 2 + (p.y_px - y) ** 2 < min_dist_sq for p in points):
            continue
        idx = len(points) + 1
        points.append(PointAnnotation(id=idx, label=make_point_label(idx, label_style), x_px=x, y_px=y))

    # Fallback without spacing constraint if min_distance_px was too dense for the box
    while len(points) < count:
        x = rng.uniform(bounds.x_min, bounds.x_max)
        y = rng.uniform(bounds.y_min, bounds.y_max)
        idx = len(points) + 1
        points.append(PointAnnotation(id=idx, label=make_point_label(idx, label_style), x_px=x, y_px=y))

    return points, used_seed


def generate_stratified_random_points(
    bounds: ActiveBounds,
    rows: int,
    cols: int,
    points_per_cell: int,
    seed: int | None = None,
    label_style: str = "numeric",
) -> tuple[list[PointAnnotation], int]:
    """Generate stratified random points: `rows x cols` cells with `points_per_cell` points each."""
    _validate_bounds(bounds)
    if rows < 1 or cols < 1:
        raise ValueError("Stratified grid rows and cols must be >= 1.")
    if points_per_cell < 1:
        raise ValueError("points_per_cell must be >= 1.")

    used_seed = _resolve_seed(seed)
    rng = random.Random(used_seed)
    cell_w = bounds.width / cols
    cell_h = bounds.height / rows

    points: list[PointAnnotation] = []
    for r in range(rows):
        y0 = bounds.y_min + r * cell_h
        y1 = y0 + cell_h
        for c in range(cols):
            x0 = bounds.x_min + c * cell_w
            x1 = x0 + cell_w
            for _ in range(points_per_cell):
                x = rng.uniform(x0, x1)
                y = rng.uniform(y0, y1)
                idx = len(points) + 1
                points.append(
                    PointAnnotation(id=idx, label=make_point_label(idx, label_style), x_px=x, y_px=y)
                )

    return points, used_seed


def generate_uniform_grid_points(
    bounds: ActiveBounds,
    rows: int,
    cols: int,
    centered: bool = True,
    label_style: str = "numeric",
) -> list[PointAnnotation]:
    """Generate regular `rows x cols` uniform grid points inside `bounds`."""
    _validate_bounds(bounds)
    if rows < 1 or cols < 1:
        raise ValueError("Grid rows and cols must be >= 1.")

    points: list[PointAnnotation] = []
    if centered:
        step_x = bounds.width / cols
        step_y = bounds.height / rows
        start_x = bounds.x_min + step_x * 0.5
        start_y = bounds.y_min + step_y * 0.5
    else:
        step_x = bounds.width / (cols - 1) if cols > 1 else 0.0
        step_y = bounds.height / (rows - 1) if rows > 1 else 0.0
        start_x = bounds.x_min if cols > 1 else bounds.x_min + bounds.width * 0.5
        start_y = bounds.y_min if rows > 1 else bounds.y_min + bounds.height * 0.5

    for r in range(rows):
        y = start_y + r * step_y
        for c in range(cols):
            x = start_x + c * step_x
            idx = len(points) + 1
            points.append(PointAnnotation(id=idx, label=make_point_label(idx, label_style), x_px=x, y_px=y))

    return points


@dataclass(slots=True)
class NormalizedPoint:
    """Resolution-independent point coordinate in [0, 1] x [0, 1] relative to ActiveBounds."""

    label: str
    u: float
    v: float


@dataclass
class FixedPointMatrix:
    """Saved reusable point matrix for permanent plots / time-series monitoring."""

    name: str
    points: list[NormalizedPoint]

    @classmethod
    def from_annotation(cls, annotation: QuadratAnnotation, name: str = "Fixed Matrix") -> FixedPointMatrix:
        bounds = annotation.effective_bounds()
        _validate_bounds(bounds)
        norm_pts = [
            NormalizedPoint(
                label=pt.label,
                u=(pt.x_px - bounds.x_min) / bounds.width,
                v=(pt.y_px - bounds.y_min) / bounds.height,
            )
            for pt in annotation.points
        ]
        return cls(name=name, points=norm_pts)

    def project_to_bounds(self, bounds: ActiveBounds) -> list[PointAnnotation]:
        _validate_bounds(bounds)
        projected: list[PointAnnotation] = []
        for idx, npt in enumerate(self.points, start=1):
            x = bounds.x_min + npt.u * bounds.width
            y = bounds.y_min + npt.v * bounds.height
            # Clamp slightly within floating-point tolerance
            x = min(max(x, bounds.x_min), bounds.x_max)
            y = min(max(y, bounds.y_min), bounds.y_max)
            projected.append(PointAnnotation(id=idx, label=npt.label or str(idx), x_px=x, y_px=y))
        return projected


def save_point_matrix(matrix: FixedPointMatrix, path: str | Path) -> None:
    """Save a FixedPointMatrix as JSON (.lqmatrix.json)."""
    payload = {
        "schema_version": "1.0",
        "name": matrix.name,
        "points": [
            {"label": p.label, "u": round(p.u, 8), "v": round(p.v, 8)}
            for p in matrix.points
            if math.isfinite(p.u) and math.isfinite(p.v)
        ],
    }
    Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def load_point_matrix(path: str | Path) -> FixedPointMatrix:
    """Load a FixedPointMatrix from JSON (.lqmatrix.json)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("points"), list):
        raise ValueError("Invalid FixedPointMatrix JSON structure.")
    pts = [
        NormalizedPoint(label=str(item.get("label", idx)), u=float(item["u"]), v=float(item["v"]))
        for idx, item in enumerate(data["points"], start=1)
        if isinstance(item, dict)
    ]
    return FixedPointMatrix(name=str(data.get("name", "Fixed Matrix")), points=pts)


def apply_sampling_to_quadrat(
    annotation: QuadratAnnotation,
    method: SamplingMethod,
    *,
    count: int = 50,
    rows: int = 5,
    cols: int = 5,
    points_per_cell: int = 2,
    seed: int | None = None,
    centered_grid: bool = True,
    fixed_matrix: FixedPointMatrix | None = None,
    label_style: str = "numeric",
) -> QuadratAnnotation:
    """Populate `annotation.points` in-place using the chosen sampling method."""
    bounds = annotation.effective_bounds()

    if method == SamplingMethod.SIMPLE_RANDOM:
        pts, used_seed = generate_simple_random_points(bounds, count=count, seed=seed, label_style=label_style)
        bounds.grid_rows = 1
        bounds.grid_cols = 1
        annotation.points = pts
        annotation.random_seed = used_seed
    elif method == SamplingMethod.STRATIFIED_RANDOM:
        pts, used_seed = generate_stratified_random_points(
            bounds,
            rows=rows,
            cols=cols,
            points_per_cell=points_per_cell,
            seed=seed,
            label_style=label_style,
        )
        bounds.grid_rows = rows
        bounds.grid_cols = cols
        annotation.points = pts
        annotation.random_seed = used_seed
    elif method == SamplingMethod.UNIFORM_GRID:
        pts = generate_uniform_grid_points(
            bounds, rows=rows, cols=cols, centered=centered_grid, label_style=label_style
        )
        bounds.grid_rows = rows
        bounds.grid_cols = cols
        annotation.points = pts
        annotation.random_seed = None
    elif method == SamplingMethod.FIXED_MATRIX:
        if fixed_matrix is None:
            raise ValueError("fixed_matrix must be provided when method is SamplingMethod.FIXED_MATRIX.")
        annotation.points = fixed_matrix.project_to_bounds(bounds)
        annotation.random_seed = None
    else:
        raise ValueError(f"Cannot generate synthetic points for method '{method}'.")

    annotation.active_bounds = bounds
    annotation.sampling_method = method
    return annotation
