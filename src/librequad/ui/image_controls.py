"""Right-side dock widget for non-destructive underwater filters, virtual grid, and EXIF readout."""

from __future__ import annotations

from librequad.core.models import ActiveBounds, ExifMetadata, VisualFilterSettings
from librequad.i18n import tr
from librequad.ui.qt_compat import QtCore, QtWidgets, Signal, qenum


class ImageControlsPanel(QtWidgets.QWidget):
    """Non-destructive visual sliders, active border/grid settings, and EXIF metadata card."""

    filtersChanged = Signal(object)  # VisualFilterSettings
    gridConfigChanged = Signal(int, int)  # rows, cols
    insetMarginRequested = Signal(float)  # margin percent [0..40]

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._suppress_signals = False
        self._debounce = QtCore.QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(30)
        self._debounce.timeout.connect(self._emit_filters)

        self._build_ui()
        self.retranslate_ui()

    def _make_slider_row(
        self,
        form: QtWidgets.QGridLayout,
        row: int,
        min_int: int,
        max_int: int,
        default_int: int,
    ) -> tuple[QtWidgets.QLabel, QtWidgets.QSlider, QtWidgets.QLabel]:
        lbl_title = QtWidgets.QLabel()
        slider = QtWidgets.QSlider(qenum(QtCore.Qt, "Orientation", "Horizontal"))
        slider.setRange(min_int, max_int)
        slider.setValue(default_int)
        lbl_val = QtWidgets.QLabel()
        lbl_val.setFixedWidth(48)
        lbl_val.setAlignment(
            qenum(QtCore.Qt, "AlignmentFlag", "AlignRight")
            | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter")
        )
        slider.valueChanged.connect(self._on_slider_moved)

        form.addWidget(lbl_title, row, 0)
        form.addWidget(slider, row, 1)
        form.addWidget(lbl_val, row, 2)
        return lbl_title, slider, lbl_val

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        # 1. Underwater Visual Filters Group
        self._grp_filters = QtWidgets.QGroupBox()
        f_grid = QtWidgets.QGridLayout(self._grp_filters)
        f_grid.setHorizontalSpacing(6)
        f_grid.setVerticalSpacing(4)

        self._lbl_bright, self._sld_bright, self._val_bright = self._make_slider_row(f_grid, 0, -60, 60, 0)
        self._lbl_contrast, self._sld_contrast, self._val_contrast = self._make_slider_row(f_grid, 1, 40, 250, 100)
        self._lbl_gamma, self._sld_gamma, self._val_gamma = self._make_slider_row(f_grid, 2, 40, 250, 100)
        self._lbl_deblue, self._sld_deblue, self._val_deblue = self._make_slider_row(f_grid, 3, -100, 100, 0)
        self._lbl_dehaze, self._sld_dehaze, self._val_dehaze = self._make_slider_row(f_grid, 4, 0, 100, 0)
        self._lbl_sharpen, self._sld_sharpen, self._val_sharpen = self._make_slider_row(f_grid, 5, 0, 150, 0)

        self._btn_reset_filters = QtWidgets.QPushButton()
        self._btn_reset_filters.clicked.connect(self.reset_filters)
        f_grid.addWidget(self._btn_reset_filters, 6, 0, 1, 3)
        root.addWidget(self._grp_filters)

        # 2. Active Border & Virtual Grid Group
        self._grp_bounds = QtWidgets.QGroupBox()
        b_layout = QtWidgets.QGridLayout(self._grp_bounds)

        self._lbl_rows = QtWidgets.QLabel()
        self._spn_rows = QtWidgets.QSpinBox()
        self._spn_rows.setRange(1, 30)
        self._spn_rows.setValue(5)
        self._spn_rows.valueChanged.connect(self._on_grid_spin_changed)

        self._lbl_cols = QtWidgets.QLabel()
        self._spn_cols = QtWidgets.QSpinBox()
        self._spn_cols.setRange(1, 30)
        self._spn_cols.setValue(5)
        self._spn_cols.valueChanged.connect(self._on_grid_spin_changed)

        b_layout.addWidget(self._lbl_rows, 0, 0)
        b_layout.addWidget(self._spn_rows, 0, 1)
        b_layout.addWidget(self._lbl_cols, 0, 2)
        b_layout.addWidget(self._spn_cols, 0, 3)

        self._lbl_margin = QtWidgets.QLabel()
        self._spn_margin = QtWidgets.QDoubleSpinBox()
        self._spn_margin.setRange(0.0, 40.0)
        self._spn_margin.setSingleStep(1.0)
        self._spn_margin.setDecimals(1)
        self._spn_margin.setValue(5.0)
        self._spn_margin.setSuffix(" %")
        self._btn_apply_margin = QtWidgets.QPushButton()
        self._btn_apply_margin.clicked.connect(
            lambda: self.insetMarginRequested.emit(float(self._spn_margin.value()))
        )

        b_layout.addWidget(self._lbl_margin, 1, 0, 1, 2)
        b_layout.addWidget(self._spn_margin, 1, 2)
        b_layout.addWidget(self._btn_apply_margin, 1, 3)
        root.addWidget(self._grp_bounds)

        # 3. EXIF / GPS / Dimensions Card
        self._grp_exif = QtWidgets.QGroupBox()
        e_form = QtWidgets.QFormLayout(self._grp_exif)
        e_form.setSpacing(4)

        self._lbl_k_dim = QtWidgets.QLabel()
        self._val_dim = QtWidgets.QLabel("—")
        self._lbl_k_cam = QtWidgets.QLabel()
        self._val_cam = QtWidgets.QLabel("—")
        self._lbl_k_dt = QtWidgets.QLabel()
        self._val_dt = QtWidgets.QLabel("—")
        self._lbl_k_gps = QtWidgets.QLabel()
        self._val_gps = QtWidgets.QLabel("—")
        self._lbl_k_depth = QtWidgets.QLabel()
        self._val_depth = QtWidgets.QLabel("—")
        self._lbl_k_pts = QtWidgets.QLabel()
        self._val_pts = QtWidgets.QLabel("—")
        self._lbl_k_scale = QtWidgets.QLabel()
        self._val_scale = QtWidgets.QLabel("—")

        e_form.addRow(self._lbl_k_dim, self._val_dim)
        e_form.addRow(self._lbl_k_cam, self._val_cam)
        e_form.addRow(self._lbl_k_dt, self._val_dt)
        e_form.addRow(self._lbl_k_gps, self._val_gps)
        e_form.addRow(self._lbl_k_depth, self._val_depth)
        e_form.addRow(self._lbl_k_pts, self._val_pts)
        e_form.addRow(self._lbl_k_scale, self._val_scale)
        root.addWidget(self._grp_exif)

        root.addStretch(1)
        self._refresh_slider_labels()

    def retranslate_ui(self) -> None:
        self._grp_filters.setTitle(tr("filters.group"))
        self._lbl_bright.setText(tr("filters.brightness"))
        self._lbl_contrast.setText(tr("filters.contrast"))
        self._lbl_gamma.setText(tr("filters.gamma"))
        self._lbl_deblue.setText(tr("filters.deblue"))
        self._lbl_dehaze.setText(tr("filters.dehaze"))
        self._lbl_sharpen.setText(tr("filters.sharpen"))
        self._btn_reset_filters.setText(tr("filters.reset"))

        self._grp_bounds.setTitle(tr("bounds.group"))
        self._lbl_rows.setText(tr("bounds.rows"))
        self._lbl_cols.setText(tr("bounds.cols"))
        self._lbl_margin.setText(tr("bounds.margin_pct"))
        self._btn_apply_margin.setText(tr("bounds.apply_margin"))

        self._grp_exif.setTitle(tr("exif.group"))
        self._lbl_k_dim.setText(tr("exif.dimensions"))
        self._lbl_k_cam.setText(tr("exif.camera"))
        self._lbl_k_dt.setText(tr("exif.datetime"))
        self._lbl_k_gps.setText(tr("exif.gps"))
        self._lbl_k_depth.setText(tr("exif.depth"))
        self._lbl_k_pts.setText(tr("exif.points"))
        self._lbl_k_scale.setText(tr("exif.scale"))

    def current_filter_settings(self) -> VisualFilterSettings:
        return VisualFilterSettings(
            brightness=self._sld_bright.value() / 100.0,
            contrast=self._sld_contrast.value() / 100.0,
            gamma=self._sld_gamma.value() / 100.0,
            deblue_degreen=self._sld_deblue.value() / 100.0,
            clahe_clip=self._sld_dehaze.value() / 100.0,
            sharpen=self._sld_sharpen.value() / 100.0,
        )

    def set_filter_settings(self, vf: VisualFilterSettings) -> None:
        self._suppress_signals = True
        try:
            self._sld_bright.setValue(int(round(vf.brightness * 100.0)))
            self._sld_contrast.setValue(int(round(vf.contrast * 100.0)))
            self._sld_gamma.setValue(int(round(vf.gamma * 100.0)))
            self._sld_deblue.setValue(int(round(vf.deblue_degreen * 100.0)))
            self._sld_dehaze.setValue(int(round(vf.clahe_clip * 100.0)))
            self._sld_sharpen.setValue(int(round(vf.sharpen * 100.0)))
            self._refresh_slider_labels()
        finally:
            self._suppress_signals = False

    def reset_filters(self) -> None:
        self.set_filter_settings(VisualFilterSettings())
        self.filtersChanged.emit(self.current_filter_settings())

    def set_bounds_state(self, bounds: ActiveBounds | None) -> None:
        if bounds is None:
            return
        self._suppress_signals = True
        try:
            self._spn_rows.setValue(max(1, bounds.grid_rows))
            self._spn_cols.setValue(max(1, bounds.grid_cols))
        finally:
            self._suppress_signals = False

    def update_metadata_display(
        self,
        width_px: int,
        height_px: int,
        exif: ExifMetadata,
        assigned_points: int,
        total_points: int,
        pixels_per_cm: float | None = None,
        total_shapes: int = 0,
    ) -> None:
        na = tr("exif.na")
        self._val_dim.setText(f"{width_px} × {height_px} px" if width_px > 0 else na)
        self._val_cam.setText(exif.camera_model or na)
        self._val_dt.setText(exif.datetime or na)
        if exif.gps_lat is not None and exif.gps_lon is not None:
            self._val_gps.setText(f"{exif.gps_lat:.5f}, {exif.gps_lon:.5f}")
        else:
            self._val_gps.setText(na)
        self._val_depth.setText(f"{exif.depth_m:.1f} m" if exif.depth_m is not None else na)
        self._val_pts.setText(f"{assigned_points} / {total_points}")
        scale_txt = f"{pixels_per_cm:.1f} px/cm" if pixels_per_cm else na
        self._val_scale.setText(f"{scale_txt} | {total_shapes}")

    def _refresh_slider_labels(self) -> None:
        self._val_bright.setText(f"{self._sld_bright.value():+d}%")
        self._val_contrast.setText(f"{self._sld_contrast.value() / 100.0:.2f}×")
        self._val_gamma.setText(f"{self._sld_gamma.value() / 100.0:.2f}")
        self._val_deblue.setText(f"{self._sld_deblue.value():+d}%")
        self._val_dehaze.setText(f"{self._sld_dehaze.value()}%")
        self._val_sharpen.setText(f"{self._sld_sharpen.value()}%")

    def _on_slider_moved(self) -> None:
        self._refresh_slider_labels()
        if not self._suppress_signals:
            self._debounce.start()

    def _emit_filters(self) -> None:
        self.filtersChanged.emit(self.current_filter_settings())

    def _on_grid_spin_changed(self) -> None:
        if not self._suppress_signals:
            self.gridConfigChanged.emit(int(self._spn_rows.value()), int(self._spn_cols.value()))
