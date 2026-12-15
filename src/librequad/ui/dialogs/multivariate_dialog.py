"""Interactive Multivariate Ecological Analysis dialog (PCA Biplot, PCoA, UPGMA Dendrogram & Dissimilarity Heatmap)."""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from librequad.core.exporters.ods_exporter import open_in_libreoffice_calc
from librequad.core.models import QuadratAnnotation, TaxonomyCatalog
from librequad.core.multivariate import (
    MultivariateSample,
    MultivariateSuiteReport,
    PcaResult,
    PcoaResult,
    UpgmaResult,
    apply_sample_grouping,
    compute_convex_hull,
    discover_and_merge_taxonomy,
    ensure_unique_sample_ids,
    export_multivariate_to_csv,
    export_multivariate_to_ods,
    load_multivariate_samples,
    run_multivariate_suite,
    samples_from_annotations,
)
from librequad.core.taxonomy_io import load_taxonomy
from librequad.i18n import get_language, tr
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, qenum

_GROUP_PALETTE: tuple[str, ...] = (
    "#38BDF8",  # Sky Cyan
    "#34D399",  # Emerald
    "#FBBF24",  # Amber
    "#F472B6",  # Pink
    "#A78BFA",  # Violet
    "#FB923C",  # Orange
    "#2DD4BF",  # Teal
    "#F87171",  # Coral Red
    "#60A5FA",  # Blue
    "#A3E635",  # Lime
)


def _nice_ticks(v_min: float, v_max: float, target_count: int = 5) -> list[float]:
    """Compute human-friendly round axis tick values spanning `[v_min, v_max]`."""
    span = v_max - v_min
    if span <= 1e-9 or not math.isfinite(span):
        return [-1.0, -0.5, 0.0, 0.5, 1.0]
    raw_step = span / max(2, target_count)
    mag = 10.0 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    if norm < 1.5:
        step = 1.0 * mag
    elif norm < 3.5:
        step = 2.0 * mag
    elif norm < 7.5:
        step = 5.0 * mag
    else:
        step = 10.0 * mag

    start = math.ceil(v_min / step) * step
    ticks: list[float] = []
    cur = start
    guard = 0
    while cur <= v_max + step * 1e-6 and guard < 30:
        ticks.append(0.0 if abs(cur) < step * 1e-6 else cur)
        cur += step
        guard += 1
    return ticks if ticks else [0.0]


def _dissimilarity_color(val: float, max_val: float, *, dark_mode: bool = True) -> QtGui.QColor:
    """Perceptually smooth ocean-to-coral gradient for `[0, max_val]` ecological dissimilarity."""
    t = 0.0 if max_val <= 1e-9 else max(0.0, min(1.0, val / max_val))
    # 3-stop interpolation: 0.0 (similar: deep teal) -> 0.5 (mid: royal blue/slate) -> 1.0 (dissimilar: warm amber/coral)
    if dark_mode:
        stops = ((16, 185, 129), (30, 64, 175), (245, 158, 11))
    else:
        stops = ((209, 250, 229), (125, 211, 252), (251, 146, 60))

    if t <= 0.5:
        u = t * 2.0
        c0, c1 = stops[0], stops[1]
    else:
        u = (t - 0.5) * 2.0
        c0, c1 = stops[1], stops[2]
    r = int(round(c0[0] + u * (c1[0] - c0[0])))
    g = int(round(c0[1] + u * (c1[1] - c0[1])))
    b = int(round(c0[2] + u * (c1[2] - c0[2])))
    return QtGui.QColor(r, g, b)


def _draw_group_marker(
    painter: QtGui.QPainter,
    center: QtCore.QPointF,
    radius: float,
    shape_idx: int,
) -> None:
    """Draw distinct geometric markers (circle, square, diamond, triangle) for multi-group accessibility."""
    kind = shape_idx % 4
    if kind == 0:
        painter.drawEllipse(center, radius, radius)
    elif kind == 1:
        r = radius * 0.88
        painter.drawRect(QtCore.QRectF(center.x() - r, center.y() - r, 2 * r, 2 * r))
    elif kind == 2:
        r = radius * 1.15
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(center.x(), center.y() - r),
                QtCore.QPointF(center.x() + r, center.y()),
                QtCore.QPointF(center.x(), center.y() + r),
                QtCore.QPointF(center.x() - r, center.y()),
            ]
        )
        painter.drawPolygon(poly)
    else:
        r = radius * 1.15
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(center.x(), center.y() - r),
                QtCore.QPointF(center.x() + r * 0.95, center.y() + r * 0.82),
                QtCore.QPointF(center.x() - r * 0.95, center.y() + r * 0.82),
            ]
        )
        painter.drawPolygon(poly)


class _ExportablePlotWidget(QtWidgets.QWidget):
    """Base widget supporting high-DPI antialiased vector rendering to screen and 300 DPI PNG/TIFF/PDF."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self._dark_mode: bool = True

    def set_dark_mode(self, dark: bool) -> None:
        self._dark_mode = bool(dark)
        self.update()

    def render_scene(
        self,
        painter: QtGui.QPainter,
        width: int,
        height: int,
        *,
        dark_mode: bool,
    ) -> None:
        raise NotImplementedError

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "TextAntialiasing"), True)
        self.render_scene(painter, self.width(), self.height(), dark_mode=self._dark_mode)
        painter.end()

    def export_figure(
        self,
        output_path: str | Path,
        *,
        base_width: int = 1100,
        base_height: int = 740,
        scale: float = 2.2,
        dpi: float = 300.0,
        dark_mode: bool | None = None,
    ) -> Path:
        """Render the scientific plot at high resolution and save as 300 DPI `.png`, `.tiff`, or `.pdf`."""
        out = Path(output_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        px_w = max(400, int(round(base_width * scale)))
        px_h = max(300, int(round(base_height * scale)))
        fmt = qenum(QtGui.QImage, "Format", "Format_ARGB32_Premultiplied")
        qimg = QtGui.QImage(px_w, px_h, fmt)
        qimg.fill(QtGui.QColor("#0F172A" if (self._dark_mode if dark_mode is None else dark_mode) else "#FFFFFF"))

        painter = QtGui.QPainter(qimg)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "TextAntialiasing"), True)
        painter.scale(scale, scale)
        self.render_scene(
            painter,
            base_width,
            base_height,
            dark_mode=self._dark_mode if dark_mode is None else dark_mode,
        )
        painter.end()

        qba = QtCore.QByteArray()
        qbuf = QtCore.QBuffer(qba)
        qbuf.open(qenum(QtCore.QIODevice, "OpenModeFlag", "WriteOnly"))
        qimg.save(qbuf, "PNG")
        qbuf.close()

        pil_img = Image.open(io.BytesIO(bytes(qba.data()))).convert("RGB")
        ext = out.suffix.lower()
        if ext == ".pdf":
            pil_img.save(out, format="PDF", resolution=float(dpi))
        elif ext in (".tif", ".tiff"):
            pil_img.save(out, format="TIFF", dpi=(dpi, dpi))
        else:
            pil_img.save(out, format="PNG", dpi=(dpi, dpi))
        return out


@dataclass(slots=True)
class _HoverTarget:
    x_px: float
    y_px: float
    radius_px: float
    tooltip: str


class OrdinationBiplotWidget(_ExportablePlotWidget):
    """2D Ordination scatter & biplot widget for both PCA and PCoA with convex hulls and Top-N taxon arrows."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(580, 390)
        self._title: str = ""
        self._subtitle: str = ""
        self._x_label: str = "PC1"
        self._y_label: str = "PC2"
        self._empty_msg: str = ""
        self._sample_ids: list[str] = []
        self._groups: list[str] = []
        self._coords_2d: np.ndarray = np.zeros((0, 2), dtype=np.float64)
        self._vectors: list[tuple[str, str, float, float, float]] = []  # (code, name, vx, vy, weight_pct)
        self._show_vectors: bool = True
        self._show_hulls: bool = True
        self._show_labels: bool = True
        self._hover_targets: list[_HoverTarget] = []

    def clear_plot(self, empty_message: str) -> None:
        self._sample_ids = []
        self._groups = []
        self._coords_2d = np.zeros((0, 2), dtype=np.float64)
        self._vectors = []
        self._hover_targets = []
        self._empty_msg = empty_message
        self.update()

    def set_pca_data(
        self,
        pca: PcaResult,
        *,
        axis_x: int = 0,
        axis_y: int = 1,
        top_n_vectors: int = 8,
        show_vectors: bool = True,
        show_hulls: bool = True,
        show_labels: bool = True,
        title: str = "",
        subtitle: str = "",
    ) -> None:
        self._show_vectors = show_vectors
        self._show_hulls = show_hulls
        self._show_labels = show_labels
        self._title = title
        self._subtitle = subtitle

        n = len(pca.sample_ids)
        ax = min(max(0, axis_x), max(0, pca.n_axes - 1))
        ay = min(max(0, axis_y), max(0, pca.n_axes - 1))

        xs = pca.scores[:, ax] if pca.n_axes > ax else np.zeros(n)
        ys = pca.scores[:, ay] if (pca.n_axes > ay and ay != ax) else np.zeros(n)
        self._coords_2d = np.column_stack([xs, ys])
        self._sample_ids = list(pca.sample_ids)
        self._groups = list(pca.groups)

        vx_pct = float(pca.explained_variance_pct[ax]) if pca.n_axes > ax else 0.0
        vy_pct = float(pca.explained_variance_pct[ay]) if (pca.n_axes > ay and ay != ax) else 0.0
        self._x_label = f"PC{ax + 1} ({vx_pct:.1f}%)"
        self._y_label = f"PC{ay + 1} ({vy_pct:.1f}%)" if ay != ax else f"PC{ax + 1} (0.0%)"

        vecs: list[tuple[str, str, float, float, float]] = []
        if pca.n_axes > 0:
            for j in pca.top_variable_indices(ax, ay, limit=top_n_vectors):
                lx = float(pca.loadings[j, ax])
                ly = float(pca.loadings[j, ay]) if (pca.n_axes > ay and ay != ax) else 0.0
                contrib = float(pca.contributions_pct[j, ax]) + (
                    float(pca.contributions_pct[j, ay]) if (pca.n_axes > ay and ay != ax) else 0.0
                )
                vecs.append((pca.variable_codes[j], pca.variable_names[j], lx, ly, contrib))
        self._vectors = vecs
        self.update()

    def set_pcoa_data(
        self,
        pcoa: PcoaResult,
        *,
        axis_x: int = 0,
        axis_y: int = 1,
        top_n_vectors: int = 8,
        show_vectors: bool = True,
        show_hulls: bool = True,
        show_labels: bool = True,
        title: str = "",
        subtitle: str = "",
    ) -> None:
        self._show_vectors = show_vectors
        self._show_hulls = show_hulls
        self._show_labels = show_labels
        self._title = title
        self._subtitle = subtitle

        n = len(pcoa.sample_ids)
        ax = min(max(0, axis_x), max(0, pcoa.n_axes - 1))
        ay = min(max(0, axis_y), max(0, pcoa.n_axes - 1))

        xs = pcoa.scores[:, ax] if pcoa.n_axes > ax else np.zeros(n)
        ys = pcoa.scores[:, ay] if (pcoa.n_axes > ay and ay != ax) else np.zeros(n)
        self._coords_2d = np.column_stack([xs, ys])
        self._sample_ids = list(pcoa.sample_ids)
        self._groups = list(pcoa.groups)

        vx_pct = float(pcoa.explained_variance_pct[ax]) if len(pcoa.explained_variance_pct) > ax else 0.0
        vy_pct = (
            float(pcoa.explained_variance_pct[ay])
            if (len(pcoa.explained_variance_pct) > ay and ay != ax)
            else 0.0
        )
        self._x_label = f"PCoA{ax + 1} ({vx_pct:.1f}%)"
        self._y_label = f"PCoA{ay + 1} ({vy_pct:.1f}%)" if ay != ax else "PCoA2 (0.0%)"

        vecs: list[tuple[str, str, float, float, float]] = []
        if pcoa.wa_scores is not None and pcoa.n_axes > 0:
            for j in pcoa.top_variable_indices(ax, ay, limit=top_n_vectors):
                lx = float(pcoa.wa_scores[j, ax])
                ly = float(pcoa.wa_scores[j, ay]) if (pcoa.n_axes > ay and ay != ax) else 0.0
                w_pct = float(pcoa.species_weights[j] * 100.0) if pcoa.species_weights is not None else 0.0
                vecs.append((pcoa.variable_codes[j], pcoa.variable_names[j], lx, ly, w_pct))
        self._vectors = vecs
        self.update()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event.position() if hasattr(event, "position") else QtCore.QPointF(event.pos())
        mx, my = float(pos.x()), float(pos.y())
        best_tip = ""
        best_d2 = math.inf
        for tgt in self._hover_targets:
            d2 = (mx - tgt.x_px) ** 2 + (my - tgt.y_px) ** 2
            if d2 <= tgt.radius_px**2 and d2 < best_d2:
                best_d2 = d2
                best_tip = tgt.tooltip
        if best_tip:
            gpos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
            QtWidgets.QToolTip.showText(gpos, best_tip, self)
        else:
            QtWidgets.QToolTip.hideText()
        super().mouseMoveEvent(event)

    def render_scene(
        self,
        painter: QtGui.QPainter,
        width: int,
        height: int,
        *,
        dark_mode: bool,
    ) -> None:
        bg_col = QtGui.QColor("#0F172A" if dark_mode else "#FFFFFF")
        panel_col = QtGui.QColor("#141E30" if dark_mode else "#F8FAFC")
        text_col = QtGui.QColor("#E2E8F0" if dark_mode else "#0F172A")
        muted_col = QtGui.QColor("#94A3B8" if dark_mode else "#475569")
        axis_col = QtGui.QColor("#64748B" if dark_mode else "#64748B")
        grid_col = QtGui.QColor(148, 163, 184, 38 if dark_mode else 65)
        arrow_col = QtGui.QColor("#FB7185" if dark_mode else "#BE123C")

        painter.fillRect(0, 0, width, height, bg_col)

        if len(self._sample_ids) < 2:
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            f_empty = QtGui.QFont("Sans Serif", 10)
            painter.setFont(f_empty)
            painter.drawText(
                QtCore.QRect(24, 24, max(40, width - 48), max(40, height - 48)),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter")
                | qenum(QtCore.Qt, "TextFlag", "TextWordWrap"),
                self._empty_msg or tr("mv.empty_hint"),
            )
            return

        unique_groups: list[str] = []
        for g in self._groups:
            lbl = g.strip() or "—"
            if lbl not in unique_groups:
                unique_groups.append(lbl)

        legend_w = 148 if len(unique_groups) > 1 else 18
        ml, mr, mt, mb = 68, 18 + legend_w, 50, 48
        pw = max(80, width - ml - mr)
        ph = max(80, height - mt - mb)

        painter.fillRect(ml, mt, pw, ph, panel_col)

        # Header title & methodological subtitle
        f_title = QtGui.QFont("Sans Serif", 10)
        f_title.setBold(True)
        painter.setFont(f_title)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, 6, width - ml - 16, 20),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            self._title,
        )
        if self._subtitle:
            f_sub = QtGui.QFont("Sans Serif", 8)
            painter.setFont(f_sub)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRect(ml, 26, width - ml - 16, 18),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                self._subtitle,
            )

        xs = self._coords_2d[:, 0]
        ys = self._coords_2d[:, 1]

        # Compute biplot arrow scaling so longest arrow occupies ~76% of sample score radius
        sample_max_r = max(
            float(np.max(np.abs(xs))),
            float(np.max(np.abs(ys))),
            1e-3,
        )
        vec_scale = 1.0
        if self._show_vectors and self._vectors:
            max_v = max(math.hypot(v[2], v[3]) for v in self._vectors)
            if max_v > 1e-9:
                vec_scale = (sample_max_r * 0.78) / max_v

        all_x = list(xs) + ([0.0] + [v[2] * vec_scale for v in self._vectors] if self._show_vectors else [0.0])
        all_y = list(ys) + ([0.0] + [v[3] * vec_scale for v in self._vectors] if self._show_vectors else [0.0])

        x_min, x_max = min(all_x), max(all_x)
        y_min, y_max = min(all_y), max(all_y)
        pad_x = max((x_max - x_min) * 0.16, 0.25)
        pad_y = max((y_max - y_min) * 0.16, 0.25)
        x_min -= pad_x
        x_max += pad_x
        y_min -= pad_y
        y_max += pad_y

        def _map_pt(xv: float, yv: float) -> QtCore.QPointF:
            nx = (xv - x_min) / max(x_max - x_min, 1e-9)
            ny = (yv - y_min) / max(y_max - y_min, 1e-9)
            return QtCore.QPointF(ml + nx * pw, mt + ph - ny * ph)

        # Gridlines & axis tick labels
        f_tick = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_tick)
        grid_pen = QtGui.QPen(grid_col, 1.0)
        for tx in _nice_ticks(x_min, x_max, 5):
            pt = _map_pt(tx, y_min)
            painter.setPen(grid_pen)
            painter.drawLine(int(pt.x()), mt, int(pt.x()), mt + ph)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRect(int(pt.x()) - 28, mt + ph + 4, 56, 16),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                f"{tx:.2f}",
            )

        for ty in _nice_ticks(y_min, y_max, 5):
            pt = _map_pt(x_min, ty)
            painter.setPen(grid_pen)
            painter.drawLine(ml, int(pt.y()), ml + pw, int(pt.y()))
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRect(4, int(pt.y()) - 9, ml - 10, 18),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignRight") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                f"{ty:.2f}",
            )

        # Dashed origin (0, 0) crosshairs
        origin = _map_pt(0.0, 0.0)
        zero_pen = QtGui.QPen(axis_col, 1.15)
        zero_pen.setStyle(qenum(QtCore.Qt, "PenStyle", "DashLine"))
        painter.setPen(zero_pen)
        if ml <= origin.x() <= ml + pw:
            painter.drawLine(QtCore.QPointF(origin.x(), mt), QtCore.QPointF(origin.x(), mt + ph))
        if mt <= origin.y() <= mt + ph:
            painter.drawLine(QtCore.QPointF(ml, origin.y()), QtCore.QPointF(ml + pw, origin.y()))

        # Group convex hulls & centroids
        group_to_indices: dict[str, list[int]] = {g: [] for g in unique_groups}
        for idx, g in enumerate(self._groups):
            group_to_indices[g.strip() or "—"].append(idx)

        if self._show_hulls:
            for g_idx, g_name in enumerate(unique_groups):
                members = group_to_indices[g_name]
                if len(members) < 2:
                    continue
                col = QtGui.QColor(_GROUP_PALETTE[g_idx % len(_GROUP_PALETTE)])
                pts_data = [(float(xs[i]), float(ys[i])) for i in members]
                hull = compute_convex_hull(pts_data)
                hull_pen = QtGui.QPen(col, 1.35)
                hull_pen.setStyle(qenum(QtCore.Qt, "PenStyle", "DashLine"))
                painter.setPen(hull_pen)
                if len(hull) >= 3:
                    fill_c = QtGui.QColor(col)
                    fill_c.setAlpha(34 if dark_mode else 44)
                    painter.setBrush(QtGui.QBrush(fill_c))
                    poly = QtGui.QPolygonF([_map_pt(hx, hy) for hx, hy in hull])
                    painter.drawPolygon(poly)
                elif len(hull) == 2:
                    painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
                    painter.drawLine(_map_pt(*hull[0]), _map_pt(*hull[1]))

                # Group centroid cross (+)
                cx = sum(p[0] for p in pts_data) / len(pts_data)
                cy = sum(p[1] for p in pts_data) / len(pts_data)
                cp = _map_pt(cx, cy)
                painter.setPen(QtGui.QPen(col, 1.8))
                painter.drawLine(QtCore.QPointF(cp.x() - 4.5, cp.y()), QtCore.QPointF(cp.x() + 4.5, cp.y()))
                painter.drawLine(QtCore.QPointF(cp.x(), cp.y() - 4.5), QtCore.QPointF(cp.x(), cp.y() + 4.5))

        hover_list: list[_HoverTarget] = []

        # Biplot species vectors (arrows from origin)
        if self._show_vectors and self._vectors:
            arr_pen = QtGui.QPen(arrow_col, 1.65)
            f_vec = QtGui.QFont("Sans Serif", 8)
            f_vec.setBold(True)
            painter.setFont(f_vec)
            for code, vname, vx, vy, contrib in self._vectors:
                tip = _map_pt(vx * vec_scale, vy * vec_scale)
                dx = tip.x() - origin.x()
                dy = tip.y() - origin.y()
                seg_len = math.hypot(dx, dy)
                if seg_len < 4.0:
                    continue
                painter.setPen(arr_pen)
                painter.drawLine(origin, tip)

                # Arrowhead
                ang = math.atan2(dy, dx)
                ah = 7.0
                p_left = QtCore.QPointF(
                    tip.x() - ah * math.cos(ang - 0.45),
                    tip.y() - ah * math.sin(ang - 0.45),
                )
                p_right = QtCore.QPointF(
                    tip.x() - ah * math.cos(ang + 0.45),
                    tip.y() - ah * math.sin(ang + 0.45),
                )
                painter.setBrush(QtGui.QBrush(arrow_col))
                painter.drawPolygon(QtGui.QPolygonF([tip, p_left, p_right]))

                ux, uy = dx / seg_len, dy / seg_len
                lbl_pt = QtCore.QPointF(tip.x() + ux * 10.0, tip.y() + uy * 9.0)
                painter.setPen(QtGui.QPen(arrow_col, 1.0))
                painter.drawText(
                    QtCore.QRectF(lbl_pt.x() - 34, lbl_pt.y() - 9, 68, 18),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                    code,
                )
                hover_list.append(
                    _HoverTarget(
                        x_px=tip.x(),
                        y_px=tip.y(),
                        radius_px=11.0,
                        tooltip=f"{code} — {vname}\n({vx:+.3f}, {vy:+.3f}) · {contrib:.1f}%",
                    )
                )

        # Sample points & optional sample ID labels
        f_lbl = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_lbl)
        outline_col = QtGui.QColor("#090E1A" if dark_mode else "#FFFFFF")
        for g_idx, g_name in enumerate(unique_groups):
            col = QtGui.QColor(_GROUP_PALETTE[g_idx % len(_GROUP_PALETTE)])
            for i in group_to_indices[g_name]:
                sp = _map_pt(float(xs[i]), float(ys[i]))
                painter.setPen(QtGui.QPen(outline_col, 1.3))
                painter.setBrush(QtGui.QBrush(col))
                _draw_group_marker(painter, sp, 5.2, g_idx)

                sid = self._sample_ids[i]
                if self._show_labels and len(self._sample_ids) <= 60:
                    painter.setPen(QtGui.QPen(text_col, 1.0))
                    painter.drawText(
                        QtCore.QPointF(sp.x() + 7.0, sp.y() - 5.0),
                        sid,
                    )
                hover_list.append(
                    _HoverTarget(
                        x_px=sp.x(),
                        y_px=sp.y(),
                        radius_px=9.0,
                        tooltip=f"{sid} [{g_name}]\n{self._x_label.split()[0]}: {xs[i]:+.3f}\n{self._y_label.split()[0]}: {ys[i]:+.3f}",
                    )
                )

        self._hover_targets = hover_list

        # Plot frame & Axis Titles
        painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
        painter.setPen(QtGui.QPen(axis_col, 1.25))
        painter.drawRect(ml, mt, pw, ph)

        f_ax = QtGui.QFont("Sans Serif", 9)
        f_ax.setBold(True)
        painter.setFont(f_ax)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, height - 22, pw, 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            self._x_label,
        )

        painter.save()
        painter.translate(16, mt + ph / 2.0)
        painter.rotate(-90.0)
        painter.drawText(
            QtCore.QRectF(-ph / 2.0, -10, ph, 20),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            self._y_label,
        )
        painter.restore()

        # Right-hand Group Legend (never overlaps data!)
        if len(unique_groups) > 1:
            lx0 = ml + pw + 12
            ly0 = mt + 4
            f_leg_hdr = QtGui.QFont("Sans Serif", 8)
            f_leg_hdr.setBold(True)
            painter.setFont(f_leg_hdr)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(QtCore.QPointF(lx0, ly0 + 10), tr("mv.col_group"))

            f_leg = QtGui.QFont("Sans Serif", 8)
            painter.setFont(f_leg)
            for g_idx, g_name in enumerate(unique_groups[:14]):
                cy = ly0 + 26 + g_idx * 20
                if cy > mt + ph - 6:
                    break
                col = QtGui.QColor(_GROUP_PALETTE[g_idx % len(_GROUP_PALETTE)])
                painter.setPen(QtGui.QPen(outline_col, 1.1))
                painter.setBrush(QtGui.QBrush(col))
                _draw_group_marker(painter, QtCore.QPointF(lx0 + 7, cy), 4.5, g_idx)
                painter.setPen(QtGui.QPen(text_col, 1.0))
                cnt = len(group_to_indices[g_name])
                disp = g_name if len(g_name) <= 14 else f"{g_name[:13]}…"
                painter.drawText(QtCore.QPointF(lx0 + 18, cy + 4), f"{disp} ({cnt})")


class DendrogramHeatmapWidget(_ExportablePlotWidget):
    """Coupled UPGMA Dendrogram + Reordered Dissimilarity Heatmap with colorbar and cell tooltips."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(580, 390)
        self._upgma: UpgmaResult | None = None
        self._title: str = ""
        self._empty_msg: str = ""
        self._hm_rect: QtCore.QRectF = QtCore.QRectF()

    def clear_plot(self, empty_message: str) -> None:
        self._upgma = None
        self._empty_msg = empty_message
        self._hm_rect = QtCore.QRectF()
        self.update()

    def set_upgma_data(self, upgma: UpgmaResult, *, title: str = "") -> None:
        self._upgma = upgma
        self._title = title
        self.update()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event.position() if hasattr(event, "position") else QtCore.QPointF(event.pos())
        if self._upgma is not None and self._hm_rect.contains(pos):
            ord_ids = self._upgma.ordered_sample_ids
            ord_grps = self._upgma.ordered_groups
            ord_d = self._upgma.ordered_dissimilarity
            n = len(ord_ids)
            if n > 0:
                c = min(n - 1, max(0, int((pos.x() - self._hm_rect.left()) / max(1e-6, self._hm_rect.width() / n))))
                r = min(n - 1, max(0, int((pos.y() - self._hm_rect.top()) / max(1e-6, self._hm_rect.height() / n))))
                tip = (
                    f"{ord_ids[r]} [{ord_grps[r]}]  ×  {ord_ids[c]} [{ord_grps[c]}]\n"
                    f"{self._upgma.distance_method}: {ord_d[r, c]:.4f}"
                )
                gpos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
                QtWidgets.QToolTip.showText(gpos, tip, self)
                super().mouseMoveEvent(event)
                return
        QtWidgets.QToolTip.hideText()
        super().mouseMoveEvent(event)

    def render_scene(
        self,
        painter: QtGui.QPainter,
        width: int,
        height: int,
        *,
        dark_mode: bool,
    ) -> None:
        bg_col = QtGui.QColor("#0F172A" if dark_mode else "#FFFFFF")
        panel_col = QtGui.QColor("#141E30" if dark_mode else "#F8FAFC")
        text_col = QtGui.QColor("#E2E8F0" if dark_mode else "#0F172A")
        muted_col = QtGui.QColor("#94A3B8" if dark_mode else "#475569")
        tree_col = QtGui.QColor("#38BDF8" if dark_mode else "#0284C7")
        border_col = QtGui.QColor("#334155" if dark_mode else "#CBD5E1")

        painter.fillRect(0, 0, width, height, bg_col)

        if self._upgma is None or len(self._upgma.sample_ids) < 2:
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.setFont(QtGui.QFont("Sans Serif", 10))
            painter.drawText(
                QtCore.QRect(24, 24, max(40, width - 48), max(40, height - 48)),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter")
                | qenum(QtCore.Qt, "TextFlag", "TextWordWrap"),
                self._empty_msg or tr("mv.empty_hint"),
            )
            return

        u = self._upgma
        ord_ids = u.ordered_sample_ids
        ord_grps = u.ordered_groups
        ord_d = u.ordered_dissimilarity
        n = len(ord_ids)

        unique_groups: list[str] = []
        for g in u.groups:
            lbl = g.strip() or "—"
            if lbl not in unique_groups:
                unique_groups.append(lbl)

        # Title & Cophenetic r badge
        f_title = QtGui.QFont("Sans Serif", 10)
        f_title.setBold(True)
        painter.setFont(f_title)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        hdr = f"{self._title}   ·   UPGMA r = {u.cophenetic_correlation:.3f}"
        painter.drawText(
            QtCore.QRect(18, 8, width - 36, 22),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            hdr,
        )

        mt = 40
        mb = 68
        avail_h = max(90, height - mt - mb)
        tree_left = 20
        tree_w = max(110, int(width * 0.25))
        lbl_w = 104
        cbar_space = 58
        hm_left = tree_left + tree_w + lbl_w
        avail_hm_w = max(90, width - hm_left - cbar_space - 16)
        side = float(min(avail_h, avail_hm_w))

        cell_h = side / n
        cell_w = side / n
        hm_top = float(mt) + (avail_h - side) * 0.5
        self._hm_rect = QtCore.QRectF(float(hm_left), hm_top, side, side)

        # 1. UPGMA Dendrogram (root at left = max_d, leaves at right = 0.0)
        painter.fillRect(QtCore.QRectF(tree_left, hm_top, tree_w, side), panel_col)
        max_d = max(u.max_distance * 1.05, 1e-6)

        def _tree_x(dist_val: float) -> float:
            ratio = max(0.0, min(1.0, dist_val / max_d))
            return float(tree_left + tree_w) - ratio * (tree_w - 10.0)

        def _tree_y(leaf_coord: float) -> float:
            return hm_top + leaf_coord * cell_h

        painter.setPen(QtGui.QPen(tree_col, 1.75))
        for seg in u.segments:
            xm = _tree_x(seg.x_merge)
            xl = _tree_x(seg.x_left)
            xr = _tree_x(seg.x_right)
            yl = _tree_y(seg.y_left)
            yr = _tree_y(seg.y_right)
            painter.drawLine(QtCore.QPointF(xl, yl), QtCore.QPointF(xm, yl))
            painter.drawLine(QtCore.QPointF(xr, yr), QtCore.QPointF(xm, yr))
            painter.drawLine(QtCore.QPointF(xm, yl), QtCore.QPointF(xm, yr))

        # Dendrogram distance axis at bottom
        ax_y = hm_top + side + 6.0
        painter.setPen(QtGui.QPen(muted_col, 1.1))
        painter.drawLine(QtCore.QPointF(_tree_x(max_d), ax_y), QtCore.QPointF(_tree_x(0.0), ax_y))
        f_small = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_small)
        for frac in (0.0, 0.5, 1.0):
            dv = u.max_distance * frac
            tx = _tree_x(dv)
            painter.drawLine(QtCore.QPointF(tx, ax_y), QtCore.QPointF(tx, ax_y + 4.0))
            painter.drawText(
                QtCore.QRectF(tx - 20, ax_y + 5.0, 40, 15),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                f"{dv:.2f}",
            )

        # 2. Row labels + group color pills between dendrogram and heatmap
        f_lbl = QtGui.QFont("Sans Serif", 8 if n <= 24 else 7)
        painter.setFont(f_lbl)
        for r_idx, (sid, grp) in enumerate(zip(ord_ids, ord_grps)):
            ry = hm_top + r_idx * cell_h
            g_clean = grp.strip() or "—"
            g_col = QtGui.QColor(_GROUP_PALETTE[unique_groups.index(g_clean) % len(_GROUP_PALETTE)])
            pill_y = ry + cell_h * 0.5
            painter.setPen(qenum(QtCore.Qt, "PenStyle", "NoPen"))
            painter.setBrush(QtGui.QBrush(g_col))
            painter.drawEllipse(QtCore.QPointF(tree_left + tree_w + 8.0, pill_y), 3.6, 3.6)

            if n <= 40:
                painter.setPen(QtGui.QPen(text_col, 1.0))
                disp = sid if len(sid) <= 13 else f"{sid[:12]}…"
                painter.drawText(
                    QtCore.QRectF(tree_left + tree_w + 15.0, ry, lbl_w - 18.0, cell_h),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                    disp,
                )

        # 3. Reordered N x N Dissimilarity Heatmap
        val_max = max(
            1.0 if u.distance_method in ("bray_curtis", "jaccard", "jaccard_binary") else float(np.max(ord_d)),
            1e-6,
        )
        cell_pen = QtGui.QPen(bg_col, 0.7) if n <= 30 else QtGui.QPen(qenum(QtCore.Qt, "PenStyle", "NoPen"))
        f_cell = QtGui.QFont("Sans Serif", 7)
        painter.setFont(f_cell)
        for r in range(n):
            for c in range(n):
                val = float(ord_d[r, c])
                c_fill = _dissimilarity_color(val, val_max, dark_mode=dark_mode)
                rx = float(hm_left) + c * cell_w
                ry = hm_top + r * cell_h
                rect = QtCore.QRectF(rx, ry, cell_w, cell_h)
                painter.setPen(cell_pen)
                painter.setBrush(QtGui.QBrush(c_fill))
                painter.drawRect(rect)
                if n <= 12 and cell_w >= 26:
                    lum = 0.299 * c_fill.red() + 0.587 * c_fill.green() + 0.114 * c_fill.blue()
                    painter.setPen(QtGui.QPen(QtGui.QColor("#0F172A" if lum > 145 else "#F8FAFC"), 1.0))
                    painter.drawText(
                        rect,
                        qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                        f"{val:.2f}",
                    )

        painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
        painter.setPen(QtGui.QPen(border_col, 1.2))
        painter.drawRect(self._hm_rect)

        # Rotated bottom column labels
        if n <= 35:
            painter.setFont(f_lbl)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            for c_idx, sid in enumerate(ord_ids):
                cx = float(hm_left) + (c_idx + 0.5) * cell_w
                painter.save()
                painter.translate(cx, hm_top + side + 6.0)
                painter.rotate(45.0)
                disp = sid if len(sid) <= 11 else f"{sid[:10]}…"
                painter.drawText(QtCore.QPointF(0.0, 4.0), disp)
                painter.restore()

        # 4. Continuous Colorbar on the right
        cb_x = float(hm_left) + side + 14.0
        cb_w = 13.0
        steps = 40
        step_h = side / steps
        painter.setPen(qenum(QtCore.Qt, "PenStyle", "NoPen"))
        for s_i in range(steps):
            frac = 1.0 - (s_i + 0.5) / steps
            painter.setBrush(QtGui.QBrush(_dissimilarity_color(frac * val_max, val_max, dark_mode=dark_mode)))
            painter.drawRect(QtCore.QRectF(cb_x, hm_top + s_i * step_h, cb_w, step_h + 0.8))

        painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
        painter.setPen(QtGui.QPen(border_col, 1.0))
        painter.drawRect(QtCore.QRectF(cb_x, hm_top, cb_w, side))

        painter.setFont(f_small)
        painter.setPen(QtGui.QPen(muted_col, 1.0))
        for frac in (0.0, 0.5, 1.0):
            cy = hm_top + side - frac * side
            painter.drawText(QtCore.QPointF(cb_x + cb_w + 4.0, cy + 4.0), f"{frac * val_max:.2f}")


class ScreePlotWidget(_ExportablePlotWidget):
    """Eigenvalue explained-variance bar chart + cumulative variance curve."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(520, 215)
        self._axis_labels: list[str] = []
        self._explained_pct: list[float] = []
        self._cumulative_pct: list[float] = []
        self._title: str = ""

    def clear_plot(self) -> None:
        self._axis_labels = []
        self._explained_pct = []
        self._cumulative_pct = []
        self.update()

    def set_variance_data(
        self,
        axis_labels: Sequence[str],
        explained_pct: Sequence[float],
        cumulative_pct: Sequence[float],
        *,
        title: str = "",
    ) -> None:
        max_bars = 12
        self._axis_labels = list(axis_labels[:max_bars])
        self._explained_pct = [float(v) for v in explained_pct[:max_bars]]
        self._cumulative_pct = [float(v) for v in cumulative_pct[:max_bars]]
        self._title = title
        self.update()

    def render_scene(
        self,
        painter: QtGui.QPainter,
        width: int,
        height: int,
        *,
        dark_mode: bool,
    ) -> None:
        bg_col = QtGui.QColor("#0F172A" if dark_mode else "#FFFFFF")
        panel_col = QtGui.QColor("#141E30" if dark_mode else "#F8FAFC")
        text_col = QtGui.QColor("#E2E8F0" if dark_mode else "#0F172A")
        muted_col = QtGui.QColor("#94A3B8" if dark_mode else "#475569")
        bar_col = QtGui.QColor("#38BDF8" if dark_mode else "#0284C7")
        line_col = QtGui.QColor("#34D399" if dark_mode else "#059669")
        grid_col = QtGui.QColor(148, 163, 184, 38 if dark_mode else 65)

        painter.fillRect(0, 0, width, height, bg_col)
        if not self._explained_pct:
            return

        ml, mr, mt, mb = 52, 20, 32, 34
        pw = max(60, width - ml - mr)
        ph = max(60, height - mt - mb)
        painter.fillRect(ml, mt, pw, ph, panel_col)

        f_title = QtGui.QFont("Sans Serif", 9)
        f_title.setBold(True)
        painter.setFont(f_title)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, 6, pw, 20),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            self._title,
        )

        f_tick = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_tick)
        for pct in (0.0, 25.0, 50.0, 75.0, 100.0):
            py = mt + ph - (pct / 100.0) * ph
            painter.setPen(QtGui.QPen(grid_col, 1.0))
            painter.drawLine(ml, int(py), ml + pw, int(py))
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRect(4, int(py) - 8, ml - 8, 16),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignRight") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                f"{int(pct)}%",
            )

        k = len(self._explained_pct)
        slot_w = pw / max(1, k)
        bar_w = min(44.0, slot_w * 0.56)
        cum_pts: list[QtCore.QPointF] = []

        for i in range(k):
            cx = ml + (i + 0.5) * slot_w
            bh = max(1.0, (self._explained_pct[i] / 100.0) * ph)
            by = mt + ph - bh
            painter.setPen(qenum(QtCore.Qt, "PenStyle", "NoPen"))
            painter.setBrush(QtGui.QBrush(bar_col))
            painter.drawRoundedRect(QtCore.QRectF(cx - bar_w * 0.5, by, bar_w, bh), 2.5, 2.5)

            painter.setPen(QtGui.QPen(text_col, 1.0))
            painter.drawText(
                QtCore.QRectF(cx - slot_w * 0.5, mt + ph + 4, slot_w, 18),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                self._axis_labels[i],
            )
            painter.drawText(
                QtCore.QRectF(cx - 24, max(mt, by - 16), 48, 15),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                f"{self._explained_pct[i]:.1f}%",
            )
            cy_cum = mt + ph - (min(100.0, self._cumulative_pct[i]) / 100.0) * ph
            cum_pts.append(QtCore.QPointF(cx, cy_cum))

        painter.setPen(QtGui.QPen(line_col, 2.0))
        for i in range(len(cum_pts) - 1):
            painter.drawLine(cum_pts[i], cum_pts[i + 1])
        painter.setBrush(QtGui.QBrush(line_col))
        for pt in cum_pts:
            painter.drawEllipse(pt, 3.2, 3.2)


class MultivariateAnalysisDialog(QtWidgets.QDialog):
    """Multi-file / multi-folder Multivariate Ecological Analysis Dialog (PCA, PCoA, UPGMA & Heatmap)."""

    def __init__(
        self,
        catalog: TaxonomyCatalog,
        *,
        initial_annotations: Sequence[QuadratAnnotation] | None = None,
        initial_paths: Sequence[str | Path] | None = None,
        theme_name: str = "dark",
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._dark_mode = theme_name != "light"
        self._samples: list[MultivariateSample] = []
        self._excluded_codes: set[str] = set()
        self._report: MultivariateSuiteReport | None = None
        self._syncing_table: bool = False
        self._syncing_loadings: bool = False

        self.setWindowTitle(tr("mv.title"))
        self.resize(1180, 740)
        self._build_ui()

        if initial_annotations:
            seeded = samples_from_annotations(
                initial_annotations,
                source_paths=initial_paths,
                group_by="folder",
                default_group=tr("mv.default_group"),
            )
            self._samples.extend(seeded)
        elif initial_paths:
            self._samples.extend(load_multivariate_samples(initial_paths, group_by="folder"))

        if self._samples:
            self._catalog = discover_and_merge_taxonomy(
                self._catalog,
                self._samples,
                extra_paths=initial_paths or (),
            )

        self._refresh_samples_table()
        self.recompute()

    @property
    def samples(self) -> list[MultivariateSample]:
        return list(self._samples)

    @property
    def report(self) -> MultivariateSuiteReport | None:
        return self._report

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        splitter = QtWidgets.QSplitter(qenum(QtCore.Qt, "Orientation", "Horizontal"), self)

        # ================= LEFT PANEL: Sample & Multi-Folder Selector =================
        left_box = QtWidgets.QGroupBox(tr("mv.samples_group"))
        left_lay = QtWidgets.QVBoxLayout(left_box)
        left_lay.setSpacing(6)

        row_add = QtWidgets.QHBoxLayout()
        self._btn_add_files = QtWidgets.QPushButton(tr("mv.add_files"))
        self._btn_add_files.clicked.connect(self._on_add_files_clicked)
        self._btn_add_folder = QtWidgets.QPushButton(tr("mv.add_folder"))
        self._btn_add_folder.clicked.connect(self._on_add_folder_clicked)
        self._btn_add_csv = QtWidgets.QPushButton(tr("mv.add_csv"))
        self._btn_add_csv.clicked.connect(self._on_add_csv_clicked)
        self._btn_load_codes = QtWidgets.QPushButton(tr("mv.load_codes"))
        self._btn_load_codes.setToolTip(tr("mv.load_codes_tip"))
        self._btn_load_codes.clicked.connect(self._on_load_codes_clicked)
        row_add.addWidget(self._btn_add_files)
        row_add.addWidget(self._btn_add_folder)
        row_add.addWidget(self._btn_add_csv)
        row_add.addWidget(self._btn_load_codes)
        left_lay.addLayout(row_add)

        row_grp = QtWidgets.QHBoxLayout()
        row_grp.addWidget(QtWidgets.QLabel(tr("mv.group_by")))
        self._cmb_group_by = QtWidgets.QComboBox()
        self._cmb_group_by.addItem(tr("mv.group_folder"), "folder")
        self._cmb_group_by.addItem(tr("mv.group_site"), "site")
        self._cmb_group_by.addItem(tr("mv.group_transect"), "transect")
        self._cmb_group_by.addItem(tr("mv.group_timepoint"), "timepoint")
        self._cmb_group_by.addItem(tr("mv.group_manual"), "manual")
        self._cmb_group_by.currentIndexChanged.connect(self._on_group_by_changed)
        row_grp.addWidget(self._cmb_group_by, 1)
        left_lay.addLayout(row_grp)

        self._tbl_samples = QtWidgets.QTableWidget(0, 3)
        self._tbl_samples.verticalHeader().setVisible(False)
        self._tbl_samples.setHorizontalHeaderLabels(
            [tr("mv.col_sample"), tr("mv.col_group"), tr("mv.col_points")]
        )
        stretch = qenum(QtWidgets.QHeaderView, "ResizeMode", "Stretch")
        resize_contents = qenum(QtWidgets.QHeaderView, "ResizeMode", "ResizeToContents")
        self._tbl_samples.horizontalHeader().setSectionResizeMode(0, stretch)
        self._tbl_samples.horizontalHeader().setSectionResizeMode(1, stretch)
        self._tbl_samples.horizontalHeader().setSectionResizeMode(2, resize_contents)
        self._tbl_samples.itemChanged.connect(self._on_sample_item_changed)
        left_lay.addWidget(self._tbl_samples, 1)

        row_sel = QtWidgets.QHBoxLayout()
        btn_all = QtWidgets.QPushButton(tr("mv.select_all"))
        btn_all.clicked.connect(lambda: self._set_all_samples_enabled(True))
        btn_none = QtWidgets.QPushButton(tr("mv.select_none"))
        btn_none.clicked.connect(lambda: self._set_all_samples_enabled(False))
        btn_rem = QtWidgets.QPushButton(tr("mv.remove_selected"))
        btn_rem.clicked.connect(self._remove_selected_sample_rows)
        btn_clr = QtWidgets.QPushButton(tr("mv.clear_samples"))
        btn_clr.clicked.connect(self.clear_samples)
        row_sel.addWidget(btn_all)
        row_sel.addWidget(btn_none)
        row_sel.addWidget(btn_rem)
        row_sel.addWidget(btn_clr)
        left_lay.addLayout(row_sel)

        splitter.addWidget(left_box)

        # ================= RIGHT PANEL: Ecological Settings, Plots & Tables =================
        right_panel = QtWidgets.QWidget()
        right_lay = QtWidgets.QVBoxLayout(right_panel)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(6)

        params_grid = QtWidgets.QGridLayout()
        params_grid.setSpacing(6)

        self._cmb_domain = QtWidgets.QComboBox()
        self._cmb_domain.addItem(tr("mv.domain_biotic"), "biotic")
        self._cmb_domain.addItem(tr("mv.domain_valid"), "valid_bottom")

        self._cmb_level = QtWidgets.QComboBox()
        self._cmb_level.addItem(tr("mv.level_sub"), "subcategory")
        self._cmb_level.addItem(tr("mv.level_major"), "major")

        self._cmb_metric = QtWidgets.QComboBox()
        self._cmb_metric.addItem(tr("mv.metric_pct_valid"), "pct_valid")
        self._cmb_metric.addItem(tr("mv.metric_pct_biotic"), "pct_biotic")
        self._cmb_metric.addItem(tr("mv.metric_count"), "count")
        self._cmb_metric.addItem(tr("mv.metric_area"), "area_cm2")

        self._cmb_axes = QtWidgets.QComboBox()
        self._cmb_axes.addItem("1 vs 2", (0, 1))
        self._cmb_axes.addItem("1 vs 3", (0, 2))
        self._cmb_axes.addItem("2 vs 3", (1, 2))

        self._cmb_transform = QtWidgets.QComboBox()
        self._cmb_transform.addItem(tr("mv.transf_hellinger"), "hellinger")
        self._cmb_transform.addItem(tr("mv.transf_raw"), "raw")
        self._cmb_transform.addItem(tr("mv.transf_log1p"), "log1p")
        self._cmb_transform.addItem(tr("mv.transf_zscore"), "zscore")

        self._cmb_distance = QtWidgets.QComboBox()
        self._cmb_distance.addItem("Bray-Curtis", "bray_curtis")
        self._cmb_distance.addItem("Jaccard (Ružička)", "jaccard")
        self._cmb_distance.addItem(tr("mv.dist_jaccard_pa"), "jaccard_binary")
        self._cmb_distance.addItem("Hellinger", "hellinger")
        self._cmb_distance.addItem(tr("mv.dist_euclidean"), "euclidean")

        self._chk_vectors = QtWidgets.QCheckBox(tr("mv.show_vectors"))
        self._chk_vectors.setChecked(True)
        self._spn_top_n = QtWidgets.QSpinBox()
        self._spn_top_n.setRange(1, 30)
        self._spn_top_n.setValue(8)
        self._spn_top_n.setToolTip(tr("mv.top_vectors_tip"))

        self._chk_hulls = QtWidgets.QCheckBox(tr("mv.show_hulls"))
        self._chk_hulls.setChecked(True)
        self._chk_labels = QtWidgets.QCheckBox(tr("mv.show_labels"))
        self._chk_labels.setChecked(True)

        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_domain")), 0, 0)
        params_grid.addWidget(self._cmb_domain, 0, 1)
        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_level")), 0, 2)
        params_grid.addWidget(self._cmb_level, 0, 3)
        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_metric")), 0, 4)
        params_grid.addWidget(self._cmb_metric, 0, 5)
        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_axes")), 0, 6)
        params_grid.addWidget(self._cmb_axes, 0, 7)

        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_pca_transf")), 1, 0)
        params_grid.addWidget(self._cmb_transform, 1, 1)
        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_distance")), 1, 2)
        params_grid.addWidget(self._cmb_distance, 1, 3)

        toggles_lay = QtWidgets.QHBoxLayout()
        toggles_lay.setContentsMargins(0, 0, 0, 0)
        toggles_lay.addWidget(self._chk_vectors)
        toggles_lay.addWidget(self._spn_top_n)
        toggles_lay.addWidget(self._chk_hulls)
        toggles_lay.addWidget(self._chk_labels)
        toggles_lay.addStretch(1)
        params_grid.addLayout(toggles_lay, 1, 4, 1, 4)

        for cmb in (self._cmb_domain, self._cmb_level, self._cmb_metric, self._cmb_transform, self._cmb_distance):
            cmb.currentIndexChanged.connect(lambda _idx: self.recompute())
        self._cmb_axes.currentIndexChanged.connect(lambda _idx: self._refresh_visuals_only())
        self._chk_vectors.toggled.connect(lambda _v: self._refresh_visuals_only())
        self._spn_top_n.valueChanged.connect(lambda _v: self._refresh_visuals_only())
        self._chk_hulls.toggled.connect(lambda _v: self._refresh_visuals_only())
        self._chk_labels.toggled.connect(lambda _v: self._refresh_visuals_only())

        right_lay.addLayout(params_grid)

        self._lbl_kpi = QtWidgets.QLabel("—")
        self._lbl_kpi.setStyleSheet(
            "background-color: #1D3557; color: #FFFFFF; font-weight: bold; padding: 8px; border-radius: 4px;"
        )
        right_lay.addWidget(self._lbl_kpi)

        self._tabs = QtWidgets.QTabWidget()
        self._tabs.setElideMode(qenum(QtCore.Qt, "TextElideMode", "ElideNone"))
        self._tabs.tabBar().setStyleSheet("QTabBar::tab { padding: 5px 14px; }")
        self._pca_plot = OrdinationBiplotWidget(self)
        self._pca_plot.set_dark_mode(self._dark_mode)
        self._pcoa_plot = OrdinationBiplotWidget(self)
        self._pcoa_plot.set_dark_mode(self._dark_mode)
        self._cluster_plot = DendrogramHeatmapWidget(self)
        self._cluster_plot.set_dark_mode(self._dark_mode)

        var_page = QtWidgets.QWidget()
        var_lay = QtWidgets.QVBoxLayout(var_page)
        self._scree_plot = ScreePlotWidget(var_page)
        self._scree_plot.set_dark_mode(self._dark_mode)
        var_lay.addWidget(self._scree_plot, 1)

        tables_tabs = QtWidgets.QTabWidget(var_page)
        self._tbl_scores = QtWidgets.QTableWidget()
        self._tbl_loadings = QtWidgets.QTableWidget()
        self._tbl_loadings.itemChanged.connect(self._on_loading_item_changed)
        tables_tabs.addTab(self._tbl_scores, tr("mv.subtab_scores"))
        tables_tabs.addTab(self._tbl_loadings, tr("mv.subtab_loadings"))
        var_lay.addWidget(tables_tabs, 1)

        self._tabs.addTab(self._pca_plot, tr("mv.tab_pca"))
        self._tabs.addTab(self._pcoa_plot, tr("mv.tab_pcoa"))
        self._tabs.addTab(self._cluster_plot, tr("mv.tab_cluster"))
        self._tabs.addTab(var_page, tr("mv.tab_variance"))
        right_lay.addWidget(self._tabs, 1)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 820])
        root.addWidget(splitter, 1)

        # ================= BOTTOM BAR: Exports =================
        bottom = QtWidgets.QHBoxLayout()
        self._btn_export_fig = QtWidgets.QPushButton(tr("mv.export_plot"))
        self._btn_export_fig.setEnabled(False)
        self._btn_export_fig.clicked.connect(self._on_export_plot_clicked)

        self._btn_export_ods = QtWidgets.QPushButton(tr("mv.export_ods"))
        self._btn_export_ods.setEnabled(False)
        self._btn_export_ods.clicked.connect(self._on_export_ods_clicked)

        self._btn_export_csv = QtWidgets.QPushButton(tr("mv.export_csv"))
        self._btn_export_csv.setEnabled(False)
        self._btn_export_csv.clicked.connect(self._on_export_csv_clicked)

        btn_close = QtWidgets.QPushButton(tr("mv.close"))
        btn_close.setDefault(True)
        btn_close.clicked.connect(self.accept)

        bottom.addWidget(self._btn_export_fig)
        bottom.addWidget(self._btn_export_ods)
        bottom.addWidget(self._btn_export_csv)
        bottom.addStretch(1)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    def add_paths(self, paths: Sequence[str | Path]) -> int:
        """Load and append files/folders/CSV matrices into the sample table and recompute."""
        mode = str(self._cmb_group_by.currentData())
        grp_mode = "folder" if mode == "manual" else mode
        loaded = load_multivariate_samples(paths, group_by=grp_mode)
        if not loaded:
            return 0
        existing_sources = {s.source_path for s in self._samples if s.source_path and s.csv_values is None}
        added = 0
        for s in loaded:
            if s.csv_values is None and s.source_path and s.source_path in existing_sources:
                continue
            self._samples.append(s)
            if s.source_path and s.csv_values is None:
                existing_sources.add(s.source_path)
            added += 1
        ensure_unique_sample_ids(self._samples)
        self._catalog = discover_and_merge_taxonomy(self._catalog, self._samples, extra_paths=paths)
        self._refresh_samples_table()
        self.recompute()
        return added

    def load_taxonomy_file(self, path: str | Path) -> None:
        """Explicitly load/merge a CPCe `.txt` or `.lqcodes.json` codefile for accurate 3-domain filtering."""
        cat = load_taxonomy(path)
        self._catalog = discover_and_merge_taxonomy(cat, self._samples, extra_paths=[path])
        self._excluded_codes.clear()
        self._refresh_samples_table()
        self.recompute()

    def clear_samples(self) -> None:
        self._samples.clear()
        self._refresh_samples_table()
        self.recompute()

    def _refresh_samples_table(self) -> None:
        self._syncing_table = True
        try:
            self._tbl_samples.setRowCount(len(self._samples))
            checked_flag = qenum(QtCore.Qt, "CheckState", "Checked")
            unchecked_flag = qenum(QtCore.Qt, "CheckState", "Unchecked")
            editable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsEditable")
            checkable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsUserCheckable")
            enabled_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsEnabled")
            selectable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsSelectable")

            for r, s in enumerate(self._samples):
                it_id = QtWidgets.QTableWidgetItem(s.sample_id)
                it_id.setFlags(enabled_flag | selectable_flag | checkable_flag)
                it_id.setCheckState(checked_flag if s.enabled else unchecked_flag)
                if s.source_path:
                    it_id.setToolTip(s.source_path)

                it_grp = QtWidgets.QTableWidgetItem(s.group)
                it_grp.setFlags(enabled_flag | selectable_flag | editable_flag)

                it_pts = QtWidgets.QTableWidgetItem(str(s.valid_point_count(self._catalog)))
                it_pts.setFlags(enabled_flag | selectable_flag)

                self._tbl_samples.setItem(r, 0, it_id)
                self._tbl_samples.setItem(r, 1, it_grp)
                self._tbl_samples.setItem(r, 2, it_pts)
        finally:
            self._syncing_table = False

    def _on_sample_item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._syncing_table:
            return
        r = item.row()
        if not (0 <= r < len(self._samples)):
            return
        checked_flag = qenum(QtCore.Qt, "CheckState", "Checked")
        if item.column() == 0:
            self._samples[r].enabled = item.checkState() == checked_flag
            self.recompute()
        elif item.column() == 1:
            self._samples[r].group = item.text().strip()
            self._cmb_group_by.blockSignals(True)
            manual_idx = self._cmb_group_by.findData("manual")
            if manual_idx >= 0:
                self._cmb_group_by.setCurrentIndex(manual_idx)
            self._cmb_group_by.blockSignals(False)
            self.recompute()

    def _on_group_by_changed(self, _idx: int) -> None:
        mode = str(self._cmb_group_by.currentData())
        if mode == "manual":
            return
        apply_sample_grouping(self._samples, mode)
        self._refresh_samples_table()
        self.recompute()

    def _set_all_samples_enabled(self, enabled: bool) -> None:
        for s in self._samples:
            s.enabled = enabled
        self._refresh_samples_table()
        self.recompute()

    def _remove_selected_sample_rows(self) -> None:
        rows = sorted({idx.row() for idx in self._tbl_samples.selectedIndexes()}, reverse=True)
        if not rows:
            return
        for r in rows:
            if 0 <= r < len(self._samples):
                self._samples.pop(r)
        self._refresh_samples_table()
        self.recompute()

    def _on_add_files_clicked(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            tr("mv.dlg_pick_files"),
            str(Path.home()),
            "LibreQuad & CPCe (*.lquad.json *.cpc *.json *.lqproj *.jpg *.jpeg *.png *.tif *.tiff);;All Files (*)",
        )
        if chosen:
            self.add_paths(chosen)

    def _on_add_folder_clicked(self) -> None:
        chosen = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            tr("mv.dlg_pick_folder"),
            str(Path.home()),
        )
        if chosen:
            self.add_paths([chosen])

    def _on_add_csv_clicked(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            tr("mv.dlg_pick_csv"),
            str(Path.home()),
            "CSV Matrix (*.csv);;All Files (*)",
        )
        if chosen:
            self.add_paths(chosen)

    def _on_load_codes_clicked(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            tr("menu.load_taxonomy"),
            str(Path.home()),
            "CPCe & LibreQuad Codes (*.txt *.lqcodes.json *.json);;All Files (*)",
        )
        if chosen:
            self.load_taxonomy_file(chosen)

    def recompute(self) -> MultivariateSuiteReport | None:
        """Rebuild matrix and run PCA, Dissimilarity, PCoA, and UPGMA across checked samples."""
        domain_scope = str(self._cmb_domain.currentData())
        tax_level = str(self._cmb_level.currentData())
        metric = str(self._cmb_metric.currentData())
        pca_transf = str(self._cmb_transform.currentData())
        dist_method = str(self._cmb_distance.currentData())

        try:
            rep = run_multivariate_suite(
                self._samples,
                self._catalog,
                domain_scope=domain_scope,
                tax_level=tax_level,
                metric=metric,
                pca_transform=pca_transf,
                dissimilarity_method=dist_method,
                excluded_codes=self._excluded_codes,
            )
        except ValueError:
            self._report = None
            msg = tr("mv.empty_hint")
            self._lbl_kpi.setText(msg)
            self._pca_plot.clear_plot(msg)
            self._pcoa_plot.clear_plot(msg)
            self._cluster_plot.clear_plot(msg)
            self._scree_plot.clear_plot()
            self._tbl_scores.setRowCount(0)
            self._tbl_loadings.setRowCount(0)
            self._btn_export_fig.setEnabled(False)
            self._btn_export_ods.setEnabled(False)
            self._btn_export_csv.setEnabled(False)
            return None

        self._report = rep
        self._btn_export_fig.setEnabled(True)
        self._btn_export_ods.setEnabled(True)
        self._btn_export_csv.setEnabled(True)
        self._refresh_visuals_only()
        self._populate_tables()
        return rep

    def _refresh_visuals_only(self) -> None:
        if self._report is None:
            return
        rep = self._report
        ax, ay = self._cmb_axes.currentData()
        top_n = int(self._spn_top_n.value())
        show_vec = self._chk_vectors.isChecked()
        show_hulls = self._chk_hulls.isChecked()
        show_lbl = self._chk_labels.isChecked()

        pca_12 = float(rep.pca.cumulative_variance_pct[min(1, rep.pca.n_axes - 1)])
        pcoa_12 = float(rep.pcoa.cumulative_variance_pct[min(1, len(rep.pcoa.cumulative_variance_pct) - 1)])
        self._lbl_kpi.setText(
            tr(
                "mv.kpi_summary",
                n=rep.matrix.n_samples,
                p=rep.matrix.n_variables,
                pca_var=f"{pca_12:.1f}",
                pcoa_var=f"{pcoa_12:.1f}",
                dist=self._cmb_distance.currentText(),
                coph=f"{rep.upgma.cophenetic_correlation:.3f}",
            )
        )

        sub_meta = (
            f"{self._cmb_domain.currentText()} · {self._cmb_level.currentText()} · "
            f"{self._cmb_metric.currentText()} (N={rep.matrix.n_samples}, P={rep.matrix.n_variables})"
        )
        self._pca_plot.set_pca_data(
            rep.pca,
            axis_x=ax,
            axis_y=ay,
            top_n_vectors=top_n,
            show_vectors=show_vec,
            show_hulls=show_hulls,
            show_labels=show_lbl,
            title=f"PCA Biplot — {self._cmb_transform.currentText()}",
            subtitle=sub_meta,
        )
        self._pcoa_plot.set_pcoa_data(
            rep.pcoa,
            axis_x=ax,
            axis_y=ay,
            top_n_vectors=top_n,
            show_vectors=show_vec,
            show_hulls=show_hulls,
            show_labels=show_lbl,
            title=f"PCoA — {self._cmb_distance.currentText()}",
            subtitle=sub_meta,
        )
        self._cluster_plot.set_upgma_data(
            rep.upgma,
            title=f"{tr('mv.cluster_title')} ({self._cmb_distance.currentText()})",
        )
        self._scree_plot.set_variance_data(
            [f"PC{k + 1}" for k in range(rep.pca.n_axes)],
            list(rep.pca.explained_variance_pct),
            list(rep.pca.cumulative_variance_pct),
            title=f"PCA Scree Plot — {self._cmb_transform.currentText()}",
        )

    def _populate_tables(self) -> None:
        if self._report is None:
            return
        rep = self._report
        pca = rep.pca
        pcoa = rep.pcoa
        mat = rep.matrix

        k_pca = min(pca.n_axes, 4)
        k_pcoa = min(pcoa.n_axes, 3)
        score_hdrs = [
            tr("mv.col_sample"),
            tr("mv.col_group"),
            *[f"PC{k + 1} ({pca.explained_variance_pct[k]:.1f}%)" for k in range(k_pca)],
            *[f"PCoA{k + 1} ({pcoa.explained_variance_pct[k]:.1f}%)" for k in range(k_pcoa)],
        ]
        self._tbl_scores.setColumnCount(len(score_hdrs))
        self._tbl_scores.setHorizontalHeaderLabels(score_hdrs)
        self._tbl_scores.setRowCount(mat.n_samples)
        for i in range(mat.n_samples):
            vals = [
                mat.sample_ids[i],
                mat.groups[i],
                *[f"{pca.scores[i, k]:+.4f}" for k in range(k_pca)],
                *[f"{pcoa.scores[i, k]:+.4f}" for k in range(k_pcoa)],
            ]
            for c, txt in enumerate(vals):
                self._tbl_scores.setItem(i, c, QtWidgets.QTableWidgetItem(txt))

        load_hdrs = [
            tr("assign.col_code"),
            tr("assign.col_name"),
            tr("assign.col_domain"),
            *[f"PC{k + 1} Loading" for k in range(k_pca)],
            *[f"PC{k + 1} %" for k in range(min(k_pca, 2))],
        ]
        self._syncing_loadings = True
        try:
            checked_flag = qenum(QtCore.Qt, "CheckState", "Checked")
            unchecked_flag = qenum(QtCore.Qt, "CheckState", "Unchecked")
            checkable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsUserCheckable")
            enabled_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsEnabled")
            selectable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsSelectable")

            all_rows: list[tuple[str, str, str, list[str], bool]] = []
            for j in range(mat.n_variables):
                all_rows.append(
                    (
                        mat.variable_codes[j],
                        mat.variable_names[j],
                        mat.variable_domains[j].value.upper(),
                        [
                            *[f"{pca.loadings[j, k]:+.4f}" for k in range(k_pca)],
                            *[f"{pca.contributions_pct[j, k]:.1f}%" for k in range(min(k_pca, 2))],
                        ],
                        True,
                    )
                )
            for ex_code in sorted(self._excluded_codes):
                sub_obj = self._catalog.get_subcategory(ex_code)
                ex_name = sub_obj.name if sub_obj is not None else ex_code
                all_rows.append((ex_code, ex_name, "EXCL", ["—"] * (k_pca + min(k_pca, 2)), False))

            self._tbl_loadings.setColumnCount(len(load_hdrs))
            self._tbl_loadings.setHorizontalHeaderLabels(load_hdrs)
            self._tbl_loadings.setRowCount(len(all_rows))
            for r_idx, (v_code, v_name, v_dom, num_txts, is_on) in enumerate(all_rows):
                it_code = QtWidgets.QTableWidgetItem(v_code)
                it_code.setFlags(enabled_flag | selectable_flag | checkable_flag)
                it_code.setCheckState(checked_flag if is_on else unchecked_flag)
                self._tbl_loadings.setItem(r_idx, 0, it_code)
                for c_idx, txt in enumerate([v_name, v_dom, *num_txts], start=1):
                    it = QtWidgets.QTableWidgetItem(txt)
                    it.setFlags(enabled_flag | selectable_flag)
                    self._tbl_loadings.setItem(r_idx, c_idx, it)
        finally:
            self._syncing_loadings = False

    def _on_loading_item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._syncing_loadings or item.column() != 0:
            return
        code_key = item.text().strip().upper()
        if not code_key:
            return
        checked_flag = qenum(QtCore.Qt, "CheckState", "Checked")
        if item.checkState() == checked_flag:
            self._excluded_codes.discard(code_key)
        else:
            self._excluded_codes.add(code_key)
        self.recompute()

    def active_plot_widget(self) -> _ExportablePlotWidget:
        idx = self._tabs.currentIndex()
        if idx == 1:
            return self._pcoa_plot
        if idx == 2:
            return self._cluster_plot
        if idx == 3:
            return self._scree_plot
        return self._pca_plot

    def export_active_plot_to(self, path: str | Path, *, dpi: float = 300.0) -> Path:
        if self._report is None:
            raise ValueError("No active multivariate report to export.")
        return self.active_plot_widget().export_figure(path, dpi=dpi)

    def export_ods_to(self, path: str | Path, *, launch_calc: bool = False) -> Path:
        if self._report is None:
            raise ValueError("No active multivariate report to export.")
        out = export_multivariate_to_ods(self._report, path, lang=get_language())
        if launch_calc:
            open_in_libreoffice_calc(out)
        return out

    def export_csv_to(self, folder: str | Path) -> dict[str, Path]:
        if self._report is None:
            raise ValueError("No active multivariate report to export.")
        return export_multivariate_to_csv(self._report, folder)

    def _on_export_plot_clicked(self) -> None:
        if self._report is None:
            return
        tab_slug = ("pca", "pcoa", "upgma_heatmap", "scree")[min(3, max(0, self._tabs.currentIndex()))]
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("mv.export_plot"),
            str(Path.home() / f"librequad_{tab_slug}.png"),
            "Publication Figures (*.png *.tif *.tiff *.pdf)",
        )
        if chosen:
            self.export_active_plot_to(chosen, dpi=300.0)

    def _on_export_ods_clicked(self) -> None:
        if self._report is None:
            return
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("mv.export_ods"),
            str(Path.home() / "multivariado_librequad.ods"),
            "LibreOffice Calc (*.ods)",
        )
        if chosen:
            target = chosen if chosen.lower().endswith(".ods") else f"{chosen}.ods"
            self.export_ods_to(target, launch_calc=True)

    def _on_export_csv_clicked(self) -> None:
        if self._report is None:
            return
        chosen = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            tr("mv.export_csv"),
            str(Path.home()),
        )
        if chosen:
            self.export_csv_to(chosen)
