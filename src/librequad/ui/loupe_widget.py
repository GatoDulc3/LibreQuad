"""Dynamic high-magnification loupe widget centered on the active point or cursor."""

from __future__ import annotations

import numpy as np

from librequad.core.image_pipeline import extract_loupe_patch
from librequad.core.models import PointAnnotation
from librequad.i18n import tr
from librequad.ui.qt_compat import (
    QtCore,
    QtGui,
    QtWidgets,
    qenum,
    rgb_array_to_qpixmap,
)


class LoupeWidget(QtWidgets.QWidget):
    """Displays a magnified crop around the active point (or cursor) with target crosshairs."""

    VIEW_SIZE_PX = 220

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._rgb: np.ndarray | None = None
        self._target_x: float = 0.0
        self._target_y: float = 0.0
        self._active_point: PointAnnotation | None = None
        self._zoom_factor: int = 4

        self._build_ui()
        self.retranslate_ui()

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        top_bar = QtWidgets.QHBoxLayout()
        self._lbl_zoom = QtWidgets.QLabel()
        self._cmb_zoom = QtWidgets.QComboBox()
        for z in (2, 4, 8, 12):
            self._cmb_zoom.addItem(f"{z}×", z)
        self._cmb_zoom.setCurrentIndex(1)  # 4x default
        self._cmb_zoom.currentIndexChanged.connect(self._on_zoom_changed)

        self._chk_follow_cursor = QtWidgets.QCheckBox()
        self._chk_follow_cursor.setChecked(False)
        self._chk_follow_cursor.toggled.connect(lambda _: self._refresh_patch())

        top_bar.addWidget(self._lbl_zoom)
        top_bar.addWidget(self._cmb_zoom)
        top_bar.addStretch(1)
        top_bar.addWidget(self._chk_follow_cursor)
        layout.addLayout(top_bar)

        self._img_label = QtWidgets.QLabel()
        self._img_label.setFixedSize(self.VIEW_SIZE_PX, self.VIEW_SIZE_PX)
        self._img_label.setAlignment(qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"))
        self._img_label.setStyleSheet(
            "background-color: #161B22; border: 1px solid #30363D; color: #8B949E; border-radius: 4px;"
        )
        layout.addWidget(self._img_label, alignment=qenum(QtCore.Qt, "AlignmentFlag", "AlignHCenter"))

        self._lbl_point_info = QtWidgets.QLabel()
        self._lbl_point_info.setAlignment(qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"))
        self._lbl_point_info.setStyleSheet("font-weight: bold;")
        layout.addWidget(self._lbl_point_info)

    @property
    def follow_cursor(self) -> bool:
        return self._chk_follow_cursor.isChecked()

    def set_follow_cursor(self, enabled: bool) -> None:
        self._chk_follow_cursor.setChecked(enabled)

    def retranslate_ui(self) -> None:
        self._lbl_zoom.setText(tr("loupe.zoom"))
        self._chk_follow_cursor.setText(tr("loupe.follow_cursor"))
        self._update_info_text()
        if self._rgb is None:
            self._img_label.setText(tr("loupe.no_image"))

    def set_image_rgb(self, rgb: np.ndarray | None) -> None:
        self._rgb = rgb
        if rgb is not None and self._active_point is None:
            self._target_x = rgb.shape[1] * 0.5
            self._target_y = rgb.shape[0] * 0.5
        self._refresh_patch()

    def set_active_point(self, point: PointAnnotation | None) -> None:
        self._active_point = point
        if point is not None:
            self._target_x = point.x_px
            self._target_y = point.y_px
        self._update_info_text()
        self._refresh_patch()

    def update_cursor_position(self, x_px: float, y_px: float) -> None:
        if self._rgb is None:
            return
        if self._chk_follow_cursor.isChecked() or self._active_point is None:
            self._target_x = x_px
            self._target_y = y_px
            self._refresh_patch()

    def _on_zoom_changed(self) -> None:
        data = self._cmb_zoom.currentData()
        if isinstance(data, int) and data > 0:
            self._zoom_factor = data
            self._refresh_patch()

    def _update_info_text(self) -> None:
        if self._active_point is None:
            self._lbl_point_info.setText("—")
            return
        code_txt = self._active_point.code or tr("loupe.unassigned")
        self._lbl_point_info.setText(
            tr("loupe.point_info", label=self._active_point.label, code=code_txt)
        )

    def _refresh_patch(self) -> None:
        if self._rgb is None:
            self._img_label.setPixmap(QtGui.QPixmap())
            self._img_label.setText(tr("loupe.no_image"))
            return

        radius = max(8, self.VIEW_SIZE_PX // (2 * self._zoom_factor))
        patch = extract_loupe_patch(self._rgb, self._target_x, self._target_y, radius_px=radius)
        base_pix = rgb_array_to_qpixmap(patch)
        scaled = base_pix.scaled(
            self.VIEW_SIZE_PX,
            self.VIEW_SIZE_PX,
            qenum(QtCore.Qt, "AspectRatioMode", "KeepAspectRatio"),
            qenum(QtCore.Qt, "TransformationMode", "FastTransformation"),
        )

        # Draw crisp precision crosshair and center target gap
        painter = QtGui.QPainter(scaled)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        c = self.VIEW_SIZE_PX // 2
        gap = 7

        shadow_pen = QtGui.QPen(QtGui.QColor(0, 0, 0, 190), 3.0)
        fg_pen = QtGui.QPen(QtGui.QColor("#00F5D4"), 1.5)
        for pen in (shadow_pen, fg_pen):
            painter.setPen(pen)
            painter.drawLine(0, c, c - gap, c)
            painter.drawLine(c + gap, c, self.VIEW_SIZE_PX, c)
            painter.drawLine(c, 0, c, c - gap)
            painter.drawLine(c, c + gap, c, self.VIEW_SIZE_PX)
            painter.drawEllipse(QtCore.QPoint(c, c), gap, gap)
        painter.end()

        self._img_label.setPixmap(scaled)
