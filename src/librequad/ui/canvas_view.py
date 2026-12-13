"""High-performance QGraphicsView canvas for photoquadrats, grids, points, vector shapes, and 4-corner tools."""

from __future__ import annotations

import math
from enum import Enum

import numpy as np

from librequad.core.geometry import (
    decimate_freehand_vertices,
    point_in_shape,
    polygon_area_px2,
    polyline_length_px,
    shape_centroid_px,
)
from librequad.core.models import (
    ActiveBounds,
    PointAnnotation,
    ShapeAnnotation,
    ShapeType,
    TaxonomyCatalog,
)
from librequad.ui.qt_compat import (
    QtCore,
    QtGui,
    QtWidgets,
    Signal,
    qenum,
    rgb_array_to_qpixmap,
)


class CanvasToolMode(str, Enum):
    PAN_SELECT = "pan_select"
    DRAW_BOUNDS = "draw_bounds"
    CALIBRATE_SCALE = "calibrate_scale"
    PICK_4_CORNERS = "pick_4_corners"
    DRAW_POLYGON = "draw_polygon"
    DRAW_FREEHAND = "draw_freehand"
    DRAW_ELLIPSE = "draw_ellipse"
    DRAW_POLYLINE = "draw_polyline"
    AI_CLICK_SEGMENT = "ai_click_segment"


class QuadratCanvasView(QtWidgets.QGraphicsView):
    """Zoomable, pannable photoquadrat canvas with active border, grid, points, and planar/linear shapes."""

    cursorMoved = Signal(float, float, float)  # x_px, y_px, zoom_pct
    pointSelected = Signal(int)  # 0-based index in points list
    shapeSelected = Signal(int)  # 0-based index in shapes list
    activeBoundsDrawn = Signal(object)  # ActiveBounds
    scaleLineMeasured = Signal(object, object)  # (x1, y1), (x2, y2)
    perspectiveCornersPicked = Signal(object)  # list[(x, y)] of length 4
    shapeCreated = Signal(object, object)  # ShapeType, list[(x, y)]
    shapeVertexDragStarted = Signal(int)  # shape_idx (before mutation)
    shapeVerticesChanged = Signal(int, object)  # shape_idx, list[(x, y)]
    aiSegmentClicked = Signal(float, float)  # seed_x_px, seed_y_px
    toolModeChanged = Signal(object)  # CanvasToolMode

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._scene = QtWidgets.QGraphicsScene(self)
        self.setScene(self._scene)
        self.setFrameShape(qenum(QtWidgets.QFrame, "Shape", "NoFrame"))
        # Let external file/folder drag & drop bubble up to MainWindow
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)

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
        self.setBackgroundBrush(QtGui.QBrush(QtGui.QColor("#090E1A")))

        self._pixmap_item: QtWidgets.QGraphicsPixmapItem | None = None
        self._overlay_items: list[QtWidgets.QGraphicsItem] = []
        self._preview_items: list[QtWidgets.QGraphicsItem] = []
        self._img_w: int = 0
        self._img_h: int = 0

        self._bounds: ActiveBounds | None = None
        self._show_grid: bool = True
        self._hide_overlays: bool = False
        self._points: list[PointAnnotation] = []
        self._shapes: list[ShapeAnnotation] = []
        self._active_point_idx: int = -1
        self._active_shape_idx: int = -1
        self._taxonomy: TaxonomyCatalog | None = None

        # Interactive tool state
        self._tool_mode: CanvasToolMode = CanvasToolMode.PAN_SELECT
        self._draft_vertices: list[tuple[float, float]] = []
        self._hover_scene_pt: tuple[float, float] | None = None
        self._is_dragging_shape: bool = False
        self._dragging_vertex: tuple[int, int] | None = None  # (shape_idx, vertex_idx)

    @property
    def zoom_percent(self) -> float:
        return round(self.transform().m11() * 100.0, 1)

    @property
    def active_point_index(self) -> int:
        return self._active_point_idx

    @property
    def active_shape_index(self) -> int:
        return self._active_shape_idx

    @property
    def tool_mode(self) -> CanvasToolMode:
        return self._tool_mode

    @property
    def show_grid(self) -> bool:
        return self._show_grid

    @property
    def hide_overlays(self) -> bool:
        return self._hide_overlays

    def set_hide_overlays(self, hidden: bool) -> None:
        self._hide_overlays = bool(hidden)
        self.refresh_overlays()

    def set_taxonomy(self, catalog: TaxonomyCatalog | None) -> None:
        self._taxonomy = catalog
        self.refresh_overlays()

    def set_image_rgb(self, rgb: np.ndarray, *, reset_view: bool = False) -> None:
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
        shapes: list[ShapeAnnotation] | None = None,
        active_shape_idx: int = -1,
    ) -> None:
        self._bounds = bounds
        self._points = list(points)
        if shapes is not None:
            self._shapes = list(shapes)

        if not self._points:
            self._active_point_idx = -1
        elif 0 <= active_point_idx < len(self._points):
            self._active_point_idx = active_point_idx
        elif active_point_idx == -1 and active_shape_idx >= 0:
            self._active_point_idx = -1
        elif self._active_point_idx < 0 or self._active_point_idx >= len(self._points):
            self._active_point_idx = 0

        if not self._shapes or active_shape_idx < 0 or active_shape_idx >= len(self._shapes):
            self._active_shape_idx = -1
        else:
            self._active_shape_idx = active_shape_idx

        self.refresh_overlays()

    def set_active_point_index(self, index: int, *, center_on_point: bool = False) -> None:
        if not self._points:
            self._active_point_idx = -1
            return
        clamped = max(0, min(index, len(self._points) - 1))
        self._active_point_idx = clamped
        self._active_shape_idx = -1
        self.refresh_overlays()
        if center_on_point:
            pt = self._points[clamped]
            self.centerOn(pt.x_px, pt.y_px)

    def set_active_shape_index(self, index: int) -> None:
        if not self._shapes or not (0 <= index < len(self._shapes)):
            self._active_shape_idx = -1
        else:
            self._active_shape_idx = index
            self._active_point_idx = -1
        self.refresh_overlays()

    def set_show_grid(self, visible: bool) -> None:
        self._show_grid = visible
        self.refresh_overlays()

    def set_canvas_background(self, color_hex: str) -> None:
        self.setBackgroundBrush(QtGui.QBrush(QtGui.QColor(color_hex)))

    def set_tool_mode(self, mode: CanvasToolMode) -> None:
        self._tool_mode = mode
        self._draft_vertices.clear()
        self._is_dragging_shape = False
        self._clear_preview_items()

        if mode == CanvasToolMode.PAN_SELECT:
            self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "ScrollHandDrag"))
            self.viewport().unsetCursor()
        else:
            self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "NoDrag"))
            self.viewport().setCursor(qenum(QtCore.Qt, "CursorShape", "CrossCursor"))
        self.toolModeChanged.emit(mode)

    def set_draw_bounds_mode(self, enabled: bool) -> None:
        self.set_tool_mode(CanvasToolMode.DRAW_BOUNDS if enabled else CanvasToolMode.PAN_SELECT)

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
        pad_x = self._img_w * 0.03
        pad_y = self._img_h * 0.03
        aspect = qenum(QtCore.Qt, "AspectRatioMode", "KeepAspectRatio")
        self.fitInView(
            QtCore.QRectF(-pad_x, -pad_y, float(self._img_w) + 2 * pad_x, float(self._img_h) + 2 * pad_y),
            aspect,
        )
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

    def _clamp_scene_pt(self, pt: QtCore.QPointF) -> tuple[float, float]:
        x = min(max(0.0, float(pt.x())), float(max(1, self._img_w)))
        y = min(max(0.0, float(pt.y())), float(max(1, self._img_h)))
        return x, y

    def _clear_preview_items(self) -> None:
        for item in self._preview_items:
            self._scene.removeItem(item)
        self._preview_items.clear()

    def _refresh_preview_items(self) -> None:
        self._clear_preview_items()
        if not self._draft_vertices:
            return

        pen = QtGui.QPen(QtGui.QColor("#FFBE0B"), 2.2)
        pen.setCosmetic(True)

        mode = self._tool_mode
        pts = list(self._draft_vertices)
        if self._hover_scene_pt is not None and mode in (
            CanvasToolMode.DRAW_POLYGON,
            CanvasToolMode.DRAW_POLYLINE,
            CanvasToolMode.CALIBRATE_SCALE,
        ):
            pts.append(self._hover_scene_pt)

        if mode in (CanvasToolMode.DRAW_BOUNDS, CanvasToolMode.DRAW_ELLIPSE) and len(pts) >= 2:
            x0, y0 = min(pts[0][0], pts[-1][0]), min(pts[0][1], pts[-1][1])
            w = max(1.0, abs(pts[-1][0] - pts[0][0]))
            h = max(1.0, abs(pts[-1][1] - pts[0][1]))
            rect = QtCore.QRectF(x0, y0, w, h)
            if mode == CanvasToolMode.DRAW_ELLIPSE:
                it = self._scene.addEllipse(rect, pen, QtGui.QBrush(QtGui.QColor(255, 190, 11, 45)))
            else:
                it = self._scene.addRect(rect, pen)
            it.setZValue(25.0)
            self._preview_items.append(it)
            return

        # Draw segments + vertex markers (used for polygon, polyline, freehand, scale, and 4-corners)
        for i in range(len(pts) - 1):
            ln = self._scene.addLine(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], pen)
            ln.setZValue(25.0)
            self._preview_items.append(ln)

        if mode == CanvasToolMode.PICK_4_CORNERS:
            font = QtGui.QFont("Sans Serif", 11)
            font.setBold(True)
            for idx, (vx, vy) in enumerate(self._draft_vertices, start=1):
                dot = self._scene.addEllipse(vx - 5, vy - 5, 10, 10, pen, QtGui.QBrush(QtGui.QColor("#FF3366")))
                dot.setZValue(26.0)
                lbl = self._scene.addSimpleText(str(idx), font)
                lbl.setBrush(QtGui.QBrush(QtGui.QColor("#FFBE0B")))
                lbl.setPos(vx + 6, vy - 16)
                lbl.setZValue(26.0)
                self._preview_items.extend([dot, lbl])

    def refresh_overlays(self) -> None:
        for item in self._overlay_items:
            self._scene.removeItem(item)
        self._overlay_items.clear()

        if self._img_w <= 0 or self._img_h <= 0:
            return

        photo_pen = QtGui.QPen(QtGui.QColor(148, 163, 184, 90), 1.0)
        photo_pen.setCosmetic(True)
        photo_frame = self._scene.addRect(
            QtCore.QRectF(0.0, 0.0, float(self._img_w), float(self._img_h)),
            photo_pen,
        )
        photo_frame.setZValue(1.0)
        self._overlay_items.append(photo_frame)

        if self._hide_overlays:
            return

        base_unit = max(6.0, min(self._img_w, self._img_h) / 180.0)
        font = QtGui.QFont("Sans Serif")
        font.setPixelSize(int(max(11, round(base_unit * 1.45))))
        font.setBold(True)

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

        # 2. Planar Area & Linear Length Shapes
        for s_idx, shp in enumerate(self._shapes):
            if not shp.vertices_px:
                continue
            is_sel = s_idx == self._active_shape_idx
            if shp.code and self._taxonomy is not None:
                hex_col = self._taxonomy.effective_color(shp.code, fallback="#06D6A0")
            else:
                hex_col = "#06D6A0"

            qcol = QtGui.QColor(hex_col)
            stroke = QtGui.QPen(QtGui.QColor("#FF3366") if is_sel else qcol, 2.8 if is_sel else 2.0)
            stroke.setCosmetic(True)
            fill_col = QtGui.QColor(qcol.red(), qcol.green(), qcol.blue(), 85 if is_sel else 50)
            brush = QtGui.QBrush(fill_col)

            if shp.shape_type == ShapeType.ELLIPSE and len(shp.vertices_px) >= 2:
                xs = [v[0] for v in shp.vertices_px]
                ys = [v[1] for v in shp.vertices_px]
                erect = QtCore.QRectF(min(xs), min(ys), max(1.0, max(xs) - min(xs)), max(1.0, max(ys) - min(ys)))
                el_item = self._scene.addEllipse(erect, stroke, brush)
                el_item.setZValue(7.0)
                self._overlay_items.append(el_item)
            elif shp.shape_type in (ShapeType.POLYGON, ShapeType.FREEHAND) and len(shp.vertices_px) >= 3:
                qpoly = QtGui.QPolygonF([QtCore.QPointF(vx, vy) for vx, vy in shp.vertices_px])
                p_item = self._scene.addPolygon(qpoly, stroke, brush)
                p_item.setZValue(7.0)
                self._overlay_items.append(p_item)
            elif shp.shape_type == ShapeType.POLYLINE and len(shp.vertices_px) >= 2:
                path = QtGui.QPainterPath(QtCore.QPointF(*shp.vertices_px[0]))
                for vx, vy in shp.vertices_px[1:]:
                    path.lineTo(vx, vy)
                l_item = self._scene.addPath(path, stroke)
                l_item.setZValue(7.5)
                self._overlay_items.append(l_item)

            # Shape metric & code caption
            cx, cy = shape_centroid_px(shp)
            code_part = shp.code or f"S{shp.id}"
            if shp.shape_type == ShapeType.POLYLINE:
                metric_str = (
                    f"{shp.length_cm:.2f} cm"
                    if shp.length_cm is not None
                    else f"{polyline_length_px(shp.vertices_px):.0f} px"
                )
            else:
                metric_str = (
                    f"{shp.area_cm2:.2f} cm²"
                    if shp.area_cm2 is not None
                    else f"{polygon_area_px2(shp.vertices_px):.0f} px²"
                )
            s_lbl = self._scene.addSimpleText(f"{code_part} ({metric_str})", font)
            s_lbl.setBrush(QtGui.QBrush(QtGui.QColor("#FFFFFF" if is_sel else hex_col)))
            s_pen = QtGui.QPen(QtGui.QColor(0, 0, 0, 220), 0.8)
            s_pen.setCosmetic(True)
            s_lbl.setPen(s_pen)
            s_lbl.setPos(cx, cy)
            s_lbl.setZValue(8.5)
            self._overlay_items.append(s_lbl)

            if is_sel:
                handle_pen = QtGui.QPen(QtGui.QColor("#FF3366"), 1.8)
                handle_pen.setCosmetic(True)
                handle_brush = QtGui.QBrush(QtGui.QColor("#FFFFFF"))
                hr = max(3.5, base_unit * 0.55)
                step = max(1, len(shp.vertices_px) // 24) if shp.shape_type == ShapeType.FREEHAND else 1
                for v_idx in range(0, len(shp.vertices_px), step):
                    vx, vy = shp.vertices_px[v_idx]
                    h_dot = self._scene.addEllipse(vx - hr, vy - hr, hr * 2, hr * 2, handle_pen, handle_brush)
                    h_dot.setZValue(9.2)
                    self._overlay_items.append(h_dot)

        # 3. Point markers with crosshairs, 3-domain color, and active highlight ring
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

    def finish_active_drawing(self) -> None:
        """Finalize multi-click polygon or polyline drawing when Enter, double-click, or right-click occurs."""
        mode = self._tool_mode
        verts = list(self._draft_vertices)
        if mode == CanvasToolMode.DRAW_POLYGON and len(verts) >= 3:
            self.set_tool_mode(CanvasToolMode.PAN_SELECT)
            self.shapeCreated.emit(ShapeType.POLYGON, verts)
        elif mode == CanvasToolMode.DRAW_POLYLINE and len(verts) >= 2:
            self.set_tool_mode(CanvasToolMode.PAN_SELECT)
            self.shapeCreated.emit(ShapeType.POLYLINE, verts)

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_in()
        elif delta < 0:
            self.zoom_out()
        event.accept()

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._tool_mode in (CanvasToolMode.DRAW_POLYGON, CanvasToolMode.DRAW_POLYLINE):
            self.finish_active_drawing()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        left_btn = qenum(QtCore.Qt, "MouseButton", "LeftButton")
        right_btn = qenum(QtCore.Qt, "MouseButton", "RightButton")
        scene_pt = self.mapToScene(event.pos())
        cx, cy = self._clamp_scene_pt(scene_pt)

        if self._tool_mode in (CanvasToolMode.DRAW_POLYGON, CanvasToolMode.DRAW_POLYLINE):
            if event.button() == left_btn:
                self._draft_vertices.append((cx, cy))
                self._refresh_preview_items()
                event.accept()
                return
            if event.button() == right_btn:
                self.finish_active_drawing()
                event.accept()
                return

        if self._tool_mode == CanvasToolMode.AI_CLICK_SEGMENT and event.button() == left_btn and self._img_w > 0:
            self.aiSegmentClicked.emit(cx, cy)
            event.accept()
            return

        if self._tool_mode == CanvasToolMode.PICK_4_CORNERS and event.button() == left_btn:
            self._draft_vertices.append((cx, cy))
            self._refresh_preview_items()
            if len(self._draft_vertices) == 4:
                picked = list(self._draft_vertices)
                self.set_tool_mode(CanvasToolMode.PAN_SELECT)
                self.perspectiveCornersPicked.emit(picked)
            event.accept()
            return

        if (
            self._tool_mode
            in (
                CanvasToolMode.DRAW_BOUNDS,
                CanvasToolMode.CALIBRATE_SCALE,
                CanvasToolMode.DRAW_ELLIPSE,
                CanvasToolMode.DRAW_FREEHAND,
            )
            and event.button() == left_btn
            and self._img_w > 0
        ):
            self._is_dragging_shape = True
            self._draft_vertices = [(cx, cy)]
            self._refresh_preview_items()
            event.accept()
            return

        if self._tool_mode == CanvasToolMode.PAN_SELECT and event.button() == left_btn:
            scale = max(self.transform().m11(), 1e-4)

            # 0. Hit-test draggable vertex handles of the currently selected shape first
            if 0 <= self._active_shape_idx < len(self._shapes):
                sel_shp = self._shapes[self._active_shape_idx]
                v_hit_rad = 14.0 / scale
                best_v = -1
                best_vd = v_hit_rad
                for v_idx, (vx, vy) in enumerate(sel_shp.vertices_px):
                    vd = math.hypot(vx - scene_pt.x(), vy - scene_pt.y())
                    if vd <= best_vd:
                        best_vd = vd
                        best_v = v_idx
                if best_v >= 0:
                    self.shapeVertexDragStarted.emit(self._active_shape_idx)
                    self._dragging_vertex = (self._active_shape_idx, best_v)
                    self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "NoDrag"))
                    event.accept()
                    return

            hit_radius_scene = 18.0 / scale

            # 1. Hit-test points first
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

            # 2. Hit-test vector shapes (reverse order so topmost shape wins)
            for s_idx in range(len(self._shapes) - 1, -1, -1):
                if point_in_shape(scene_pt.x(), scene_pt.y(), self._shapes[s_idx], tolerance_px=10.0 / scale):
                    self.set_active_shape_index(s_idx)
                    self.shapeSelected.emit(s_idx)
                    event.accept()
                    return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        scene_pt = self.mapToScene(event.pos())
        if self._img_w > 0 and self._img_h > 0:
            self.cursorMoved.emit(scene_pt.x(), scene_pt.y(), self.zoom_percent)

        cx, cy = self._clamp_scene_pt(scene_pt)
        self._hover_scene_pt = (cx, cy)

        if self._dragging_vertex is not None:
            s_idx, v_idx = self._dragging_vertex
            if 0 <= s_idx < len(self._shapes) and 0 <= v_idx < len(self._shapes[s_idx].vertices_px):
                self._shapes[s_idx].vertices_px[v_idx] = (cx, cy)
                self.refresh_overlays()
                self.shapeVerticesChanged.emit(s_idx, list(self._shapes[s_idx].vertices_px))
                event.accept()
                return

        if self._is_dragging_shape:
            if self._tool_mode == CanvasToolMode.DRAW_FREEHAND:
                self._draft_vertices.append((cx, cy))
            else:
                self._draft_vertices = [self._draft_vertices[0], (cx, cy)]
            self._refresh_preview_items()
            event.accept()
            return

        if self._tool_mode in (CanvasToolMode.DRAW_POLYGON, CanvasToolMode.DRAW_POLYLINE) and self._draft_vertices:
            self._refresh_preview_items()
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        left_btn = qenum(QtCore.Qt, "MouseButton", "LeftButton")
        if self._dragging_vertex is not None and event.button() == left_btn:
            scene_pt = self.mapToScene(event.pos())
            cx, cy = self._clamp_scene_pt(scene_pt)
            s_idx, v_idx = self._dragging_vertex
            self._dragging_vertex = None
            if self._tool_mode == CanvasToolMode.PAN_SELECT:
                self.setDragMode(qenum(QtWidgets.QGraphicsView, "DragMode", "ScrollHandDrag"))
            if 0 <= s_idx < len(self._shapes) and 0 <= v_idx < len(self._shapes[s_idx].vertices_px):
                self._shapes[s_idx].vertices_px[v_idx] = (cx, cy)
                self.refresh_overlays()
                self.shapeVerticesChanged.emit(s_idx, list(self._shapes[s_idx].vertices_px))
            event.accept()
            return

        if self._is_dragging_shape and event.button() == left_btn:
            scene_pt = self.mapToScene(event.pos())
            cx, cy = self._clamp_scene_pt(scene_pt)
            mode = self._tool_mode
            start_pt = self._draft_vertices[0]

            if mode == CanvasToolMode.DRAW_BOUNDS:
                x0, y0 = min(start_pt[0], cx), min(start_pt[1], cy)
                x1, y1 = max(start_pt[0], cx), max(start_pt[1], cy)
                self.set_tool_mode(CanvasToolMode.PAN_SELECT)
                if (x1 - x0) >= 10.0 and (y1 - y0) >= 10.0:
                    rows = self._bounds.grid_rows if self._bounds is not None else 5
                    cols = self._bounds.grid_cols if self._bounds is not None else 5
                    new_bounds = ActiveBounds(x0, y0, x1, y1, grid_rows=rows, grid_cols=cols)
                    self._bounds = new_bounds
                    self.refresh_overlays()
                    self.activeBoundsDrawn.emit(new_bounds)
            elif mode == CanvasToolMode.CALIBRATE_SCALE:
                self.set_tool_mode(CanvasToolMode.PAN_SELECT)
                if math.hypot(cx - start_pt[0], cy - start_pt[1]) >= 3.0:
                    self.scaleLineMeasured.emit(start_pt, (cx, cy))
            elif mode == CanvasToolMode.DRAW_ELLIPSE:
                self.set_tool_mode(CanvasToolMode.PAN_SELECT)
                if abs(cx - start_pt[0]) >= 4.0 and abs(cy - start_pt[1]) >= 4.0:
                    self.shapeCreated.emit(ShapeType.ELLIPSE, [start_pt, (cx, cy)])
            elif mode == CanvasToolMode.DRAW_FREEHAND:
                raw_verts = list(self._draft_vertices) + [(cx, cy)]
                clean_verts = decimate_freehand_vertices(raw_verts, min_step_px=3.5)
                self.set_tool_mode(CanvasToolMode.PAN_SELECT)
                if len(clean_verts) >= 3:
                    self.shapeCreated.emit(ShapeType.FREEHAND, clean_verts)

            event.accept()
            return

        super().mouseReleaseEvent(event)
