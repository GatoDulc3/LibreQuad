"""High-DPI antialiased vector plot widgets for Multivariate Analysis (PCA/PCoA Biplot, UPGMA Heatmap, Scree Plot)."""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from librequad.core.multivariate import (
    CaResult,
    NmdsResult,
    PcaResult,
    PcoaResult,
    RankAbundanceResult,
    UpgmaResult,
    compute_convex_hull,
)
from librequad.i18n import tr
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

    def set_nmds_data(
        self,
        nmds: NmdsResult,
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

        n = len(nmds.sample_ids)
        ax = min(max(0, axis_x), max(0, nmds.n_axes - 1))
        ay = min(max(0, axis_y), max(0, nmds.n_axes - 1))

        xs = nmds.scores[:, ax] if nmds.n_axes > ax else np.zeros(n)
        ys = nmds.scores[:, ay] if (nmds.n_axes > ay and ay != ax) else np.zeros(n)
        self._coords_2d = np.column_stack([xs, ys])
        self._sample_ids = list(nmds.sample_ids)
        self._groups = list(nmds.groups)

        self._x_label = f"NMDS{ax + 1}"
        self._y_label = f"NMDS{ay + 1}" if ay != ax else "NMDS2"

        vecs: list[tuple[str, str, float, float, float]] = []
        if nmds.wa_scores is not None and nmds.n_axes > 0:
            for j in nmds.top_variable_indices(ax, ay, limit=top_n_vectors):
                lx = float(nmds.wa_scores[j, ax])
                ly = float(nmds.wa_scores[j, ay]) if (nmds.n_axes > ay and ay != ax) else 0.0
                w_pct = float(nmds.species_weights[j] * 100.0) if nmds.species_weights is not None else 0.0
                vecs.append((nmds.variable_codes[j], nmds.variable_names[j], lx, ly, w_pct))
        self._vectors = vecs
        self.update()

    def set_ca_data(
        self,
        ca: CaResult,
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

        n = len(ca.sample_ids)
        ax = min(max(0, axis_x), max(0, ca.n_axes - 1))
        ay = min(max(0, axis_y), max(0, ca.n_axes - 1))

        xs = ca.sample_scores[:, ax] if ca.n_axes > ax else np.zeros(n)
        ys = ca.sample_scores[:, ay] if (ca.n_axes > ay and ay != ax) else np.zeros(n)
        self._coords_2d = np.column_stack([xs, ys])
        self._sample_ids = list(ca.sample_ids)
        self._groups = list(ca.groups)

        vx_pct = float(ca.explained_inertia_pct[ax]) if len(ca.explained_inertia_pct) > ax else 0.0
        vy_pct = (
            float(ca.explained_inertia_pct[ay])
            if (len(ca.explained_inertia_pct) > ay and ay != ax)
            else 0.0
        )
        self._x_label = f"CA{ax + 1} ({vx_pct:.1f}%)"
        self._y_label = f"CA{ay + 1} ({vy_pct:.1f}%)" if ay != ax else "CA2 (0.0%)"

        vecs: list[tuple[str, str, float, float, float]] = []
        if ca.n_axes > 0:
            for j in ca.top_variable_indices(ax, ay, limit=top_n_vectors):
                lx = float(ca.species_scores[j, ax])
                ly = float(ca.species_scores[j, ay]) if (ca.n_axes > ay and ay != ax) else 0.0
                w_pct = float(ca.species_weights[j] * 100.0) if len(ca.species_weights) > j else 0.0
                vecs.append((ca.variable_codes[j], ca.variable_names[j], lx, ly, w_pct))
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


def _stress_quality_badge(stress: float) -> tuple[str, str]:
    """Return `(tr_key, hex_color)` following Clarke (1993) NMDS Stress-1 thresholds."""
    if stress < 0.05:
        return "mv.stress_excellent", "#10B981"
    if stress < 0.10:
        return "mv.stress_good", "#38BDF8"
    if stress < 0.20:
        return "mv.stress_fair", "#F59E0B"
    return "mv.stress_poor", "#EF4444"


class ShepardPlotWidget(_ExportablePlotWidget):
    """Shepard diagnostic diagram (Observed Dissimilarity vs. NMDS Ordination Distance + isotonic step fit)."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self._nmds: NmdsResult | None = None
        self._empty_msg: str = ""

    def clear_plot(self, empty_message: str = "") -> None:
        self._nmds = None
        self._empty_msg = empty_message
        self.update()

    def set_nmds_data(self, nmds: NmdsResult) -> None:
        self._nmds = nmds
        self._empty_msg = ""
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
        grid_col = QtGui.QColor(148, 163, 184, 38 if dark_mode else 65)
        dot_col = QtGui.QColor(56, 189, 248, 165 if dark_mode else 190)
        fit_col = QtGui.QColor("#FB7185" if dark_mode else "#E11D48")

        painter.fillRect(0, 0, width, height, bg_col)
        if self._nmds is None or len(self._nmds.shepard_observed) == 0:
            if self._empty_msg:
                painter.setPen(QtGui.QPen(muted_col, 1.0))
                painter.setFont(QtGui.QFont("Sans Serif", 9))
                painter.drawText(
                    QtCore.QRect(16, 16, max(40, width - 32), max(40, height - 32)),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter")
                    | qenum(QtCore.Qt, "TextFlag", "TextWordWrap"),
                    self._empty_msg,
                )
            return

        nmds = self._nmds
        ml, mr, mt, mb = 52, 18, 66, 46
        pw = max(60, width - ml - mr)
        ph = max(60, height - mt - mb)
        painter.fillRect(ml, mt, pw, ph, panel_col)

        # Title
        f_title = QtGui.QFont("Sans Serif", 9)
        f_title.setBold(True)
        painter.setFont(f_title)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, 6, max(40, width - ml - 10), 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            tr("mv.shepard_title"),
        )

        # Stress-1 badge + R^2 stats
        q_key, q_hex = _stress_quality_badge(nmds.stress)
        badge_col = QtGui.QColor(q_hex)
        f_sub = QtGui.QFont("Sans Serif", 8)
        f_sub.setBold(True)
        painter.setFont(f_sub)
        painter.setPen(QtGui.QPen(badge_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, 24, max(40, width - ml - 10), 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            f"Stress-1 = {nmds.stress:.4f} ({tr(q_key)}) · k={nmds.n_components}",
        )
        f_r2 = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_r2)
        painter.setPen(QtGui.QPen(muted_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, 42, max(40, width - ml - 10), 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            f"R² non-metric = {nmds.nonmetric_r2:.3f}  |  R² linear = {nmds.linear_r2:.3f}",
        )

        obs = nmds.shepard_observed
        ord_d = nmds.shepard_ordination
        fit_d = nmds.shepard_fitted

        x_min = 0.0
        x_max = max(float(np.max(obs)) * 1.06, 1e-3)
        y_min = 0.0
        y_max = max(float(np.max(ord_d)) * 1.08, float(np.max(fit_d)) * 1.08, 1e-3)

        def _tx(v: float) -> float:
            return ml + ((v - x_min) / (x_max - x_min)) * pw

        def _ty(v: float) -> float:
            return mt + ph - ((v - y_min) / (y_max - y_min)) * ph

        # Grid & ticks
        f_tick = QtGui.QFont("Sans Serif", 7)
        painter.setFont(f_tick)
        for tv in _nice_ticks(x_min, x_max, 4):
            px = _tx(tv)
            if ml - 1 <= px <= ml + pw + 1:
                painter.setPen(QtGui.QPen(grid_col, 1.0))
                painter.drawLine(int(px), mt, int(px), mt + ph)
                painter.setPen(QtGui.QPen(muted_col, 1.0))
                painter.drawText(
                    QtCore.QRectF(px - 22, mt + ph + 3, 44, 14),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                    f"{tv:.2f}",
                )
        for tv in _nice_ticks(y_min, y_max, 4):
            py = _ty(tv)
            if mt - 1 <= py <= mt + ph + 1:
                painter.setPen(QtGui.QPen(grid_col, 1.0))
                painter.drawLine(ml, int(py), ml + pw, int(py))
                painter.setPen(QtGui.QPen(muted_col, 1.0))
                painter.drawText(
                    QtCore.QRectF(2, py - 7, ml - 6, 14),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignRight")
                    | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                    f"{tv:.2f}",
                )

        # Panel border
        painter.setPen(QtGui.QPen(muted_col, 1.0))
        painter.setBrush(qenum(QtCore.Qt, "BrushStyle", "NoBrush"))
        painter.drawRect(ml, mt, pw, ph)

        # Scatter points (downsample slightly only if thousands of pairs to keep UI silky)
        step = max(1, len(obs) // 1800)
        painter.setPen(qenum(QtCore.Qt, "PenStyle", "NoPen"))
        painter.setBrush(QtGui.QBrush(dot_col))
        for idx in range(0, len(obs), step):
            painter.drawEllipse(QtCore.QPointF(_tx(float(obs[idx])), _ty(float(ord_d[idx]))), 2.4, 2.4)

        # Monotonic isotonic step curve
        if len(obs) >= 2:
            path = QtGui.QPainterPath()
            path.moveTo(_tx(float(obs[0])), _ty(float(fit_d[0])))
            for idx in range(1, len(obs), step):
                px = _tx(float(obs[idx]))
                py_prev = _ty(float(fit_d[idx - step if idx >= step else 0]))
                py = _ty(float(fit_d[idx]))
                path.lineTo(px, py_prev)
                path.lineTo(px, py)
            path.lineTo(_tx(float(obs[-1])), _ty(float(fit_d[-1])))
            painter.setPen(QtGui.QPen(fit_col, 2.0))
            painter.setBrush(qenum(QtCore.Qt, "BrushStyle", "NoBrush"))
            painter.drawPath(path)

        # Axis titles
        f_ax = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_ax)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(ml, mt + ph + 20, pw, 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.shepard_xlabel"),
        )
        painter.save()
        painter.translate(14, mt + ph / 2.0)
        painter.rotate(-90.0)
        painter.drawText(
            QtCore.QRectF(-ph / 2.0, -8, ph, 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.shepard_ylabel"),
        )
        painter.restore()


class NmdsCompositeWidget(_ExportablePlotWidget):
    """Unified 2-panel NMDS Ordination Biplot (left) + Shepard Diagnostic Diagram (right) with single-click 300 DPI export."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(640, 390)
        self._biplot = OrdinationBiplotWidget()
        self._shepard = ShepardPlotWidget()
        self._left_w: int = 420

    def set_dark_mode(self, dark: bool) -> None:
        self._dark_mode = bool(dark)
        self._biplot.set_dark_mode(dark)
        self._shepard.set_dark_mode(dark)
        self.update()

    def clear_plot(self, empty_message: str) -> None:
        self._biplot.clear_plot(empty_message)
        self._shepard.clear_plot("")
        self.update()

    def set_nmds_data(
        self,
        nmds: NmdsResult,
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
        self._biplot.set_nmds_data(
            nmds,
            axis_x=axis_x,
            axis_y=axis_y,
            top_n_vectors=top_n_vectors,
            show_vectors=show_vectors,
            show_hulls=show_hulls,
            show_labels=show_labels,
            title=title,
            subtitle=subtitle,
        )
        self._shepard.set_nmds_data(nmds)
        self.update()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event.position() if hasattr(event, "position") else QtCore.QPointF(event.pos())
        mx, my = float(pos.x()), float(pos.y())
        if mx <= self._left_w:
            best_tip = ""
            best_d2 = math.inf
            for tgt in self._biplot._hover_targets:
                d2 = (mx - tgt.x_px) ** 2 + (my - tgt.y_px) ** 2
                if d2 <= tgt.radius_px**2 and d2 < best_d2:
                    best_d2 = d2
                    best_tip = tgt.tooltip
            if best_tip:
                gpos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
                QtWidgets.QToolTip.showText(gpos, best_tip, self)
            else:
                QtWidgets.QToolTip.hideText()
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
        div_col = QtGui.QColor("#334155" if dark_mode else "#CBD5E1")
        painter.fillRect(0, 0, width, height, bg_col)

        left_w = max(240, int(round(width * 0.64)))
        right_w = max(160, width - left_w)
        self._left_w = left_w

        painter.save()
        painter.setClipRect(0, 0, left_w, height)
        self._biplot.render_scene(painter, left_w, height, dark_mode=dark_mode)
        painter.restore()

        painter.save()
        painter.translate(left_w, 0)
        painter.setClipRect(0, 0, right_w, height)
        self._shepard.render_scene(painter, right_w, height, dark_mode=dark_mode)
        painter.restore()

        painter.setPen(QtGui.QPen(div_col, 1.0))
        painter.drawLine(left_w, 10, left_w, max(10, height - 10))


class RankAbundanceKDomWidget(_ExportablePlotWidget):
    """Side-by-side Rank-Abundance (Whittaker) and k-Dominance cumulative curves per group."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(620, 380)
        self._result: RankAbundanceResult | None = None
        self._log_scale: bool = True
        self._show_labels: bool = True
        self._show_global: bool = False
        self._top_n_labels: int = 5
        self._title: str = ""
        self._subtitle: str = ""
        self._empty_msg: str = ""
        self._hover_targets: list[_HoverTarget] = []

    def clear_plot(self, empty_message: str) -> None:
        self._result = None
        self._hover_targets = []
        self._empty_msg = empty_message
        self.update()

    def set_rank_data(
        self,
        result: RankAbundanceResult,
        *,
        log_scale: bool = True,
        show_labels: bool = True,
        show_global: bool = False,
        top_n_labels: int = 5,
        title: str = "",
        subtitle: str = "",
    ) -> None:
        self._result = result
        self._log_scale = bool(log_scale)
        self._show_labels = bool(show_labels)
        self._show_global = bool(show_global)
        self._top_n_labels = max(1, int(top_n_labels))
        self._title = title
        self._subtitle = subtitle
        self._empty_msg = ""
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
        grid_col = QtGui.QColor(148, 163, 184, 38 if dark_mode else 65)

        painter.fillRect(0, 0, width, height, bg_col)
        self._hover_targets = []

        if self._result is None or not self._result.group_curves:
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.setFont(QtGui.QFont("Sans Serif", 10))
            painter.drawText(
                QtCore.QRect(24, 24, max(40, width - 48), max(40, height - 48)),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter")
                | qenum(QtCore.Qt, "TextFlag", "TextWordWrap"),
                self._empty_msg or tr("mv.empty_hint"),
            )
            return

        curves = list(self._result.group_curves)
        if self._show_global and self._result.global_curve is not None and len(curves) > 1:
            curves.append(self._result.global_curve)

        # Header
        f_title = QtGui.QFont("Sans Serif", 10)
        f_title.setBold(True)
        painter.setFont(f_title)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(18, 6, width - 36, 20),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            self._title or tr("mv.rank_title"),
        )
        if self._subtitle:
            painter.setFont(QtGui.QFont("Sans Serif", 8))
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRect(18, 26, width - 36, 16),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                self._subtitle,
            )

        legend_w = 148 if len(curves) > 1 else 16
        top_y = 54
        bot_m = 46
        gap = 56
        avail_w = max(240, width - 18 - legend_w - 56 - gap)
        p1_x = 56
        p1_w = avail_w // 2
        p2_x = p1_x + p1_w + gap
        p2_w = avail_w - p1_w
        ph = max(90, height - top_y - bot_m)

        max_rank = max(max(c.ranks) for c in curves)
        max_rel = max(float(np.max(c.relative_abundance_pct)) for c in curves)
        min_rel = min(float(np.min(c.relative_abundance_pct)) for c in curves)

        # ================= LEFT PANEL: Rank-Abundance (Whittaker) =================
        painter.fillRect(p1_x, top_y, p1_w, ph, panel_col)
        f_sub = QtGui.QFont("Sans Serif", 9)
        f_sub.setBold(True)
        painter.setFont(f_sub)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(p1_x, top_y - 18, p1_w, 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.rank_panel_whittaker"),
        )

        if self._log_scale:
            y_lo_log = math.floor(math.log10(max(0.05, min_rel * 0.8)))
            y_hi_log = max(y_lo_log + 1.0, math.ceil(math.log10(max(1.0, max_rel * 1.15))))
            y_hi_log = min(2.05, max(y_hi_log, 2.0))

            def _ty_left(pct: float) -> float:
                lv = math.log10(max(10.0**y_lo_log, pct))
                return top_y + ph - ((lv - y_lo_log) / (y_hi_log - y_lo_log)) * ph

            y_ticks_left = [10.0**e for e in range(int(y_lo_log), int(math.ceil(y_hi_log)) + 1) if 10.0**e <= 105.0]
        else:
            y_max_lin = min(100.0, max(10.0, max_rel * 1.12))

            def _ty_left(pct: float) -> float:
                return top_y + ph - (pct / y_max_lin) * ph

            y_ticks_left = _nice_ticks(0.0, y_max_lin, 5)

        def _tx_left(rank: int) -> float:
            if max_rank <= 1:
                return p1_x + p1_w * 0.5
            return p1_x + ((rank - 1) / float(max_rank - 1)) * (p1_w - 16) + 8

        f_tick = QtGui.QFont("Sans Serif", 7)
        painter.setFont(f_tick)
        for tv in y_ticks_left:
            py = _ty_left(tv)
            if top_y - 2 <= py <= top_y + ph + 2:
                painter.setPen(QtGui.QPen(grid_col, 1.0))
                painter.drawLine(p1_x, int(py), p1_x + p1_w, int(py))
                painter.setPen(QtGui.QPen(muted_col, 1.0))
                lbl_t = f"{tv:.0f}%" if tv >= 1.0 else f"{tv:.1f}%"
                painter.drawText(
                    QtCore.QRectF(4, py - 7, p1_x - 8, 14),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignRight")
                    | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                    lbl_t,
                )

        rank_ticks = sorted({1, max_rank, *[int(round(t)) for t in _nice_ticks(1.0, float(max(2, max_rank)), 5) if 1 <= t <= max_rank]})
        for rk in rank_ticks:
            px = _tx_left(rk)
            painter.setPen(QtGui.QPen(grid_col, 1.0))
            painter.drawLine(int(px), top_y, int(px), top_y + ph)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRectF(px - 16, top_y + ph + 4, 32, 14),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                str(rk),
            )

        painter.setPen(QtGui.QPen(muted_col, 1.0))
        painter.setBrush(qenum(QtCore.Qt, "BrushStyle", "NoBrush"))
        painter.drawRect(p1_x, top_y, p1_w, ph)

        # ================= RIGHT PANEL: k-Dominance Cumulative =================
        painter.fillRect(p2_x, top_y, p2_w, ph, panel_col)
        painter.setFont(f_sub)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(p2_x, top_y - 18, p2_w, 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.rank_panel_kdom"),
        )

        max_log_r = math.log10(float(max(2, max_rank)))

        def _tx_right(rank: int) -> float:
            if max_rank <= 1:
                return p2_x + p2_w * 0.5
            if self._log_scale:
                frac = math.log10(float(max(1, rank))) / max_log_r
            else:
                frac = (rank - 1) / float(max_rank - 1)
            return p2_x + frac * (p2_w - 16) + 8

        def _ty_right(cum_pct: float) -> float:
            return top_y + ph - (min(100.0, max(0.0, cum_pct)) / 100.0) * ph

        painter.setFont(f_tick)
        for pct in (0.0, 25.0, 50.0, 75.0, 100.0):
            py = _ty_right(pct)
            painter.setPen(QtGui.QPen(grid_col, 1.0))
            painter.drawLine(p2_x, int(py), p2_x + p2_w, int(py))
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRectF(p2_x - 36, py - 7, 32, 14),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignRight")
                | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                f"{int(pct)}%",
            )

        for rk in rank_ticks:
            px = _tx_right(rk)
            painter.setPen(QtGui.QPen(grid_col, 1.0))
            painter.drawLine(int(px), top_y, int(px), top_y + ph)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(
                QtCore.QRectF(px - 16, top_y + ph + 4, 32, 14),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                str(rk),
            )

        painter.setPen(QtGui.QPen(muted_col, 1.0))
        painter.setBrush(qenum(QtCore.Qt, "BrushStyle", "NoBrush"))
        painter.drawRect(p2_x, top_y, p2_w, ph)

        # Draw curves on both panels
        f_lbl = QtGui.QFont("Sans Serif", 7)
        for c_idx, curve in enumerate(curves):
            is_glob = self._show_global and curve is self._result.global_curve and len(curves) > 1
            col = QtGui.QColor("#E2E8F0" if dark_mode else "#334155") if is_glob else QtGui.QColor(
                _GROUP_PALETTE[c_idx % len(_GROUP_PALETTE)]
            )
            pen = QtGui.QPen(col, 2.0)
            if is_glob:
                pen.setStyle(qenum(QtCore.Qt, "PenStyle", "DashLine"))

            pts_l = [
                QtCore.QPointF(_tx_left(rk), _ty_left(float(val)))
                for rk, val in zip(curve.ranks, curve.relative_abundance_pct, strict=False)
            ]
            pts_r = [
                QtCore.QPointF(_tx_right(rk), _ty_right(float(cum)))
                for rk, cum in zip(curve.ranks, curve.cumulative_pct, strict=False)
            ]

            painter.setPen(pen)
            for i in range(len(pts_l) - 1):
                painter.drawLine(pts_l[i], pts_l[i + 1])
                painter.drawLine(pts_r[i], pts_r[i + 1])

            painter.setPen(QtGui.QPen(bg_col, 1.0))
            painter.setBrush(QtGui.QBrush(col))
            for i, (pl, pr) in enumerate(zip(pts_l, pts_r, strict=False)):
                _draw_group_marker(painter, pl, 4.0, c_idx)
                _draw_group_marker(painter, pr, 4.0, c_idx)
                tip = (
                    f"{curve.group_name} (n={curve.sample_count})\n"
                    f"#{curve.ranks[i]} {curve.variable_codes[i]} — {curve.variable_names[i]}\n"
                    f"Rel: {curve.relative_abundance_pct[i]:.2f}%  |  Cum: {curve.cumulative_pct[i]:.2f}%"
                )
                self._hover_targets.append(_HoverTarget(pl.x(), pl.y(), 8.0, tip))
                self._hover_targets.append(_HoverTarget(pr.x(), pr.y(), 8.0, tip))

                if self._show_labels and i < self._top_n_labels and not is_glob:
                    painter.setFont(f_lbl)
                    painter.setPen(QtGui.QPen(text_col, 1.0))
                    painter.drawText(
                        QtCore.QRectF(pl.x() + 5, pl.y() - 12, 64, 14),
                        qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft")
                        | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                        curve.variable_codes[i],
                    )
                    painter.setPen(QtGui.QPen(bg_col, 1.0))
                    painter.setBrush(QtGui.QBrush(col))

        # Axis titles
        f_ax = QtGui.QFont("Sans Serif", 8)
        painter.setFont(f_ax)
        painter.setPen(QtGui.QPen(text_col, 1.0))
        painter.drawText(
            QtCore.QRect(p1_x, top_y + ph + 20, p1_w, 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.rank_xlabel"),
        )
        painter.drawText(
            QtCore.QRect(p2_x, top_y + ph + 20, p2_w, 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.rank_xlabel_kdom_log") if self._log_scale else tr("mv.rank_xlabel"),
        )
        painter.save()
        painter.translate(14, top_y + ph / 2.0)
        painter.rotate(-90.0)
        painter.drawText(
            QtCore.QRectF(-ph / 2.0, -8, ph, 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.rank_ylabel_log") if self._log_scale else tr("mv.rank_ylabel_lin"),
        )
        painter.restore()

        painter.save()
        painter.translate(p2_x - 42, top_y + ph / 2.0)
        painter.rotate(-90.0)
        painter.drawText(
            QtCore.QRectF(-ph / 2.0, -8, ph, 16),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            tr("mv.rank_ylabel_kdom"),
        )
        painter.restore()

        # Right legend when multiple curves exist
        if len(curves) > 1:
            lx = p2_x + p2_w + 14
            ly = top_y + 6
            painter.setFont(f_ax)
            painter.setPen(QtGui.QPen(muted_col, 1.0))
            painter.drawText(lx, ly + 10, tr("mv.col_group"))
            ly += 20
            for c_idx, curve in enumerate(curves):
                is_glob = self._show_global and curve is self._result.global_curve
                col = QtGui.QColor("#E2E8F0" if dark_mode else "#334155") if is_glob else QtGui.QColor(
                    _GROUP_PALETTE[c_idx % len(_GROUP_PALETTE)]
                )
                painter.setPen(QtGui.QPen(bg_col, 1.0))
                painter.setBrush(QtGui.QBrush(col))
                _draw_group_marker(painter, QtCore.QPointF(lx + 6, ly + 6), 4.2, c_idx)
                painter.setPen(QtGui.QPen(text_col, 1.0))
                painter.drawText(
                    QtCore.QRect(lx + 16, ly - 2, legend_w - 22, 16),
                    qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                    f"{curve.group_name} ({curve.sample_count})",
                )
                ly += 20



