"""High-performance QGraphicsView canvas for 20-50 MP photoquadrats, grids, and point overlays."""

from __future__ import annotations

import math

import numpy as np

from librequad.core.models import ActiveBounds, PointAnnotation, TaxonomyCatalog
from librequad.ui.qt_compat import (
    QtCore,
    QtGui,
    QtWidgets,
    Signal,
    qenum,
    rgb_array_to_qpixmap,
)


class QuadratCanvasView(QtWidgets.QGraphicsView):
    """Zoomable, pannable photoquadrat canvas with active border, virtual grid, and point markers."""

    cursorMoved = Signal(float, float, float)  # x_px, y_px, zoom_pct
    pointSelected = Signal(int)  # 0-based index in points list
    activeBoundsDrawn = Signal(object)  # ActiveBounds

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._scene = QtWidgets.QGraphicsScene(self)
        self.setScene(self._scene)

        self.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        self.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "SmoothPixmapTransform"), True)
        self.setTransformationAnchor(
            qenum(QtWidgets.QGraphicsView, "ViewportAnchor", "AnchorUnderMouse")
        )
        self.setResizeAnchor(
            qenum(QtWidgets.QGraphicsView, "ViewportAnchor", "AnchorViewCenter")
        )
        self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "ScrollHandDrag"))
        self.setMouseTracking(True)
        self.setBackgroundBrush(QtGui.QBrush(QtGui.QColor("#161B22")))

        self._pixmap_item: QtWidgets.QGraphicsPixmapItem | None = None
        self._overlay_items: list[QtWidgets.QGraphicsItem] = []
        self._img_w: int = 0
        self._img_h: int = 0

        self._bounds: ActiveBounds | None = None
        self._show_grid: bool = True
        self._points: list[PointAnnotation] = []
        self._active_point_idx: int = -1
        self._taxonomy: TaxonomyCatalog | None = None

        # Interactive active-border drawing state
        self._drawing_bounds_mode: bool = False
        self._drag_origin_scene: QtCore.QPointF | None = None
        self._rubber_rect_item: QtWidgets.QGraphicsRectItem | None = None

    @property
    def zoom_percent(self) -> float:
        return round(self.transform().m11() * 100.0, 1)

    @property
    def active_point_index(self) -> int:
        return self._active_point_idx

    @property
    def show_grid(self) -> bool:
        return self._show_grid

    def set_taxonomy(self, catalog: TaxonomyCatalog | None) -> None:
        self._taxonomy = catalog
        self.refresh_overlays()

    def set_image_rgb(self, rgb: np.ndarray, *, reset_view: bool = False) -> None:
        """Load or update the displayed RGB image without losing current zoom/pan unless requested."""
        pixmap = rgb_array_to_qpixmap(rgb)
        self._img_h, self._img_w = rgb.shape[:2]

        if self._pixmap_item is None:
            self._pixmap_item = self._scene.addPixmap(pixmap)
            self._pixmap_item.setZValue(0.0)
        else:
            self._pixmap_item.setPixmap(pixmap)

        self._scene.setSceneRect(0.0, 0.0, float(self._img_w), float(self._img_h))
        self.refresh_overlays()
        if reset_view:
            self.zoom_fit()

    def set_annotations(
        self,
        bounds: ActiveBounds | None,
        points: list[PointAnnotation],
        active_point_idx: int = -1,
    ) -> None:
        self._bounds = bounds
        self._points = list(points)
        if not self._points:
            self._active_point_idx = -1
        elif 0 <= active_point_idx < len(self._points):
            self._active_point_idx = active_point_idx
        elif self._active_point_idx < 0 or self._active_point_idx >= len(self._points):
            self._active_point_idx = 0
        self.refresh_overlays()

    def set_active_point_index(self, index: int, *, center_on_point: bool = False) -> None:
        if not self._points:
            self._active_point_idx = -1
            return
        clamped = max(0, min(index, len(self._points) - 1))
        self._active_point_idx = clamped
        self.refresh_overlays()
        if center_on_point:
            pt = self._points[clamped]
            self.centerOn(pt.x_px, pt.y_px)

    def set_show_grid(self, visible: bool) -> None:
        self._show_grid = visible
        self.refresh_overlays()

    def set_draw_bounds_mode(self, enabled: bool) -> None:
        self._drawing_bounds_mode = enabled
        if enabled:
            self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "NoDrag"))
            self.viewport().setCursor(qenum(QtCore.Qt, "CursorShape", "CrossCursor"))
        else:
            self._drag_origin_scene = None
            if self._rubber_rect_item is not None:
                self._scene.removeItem(self._rubber_rect_item)
                self._rubber_rect_item = None
            self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "ScrollHandDrag"))

    def zoom_in(self) -> None:
        self._apply_zoom_factor(1.25)

    def zoom_out(self) -> None:
        self._apply_zoom_factor(1.0 / 1.25)

    def zoom_100(self) -> None:
        self.resetTransform()
        self._emit_zoom_status()

    def zoom_fit(self) -> None:
        if self._img_w <= 0 or self._img_h <= 0:
            return
        aspect = qenum(QtCore.Qt, "AspectRatioMode", "KeepAspectRatio")
        self.fitInView(QtCore.QRectF(0.0, 0.0, float(self._img_w), float(self._img_h)), aspect)
        self._emit_zoom_status()

    def _apply_zoom_factor(self, factor: float) -> None:
        current = self.transform().m11()
        new_scale = current * factor
        if 0.03 <= new_scale <= 40.0:
            self.scale(factor, factor)
            self._emit_zoom_status()

    def _emit_zoom_status(self) -> None:
        center_scene = self.mapToScene(self.viewport().rect().center())
        self.cursorMoved.emit(center_scene.x(), center_scene.y(), self.zoom_percent)

    def refresh_overlays(self) -> None:
        for item in self._overlay_items:
            self._scene.removeItem(item)
        self._overlay_items.clear()

        if self._img_w <= 0 or self._img_h <= 0:
            return

        # Scale marker stroke/size mildly with image resolution so 40 MP photos remain legible
        base_unit = max(6.0, min(self._img_w, self._img_h) / 180.0)

        # 1. Active border & virtual RxC grid
        if self._show_grid and self._bounds is not None and self._bounds.width > 0 and self._bounds.height > 0:
            b = self._bounds
            border_pen = QtGui.QPen(QtGui.QColor("#00E5FF"), max(1.5, base_unit * 0.22))
            border_pen.setCosmetic(True)
            rect_item = self._scene.addRect(
                QtCore.QRectF(b.x_min, b.y_min, b.width, b.height),
                border_pen,
            )
            rect_item.setZValue(5.0)
            self._overlay_items.append(rect_item)

            if b.grid_rows > 1 or b.grid_cols > 1:
                grid_pen = QtGui.QPen(QtGui.QColor(0, 229, 255, 130), 1.0)
                grid_pen.setStyle(qenum(QtCore.Qt, "PenStyle", "DashLine"))
                grid_pen.setCosmetic(True)

                for r in range(1, b.grid_rows):
                    y = b.y_min + r * (b.height / b.grid_rows)
                    ln = self._scene.addLine(b.x_min, y, b.x_max, y, grid_pen)
                    ln.setZValue(4.0)
                    self._overlay_items.append(ln)
                for c in range(1, b.grid_cols):
                    x = b.x_min + c * (b.width / b.grid_cols)
                    ln = self._scene.addLine(x, b.y_min, x, b.y_max, grid_pen)
                    ln.setZValue(4.0)
                    self._overlay_items.append(ln)

        # 2. Point markers with crosshairs, 3-domain color, and active highlight ring
        font = QtGui.QFont("Sans Serif")
        font.setPixelSize(int(max(11, round(base_unit * 1.45))))
        font.setBold(True)

        for idx, pt in enumerate(self._points):
            is_active = idx == self._active_point_idx
            if pt.code and self._taxonomy is not None:
                hex_col = self._taxonomy.effective_color(pt.code, fallback="#FFD166")
            elif pt.code:
                hex_col = "#06D6A0"
            else:
                hex_col = "#FFD166"

            color = QtGui.QColor(hex_col)
            arm = base_unit * (1.45 if is_active else 1.0)

            # Dark halo beneath crosshair for legibility on bright sand/bleached coral
            halo_pen = QtGui.QPen(QtGui.QColor(0, 0, 0, 200), 3.5 if is_active else 2.6)
            halo_pen.setCosmetic(True)
            fg_pen = QtGui.QPen(QtGui.QColor("#FFFFFF") if is_active else color, 2.0 if is_active else 1.5)
            fg_pen.setCosmetic(True)

            for pen, z_offset in ((halo_pen, 0.0), (fg_pen, 0.1)):
                h_line = self._scene.addLine(pt.x_px - arm, pt.y_px, pt.x_px + arm, pt.y_px, pen)
                v_line = self._scene.addLine(pt.x_px, pt.y_px - arm, pt.x_px, pt.y_px + arm, pen)
                h_line.setZValue(10.0 + z_offset)
                v_line.setZValue(10.0 + z_offset)
                self._overlay_items.extend([h_line, v_line])

            if is_active:
                ring_pen = QtGui.QPen(QtGui.QColor("#FF3366"), 2.4)
                ring_pen.setCosmetic(True)
                ring = self._scene.addEllipse(
                    pt.x_px - arm * 1.35,
                    pt.y_px - arm * 1.35,
                    arm * 2.7,
                    arm * 2.7,
                    ring_pen,
                )
                ring.setZValue(12.0)
                self._overlay_items.append(ring)

            caption = f"{pt.label}:{pt.code}" if pt.code else pt.label
            txt = self._scene.addSimpleText(caption, font)
            txt.setBrush(QtGui.QBrush(color if not is_active else QtGui.QColor("#FFCCD5")))
            txt_pen = QtGui.QPen(QtGui.QColor(0, 0, 0, 210), 0.7)
            txt_pen.setCosmetic(True)
            txt.setPen(txt_pen)
            txt.setPos(pt.x_px + arm * 0.55, pt.y_px - arm * 1.35)
            txt.setZValue(11.0)
            self._overlay_items.append(txt)

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_in()
        elif delta < 0:
            self.zoom_out()
        event.accept()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        left_btn = qenum(QtCore.Qt, "MouseButton", "LeftButton")
        scene_pt = self.mapToScene(event.pos())

        if self._drawing_bounds_mode and event.button() == left_btn and self._img_w > 0:
            cx = min(max(0.0, scene_pt.x()), float(self._img_w))
            cy = min(max(0.0, scene_pt.y()), float(self._img_h))
            self._drag_origin_scene = QtCore.QPointF(cx, cy)
            pen = QtGui.QPen(QtGui.QColor("#FFBE0B"), 2.0)
            pen.setCosmetic(True)
            self._rubber_rect_item = self._scene.addRect(QtCore.QRectF(cx, cy, 1.0, 1.0), pen)
            self._rubber_rect_item.setZValue(20.0)
            event.accept()
            return

        if event.button() == left_btn and self._points:
            # Hit-test nearest point within 18 screen pixels
            scale = max(self.transform().m11(), 1e-4)
            hit_radius_scene = 18.0 / scale
            best_idx = -1
            best_dist = hit_radius_scene
            for idx, pt in enumerate(self._points):
                d = math.hypot(pt.x_px - scene_pt.x(), pt.y_px - scene_pt.y())
                if d <= best_dist:
                    best_dist = d
                    best_idx = idx
            if best_idx >= 0:
                self.set_active_point_index(best_idx)
                self.pointSelected.emit(best_idx)
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        scene_pt = self.mapToScene(event.pos())
        if self._img_w > 0 and self._img_h > 0:
            self.cursorMoved.emit(scene_pt.x(), scene_pt.y(), self.zoom_percent)

        if self._drawing_bounds_mode and self._drag_origin_scene is not None and self._rubber_rect_item is not None:
            cx = min(max(0.0, scene_pt.x()), float(self._img_w))
            cy = min(max(0.0, scene_pt.y()), float(self._img_h))
            x0 = min(self._drag_origin_scene.x(), cx)
            y0 = min(self._drag_origin_scene.y(), cy)
            x1 = max(self._drag_origin_scene.x(), cx)
            y1 = max(self._drag_origin_scene.y(), cy)
            self._rubber_rect_item.setRect(QtCore.QRectF(x0, y0, max(1.0, x1 - x0), max(1.0, y1 - y0)))
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        left_btn = qenum(QtCore.Qt, "MouseButton", "LeftButton")
        if self._drawing_bounds_mode and event.button() == left_btn and self._drag_origin_scene is not None:
            scene_pt = self.mapToScene(event.pos())
            cx = min(max(0.0, scene_pt.x()), float(self._img_w))
            cy = min(max(0.0, scene_pt.y()), float(self._img_h))
            x0 = min(self._drag_origin_scene.x(), cx)
            y0 = min(self._drag_origin_scene.y(), cy)
            x1 = max(self._drag_origin_scene.x(), cx)
            y1 = max(self._drag_origin_scene.y(), cy)
            self.set_draw_bounds_mode(False)
            if (x1 - x0) >= 10.0 and (y1 - y0) >= 10.0:
                rows = self._bounds.grid_rows if self._bounds is not None else 5
                cols = self._bounds.grid_cols if self._bounds is not None else 5
                new_bounds = ActiveBounds(x0, y0, x1, y1, grid_rows=rows, grid_cols=cols)
                self._bounds = new_bounds
                self.refresh_overlays()
                self.activeBoundsDrawn.emit(new_bounds)
            event.accept()
            return

        super().mouseReleaseEvent(event)
