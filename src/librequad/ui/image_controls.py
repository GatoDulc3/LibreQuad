"""Right-side inspector widget with tabs for underwater filters (+ presets), virtual grid, shapes list, and EXIF."""

from __future__ import annotations

from librequad.core.geometry import polygon_area_px2, polyline_length_px
from librequad.core.models import (
    ActiveBounds,
    ExifMetadata,
    ShapeAnnotation,
    ShapeType,
    TaxonomyCatalog,
    VisualFilterSettings,
)
from librequad.i18n import tr
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, Signal, qenum
from librequad.ui.theme import DARK_MARINE_PALETTE, ThemePalette

FILTER_PRESETS: dict[str, VisualFilterSettings] = {
    "green_water": VisualFilterSettings(
        brightness=0.04,
        contrast=1.18,
        gamma=1.05,
        deblue_degreen=0.55,
        clahe_clip=0.35,
        sharpen=0.25,
    ),
    "blue_water": VisualFilterSettings(
        brightness=0.05,
        contrast=1.14,
        gamma=1.08,
        deblue_degreen=0.72,
        clahe_clip=0.22,
        sharpen=0.20,
    ),
    "shadow": VisualFilterSettings(
        brightness=0.18,
        contrast=1.12,
        gamma=1.35,
        deblue_degreen=0.20,
        clahe_clip=0.45,
        sharpen=0.15,
    ),
}


class ImageControlsPanel(QtWidgets.QWidget):
    """Tabbed non-destructive visual sliders (+ 1-click presets), grid settings, shapes list, and EXIF card."""

    filtersChanged = Signal(object)  # VisualFilterSettings
    gridConfigChanged = Signal(int, int)  # rows, cols
    insetMarginRequested = Signal(float)  # margin percent [0..40]
    drawBoundsRequested = Signal()
    shapeFocusRequested = Signal(int)  # 0-based shape index
    shapeDeleteRequested = Signal(int)  # 0-based shape index
    shapeClearCodeRequested = Signal(int)  # 0-based shape index

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._suppress_signals = False
        self._suppress_shape_list_signals = False
        self._palette: ThemePalette = DARK_MARINE_PALETTE
        self._cached_shapes: list[ShapeAnnotation] = []
        self._cached_catalog: TaxonomyCatalog | None = None
        self._cached_active_shape_idx: int = -1
        self._cached_ppcm: float | None = None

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
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        self._tabs = QtWidgets.QTabWidget()
        self._tabs.setDocumentMode(False)
        root.addWidget(self._tabs, 1)

        # Tab 0: Underwater Visual Filters + 1-Click Presets
        self._tab_filters = QtWidgets.QWidget()
        f_outer = QtWidgets.QVBoxLayout(self._tab_filters)
        f_outer.setContentsMargins(10, 8, 10, 8)
        f_outer.setSpacing(7)

        self._lbl_filters_hint = QtWidgets.QLabel()
        self._lbl_filters_hint.setWordWrap(True)
        f_outer.addWidget(self._lbl_filters_hint)

        presets_row = QtWidgets.QHBoxLayout()
        presets_row.setSpacing(4)
        self._btn_preset_green = QtWidgets.QPushButton()
        self._btn_preset_green.clicked.connect(lambda: self.apply_filter_preset("green_water"))
        self._btn_preset_blue = QtWidgets.QPushButton()
        self._btn_preset_blue.clicked.connect(lambda: self.apply_filter_preset("blue_water"))
        self._btn_preset_shadow = QtWidgets.QPushButton()
        self._btn_preset_shadow.clicked.connect(lambda: self.apply_filter_preset("shadow"))
        presets_row.addWidget(self._btn_preset_green, 1)
        presets_row.addWidget(self._btn_preset_blue, 1)
        presets_row.addWidget(self._btn_preset_shadow, 1)
        f_outer.addLayout(presets_row)

        f_grid = QtWidgets.QGridLayout()
        f_grid.setHorizontalSpacing(8)
        f_grid.setVerticalSpacing(6)
        f_grid.setColumnStretch(1, 1)

        self._lbl_bright, self._sld_bright, self._val_bright = self._make_slider_row(f_grid, 0, -60, 60, 0)
        self._lbl_contrast, self._sld_contrast, self._val_contrast = self._make_slider_row(f_grid, 1, 40, 250, 100)
        self._lbl_gamma, self._sld_gamma, self._val_gamma = self._make_slider_row(f_grid, 2, 40, 250, 100)
        self._lbl_deblue, self._sld_deblue, self._val_deblue = self._make_slider_row(f_grid, 3, -100, 100, 0)
        self._lbl_dehaze, self._sld_dehaze, self._val_dehaze = self._make_slider_row(f_grid, 4, 0, 100, 0)
        self._lbl_sharpen, self._sld_sharpen, self._val_sharpen = self._make_slider_row(f_grid, 5, 0, 150, 0)
        f_outer.addLayout(f_grid)

        self._btn_reset_filters = QtWidgets.QPushButton()
        self._btn_reset_filters.clicked.connect(self.reset_filters)
        f_outer.addWidget(self._btn_reset_filters)
        f_outer.addStretch(1)
        self._tabs.addTab(self._tab_filters, "")

        # Tab 1: Active Border & Virtual Grid
        self._tab_bounds = QtWidgets.QWidget()
        b_outer = QtWidgets.QVBoxLayout(self._tab_bounds)
        b_outer.setContentsMargins(10, 10, 10, 10)
        b_outer.setSpacing(10)

        self._lbl_bounds_hint = QtWidgets.QLabel()
        self._lbl_bounds_hint.setWordWrap(True)
        b_outer.addWidget(self._lbl_bounds_hint)

        b_grid = QtWidgets.QGridLayout()
        b_grid.setHorizontalSpacing(8)
        b_grid.setVerticalSpacing(8)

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

        b_grid.addWidget(self._lbl_rows, 0, 0)
        b_grid.addWidget(self._spn_rows, 0, 1)
        b_grid.addWidget(self._lbl_cols, 0, 2)
        b_grid.addWidget(self._spn_cols, 0, 3)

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

        b_grid.addWidget(self._lbl_margin, 1, 0, 1, 2)
        b_grid.addWidget(self._spn_margin, 1, 2)
        b_grid.addWidget(self._btn_apply_margin, 1, 3)
        b_outer.addLayout(b_grid)

        self._btn_draw_bounds = QtWidgets.QPushButton()
        self._btn_draw_bounds.clicked.connect(self.drawBoundsRequested.emit)
        b_outer.addWidget(self._btn_draw_bounds)
        b_outer.addStretch(1)
        self._tabs.addTab(self._tab_bounds, "")

        # Tab 2: Interactive Shapes / Colonies List
        self._tab_shapes = QtWidgets.QWidget()
        s_outer = QtWidgets.QVBoxLayout(self._tab_shapes)
        s_outer.setContentsMargins(10, 8, 10, 8)
        s_outer.setSpacing(6)

        self._lbl_shapes_hint = QtWidgets.QLabel()
        self._lbl_shapes_hint.setWordWrap(True)
        s_outer.addWidget(self._lbl_shapes_hint)

        self._shapes_list = QtWidgets.QListWidget()
        self._shapes_list.currentRowChanged.connect(self._on_shape_row_changed)
        s_outer.addWidget(self._shapes_list, 1)

        self._lbl_shapes_summary = QtWidgets.QLabel()
        s_outer.addWidget(self._lbl_shapes_summary)

        s_btns = QtWidgets.QHBoxLayout()
        s_btns.setSpacing(6)
        self._btn_shape_clear_code = QtWidgets.QPushButton()
        self._btn_shape_clear_code.setEnabled(False)
        self._btn_shape_clear_code.clicked.connect(self._on_clear_selected_shape_code)
        self._btn_shape_delete = QtWidgets.QPushButton()
        self._btn_shape_delete.setEnabled(False)
        self._btn_shape_delete.clicked.connect(self._on_delete_selected_shape)
        s_btns.addWidget(self._btn_shape_clear_code, 1)
        s_btns.addWidget(self._btn_shape_delete, 1)
        s_outer.addLayout(s_btns)
        self._tabs.addTab(self._tab_shapes, "")

        # Tab 3: EXIF / GPS / Dimensions & Metric Scale
        self._tab_exif = QtWidgets.QWidget()
        e_outer = QtWidgets.QVBoxLayout(self._tab_exif)
        e_outer.setContentsMargins(10, 10, 10, 10)
        e_outer.setSpacing(6)

        self._lbl_exif_hint = QtWidgets.QLabel()
        self._lbl_exif_hint.setWordWrap(True)
        e_outer.addWidget(self._lbl_exif_hint)

        e_form = QtWidgets.QGridLayout()
        e_form.setHorizontalSpacing(10)
        e_form.setVerticalSpacing(7)
        e_form.setColumnStretch(1, 1)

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

        self._exif_keys = [
            self._lbl_k_dim,
            self._lbl_k_cam,
            self._lbl_k_dt,
            self._lbl_k_gps,
            self._lbl_k_depth,
            self._lbl_k_pts,
            self._lbl_k_scale,
        ]
        self._exif_vals = [
            self._val_dim,
            self._val_cam,
            self._val_dt,
            self._val_gps,
            self._val_depth,
            self._val_pts,
            self._val_scale,
        ]
        align_right = qenum(QtCore.Qt, "AlignmentFlag", "AlignRight") | qenum(
            QtCore.Qt, "AlignmentFlag", "AlignVCenter"
        )
        for row_idx, (k_lbl, v_lbl) in enumerate(zip(self._exif_keys, self._exif_vals)):
            v_lbl.setAlignment(align_right)
            v_lbl.setTextInteractionFlags(
                qenum(QtCore.Qt, "TextInteractionFlag", "TextSelectableByMouse")
            )
            e_form.addWidget(k_lbl, row_idx, 0)
            e_form.addWidget(v_lbl, row_idx, 1)

        e_outer.addLayout(e_form)
        e_outer.addStretch(1)
        self._tabs.addTab(self._tab_exif, "")

        self._refresh_slider_labels()
        self.apply_palette(self._palette)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        hint_css = f"color: {palette.text_secondary}; font-weight: 600; font-size: 11px;"
        self._lbl_filters_hint.setStyleSheet(hint_css)
        self._lbl_bounds_hint.setStyleSheet(hint_css)
        self._lbl_shapes_hint.setStyleSheet(hint_css)
        self._lbl_exif_hint.setStyleSheet(hint_css)
        self._lbl_shapes_summary.setStyleSheet(
            f"color: {palette.text_primary}; font-weight: 600; font-size: 11px;"
        )

        preset_css = (
            f"QPushButton {{ padding: 4px 6px; font-size: 11px; font-weight: 600; "
            f"background-color: {palette.bg_elevated}; border: 1px solid {palette.border}; border-radius: 5px; }}"
            f"QPushButton:hover {{ background-color: {palette.bg_hover}; border-color: {palette.accent}; }}"
        )
        for btn in (self._btn_preset_green, self._btn_preset_blue, self._btn_preset_shadow):
            btn.setStyleSheet(preset_css)

        val_badge_css = f"color: {palette.accent}; font-weight: 600; font-size: 11px;"
        for v_lbl in (
            self._val_bright,
            self._val_contrast,
            self._val_gamma,
            self._val_deblue,
            self._val_dehaze,
            self._val_sharpen,
        ):
            v_lbl.setStyleSheet(val_badge_css)

        for k_lbl in self._exif_keys:
            k_lbl.setStyleSheet(f"color: {palette.text_secondary};")
        for v_lbl in self._exif_vals:
            v_lbl.setStyleSheet(f"color: {palette.text_primary}; font-weight: 600;")

        self._render_shapes_list()

    def retranslate_ui(self) -> None:
        self._tabs.setTabText(0, tr("inspector.tab_filters"))
        self._tabs.setTabText(1, tr("inspector.tab_grid"))
        self._tabs.setTabText(2, tr("inspector.tab_shapes"))
        self._tabs.setTabText(3, tr("inspector.tab_exif"))

        self._lbl_filters_hint.setText(tr("filters.group"))
        self._btn_preset_green.setText(tr("filters.preset_green"))
        self._btn_preset_green.setToolTip(tr("filters.preset_green_tip"))
        self._btn_preset_blue.setText(tr("filters.preset_blue"))
        self._btn_preset_blue.setToolTip(tr("filters.preset_blue_tip"))
        self._btn_preset_shadow.setText(tr("filters.preset_shadow"))
        self._btn_preset_shadow.setToolTip(tr("filters.preset_shadow_tip"))
        self._lbl_bright.setText(tr("filters.brightness"))
        self._lbl_contrast.setText(tr("filters.contrast"))
        self._lbl_gamma.setText(tr("filters.gamma"))
        self._lbl_deblue.setText(tr("filters.deblue"))
        self._lbl_dehaze.setText(tr("filters.dehaze"))
        self._lbl_sharpen.setText(tr("filters.sharpen"))
        self._btn_reset_filters.setText(tr("filters.reset"))

        self._lbl_bounds_hint.setText(tr("bounds.group"))
        self._lbl_rows.setText(tr("bounds.rows"))
        self._lbl_cols.setText(tr("bounds.cols"))
        self._lbl_margin.setText(tr("bounds.margin_pct"))
        self._btn_apply_margin.setText(tr("bounds.apply_margin"))
        self._btn_draw_bounds.setText(tr("bounds.draw_btn"))

        self._lbl_shapes_hint.setText(tr("shapes.hint"))
        self._btn_shape_clear_code.setText(tr("shapes.clear_code_btn"))
        self._btn_shape_delete.setText(tr("shapes.delete_btn"))
        self._render_shapes_list()

        self._lbl_exif_hint.setText(tr("exif.group"))
        self._lbl_k_dim.setText(tr("exif.dimensions"))
        self._lbl_k_cam.setText(tr("exif.camera"))
        self._lbl_k_dt.setText(tr("exif.datetime"))
        self._lbl_k_gps.setText(tr("exif.gps"))
        self._lbl_k_depth.setText(tr("exif.depth"))
        self._lbl_k_pts.setText(tr("exif.points"))
        self._lbl_k_scale.setText(tr("exif.scale"))

    def apply_filter_preset(self, preset_name: str) -> VisualFilterSettings:
        preset = FILTER_PRESETS.get(preset_name)
        if preset is None:
            raise KeyError(f"Unknown filter preset: {preset_name}")
        self.set_filter_settings(preset)
        current = self.current_filter_settings()
        self.filtersChanged.emit(current)
        return current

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

    def update_shapes_list(
        self,
        shapes: list[ShapeAnnotation],
        catalog: TaxonomyCatalog | None = None,
        active_shape_idx: int = -1,
        pixels_per_cm: float | None = None,
    ) -> None:
        self._cached_shapes = list(shapes)
        self._cached_catalog = catalog
        self._cached_active_shape_idx = active_shape_idx
        self._cached_ppcm = pixels_per_cm
        self._render_shapes_list()

    def _make_swatch_icon(self, hex_col: str) -> QtGui.QIcon:
        pix = QtGui.QPixmap(20, 20)
        pix.setDevicePixelRatio(2.0)
        pix.fill(QtGui.QColor(0, 0, 0, 0))
        painter = QtGui.QPainter(pix)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 60), 0.8))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(hex_col)))
        painter.drawRoundedRect(QtCore.QRectF(1.0, 1.0, 8.0, 8.0), 2.0, 2.0)
        painter.end()
        return QtGui.QIcon(pix)

    def _render_shapes_list(self) -> None:
        self._suppress_shape_list_signals = True
        try:
            self._shapes_list.clear()
            total_area_cm2 = 0.0
            total_area_px2 = 0.0
            has_cm2 = bool(self._cached_ppcm and self._cached_ppcm > 0)

            for idx, shp in enumerate(self._cached_shapes):
                code_lbl = shp.code or tr("loupe.unassigned")
                hex_col = (
                    self._cached_catalog.effective_color(shp.code, fallback="#06D6A0")
                    if (shp.code and self._cached_catalog is not None)
                    else "#06D6A0"
                )
                if shp.shape_type == ShapeType.POLYLINE:
                    metric = (
                        f"{shp.length_cm:.2f} cm"
                        if shp.length_cm is not None
                        else f"{polyline_length_px(shp.vertices_px):.0f} px"
                    )
                else:
                    if shp.area_cm2 is not None:
                        total_area_cm2 += shp.area_cm2
                        metric = f"{shp.area_cm2:.2f} cm²"
                    else:
                        apx = polygon_area_px2(shp.vertices_px)
                        total_area_px2 += apx
                        metric = f"{apx:.0f} px²"

                item = QtWidgets.QListWidgetItem(f"#S{shp.id}  ·  {code_lbl}  —  {metric}")
                item.setIcon(self._make_swatch_icon(hex_col))
                self._shapes_list.addItem(item)
                if idx == self._cached_active_shape_idx:
                    self._shapes_list.setCurrentRow(idx)

            count = len(self._cached_shapes)
            area_txt = f"{total_area_cm2:.2f} cm²" if has_cm2 else f"{total_area_px2:.0f} px²"
            self._lbl_shapes_summary.setText(
                tr("shapes.summary", count=count, area=area_txt) if count > 0 else tr("shapes.empty")
            )
            has_sel = 0 <= self._cached_active_shape_idx < count
            self._btn_shape_clear_code.setEnabled(has_sel)
            self._btn_shape_delete.setEnabled(has_sel)
        finally:
            self._suppress_shape_list_signals = False

    def _on_shape_row_changed(self, row: int) -> None:
        if self._suppress_shape_list_signals:
            return
        if 0 <= row < len(self._cached_shapes):
            self._cached_active_shape_idx = row
            self._btn_shape_clear_code.setEnabled(True)
            self._btn_shape_delete.setEnabled(True)
            self.shapeFocusRequested.emit(row)

    def _on_clear_selected_shape_code(self) -> None:
        row = self._shapes_list.currentRow()
        if 0 <= row < len(self._cached_shapes):
            self.shapeClearCodeRequested.emit(row)

    def _on_delete_selected_shape(self) -> None:
        row = self._shapes_list.currentRow()
        if 0 <= row < len(self._cached_shapes):
            self.shapeDeleteRequested.emit(row)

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
        self._val_scale.setText(f"{scale_txt}  ·  {total_shapes}")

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
