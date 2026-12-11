"""Interactive wide-angle / GoPro / underwater dome lens distortion correction dialog with live preview."""

from __future__ import annotations

import numpy as np

from librequad.core.models import LensCorrectionSettings
from librequad.core.raw_and_lens import LENS_PRESETS, undistort_rgb_image
from librequad.i18n import get_language
from librequad.ui.qt_compat import (
    QtCore,
    QtGui,
    QtWidgets,
    qenum,
    rgb_array_to_qpixmap,
)


class LensCorrectionDialog(QtWidgets.QDialog):
    """Configure preset or custom Brown-Conrady lens distortion parameters with live preview."""

    PREVIEW_MAX_W = 460
    PREVIEW_MAX_H = 340

    def __init__(
        self,
        source_rgb: np.ndarray,
        initial: LensCorrectionSettings,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        es = get_language() == "es"
        self.setWindowTitle(
            "Corrección de Lente Gran Angular / GoPro / Ojo de Pez"
            if es
            else "Wide-Angle / GoPro / Fisheye Lens Distortion Correction"
        )
        self.resize(740, 460)

        # Downsample source image once so live slider preview updates in <5 ms!
        h, w = source_rgb.shape[:2]
        step = max(1, max(w // self.PREVIEW_MAX_W, h // self.PREVIEW_MAX_H))
        self._thumb_rgb = np.ascontiguousarray(source_rgb[::step, ::step, :])
        self._suppress = False

        self._build_ui()
        self.set_settings(initial)

    def _build_ui(self) -> None:
        es = get_language() == "es"
        root = QtWidgets.QHBoxLayout(self)

        # Left form: Preset & coefficients
        left = QtWidgets.QVBoxLayout()
        form = QtWidgets.QFormLayout()

        self._cmb_preset = QtWidgets.QComboBox()
        for preset in LENS_PRESETS:
            self._cmb_preset.addItem(preset.name_es if es else preset.name_en, preset.preset_id)
        self._cmb_preset.addItem("Personalizado (Custom)" if es else "Custom Profile", "custom")
        self._cmb_preset.currentIndexChanged.connect(self._on_preset_changed)
        form.addRow("Perfil de cámara/lente:" if es else "Camera / Lens Profile:", self._cmb_preset)

        self._spn_k1 = self._make_coeff_spin(-1.20, 1.20, 0.01)
        self._spn_k2 = self._make_coeff_spin(-1.00, 1.00, 0.01)
        self._spn_k3 = self._make_coeff_spin(-0.50, 0.50, 0.005)
        self._spn_p1 = self._make_coeff_spin(-0.30, 0.30, 0.005)
        self._spn_p2 = self._make_coeff_spin(-0.30, 0.30, 0.005)

        form.addRow("Radial k1 (barril < 0):", self._spn_k1)
        form.addRow("Radial k2:", self._spn_k2)
        form.addRow("Radial k3:", self._spn_k3)
        form.addRow("Tangencial p1:", self._spn_p1)
        form.addRow("Tangencial p2:", self._spn_p2)
        left.addLayout(form)
        left.addStretch(1)

        btns = QtWidgets.QHBoxLayout()
        btn_reset = QtWidgets.QPushButton("Sin corrección" if es else "Reset (None)")
        btn_reset.clicked.connect(lambda: self._cmb_preset.setCurrentIndex(0))
        btn_cancel = QtWidgets.QPushButton("Cancelar" if es else "Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QtWidgets.QPushButton("Aplicar" if es else "Apply")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)

        btns.addWidget(btn_reset)
        btns.addStretch(1)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        left.addLayout(btns)
        root.addLayout(left, 1)

        # Right: Live preview with reference straight grid lines
        self._lbl_preview = QtWidgets.QLabel()
        self._lbl_preview.setFixedSize(self.PREVIEW_MAX_W, self.PREVIEW_MAX_H)
        self._lbl_preview.setAlignment(qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"))
        self._lbl_preview.setStyleSheet("background-color: #141922; border: 1px solid #30363D; border-radius: 4px;")
        root.addWidget(self._lbl_preview)

    def _make_coeff_spin(self, low: float, high: float, step: float) -> QtWidgets.QDoubleSpinBox:
        spn = QtWidgets.QDoubleSpinBox()
        spn.setRange(low, high)
        spn.setSingleStep(step)
        spn.setDecimals(4)
        spn.valueChanged.connect(self._on_coeff_edited)
        return spn

    def set_settings(self, s: LensCorrectionSettings) -> None:
        self._suppress = True
        try:
            p_idx = self._cmb_preset.findData(s.profile_name or ("none" if not s.enabled else "custom"))
            self._cmb_preset.setCurrentIndex(p_idx if p_idx >= 0 else (self._cmb_preset.count() - 1))
            self._spn_k1.setValue(s.k1 if s.enabled else 0.0)
            self._spn_k2.setValue(s.k2 if s.enabled else 0.0)
            self._spn_k3.setValue(s.k3 if s.enabled else 0.0)
            self._spn_p1.setValue(s.p1 if s.enabled else 0.0)
            self._spn_p2.setValue(s.p2 if s.enabled else 0.0)
        finally:
            self._suppress = False
        self._refresh_preview()

    def current_settings(self) -> LensCorrectionSettings:
        pid = str(self._cmb_preset.currentData())
        k1 = float(self._spn_k1.value())
        k2 = float(self._spn_k2.value())
        k3 = float(self._spn_k3.value())
        p1 = float(self._spn_p1.value())
        p2 = float(self._spn_p2.value())
        is_active = pid != "none" and any(abs(v) >= 1e-6 for v in (k1, k2, k3, p1, p2))
        return LensCorrectionSettings(
            enabled=is_active,
            profile_name=pid if is_active else "none",
            k1=k1 if is_active else 0.0,
            k2=k2 if is_active else 0.0,
            k3=k3 if is_active else 0.0,
            p1=p1 if is_active else 0.0,
            p2=p2 if is_active else 0.0,
        )

    def _on_preset_changed(self) -> None:
        if self._suppress:
            return
        pid = str(self._cmb_preset.currentData())
        for p in LENS_PRESETS:
            if p.preset_id == pid:
                self._suppress = True
                try:
                    self._spn_k1.setValue(p.k1)
                    self._spn_k2.setValue(p.k2)
                    self._spn_k3.setValue(p.k3)
                    self._spn_p1.setValue(p.p1)
                    self._spn_p2.setValue(p.p2)
                finally:
                    self._suppress = False
                break
        self._refresh_preview()

    def _on_coeff_edited(self) -> None:
        if self._suppress:
            return
        self._suppress = True
        try:
            custom_idx = self._cmb_preset.findData("custom")
            if custom_idx >= 0:
                self._cmb_preset.setCurrentIndex(custom_idx)
        finally:
            self._suppress = False
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        warped = undistort_rgb_image(self._thumb_rgb, self.current_settings())
        pix = rgb_array_to_qpixmap(warped).scaled(
            self.PREVIEW_MAX_W,
            self.PREVIEW_MAX_H,
            qenum(QtCore.Qt, "AspectRatioMode", "KeepAspectRatio"),
            qenum(QtCore.Qt, "TransformationMode", "SmoothTransformation"),
        )
        # Overlay reference straight alignment grid lines so barrel straightening is visually obvious
        painter = QtGui.QPainter(pix)
        pen = QtGui.QPen(QtGui.QColor(0, 229, 255, 115), 1.0)
        pen.setStyle(qenum(QtCore.Qt, "PenStyle", "DashLine"))
        painter.setPen(pen)
        pw, ph = pix.width(), pix.height()
        for frac in (0.15, 0.5, 0.85):
            painter.drawLine(int(pw * frac), 0, int(pw * frac), ph)
            painter.drawLine(0, int(ph * frac), pw, int(ph * frac))
        painter.end()
        self._lbl_preview.setPixmap(pix)
