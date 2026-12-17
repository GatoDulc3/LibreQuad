"""Main bilingual desktop window for LibreQuad (Phases 3-4: Viewer, Loupe, Fast Annotation, .cpc/.lquad IO)."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from librequad import __version__
from librequad.core.cpc_io import export_cpc_bundle, write_cpc_file
from librequad.core.exporters.figure_exporter import export_annotated_figure
from librequad.core.exporters.ods_exporter import (
    export_batch_to_ods,
    open_in_libreoffice_calc,
)
from librequad.core.exporters.r_csv_exporter import (
    export_batch_to_xlsx,
    export_r_vegan_suite,
)
from librequad.core.geometry import (
    calibrate_pixels_per_cm,
    compute_shape_metrics,
    recompute_all_shape_metrics,
    rectify_quadrat_perspective,
)
from librequad.core.image_pipeline import (
    apply_visual_filters,
    extract_exif_metadata,
    load_rgb_image,
)
from librequad.core.models import (
    ActiveBounds,
    ExifMetadata,
    LensCorrectionSettings,
    PerspectiveCalibration,
    PointAnnotation,
    QuadratAnnotation,
    SamplingMethod,
    ShapeAnnotation,
    ShapeType,
    TaxonomyCatalog,
    VisualFilterSettings,
)
from librequad.core.native_io import load_quadrat, write_native_quadrat
from librequad.core.raw_and_lens import RAW_EXTENSIONS, undistort_rgb_image
from librequad.core.sampling import (
    FixedPointMatrix,
    apply_sampling_to_quadrat,
    save_point_matrix,
)
from librequad.core.stats import BatchStats, analyze_batch
from librequad.core.taxonomy_io import load_taxonomy, write_cpce_codefile
from librequad.core.templates import create_template_catalog
from librequad.i18n import get_i18n, get_language, set_language, tr
from librequad.plugins import load_ai_assistant_plugin
from librequad.plugins.base import TrainingSummary
from librequad.ui.canvas_view import CanvasToolMode, QuadratCanvasView
from librequad.ui.code_assigner import CodeAssignerPanel
from librequad.ui.dialogs.lab_dialogs import (
    InterObserverDialog,
    TimeSeriesDialog,
)
from librequad.ui.dialogs.lens_dialog import LensCorrectionDialog
from librequad.ui.dialogs.multivariate_dialog import MultivariateAnalysisDialog
from librequad.ui.dialogs.sampling_dialog import SamplingDialog
from librequad.ui.hotkey_edit import hotkey_from_key_event
from librequad.ui.image_controls import ImageControlsPanel
from librequad.ui.loupe_widget import LoupeWidget
from librequad.ui.qt_compat import (
    QAction,
    QtCore,
    QtGui,
    QtWidgets,
    exec_qt,
    qenum,
)
from librequad.ui.stats_preview import StatsPreviewDialog
from librequad.ui.taxonomy_editor import TaxonomyEditorDialog
from librequad.ui.theme import (
    build_stylesheet,
    get_palette,
    make_vector_icon,
)

_SUPPORTED_IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
    *RAW_EXTENSIONS,
}
_SUPPORTED_ANNOTATION_EXTS = {".cpc", ".json"}
_SUPPORTED_TAXONOMY_EXTS = {".txt"}


@dataclass
class _UndoSnapshot:
    annotation: QuadratAnnotation
    active_point_idx: int
    active_shape_idx: int


def build_synthetic_underwater_demo() -> tuple[np.ndarray, QuadratAnnotation, TaxonomyCatalog]:
    """Generate a realistic 1200x900 synthetic underwater quadrat for instant testing."""
    h, w = 900, 1200
    rng = np.random.default_rng(2026)

    yy, xx = np.mgrid[0:h, 0:w]
    rock_tex = (
        45.0
        + 18.0 * np.sin(xx / 43.0) * np.cos(yy / 37.0)
        + rng.normal(0.0, 9.0, size=(h, w))
    )
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = np.clip(rock_tex * 0.72, 15, 220)
    rgb[:, :, 1] = np.clip(rock_tex * 1.45 + 32.0, 30, 240)
    rgb[:, :, 2] = np.clip(rock_tex * 1.65 + 48.0, 40, 250)

    sand_mask = ((xx - 860) ** 2) / (230**2) + ((yy - 610) ** 2) / (170**2) < 1.0
    rgb[sand_mask, 0] = np.clip(138 + rng.normal(0, 8, np.count_nonzero(sand_mask)), 80, 230)
    rgb[sand_mask, 1] = np.clip(175 + rng.normal(0, 8, np.count_nonzero(sand_mask)), 100, 245)
    rgb[sand_mask, 2] = np.clip(168 + rng.normal(0, 8, np.count_nonzero(sand_mask)), 100, 245)

    for cx, cy, rx, ry in ((340, 290, 145, 95), (420, 620, 120, 85)):
        m = ((xx - cx) ** 2) / (rx**2) + ((yy - cy) ** 2) / (ry**2) < 1.0
        rgb[m, 0] = np.clip(35 + rng.normal(0, 6, np.count_nonzero(m)), 10, 120)
        rgb[m, 1] = np.clip(165 + rng.normal(0, 12, np.count_nonzero(m)), 90, 240)
        rgb[m, 2] = np.clip(95 + rng.normal(0, 8, np.count_nonzero(m)), 40, 180)

    for cx, cy, r in ((670, 310, 115), (620, 440, 85)):
        m = (xx - cx) ** 2 + (yy - cy) ** 2 < r**2
        rgb[m, 0] = np.clip(28 + rng.normal(0, 7, np.count_nonzero(m)), 10, 90)
        rgb[m, 1] = np.clip(52 + rng.normal(0, 8, np.count_nonzero(m)), 20, 115)
        rgb[m, 2] = np.clip(88 + rng.normal(0, 9, np.count_nonzero(m)), 35, 145)

    frame_mask = (
        ((xx >= 35) & (xx <= 62) & (yy >= 35) & (yy <= h - 35))
        | ((xx >= w - 62) & (xx <= w - 35) & (yy >= 35) & (yy <= h - 35))
        | ((yy >= 35) & (yy <= 62) & (xx >= 35) & (xx <= w - 35))
        | ((yy >= h - 62) & (yy <= h - 35) & (xx >= 35) & (xx <= w - 35))
    )
    rgb[frame_mask] = [215.0, 232.0, 235.0]

    demo_rgb = np.ascontiguousarray(np.clip(np.rint(rgb), 0, 255).astype(np.uint8))
    catalog = create_template_catalog("rocky_intertidal", lang=get_language())

    ann = QuadratAnnotation(
        image_path="demo_intermareal_submarino.jpg",
        image_width_px=w,
        image_height_px=h,
        active_bounds=ActiveBounds(65.0, 65.0, float(w - 65), float(h - 65), grid_rows=5, grid_cols=5),
        exif=ExifMetadata(
            datetime="2026-12-10 11:42:18",
            gps_lat=-33.50194,
            gps_lon=-71.63321,
            camera_model="OM System TG-7",
            depth_m=6.4,
        ),
    )
    apply_sampling_to_quadrat(ann, SamplingMethod.STRATIFIED_RANDOM, rows=5, cols=5, points_per_cell=1, seed=42)

    sample_codes = ["ULVA", "MYT", "HARD", "SAND", "BAL", "CORA", "MIXD", "SHAD", "HARD", "ULVA"]
    for i, code in enumerate(sample_codes):
        if i < len(ann.points):
            ann.points[i].code = code

    return demo_rgb, ann, catalog


class LibreQuadMainWindow(QtWidgets.QMainWindow):
    """Main desktop window integrating Batch Explorer, Fast Code Assigner, Canvas, Loupe, and Filters."""

    MAX_UNDO_STEPS = 60
    MAX_RECENT_PATHS = 10

    def __init__(
        self,
        initial_path: str | Path | None = None,
        *,
        enable_ai_plugin: bool = True,
        persist_settings: bool = False,
        lang_override: str | None = None,
    ) -> None:
        super().__init__()
        self.resize(1480, 900)
        self.setAcceptDrops(True)

        self._persist_settings: bool = bool(persist_settings)
        self._sensor_rgb: np.ndarray | None = None
        self._raw_rgb: np.ndarray | None = None
        self._unwarped_raw_rgb: np.ndarray | None = None
        self._filtered_rgb: np.ndarray | None = None
        self._annotation: QuadratAnnotation | None = None
        self._current_save_path: Path | None = None
        self._taxonomy: TaxonomyCatalog = create_template_catalog("rocky_intertidal", lang=get_language())
        self._folder_paths: list[Path] = []
        self._active_batch_row: int = -1
        self._undo_stack: list[_UndoSnapshot] = []
        self._redo_stack: list[_UndoSnapshot] = []
        self._is_dirty: bool = False
        self._is_demo: bool = False
        self._auto_save_batch: bool = True
        self._recent_paths: list[str] = []
        self._peek_key_held: bool = False
        self._ai_assistant = load_ai_assistant_plugin() if enable_ai_plugin else None
        self._ai_seg_tolerance: float = 30.0
        self._ai_seg_max_radius: int = 260
        self._theme_name: str = "dark"
        self._initial_show_done: bool = False
        self._last_batch_visible: bool | None = None

        self._build_ui()
        if self._persist_settings:
            self.load_preferences(apply_language=(lang_override is None))
        if lang_override is not None:
            set_language(lang_override)
        self.apply_theme(self._theme_name)
        self._unsub_i18n = get_i18n().subscribe(lambda _: self.retranslate_ui())
        self.retranslate_ui()

        if initial_path is not None:
            p = Path(initial_path)
            if p.is_dir():
                self.open_folder(p)
            elif p.is_file():
                self.load_path(p)
        else:
            self.load_demo_quadrat()

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        if not self._initial_show_done:
            self._initial_show_done = True
            self._reset_dock_layout()
            QtCore.QTimer.singleShot(0, self._canvas.zoom_fit)

    def _reset_dock_layout(self) -> None:
        for dock in (self._dock_files, self._dock_assigner, self._dock_loupe, self._dock_controls):
            dock.setVisible(True)
        horiz = qenum(QtCore.Qt, "Orientation", "Horizontal")
        self.resizeDocks([self._dock_files, self._dock_assigner], [295, 295], horiz)
        self.resizeDocks([self._dock_loupe, self._dock_controls], [285, 285], horiz)
        QtCore.QTimer.singleShot(0, self._canvas.zoom_fit)

    def apply_theme(self, theme_name: str) -> None:
        self._theme_name = "light" if theme_name == "light" else "dark"
        palette = get_palette(self._theme_name)
        self.setStyleSheet(build_stylesheet(palette))
        self._canvas.set_canvas_background(palette.bg_canvas)
        self._assigner.apply_palette(palette)
        self._loupe.apply_palette(palette)
        self._controls.apply_palette(palette)
        self._refresh_batch_header_style(palette)
        self._refresh_toolbar_icons(palette)
        self._refresh_batch_list_badges()
        if hasattr(self, "_act_theme_toggle"):
            tip_key = "toolbar.theme_dark" if self._theme_name == "dark" else "toolbar.theme_light"
            self._tb_theme.setToolTip(tr(tip_key))

    def toggle_theme(self) -> None:
        self.apply_theme("light" if self._theme_name == "dark" else "dark")

    @property
    def is_dirty(self) -> bool:
        return self._is_dirty

    @property
    def auto_save_batch(self) -> bool:
        return self._auto_save_batch

    def set_auto_save_batch(self, enabled: bool) -> None:
        self._auto_save_batch = bool(enabled)
        if hasattr(self, "_act_auto_save_batch"):
            self._act_auto_save_batch.blockSignals(True)
            self._act_auto_save_batch.setChecked(self._auto_save_batch)
            self._act_auto_save_batch.blockSignals(False)

    def _update_window_title(self) -> None:
        prefix = "● " if self._is_dirty else ""
        self.setWindowTitle(f"{prefix}{tr('app.title')} v{__version__} — {tr('app.subtitle')}")

    def _mark_dirty(self, dirty: bool = True) -> None:
        self._is_dirty = bool(dirty)
        self._update_window_title()
        self._update_undo_redo_actions()
        self._refresh_batch_list_badges()

    def _default_settings(self) -> QtCore.QSettings:
        return QtCore.QSettings("LibreQuad", "LibreQuad")

    def save_preferences(self, settings: QtCore.QSettings | None = None) -> None:
        s = settings if settings is not None else self._default_settings()
        s.setValue("ui/theme", self._theme_name)
        s.setValue("ui/language", get_language())
        s.setValue("ui/geometry", self.saveGeometry())
        s.setValue("workflow/auto_advance", self._assigner.auto_advance)
        s.setValue("workflow/center_on_advance", self._assigner.center_on_advance)
        s.setValue("workflow/auto_save_batch", self._auto_save_batch)
        s.setValue("workflow/show_grid", self._canvas.show_grid)
        s.setValue("recent/paths", list(self._recent_paths[: self.MAX_RECENT_PATHS]))
        s.sync()

    def load_preferences(
        self,
        settings: QtCore.QSettings | None = None,
        *,
        apply_language: bool = True,
    ) -> None:
        s = settings if settings is not None else self._default_settings()

        def _as_bool(val, default: bool) -> bool:
            if val is None:
                return default
            if isinstance(val, bool):
                return val
            return str(val).strip().lower() in ("1", "true", "yes", "on")

        saved_theme = str(s.value("ui/theme", self._theme_name) or self._theme_name)
        if saved_theme in ("dark", "light"):
            self._theme_name = saved_theme

        if apply_language:
            saved_lang = str(s.value("ui/language", get_language()) or get_language())
            if saved_lang in ("es", "en"):
                set_language(saved_lang)

        geom = s.value("ui/geometry")
        if isinstance(geom, QtCore.QByteArray) and not geom.isEmpty():
            self.restoreGeometry(geom)

        self._assigner.set_auto_advance(_as_bool(s.value("workflow/auto_advance"), True))
        self._assigner.set_center_on_advance(_as_bool(s.value("workflow/center_on_advance"), False))
        self.set_auto_save_batch(_as_bool(s.value("workflow/auto_save_batch"), True))

        show_grid = _as_bool(s.value("workflow/show_grid"), True)
        self._act_toggle_grid.setChecked(show_grid)

        raw_recent = s.value("recent/paths", [])
        if isinstance(raw_recent, str):
            cand_list = [raw_recent] if raw_recent else []
        elif isinstance(raw_recent, (list, tuple)):
            cand_list = [str(x) for x in raw_recent if x]
        else:
            cand_list = []
        self._recent_paths = [p for p in cand_list if Path(p).exists()][: self.MAX_RECENT_PATHS]
        self._rebuild_recent_menu()

    def _record_recent_path(self, path: str | Path) -> None:
        resolved = str(Path(path).resolve())
        self._recent_paths = [resolved] + [p for p in self._recent_paths if p != resolved]
        self._recent_paths = self._recent_paths[: self.MAX_RECENT_PATHS]
        self._rebuild_recent_menu()

    def clear_recent_paths(self) -> None:
        self._recent_paths.clear()
        self._rebuild_recent_menu()

    def _rebuild_recent_menu(self) -> None:
        if not hasattr(self, "_menu_recent"):
            return
        self._menu_recent.clear()
        valid = [p for p in self._recent_paths if Path(p).exists()]
        self._recent_paths = valid
        if not valid:
            empty_act = QAction(tr("menu.recent_empty"), self)
            empty_act.setEnabled(False)
            self._menu_recent.addAction(empty_act)
            return

        for p_str in valid:
            p = Path(p_str)
            label = f"{p.name}  —  {p.parent}"
            act = QAction(label, self)
            act.triggered.connect(lambda _chk=False, target=p: self._open_recent_target(target))
            self._menu_recent.addAction(act)
        self._menu_recent.addSeparator()
        act_clear = QAction(tr("menu.clear_recent"), self)
        act_clear.triggered.connect(self.clear_recent_paths)
        self._menu_recent.addAction(act_clear)

    def _open_recent_target(self, target: Path) -> None:
        if not self._maybe_persist_dirty_before_switch():
            return
        if target.is_dir():
            self.open_folder(target)
        elif target.is_file():
            self.load_path(target)

    def _resolve_autosave_target(self) -> Path | None:
        if self._is_demo or self._annotation is None:
            return None
        if self._current_save_path is not None:
            return self._current_save_path
        img_p = Path(self._annotation.image_path)
        if img_p.is_absolute() and img_p.parent.is_dir():
            if img_p.name.lower().endswith(".lquad.json"):
                return img_p
            return img_p.with_suffix(".lquad.json")
        if 0 <= self._active_batch_row < len(self._folder_paths):
            cand = self._folder_paths[self._active_batch_row]
            if cand.name.lower().endswith(".lquad.json"):
                return cand
            return cand.with_suffix(".lquad.json")
        return None

    def auto_save_if_needed(self) -> Path | None:
        """Automatically persist dirty real-file annotations to sidecar `.lquad.json` when enabled."""
        if not self._is_dirty or self._is_demo or self._annotation is None:
            return None
        target = self._resolve_autosave_target()
        if target is None:
            return None
        write_native_quadrat(self._annotation, target)
        self._current_save_path = target
        self._mark_dirty(False)
        self._refresh_batch_list_badges()
        self._lbl_status_main.setText(tr("status.autosaved", path=target.name))
        return target

    def _maybe_persist_dirty_before_switch(self) -> bool:
        """Return True if safe to switch/close, auto-saving or prompting interactively when needed."""
        if not self._is_dirty or self._is_demo or self._annotation is None:
            return True
        if self._auto_save_batch and (bool(self._folder_paths) or self._current_save_path is not None):
            if self.auto_save_if_needed() is not None:
                return True
        if not self.isVisible():
            return True

        save_btn = qenum(QtWidgets.QMessageBox, "StandardButton", "Save")
        discard_btn = qenum(QtWidgets.QMessageBox, "StandardButton", "Discard")
        cancel_btn = qenum(QtWidgets.QMessageBox, "StandardButton", "Cancel")
        choice = QtWidgets.QMessageBox.question(
            self,
            tr("dialog.unsaved_title"),
            tr("dialog.unsaved_msg"),
            save_btn | discard_btn | cancel_btn,
            save_btn,
        )
        if choice == int(cancel_btn) or choice == cancel_btn:
            return False
        if choice == int(save_btn) or choice == save_btn:
            target = self._resolve_autosave_target()
            if target is not None:
                self.save_native_to(target)
            else:
                self.prompt_save_native()
                if self._is_dirty:
                    return False
        return True

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if not self._maybe_persist_dirty_before_switch():
            event.ignore()
            return
        if self._persist_settings:
            self.save_preferences()
        self._unsub_i18n()
        super().closeEvent(event)

    def _build_ui(self) -> None:
        left_area = qenum(QtCore.Qt, "DockWidgetArea", "LeftDockWidgetArea")
        right_area = qenum(QtCore.Qt, "DockWidgetArea", "RightDockWidgetArea")
        movable_only = qenum(QtWidgets.QDockWidget, "DockWidgetFeature", "DockWidgetMovable")

        # Center canvas
        self._canvas = QuadratCanvasView(self)
        self._canvas.set_taxonomy(self._taxonomy)
        self._canvas.cursorMoved.connect(self._on_canvas_cursor_moved)
        self._canvas.pointSelected.connect(self._on_point_selected)
        self._canvas.shapeSelected.connect(self._on_shape_selected)
        self._canvas.activeBoundsDrawn.connect(self._on_active_bounds_drawn)
        self._canvas.scaleLineMeasured.connect(self._on_scale_line_measured)
        self._canvas.perspectiveCornersPicked.connect(self._on_perspective_corners_picked)
        self._canvas.shapeCreated.connect(self._on_shape_created_on_canvas)
        self._canvas.shapeVertexDragStarted.connect(self._on_shape_vertex_drag_started)
        self._canvas.shapeVerticesChanged.connect(self._on_shape_vertices_changed)
        self._canvas.aiSegmentClicked.connect(self._on_ai_segment_clicked)
        self._canvas.toolModeChanged.connect(self._on_canvas_tool_mode_changed)
        self.setCentralWidget(self._canvas)

        # Left Top Dock: Smart Compact Batch Explorer (collapses list when in single-file mode)
        self._dock_files = QtWidgets.QDockWidget(self)
        self._dock_files.setAllowedAreas(left_area | right_area)
        self._dock_files.setFeatures(movable_only)

        self._batch_panel = QtWidgets.QWidget()
        batch_lay = QtWidgets.QVBoxLayout(self._batch_panel)
        batch_lay.setContentsMargins(8, 6, 8, 6)
        batch_lay.setSpacing(6)

        batch_hdr = QtWidgets.QHBoxLayout()
        batch_hdr.setSpacing(4)
        self._lbl_batch_info = QtWidgets.QLabel()
        self._btn_batch_prev = QtWidgets.QToolButton()
        self._btn_batch_prev.clicked.connect(lambda: self._step_batch_file(-1))
        self._btn_batch_next = QtWidgets.QToolButton()
        self._btn_batch_next.clicked.connect(lambda: self._step_batch_file(1))
        self._btn_batch_open = QtWidgets.QPushButton()
        self._btn_batch_open.clicked.connect(self.prompt_open_folder)

        batch_hdr.addWidget(self._lbl_batch_info, 1)
        batch_hdr.addWidget(self._btn_batch_prev)
        batch_hdr.addWidget(self._btn_batch_next)
        batch_hdr.addWidget(self._btn_batch_open)
        batch_lay.addLayout(batch_hdr)

        self._file_list = QtWidgets.QListWidget()
        self._file_list.setMaximumHeight(165)
        self._file_list.currentRowChanged.connect(self._on_file_list_row_changed)
        self._file_list.setVisible(False)
        batch_lay.addWidget(self._file_list)

        self._dock_files.setWidget(self._batch_panel)
        self.addDockWidget(left_area, self._dock_files)

        # Left Bottom Dock: Fast 3-Domain Code Assigner
        self._dock_assigner = QtWidgets.QDockWidget(self)
        self._dock_assigner.setAllowedAreas(left_area | right_area)
        self._dock_assigner.setFeatures(movable_only)
        self._dock_assigner.setMinimumWidth(275)
        self._assigner = CodeAssignerPanel(self._taxonomy, self)
        self._assigner.codeAssigned.connect(self.assign_code_to_active_point)
        self._assigner.notesChanged.connect(self.set_notes_for_active_point)
        self._dock_assigner.setWidget(self._assigner)
        self.addDockWidget(left_area, self._dock_assigner)

        # Right Top Dock: Dynamic Loupe
        self._dock_loupe = QtWidgets.QDockWidget(self)
        self._dock_loupe.setAllowedAreas(left_area | right_area)
        self._dock_loupe.setFeatures(movable_only)
        self._dock_loupe.setMinimumWidth(265)
        self._dock_loupe.setMaximumHeight(315)
        self._loupe = LoupeWidget(self)
        self._dock_loupe.setWidget(self._loupe)
        self.addDockWidget(right_area, self._dock_loupe)

        # Right Bottom Dock: Tabbed Image Inspector (Filters, Grid & EXIF)
        self._dock_controls = QtWidgets.QDockWidget(self)
        self._dock_controls.setAllowedAreas(left_area | right_area)
        self._dock_controls.setFeatures(movable_only)
        self._dock_controls.setMinimumWidth(265)
        self._controls = ImageControlsPanel(self)
        self._controls.filtersChanged.connect(self._on_filters_changed)
        self._controls.gridConfigChanged.connect(self._on_grid_config_changed)
        self._controls.insetMarginRequested.connect(self._on_inset_margin_requested)
        self._controls.drawBoundsRequested.connect(lambda: self._tb_draw_bounds.setChecked(True))
        self._controls.shapeFocusRequested.connect(self._on_inspector_shape_focused)
        self._controls.shapeDeleteRequested.connect(self._on_inspector_shape_delete)
        self._controls.shapeClearCodeRequested.connect(self._on_inspector_shape_clear_code)
        self._dock_controls.setWidget(self._controls)
        self.addDockWidget(right_area, self._dock_controls)

        self._build_menus_and_toolbar()
        self._update_batch_header()

        # Quick search shortcut Ctrl+K
        self._act_focus_search = QAction("Focus Search", self)
        self._act_focus_search.setShortcut(QtGui.QKeySequence("Ctrl+K"))
        self._act_focus_search.triggered.connect(self._assigner.focus_search)
        self.addAction(self._act_focus_search)

        self._lbl_status_main = QtWidgets.QLabel()
        self._lbl_status_coords = QtWidgets.QLabel()
        self.statusBar().addWidget(self._lbl_status_main, 1)
        self.statusBar().addPermanentWidget(self._lbl_status_coords)

    def _build_menus_and_toolbar(self) -> None:
        menubar = self.menuBar()

        # 1. File Menu
        self._menu_file = menubar.addMenu("")
        self._act_open = QAction("", self)
        self._act_open.setShortcut(QtGui.QKeySequence("Ctrl+O"))
        self._act_open.triggered.connect(self.prompt_open_file)

        self._act_open_folder = QAction("", self)
        self._act_open_folder.setShortcut(QtGui.QKeySequence("Ctrl+Shift+O"))
        self._act_open_folder.triggered.connect(self.prompt_open_folder)

        self._act_demo = QAction("", self)
        self._act_demo.triggered.connect(self.load_demo_quadrat)

        self._act_save_native = QAction("", self)
        self._act_save_native.setShortcut(QtGui.QKeySequence("Ctrl+S"))
        self._act_save_native.triggered.connect(self.prompt_save_native)

        self._act_export_cpc = QAction("", self)
        self._act_export_cpc.setShortcut(QtGui.QKeySequence("Ctrl+Shift+S"))
        self._act_export_cpc.triggered.connect(self.prompt_export_cpc)

        self._act_export_cpc_batch = QAction("", self)
        self._act_export_cpc_batch.triggered.connect(self.prompt_export_cpc_batch)

        self._act_export_ods = QAction("", self)
        self._act_export_ods.setShortcut(QtGui.QKeySequence("Ctrl+E"))
        self._act_export_ods.triggered.connect(lambda: self.prompt_export_ods(launch_calc=False))

        self._act_export_ods_open = QAction("", self)
        self._act_export_ods_open.setShortcut(QtGui.QKeySequence("Ctrl+Alt+E"))
        self._act_export_ods_open.triggered.connect(lambda: self.prompt_export_ods(launch_calc=True))

        self._act_export_r = QAction("", self)
        self._act_export_r.setShortcut(QtGui.QKeySequence("Ctrl+Shift+E"))
        self._act_export_r.triggered.connect(self.prompt_export_r_suite)

        self._act_export_xlsx = QAction("", self)
        self._act_export_xlsx.triggered.connect(self.prompt_export_xlsx)

        self._act_stats_preview = QAction("", self)
        self._act_stats_preview.setShortcut(QtGui.QKeySequence("Ctrl+I"))
        self._act_stats_preview.triggered.connect(self.open_stats_preview_dialog)

        self._act_export_fig = QAction("", self)
        self._act_export_fig.setShortcut(QtGui.QKeySequence("Ctrl+P"))
        self._act_export_fig.triggered.connect(self.prompt_export_figure)

        self._act_quit = QAction("", self)
        self._act_quit.setShortcut(QtGui.QKeySequence("Ctrl+Q"))
        self._act_quit.triggered.connect(self.close)

        self._menu_file.addAction(self._act_open)
        self._menu_file.addAction(self._act_open_folder)
        self._menu_recent = self._menu_file.addMenu("")
        self._rebuild_recent_menu()
        self._menu_file.addAction(self._act_demo)
        self._menu_file.addSeparator()
        self._menu_file.addAction(self._act_save_native)
        self._act_auto_save_batch = QAction("", self)
        self._act_auto_save_batch.setCheckable(True)
        self._act_auto_save_batch.setChecked(self._auto_save_batch)
        self._act_auto_save_batch.toggled.connect(self.set_auto_save_batch)
        self._menu_file.addAction(self._act_auto_save_batch)
        self._menu_file.addAction(self._act_export_cpc)
        self._menu_file.addAction(self._act_export_cpc_batch)
        self._menu_file.addSeparator()
        self._menu_file.addAction(self._act_export_ods)
        self._menu_file.addAction(self._act_export_ods_open)
        self._menu_file.addAction(self._act_export_r)
        self._menu_file.addAction(self._act_export_xlsx)
        self._menu_file.addSeparator()
        self._menu_file.addAction(self._act_stats_preview)
        self._menu_file.addAction(self._act_export_fig)
        self._menu_file.addSeparator()
        self._menu_file.addAction(self._act_quit)

        # 2. Sampling & Codes Menu
        self._menu_tools = menubar.addMenu("")
        self._act_gen_points = QAction("", self)
        self._act_gen_points.setShortcut(QtGui.QKeySequence("Ctrl+G"))
        self._act_gen_points.triggered.connect(self.open_sampling_dialog)

        self._act_save_matrix = QAction("", self)
        self._act_save_matrix.triggered.connect(self.prompt_save_fixed_matrix)

        self._act_edit_tax = QAction("", self)
        self._act_edit_tax.setShortcut(QtGui.QKeySequence("Ctrl+T"))
        self._act_edit_tax.triggered.connect(self.open_taxonomy_editor)

        self._act_load_tax = QAction("", self)
        self._act_load_tax.triggered.connect(self.prompt_load_taxonomy_file)

        self._act_undo = QAction("", self)
        self._act_undo.setShortcut(QtGui.QKeySequence("Ctrl+Z"))
        self._act_undo.setEnabled(False)
        self._act_undo.triggered.connect(self.undo)

        self._act_redo = QAction("", self)
        self._act_redo.setShortcuts([QtGui.QKeySequence("Ctrl+Shift+Z"), QtGui.QKeySequence("Ctrl+Y")])
        self._act_redo.setEnabled(False)
        self._act_redo.triggered.connect(self.redo)

        self._menu_tools.addAction(self._act_gen_points)
        self._menu_tools.addAction(self._act_save_matrix)
        self._menu_tools.addSeparator()
        self._menu_tools.addAction(self._act_edit_tax)
        self._menu_tools.addAction(self._act_load_tax)
        self._menu_tools.addSeparator()
        self._menu_tools.addAction(self._act_undo)
        self._menu_tools.addAction(self._act_redo)

        # 2b. Geometry & Planar Areas / Lengths Menu
        self._menu_geom = menubar.addMenu("")
        self._act_calib_scale = QAction("", self)
        self._act_calib_scale.triggered.connect(self.start_scale_calibration_tool)

        self._act_lens_corr = QAction("", self)
        self._act_lens_corr.triggered.connect(self.open_lens_correction_dialog)

        self._act_persp_4pt = QAction("", self)
        self._act_persp_4pt.triggered.connect(self.start_perspective_4corner_tool)

        self._act_restore_geom = QAction("", self)
        self._act_restore_geom.triggered.connect(self.restore_unrectified_geometry)

        self._act_draw_poly = QAction("", self)
        self._act_draw_poly.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_POLYGON))

        self._act_draw_free = QAction("", self)
        self._act_draw_free.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_FREEHAND))

        self._act_draw_ellipse = QAction("", self)
        self._act_draw_ellipse.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_ELLIPSE))

        self._act_draw_line = QAction("", self)
        self._act_draw_line.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_POLYLINE))

        self._act_del_shape = QAction("", self)
        self._act_del_shape.setShortcut(QtGui.QKeySequence("Delete"))
        self._act_del_shape.triggered.connect(self.delete_selected_shape)

        self._menu_geom.addAction(self._act_calib_scale)
        self._menu_geom.addAction(self._act_lens_corr)
        self._menu_geom.addAction(self._act_persp_4pt)
        self._menu_geom.addAction(self._act_restore_geom)
        self._menu_geom.addSeparator()
        self._menu_geom.addAction(self._act_draw_poly)
        self._menu_geom.addAction(self._act_draw_free)
        self._menu_geom.addAction(self._act_draw_ellipse)
        self._menu_geom.addAction(self._act_draw_line)
        self._menu_geom.addSeparator()
        self._menu_geom.addAction(self._act_del_shape)

        # 2c. Scientific Laboratory Menu (Multivariate, QA/QC, Time-Series & Optional Local AI)
        self._menu_lab = menubar.addMenu("")
        self._act_multivariate = QAction("", self)
        self._act_multivariate.setShortcut(QtGui.QKeySequence("Ctrl+M"))
        self._act_multivariate.triggered.connect(self.open_multivariate_dialog)

        self._act_qaqc = QAction("", self)
        self._act_qaqc.triggered.connect(self.open_inter_observer_dialog)

        self._act_timeseries = QAction("", self)
        self._act_timeseries.triggered.connect(self.open_timeseries_dialog)

        self._act_ai_assistant = QAction("", self)
        self._act_ai_assistant.setShortcut(QtGui.QKeySequence("Ctrl+Shift+A"))
        self._act_ai_assistant.triggered.connect(self.open_ai_assistant_dialog)

        self._act_ai_segment = QAction("", self)
        self._act_ai_segment.setShortcut(QtGui.QKeySequence("Ctrl+Alt+A"))
        self._act_ai_segment.triggered.connect(lambda: self.start_ai_click_segmentation_tool())

        has_ai = self._ai_assistant is not None
        self._act_ai_assistant.setEnabled(has_ai)
        self._act_ai_assistant.setVisible(has_ai)
        self._act_ai_segment.setEnabled(has_ai)
        self._act_ai_segment.setVisible(has_ai)

        self._menu_lab.addAction(self._act_multivariate)
        self._menu_lab.addSeparator()
        self._menu_lab.addAction(self._act_qaqc)
        self._menu_lab.addAction(self._act_timeseries)
        if has_ai:
            self._menu_lab.addSeparator()
            self._menu_lab.addAction(self._act_ai_assistant)
            self._menu_lab.addAction(self._act_ai_segment)

        # 3. View Menu
        self._menu_view = menubar.addMenu("")
        self._act_zoom_in = QAction("", self)
        self._act_zoom_in.setShortcut(QtGui.QKeySequence("Ctrl++"))
        self._act_zoom_in.triggered.connect(self._canvas.zoom_in)

        self._act_zoom_out = QAction("", self)
        self._act_zoom_out.setShortcut(QtGui.QKeySequence("Ctrl+-"))
        self._act_zoom_out.triggered.connect(self._canvas.zoom_out)

        self._act_zoom_fit = QAction("", self)
        self._act_zoom_fit.setShortcut(QtGui.QKeySequence("Ctrl+0"))
        self._act_zoom_fit.triggered.connect(self._canvas.zoom_fit)

        self._act_zoom_100 = QAction("", self)
        self._act_zoom_100.setShortcut(QtGui.QKeySequence("Ctrl+1"))
        self._act_zoom_100.triggered.connect(self._canvas.zoom_100)

        self._act_toggle_grid = QAction("", self)
        self._act_toggle_grid.setCheckable(True)
        self._act_toggle_grid.setChecked(True)
        self._act_toggle_grid.toggled.connect(self._canvas.set_show_grid)

        self._menu_view.addAction(self._act_zoom_in)
        self._menu_view.addAction(self._act_zoom_out)
        self._menu_view.addAction(self._act_zoom_fit)
        self._menu_view.addAction(self._act_zoom_100)
        self._menu_view.addSeparator()
        self._menu_view.addAction(self._act_toggle_grid)
        self._act_peek_overlays = QAction("", self)
        self._act_peek_overlays.setCheckable(True)
        self._act_peek_overlays.setChecked(False)
        self._act_peek_overlays.toggled.connect(self.set_peek_overlays)
        self._menu_view.addAction(self._act_peek_overlays)
        self._act_theme_toggle = QAction("", self)
        self._act_theme_toggle.triggered.connect(self.toggle_theme)
        self._act_reset_layout = QAction("", self)
        self._act_reset_layout.triggered.connect(self._reset_dock_layout)
        self._menu_view.addAction(self._act_theme_toggle)
        self._menu_view.addAction(self._act_reset_layout)

        # 4. Language Menu
        self._menu_lang = menubar.addMenu("")
        self._act_lang_es = QAction("Español (ES)", self)
        self._act_lang_es.setCheckable(True)
        self._act_lang_es.triggered.connect(lambda: set_language("es"))

        self._act_lang_en = QAction("English (EN)", self)
        self._act_lang_en.setCheckable(True)
        self._act_lang_en.triggered.connect(lambda: set_language("en"))

        self._menu_lang.addAction(self._act_lang_es)
        self._menu_lang.addAction(self._act_lang_en)

        # 5. Help Menu
        self._menu_help = menubar.addMenu("")
        self._act_shortcuts = QAction("", self)
        self._act_shortcuts.setShortcut(QtGui.QKeySequence("F1"))
        self._act_shortcuts.triggered.connect(self.open_shortcuts_dialog)

        self._act_spreadsheet_guide = QAction("", self)
        self._act_spreadsheet_guide.triggered.connect(lambda: self._open_doc_file("SPREADSHEET_GUIDE.md"))

        self._act_user_manual = QAction("", self)
        self._act_user_manual.triggered.connect(lambda: self._open_doc_file("USER_MANUAL.md"))

        self._act_about = QAction("", self)
        self._act_about.triggered.connect(self.open_about_dialog)

        self._menu_help.addAction(self._act_shortcuts)
        self._menu_help.addSeparator()
        self._menu_help.addAction(self._act_spreadsheet_guide)
        self._menu_help.addAction(self._act_user_manual)
        self._menu_help.addSeparator()
        self._menu_help.addAction(self._act_about)

        # Organized Zero-Overflow Top Toolbar
        tb = self.addToolBar("MainToolbar")
        self._main_toolbar = tb
        tb.setMovable(False)
        tb.setIconSize(QtCore.QSize(18, 18))
        tb.setToolButtonStyle(
            qenum(QtCore.Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon")
        )
        instant_popup = qenum(QtWidgets.QToolButton, "ToolButtonPopupMode", "InstantPopup")
        text_beside = qenum(QtCore.Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon")

        self._tb_open = QAction("", self)
        self._tb_open.triggered.connect(self.prompt_open_file)
        self._tb_folder = QAction("", self)
        self._tb_folder.triggered.connect(self.prompt_open_folder)
        self._tb_save_native = QAction("", self)
        self._tb_save_native.triggered.connect(self.prompt_save_native)
        self._tb_export_cpc = QAction("", self)
        self._tb_export_cpc.triggered.connect(self.prompt_export_cpc)
        self._tb_export_ods = QAction("", self)
        self._tb_export_ods.triggered.connect(lambda: self.prompt_export_ods(launch_calc=True))
        self._tb_export_r = QAction("", self)
        self._tb_export_r.triggered.connect(self.prompt_export_r_suite)
        self._tb_stats = QAction("", self)
        self._tb_stats.triggered.connect(self.open_stats_preview_dialog)
        self._tb_fig = QAction("", self)
        self._tb_fig.triggered.connect(self.prompt_export_figure)

        self._export_menu = QtWidgets.QMenu(self)
        self._export_menu.addAction(self._tb_export_cpc)
        self._export_menu.addAction(self._act_export_cpc_batch)
        self._export_menu.addAction(self._tb_export_ods)
        self._export_menu.addAction(self._act_export_xlsx)
        self._export_menu.addAction(self._tb_export_r)
        self._export_menu.addSeparator()
        self._export_menu.addAction(self._tb_fig)

        self._btn_export_menu = QtWidgets.QToolButton(self)
        self._btn_export_menu.setProperty("hasMenu", "true")
        self._btn_export_menu.setPopupMode(instant_popup)
        self._btn_export_menu.setToolButtonStyle(text_beside)
        self._btn_export_menu.setMenu(self._export_menu)

        self._tb_sampling = QAction("", self)
        self._tb_sampling.triggered.connect(self.open_sampling_dialog)
        self._tb_taxonomy = QAction("", self)
        self._tb_taxonomy.triggered.connect(self.open_taxonomy_editor)
        self._tb_demo = QAction("", self)
        self._tb_demo.triggered.connect(self.load_demo_quadrat)

        self._tb_pan = QAction("", self)
        self._tb_pan.setCheckable(True)
        self._tb_pan.setChecked(True)
        self._tb_pan.triggered.connect(lambda: self._canvas.set_tool_mode(CanvasToolMode.PAN_SELECT))

        self._tb_fit = QAction("", self)
        self._tb_fit.triggered.connect(self._canvas.zoom_fit)
        self._tb_100 = QAction("", self)
        self._tb_100.triggered.connect(self._canvas.zoom_100)
        self._tb_draw_bounds = QAction("", self)
        self._tb_draw_bounds.setCheckable(True)
        self._tb_draw_bounds.toggled.connect(self._on_draw_bounds_toggled)

        self._tb_scale = QAction("", self)
        self._tb_scale.triggered.connect(self.start_scale_calibration_tool)
        self._tb_lens = QAction("", self)
        self._tb_lens.triggered.connect(self.open_lens_correction_dialog)
        self._tb_persp = QAction("", self)
        self._tb_persp.triggered.connect(self.start_perspective_4corner_tool)

        self._calib_menu = QtWidgets.QMenu(self)
        self._calib_menu.addAction(self._tb_scale)
        self._calib_menu.addAction(self._tb_persp)
        self._calib_menu.addAction(self._tb_lens)
        self._calib_menu.addSeparator()
        self._calib_menu.addAction(self._act_restore_geom)

        self._btn_calib_menu = QtWidgets.QToolButton(self)
        self._btn_calib_menu.setProperty("hasMenu", "true")
        self._btn_calib_menu.setPopupMode(instant_popup)
        self._btn_calib_menu.setToolButtonStyle(text_beside)
        self._btn_calib_menu.setCheckable(True)
        self._btn_calib_menu.setMenu(self._calib_menu)

        self._tb_poly = QAction("", self)
        self._tb_poly.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_POLYGON))
        self._tb_free = QAction("", self)
        self._tb_free.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_FREEHAND))
        self._tb_ellipse = QAction("", self)
        self._tb_ellipse.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_ELLIPSE))
        self._tb_line = QAction("", self)
        self._tb_line.triggered.connect(lambda: self._activate_shape_tool(CanvasToolMode.DRAW_POLYLINE))

        self._shapes_menu = QtWidgets.QMenu(self)
        self._shapes_menu.addAction(self._tb_poly)
        self._shapes_menu.addAction(self._tb_free)
        self._shapes_menu.addAction(self._tb_ellipse)
        self._shapes_menu.addAction(self._tb_line)
        self._shapes_menu.addSeparator()
        self._shapes_menu.addAction(self._act_del_shape)

        self._btn_shapes_menu = QtWidgets.QToolButton(self)
        self._btn_shapes_menu.setProperty("hasMenu", "true")
        self._btn_shapes_menu.setPopupMode(instant_popup)
        self._btn_shapes_menu.setToolButtonStyle(text_beside)
        self._btn_shapes_menu.setCheckable(True)
        self._btn_shapes_menu.setMenu(self._shapes_menu)

        self._tb_ai = QAction("", self)
        self._tb_ai.triggered.connect(self.open_ai_assistant_dialog)
        self._tb_ai_seg = QAction("", self)
        self._tb_ai_seg.triggered.connect(lambda: self.start_ai_click_segmentation_tool())
        self._tb_ai.setEnabled(has_ai)
        self._tb_ai.setVisible(has_ai)
        self._tb_ai_seg.setEnabled(has_ai)
        self._tb_ai_seg.setVisible(has_ai)

        self._ai_menu = QtWidgets.QMenu(self)
        self._ai_menu.addAction(self._tb_ai_seg)
        self._ai_menu.addAction(self._tb_ai)

        self._btn_ai_menu = QtWidgets.QToolButton(self)
        self._btn_ai_menu.setProperty("hasMenu", "true")
        self._btn_ai_menu.setPopupMode(instant_popup)
        self._btn_ai_menu.setToolButtonStyle(text_beside)
        self._btn_ai_menu.setCheckable(True)
        self._btn_ai_menu.setMenu(self._ai_menu)

        self._tb_prev_pt = QAction("", self)
        self._tb_prev_pt.setShortcut(QtGui.QKeySequence("PgUp"))
        self._tb_prev_pt.triggered.connect(self.select_previous_point)
        self.addAction(self._tb_prev_pt)

        self._tb_next_pt = QAction("", self)
        self._tb_next_pt.setShortcut(QtGui.QKeySequence("PgDown"))
        self._tb_next_pt.triggered.connect(self.select_next_point)
        self.addAction(self._tb_next_pt)

        icon_only = qenum(QtCore.Qt, "ToolButtonStyle", "ToolButtonIconOnly")
        self._btn_grid_toggle = QtWidgets.QToolButton(self)
        self._btn_grid_toggle.setDefaultAction(self._act_toggle_grid)
        self._btn_grid_toggle.setToolButtonStyle(icon_only)

        self._btn_prev_pt = QtWidgets.QToolButton(self)
        self._btn_prev_pt.setDefaultAction(self._tb_prev_pt)
        self._btn_prev_pt.setToolButtonStyle(icon_only)

        self._btn_next_pt = QtWidgets.QToolButton(self)
        self._btn_next_pt.setDefaultAction(self._tb_next_pt)
        self._btn_next_pt.setToolButtonStyle(icon_only)

        self._tb_theme = QtWidgets.QToolButton(self)
        self._tb_theme.setToolButtonStyle(icon_only)
        self._tb_theme.clicked.connect(self.toggle_theme)

        self._cmb_lang = QtWidgets.QComboBox()
        self._cmb_lang.addItem("ES", "es")
        self._cmb_lang.addItem("EN", "en")
        self._cmb_lang.setToolTip("Español / English")
        self._cmb_lang.setFixedWidth(56)
        self._cmb_lang.currentIndexChanged.connect(self._on_toolbar_lang_changed)

        # Group 1: Project & Exports
        tb.addAction(self._tb_open)
        tb.addAction(self._tb_folder)
        tb.addAction(self._tb_save_native)
        tb.addWidget(self._btn_export_menu)
        tb.addSeparator()

        # Group 2: Sampling, Taxonomy & Stats
        tb.addAction(self._tb_sampling)
        tb.addAction(self._tb_taxonomy)
        tb.addAction(self._tb_stats)
        tb.addSeparator()

        # Group 3: Interactive Canvas Tools
        tb.addAction(self._tb_pan)
        tb.addAction(self._tb_draw_bounds)
        tb.addWidget(self._btn_calib_menu)
        tb.addWidget(self._btn_shapes_menu)
        self._act_ai_menu_widget = tb.addWidget(self._btn_ai_menu)
        self._act_ai_menu_widget.setVisible(has_ai)
        tb.addSeparator()

        # Group 4: View & Point Steppers
        tb.addAction(self._tb_fit)
        tb.addAction(self._tb_100)
        tb.addWidget(self._btn_grid_toggle)
        tb.addWidget(self._btn_prev_pt)
        tb.addWidget(self._btn_next_pt)

        # Top-Right MenuBar Corner Utilities (Demo, Theme, Language) — frees toolbar width completely
        corner_widget = QtWidgets.QWidget(menubar)
        corner_lay = QtWidgets.QHBoxLayout(corner_widget)
        corner_lay.setContentsMargins(4, 1, 6, 1)
        corner_lay.setSpacing(4)

        self._btn_demo_corner = QtWidgets.QToolButton(corner_widget)
        self._btn_demo_corner.setDefaultAction(self._tb_demo)
        self._btn_demo_corner.setToolButtonStyle(text_beside)
        self._btn_demo_corner.setIconSize(QtCore.QSize(16, 16))
        self._tb_theme.setIconSize(QtCore.QSize(16, 16))

        corner_lay.addWidget(self._btn_demo_corner)
        corner_lay.addWidget(self._tb_theme)
        corner_lay.addWidget(self._cmb_lang)
        menubar.setCornerWidget(
            corner_widget, qenum(QtCore.Qt, "Corner", "TopRightCorner")
        )

    def retranslate_ui(self) -> None:
        lang = get_language()
        self._update_window_title()

        self._menu_file.setTitle(tr("menu.file"))
        self._act_open.setText(tr("menu.open"))
        self._act_open_folder.setText(tr("menu.open_folder"))
        self._menu_recent.setTitle(tr("menu.recent"))
        self._rebuild_recent_menu()
        self._act_auto_save_batch.setText(tr("menu.auto_save_batch"))
        self._act_demo.setText(tr("menu.load_demo"))
        self._act_save_native.setText(tr("menu.save_native"))
        self._act_export_cpc.setText(tr("menu.export_cpc"))
        self._act_export_cpc_batch.setText(tr("menu.export_cpc_batch"))
        self._act_export_ods.setText(tr("menu.export_ods"))
        self._act_export_ods_open.setText(tr("menu.export_ods_open"))
        self._act_export_r.setText(tr("menu.export_r_vegan"))
        self._act_export_xlsx.setText(tr("menu.export_xlsx"))
        self._act_stats_preview.setText(tr("menu.stats_preview"))
        self._act_export_fig.setText(tr("menu.export_figure"))
        self._act_quit.setText(tr("menu.quit"))

        self._menu_tools.setTitle(tr("menu.tools"))
        self._act_gen_points.setText(tr("menu.generate_points"))
        self._act_save_matrix.setText(tr("menu.save_matrix"))
        self._act_edit_tax.setText(tr("menu.edit_taxonomy"))
        self._act_load_tax.setText(tr("menu.load_taxonomy"))
        self._act_undo.setText(tr("menu.undo_assign"))
        self._act_redo.setText(tr("menu.redo_assign"))

        self._menu_geom.setTitle(tr("menu.geometry"))
        self._act_calib_scale.setText(tr("menu.calibrate_scale"))
        self._act_lens_corr.setText(tr("menu.lens_correction"))
        self._act_persp_4pt.setText(tr("menu.perspective_4pt"))
        self._act_restore_geom.setText(tr("menu.restore_geom"))
        self._act_draw_poly.setText(tr("menu.draw_polygon"))
        self._act_draw_free.setText(tr("menu.draw_freehand"))
        self._act_draw_ellipse.setText(tr("menu.draw_ellipse"))
        self._act_draw_line.setText(tr("menu.draw_polyline"))
        self._act_del_shape.setText(tr("menu.delete_shape"))

        self._menu_lab.setTitle(tr("menu.lab"))
        self._act_multivariate.setText(tr("menu.multivariate"))
        self._act_qaqc.setText(tr("menu.qaqc_kappa"))
        self._act_timeseries.setText(tr("menu.timeseries"))
        self._act_ai_assistant.setText(tr("menu.ai_assistant"))
        self._act_ai_segment.setText(tr("menu.ai_click_segment"))

        self._menu_view.setTitle(tr("menu.view"))
        self._act_zoom_in.setText(tr("menu.zoom_in"))
        self._act_zoom_out.setText(tr("menu.zoom_out"))
        self._act_zoom_fit.setText(tr("menu.zoom_fit"))
        self._act_zoom_100.setText(tr("menu.zoom_100"))
        self._act_toggle_grid.setText(tr("menu.toggle_grid"))
        self._act_toggle_grid.setToolTip(tr("menu.toggle_grid"))
        self._act_peek_overlays.setText(tr("menu.peek_overlays"))
        self._act_theme_toggle.setText(tr("menu.theme_toggle"))
        self._act_reset_layout.setText(tr("menu.reset_layout"))
        self._menu_lang.setTitle(tr("menu.language"))
        self._menu_help.setTitle(tr("menu.help"))
        self._act_shortcuts.setText(tr("menu.help_shortcuts"))
        self._act_spreadsheet_guide.setText(tr("menu.help_spreadsheet_guide"))
        self._act_user_manual.setText(tr("menu.help_user_manual"))
        self._act_about.setText(tr("menu.help_about"))

        self._act_lang_es.setChecked(lang == "es")
        self._act_lang_en.setChecked(lang == "en")
        self._cmb_lang.blockSignals(True)
        self._cmb_lang.setCurrentIndex(0 if lang == "es" else 1)
        self._cmb_lang.blockSignals(False)

        self._tb_open.setText(tr("toolbar.open"))
        self._tb_open.setToolTip(tr("menu.open"))
        self._tb_folder.setText(tr("toolbar.open_folder"))
        self._tb_folder.setToolTip(tr("menu.open_folder"))
        self._tb_save_native.setText(tr("toolbar.save_native"))
        self._tb_save_native.setToolTip(tr("menu.save_native"))
        self._btn_export_menu.setText(tr("toolbar.export_menu"))
        self._tb_export_cpc.setText(tr("toolbar.export_cpc"))
        self._tb_export_ods.setText(tr("toolbar.export_ods"))
        self._tb_export_r.setText(tr("toolbar.export_r"))
        self._tb_stats.setText(tr("toolbar.stats_preview"))
        self._tb_stats.setToolTip(tr("menu.stats_preview"))
        self._tb_fig.setText(tr("toolbar.export_figure"))
        self._tb_sampling.setText(tr("toolbar.sampling"))
        self._tb_sampling.setToolTip(tr("menu.generate_points"))
        self._tb_taxonomy.setText(tr("toolbar.taxonomy"))
        self._tb_taxonomy.setToolTip(tr("menu.edit_taxonomy"))
        self._tb_demo.setText(tr("toolbar.demo"))
        self._tb_demo.setToolTip(tr("menu.load_demo"))
        self._tb_pan.setText(tr("toolbar.pan_select"))
        self._tb_fit.setText(tr("toolbar.fit"))
        self._tb_fit.setToolTip(tr("menu.zoom_fit"))
        self._tb_100.setText(tr("toolbar.zoom_100"))
        self._tb_100.setToolTip(tr("menu.zoom_100"))
        self._tb_draw_bounds.setText(tr("toolbar.draw_bounds"))
        self._tb_draw_bounds.setToolTip(tr("bounds.draw_hint"))
        self._btn_calib_menu.setText(tr("toolbar.calibrate_menu"))
        self._btn_shapes_menu.setText(tr("toolbar.shapes_menu"))
        self._btn_ai_menu.setText(tr("toolbar.ai_menu"))
        self._tb_scale.setText(tr("toolbar.scale"))
        self._tb_lens.setText(tr("toolbar.lens"))
        self._tb_persp.setText(tr("toolbar.perspective"))
        self._tb_poly.setText(tr("toolbar.polygon"))
        self._tb_free.setText(tr("toolbar.freehand"))
        self._tb_ellipse.setText(tr("toolbar.ellipse"))
        self._tb_line.setText(tr("toolbar.polyline"))
        self._tb_ai.setText(tr("toolbar.ai_assistant"))
        self._tb_ai_seg.setText(tr("toolbar.ai_segment"))
        self._tb_prev_pt.setText(tr("toolbar.prev_point"))
        self._tb_prev_pt.setToolTip(tr("toolbar.prev_point"))
        self._tb_next_pt.setText(tr("toolbar.next_point"))
        self._tb_next_pt.setToolTip(tr("toolbar.next_point"))
        tip_key = "toolbar.theme_dark" if self._theme_name == "dark" else "toolbar.theme_light"
        self._tb_theme.setToolTip(tr(tip_key))

        self._dock_files.setWindowTitle(tr("dock.files"))
        self._dock_assigner.setWindowTitle(tr("dock.assigner"))
        self._dock_loupe.setWindowTitle(tr("dock.loupe"))
        self._dock_controls.setWindowTitle(tr("dock.controls"))
        self._btn_batch_open.setText(tr("batch.open_btn"))
        self._update_batch_header()

        self._assigner.retranslate_ui()
        self._loupe.retranslate_ui()
        self._controls.retranslate_ui()
        self._refresh_metadata_and_status()

    @property
    def current_annotation(self) -> QuadratAnnotation | None:
        return self._annotation

    @property
    def taxonomy(self) -> TaxonomyCatalog:
        return self._taxonomy

    @property
    def canvas(self) -> QuadratCanvasView:
        return self._canvas

    @property
    def loupe(self) -> LoupeWidget:
        return self._loupe

    @property
    def controls(self) -> ImageControlsPanel:
        return self._controls

    @property
    def assigner(self) -> CodeAssignerPanel:
        return self._assigner

    @property
    def ai_assistant(self):
        return self._ai_assistant

    def set_taxonomy_catalog(self, catalog: TaxonomyCatalog) -> None:
        self._taxonomy = catalog
        self._canvas.set_taxonomy(catalog)
        self._assigner.set_catalog(catalog)
        if self._annotation is not None:
            self._assigner.update_progress(self._annotation.points)
            idx = self._canvas.active_point_index
            pt = self._annotation.points[idx] if 0 <= idx < len(self._annotation.points) else None
            self._assigner.sync_active_point(pt)

    @property
    def peeking_overlays(self) -> bool:
        return self._canvas.hide_overlays

    def set_peek_overlays(self, hidden: bool) -> None:
        flag = bool(hidden)
        self._canvas.set_hide_overlays(flag)
        self._loupe.set_show_crosshair(not flag)
        if hasattr(self, "_act_peek_overlays"):
            self._act_peek_overlays.blockSignals(True)
            self._act_peek_overlays.setChecked(flag)
            self._act_peek_overlays.blockSignals(False)
        if flag:
            self._lbl_status_main.setText(tr("status.peeking"))
        else:
            self._refresh_metadata_and_status()

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        mime = event.mimeData()
        if mime is not None and mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QtGui.QDragMoveEvent) -> None:
        mime = event.mimeData()
        if mime is not None and mime.hasUrls():
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        mime = event.mimeData()
        if mime is not None and mime.hasUrls():
            local_paths = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]
            if self.handle_dropped_paths(local_paths):
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def handle_dropped_paths(self, paths: list[Path | str]) -> bool:
        """Open dropped folders, photoquadrats, .cpc/.lquad.json annotations, or .txt/.lqcodes.json taxonomies."""
        resolved = [Path(p).resolve() for p in paths if Path(p).exists()]
        if not resolved:
            return False

        # 1. Taxonomy files (.txt or .lqcodes.json)
        tax_files = [
            p
            for p in resolved
            if p.is_file()
            and (p.suffix.lower() in _SUPPORTED_TAXONOMY_EXTS or p.name.lower().endswith(".lqcodes.json"))
        ]
        non_tax = [p for p in resolved if p not in tax_files]
        for tf in tax_files:
            cat = load_taxonomy(tf)
            if self._annotation is not None:
                self._annotation.code_file_path = str(tf)
            self.set_taxonomy_catalog(cat)
            self._lbl_status_main.setText(tr("status.dropped", name=tf.name))

        if not non_tax:
            return bool(tax_files)

        if not self._maybe_persist_dirty_before_switch():
            return False

        first = non_tax[0]
        if first.is_dir():
            self.open_folder(first)
            self._lbl_status_main.setText(tr("status.dropped", name=first.name))
            return True

        valid_quads = [
            p
            for p in non_tax
            if p.is_file()
            and not p.name.lower().endswith(".lqmatrix.json")
            and p.suffix.lower() in (_SUPPORTED_IMAGE_EXTS | _SUPPORTED_ANNOTATION_EXTS)
        ]
        if not valid_quads:
            return bool(tax_files)

        if len(valid_quads) > 1:
            self._set_batch_entries(valid_quads)
            self._lbl_status_main.setText(tr("status.dropped", name=f"{len(valid_quads)} files"))
            return True

        self._folder_paths.clear()
        self._active_batch_row = -1
        self._file_list.clear()
        self._file_list.setVisible(False)
        self.load_path(valid_quads[0])
        self._lbl_status_main.setText(tr("status.dropped", name=valid_quads[0].name))
        return True

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        key_enter = qenum(QtCore.Qt, "Key", "Key_Return")
        key_kp_enter = qenum(QtCore.Qt, "Key", "Key_Enter")
        key_esc = qenum(QtCore.Qt, "Key", "Key_Escape")
        key_h = qenum(QtCore.Qt, "Key", "Key_H")
        no_mod = qenum(QtCore.Qt, "KeyboardModifier", "NoModifier")

        if event.key() in (key_enter, key_kp_enter) and self._canvas.tool_mode in (
            CanvasToolMode.DRAW_POLYGON,
            CanvasToolMode.DRAW_POLYLINE,
        ):
            self._canvas.finish_active_drawing()
            event.accept()
            return

        if event.key() == key_esc and self._canvas.tool_mode != CanvasToolMode.PAN_SELECT:
            self._canvas.set_tool_mode(CanvasToolMode.PAN_SELECT)
            event.accept()
            return

        # Support single-key & Shift/Alt+digit subcategory hotkeys + hold-H overlay peek when focus is not in text input
        focused = QtWidgets.QApplication.focusWidget()
        if not isinstance(focused, (QtWidgets.QLineEdit, QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
            key_txt = event.text().strip()
            if key_txt == "/" and event.modifiers() == no_mod:
                self._assigner.focus_search()
                event.accept()
                return

            if self._annotation is not None and (self._annotation.points or self._annotation.shapes):
                pressed_hk = hotkey_from_key_event(event)
                if pressed_hk:
                    for sub in self._taxonomy.subcategories:
                        if sub.hotkey and sub.hotkey.upper() == pressed_hk.upper():
                            self._assigner.record_recent_code(sub.code)
                            self.assign_code_to_active_point(sub.code)
                            event.accept()
                            return

            if event.key() == key_h and event.modifiers() == no_mod and not event.isAutoRepeat():
                self._peek_key_held = True
                self.set_peek_overlays(True)
                event.accept()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QtGui.QKeyEvent) -> None:
        key_h = qenum(QtCore.Qt, "Key", "Key_H")
        if event.key() == key_h and not event.isAutoRepeat() and self._peek_key_held:
            self._peek_key_held = False
            self.set_peek_overlays(False)
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _capture_snapshot(self) -> _UndoSnapshot:
        assert self._annotation is not None
        return _UndoSnapshot(
            annotation=copy.deepcopy(self._annotation),
            active_point_idx=self._canvas.active_point_index,
            active_shape_idx=self._canvas.active_shape_index,
        )

    def _push_undo_snapshot(self) -> None:
        if self._annotation is None:
            return
        self._undo_stack.append(self._capture_snapshot())
        if len(self._undo_stack) > self.MAX_UNDO_STEPS:
            self._undo_stack = self._undo_stack[-self.MAX_UNDO_STEPS :]
        self._redo_stack.clear()
        self._mark_dirty(True)

    def _update_undo_redo_actions(self) -> None:
        if hasattr(self, "_act_undo"):
            self._act_undo.setEnabled(bool(self._undo_stack))
        if hasattr(self, "_act_redo"):
            self._act_redo.setEnabled(bool(self._redo_stack))

    def _restore_snapshot(self, snap: _UndoSnapshot) -> None:
        if self._annotation is None:
            self._annotation = copy.deepcopy(snap.annotation)
        else:
            src = copy.deepcopy(snap.annotation)
            self._annotation.active_bounds = src.active_bounds
            self._annotation.sampling_method = src.sampling_method
            self._annotation.random_seed = src.random_seed
            self._annotation.pixels_per_cm = src.pixels_per_cm
            self._annotation.points = src.points
            self._annotation.shapes = src.shapes
            self._annotation.visual_filters = src.visual_filters
        recompute_all_shape_metrics(self._annotation)
        self._controls.set_bounds_state(self._annotation.active_bounds)
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            active_point_idx=snap.active_point_idx,
            shapes=self._annotation.shapes,
            active_shape_idx=snap.active_shape_idx,
        )
        if 0 <= snap.active_shape_idx < len(self._annotation.shapes):
            self._on_shape_selected(snap.active_shape_idx)
        else:
            self._on_point_selected(snap.active_point_idx)
        self._refresh_metadata_and_status()
        self._refresh_batch_list_badges()

    def undo(self) -> bool:
        if not self._undo_stack or self._annotation is None:
            return False
        self._redo_stack.append(self._capture_snapshot())
        prev_snap = self._undo_stack.pop()
        self._restore_snapshot(prev_snap)
        self._mark_dirty(bool(self._undo_stack))
        self._lbl_status_main.setText(tr("status.undone", count=len(self._undo_stack)))
        return True

    def redo(self) -> bool:
        if not self._redo_stack or self._annotation is None:
            return False
        self._undo_stack.append(self._capture_snapshot())
        next_snap = self._redo_stack.pop()
        self._restore_snapshot(next_snap)
        self._mark_dirty(True)
        self._lbl_status_main.setText(tr("status.redone"))
        return True

    def assign_code_to_active_point(self, code: str) -> None:
        """Assign taxon/substrate/TWS code to active shape (if a shape is selected) or active point."""
        if self._annotation is None:
            return

        s_idx = self._canvas.active_shape_index
        if 0 <= s_idx < len(self._annotation.shapes):
            self._push_undo_snapshot()
            shp = self._annotation.shapes[s_idx]
            shp.code = code.strip()
            if shp.code:
                self._assigner.record_recent_code(shp.code)
            compute_shape_metrics(shp, self._annotation.pixels_per_cm)
            self._canvas.set_annotations(
                self._annotation.active_bounds,
                self._annotation.points,
                active_point_idx=-1,
                shapes=self._annotation.shapes,
                active_shape_idx=s_idx,
            )
            self._refresh_metadata_and_status()
            return

        if not self._annotation.points:
            return
        idx = self._canvas.active_point_index
        if not (0 <= idx < len(self._annotation.points)):
            idx = 0

        self._push_undo_snapshot()
        pt = self._annotation.points[idx]
        pt.code = code.strip()
        if pt.code:
            self._assigner.record_recent_code(pt.code)
        pt.timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

        sub = self._taxonomy.get_subcategory(pt.code) if pt.code else None
        sub_name = sub.name if sub is not None else tr("loupe.unassigned")

        target_idx = idx
        if pt.code and self._assigner.auto_advance and len(self._annotation.points) > 1:
            total = len(self._annotation.points)
            next_unassigned = -1
            for step in range(1, total):
                cand = (idx + step) % total
                if not self._annotation.points[cand].code:
                    next_unassigned = cand
                    break
            target_idx = next_unassigned if next_unassigned >= 0 else ((idx + 1) % total)

        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            target_idx,
            shapes=self._annotation.shapes,
        )
        if target_idx != idx and self._assigner.center_on_advance:
            self._canvas.set_active_point_index(target_idx, center_on_point=True)

        self._on_point_selected(target_idx)
        self._refresh_metadata_and_status()
        self._lbl_status_main.setText(tr("status.assigned", label=pt.label, code=pt.code or "—", name=sub_name))

    def set_notes_for_active_point(self, notes: list[str]) -> None:
        if self._annotation is None:
            return
        s_idx = self._canvas.active_shape_index
        if 0 <= s_idx < len(self._annotation.shapes):
            if self._annotation.shapes[s_idx].notes != list(notes):
                self._push_undo_snapshot()
                self._annotation.shapes[s_idx].notes = list(notes)
            return
        if not self._annotation.points:
            return
        idx = self._canvas.active_point_index
        if 0 <= idx < len(self._annotation.points):
            if self._annotation.points[idx].notes != list(notes):
                self._push_undo_snapshot()
                self._annotation.points[idx].notes = list(notes)

    def start_scale_calibration_tool(self) -> None:
        self._canvas.set_tool_mode(CanvasToolMode.CALIBRATE_SCALE)
        self._lbl_status_main.setText(tr("geom.scale_hint"))

    def apply_lens_correction(self, settings: LensCorrectionSettings) -> None:
        """Apply non-destructive radial/tangential lens undistortion on the sensor image."""
        if self._sensor_rgb is None or self._annotation is None:
            return
        self._annotation.lens_correction = settings
        self._raw_rgb = undistort_rgb_image(self._sensor_rgb, settings)
        self._unwarped_raw_rgb = None
        self._filtered_rgb = apply_visual_filters(self._raw_rgb, self._annotation.visual_filters)
        self._canvas.set_image_rgb(self._filtered_rgb, reset_view=False)
        self._loupe.set_image_rgb(self._filtered_rgb)

    def open_lens_correction_dialog(self) -> None:
        if self._sensor_rgb is None or self._annotation is None:
            return
        dlg = LensCorrectionDialog(self._sensor_rgb, self._annotation.lens_correction, self)
        if exec_qt(dlg) == int(qenum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            self.apply_lens_correction(dlg.current_settings())

    def apply_scale_calibration(
        self,
        p1_px: tuple[float, float],
        p2_px: tuple[float, float],
        known_length_cm: float,
    ) -> float:
        if self._annotation is None:
            raise ValueError("No active quadrat loaded.")
        self._push_undo_snapshot()
        ppcm = calibrate_pixels_per_cm(p1_px, p2_px, known_length_cm)
        self._annotation.pixels_per_cm = ppcm
        recompute_all_shape_metrics(self._annotation)
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            self._canvas.active_point_index,
            shapes=self._annotation.shapes,
            active_shape_idx=self._canvas.active_shape_index,
        )
        self._refresh_metadata_and_status()
        self._lbl_status_main.setText(tr("geom.scale_applied", ppcm=f"{ppcm:.2f}"))
        return ppcm

    def start_perspective_4corner_tool(self) -> None:
        self._canvas.set_tool_mode(CanvasToolMode.PICK_4_CORNERS)
        self._lbl_status_main.setText(tr("geom.persp_hint"))

    def apply_perspective_rectification(
        self,
        corners_px: list[tuple[float, float]],
        frame_width_cm: float,
        frame_height_cm: float,
    ) -> float:
        if self._raw_rgb is None or self._annotation is None:
            raise ValueError("No active quadrat image loaded.")
        base_img = self._unwarped_raw_rgb if self._unwarped_raw_rgb is not None else self._raw_rgb
        if self._unwarped_raw_rgb is None:
            self._unwarped_raw_rgb = self._raw_rgb.copy()

        warped_rgb, exact_ppcm, h_mat, ordered = rectify_quadrat_perspective(
            base_img,
            corners_px,
            frame_width_cm=frame_width_cm,
            frame_height_cm=frame_height_cm,
        )
        out_h, out_w = warped_rgb.shape[:2]
        old_bounds = self._annotation.effective_bounds()

        self._raw_rgb = warped_rgb
        self._annotation.image_width_px = out_w
        self._annotation.image_height_px = out_h
        self._annotation.pixels_per_cm = exact_ppcm
        self._annotation.perspective = PerspectiveCalibration(
            enabled=True,
            corners_px=ordered,
            frame_width_cm=frame_width_cm,
            frame_height_cm=frame_height_cm,
            homography_3x3=h_mat,
        )
        self._annotation.active_bounds = ActiveBounds(
            0.0, 0.0, float(out_w), float(out_h), grid_rows=old_bounds.grid_rows, grid_cols=old_bounds.grid_cols
        )
        recompute_all_shape_metrics(self._annotation)

        self._filtered_rgb = apply_visual_filters(self._raw_rgb, self._annotation.visual_filters)
        self._canvas.set_image_rgb(self._filtered_rgb, reset_view=True)
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            self._canvas.active_point_index,
            shapes=self._annotation.shapes,
        )
        self._loupe.set_image_rgb(self._filtered_rgb)
        self._refresh_metadata_and_status()
        self._lbl_status_main.setText(
            tr("geom.persp_applied", w=out_w, h=out_h, ppcm=f"{exact_ppcm:.2f}")
        )
        return exact_ppcm

    def restore_unrectified_geometry(self) -> bool:
        if self._unwarped_raw_rgb is None or self._annotation is None:
            return False
        self._raw_rgb = self._unwarped_raw_rgb
        self._unwarped_raw_rgb = None
        h, w = self._raw_rgb.shape[:2]
        self._annotation.image_width_px = w
        self._annotation.image_height_px = h
        self._annotation.perspective.enabled = False
        old_b = self._annotation.effective_bounds()
        self._annotation.active_bounds = ActiveBounds(
            w * 0.05, h * 0.05, w * 0.95, h * 0.95, old_b.grid_rows, old_b.grid_cols
        )
        self._filtered_rgb = apply_visual_filters(self._raw_rgb, self._annotation.visual_filters)
        self._canvas.set_image_rgb(self._filtered_rgb, reset_view=True)
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            self._canvas.active_point_index,
            shapes=self._annotation.shapes,
        )
        self._loupe.set_image_rgb(self._filtered_rgb)
        self._refresh_metadata_and_status()
        return True

    def add_shape_annotation(
        self,
        shape_type: ShapeType,
        vertices_px: list[tuple[float, float]],
        code: str = "",
    ) -> ShapeAnnotation:
        if self._annotation is None:
            raise ValueError("No active quadrat loaded.")
        self._push_undo_snapshot()
        next_id = max((s.id for s in self._annotation.shapes), default=0) + 1
        shp = ShapeAnnotation(
            id=next_id,
            shape_type=shape_type,
            vertices_px=list(vertices_px),
            code=code.strip(),
        )
        compute_shape_metrics(shp, self._annotation.pixels_per_cm)
        self._annotation.shapes.append(shp)
        new_idx = len(self._annotation.shapes) - 1
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            active_point_idx=-1,
            shapes=self._annotation.shapes,
            active_shape_idx=new_idx,
        )
        self._on_shape_selected(new_idx)
        self._refresh_metadata_and_status()
        return shp

    def delete_selected_shape(self) -> bool:
        if self._annotation is None:
            return False
        s_idx = self._canvas.active_shape_index
        if not (0 <= s_idx < len(self._annotation.shapes)):
            return False
        self._push_undo_snapshot()
        self._annotation.shapes.pop(s_idx)
        pt_idx = 0 if self._annotation.points else -1
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            active_point_idx=pt_idx,
            shapes=self._annotation.shapes,
            active_shape_idx=-1,
        )
        self._on_point_selected(pt_idx)
        self._refresh_metadata_and_status()
        return True

    def _on_inspector_shape_focused(self, shape_idx: int) -> None:
        if self._annotation is None or not (0 <= shape_idx < len(self._annotation.shapes)):
            return
        self._canvas.set_active_shape_index(shape_idx)
        self._on_shape_selected(shape_idx)
        shp = self._annotation.shapes[shape_idx]
        if shp.vertices_px:
            cx = sum(v[0] for v in shp.vertices_px) / len(shp.vertices_px)
            cy = sum(v[1] for v in shp.vertices_px) / len(shp.vertices_px)
            self._canvas.centerOn(cx, cy)

    def _on_inspector_shape_delete(self, shape_idx: int) -> None:
        if self._annotation is None or not (0 <= shape_idx < len(self._annotation.shapes)):
            return
        self._canvas.set_active_shape_index(shape_idx)
        self.delete_selected_shape()

    def _on_inspector_shape_clear_code(self, shape_idx: int) -> None:
        if self._annotation is None or not (0 <= shape_idx < len(self._annotation.shapes)):
            return
        self._canvas.set_active_shape_index(shape_idx)
        self.assign_code_to_active_point("")

    def _on_shape_vertex_drag_started(self, shape_idx: int) -> None:
        if self._annotation is not None and 0 <= shape_idx < len(self._annotation.shapes):
            self._push_undo_snapshot()

    def _on_shape_vertices_changed(
        self,
        shape_idx: int,
        vertices_px: list[tuple[float, float]],
    ) -> None:
        if self._annotation is None or not (0 <= shape_idx < len(self._annotation.shapes)):
            return
        shp = self._annotation.shapes[shape_idx]
        shp.vertices_px = list(vertices_px)
        compute_shape_metrics(shp, self._annotation.pixels_per_cm)
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            active_point_idx=-1,
            shapes=self._annotation.shapes,
            active_shape_idx=shape_idx,
        )
        self._refresh_metadata_and_status()

    def _activate_shape_tool(self, mode: CanvasToolMode) -> None:
        self._canvas.set_tool_mode(mode)
        if mode in (CanvasToolMode.DRAW_POLYGON, CanvasToolMode.DRAW_POLYLINE):
            self._lbl_status_main.setText(tr("geom.poly_hint"))
        else:
            self._lbl_status_main.setText(tr("geom.drag_shape_hint"))

    def undo_last_assignment(self) -> bool:
        return self.undo()

    def save_native_to(self, path: str | Path) -> Path:
        if self._annotation is None:
            raise ValueError("No active quadrat annotation to save.")
        out = Path(path).resolve()
        write_native_quadrat(self._annotation, out)
        self._current_save_path = out
        self._is_demo = False
        self._mark_dirty(False)
        self._record_recent_path(out)
        self._refresh_batch_list_badges()
        self._lbl_status_main.setText(tr("status.saved", path=out.name))
        return out

    def export_cpc_to(self, path: str | Path) -> Path:
        if self._annotation is None:
            raise ValueError("No active quadrat annotation to export.")
        out = Path(path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        # Ensure a valid companion CPCe .txt codefile exists so CPCe 4.1 on Windows opens it seamlessly
        code_ref = self._annotation.code_file_path.strip()
        code_override: str | None = None
        if not code_ref or code_ref.lower().endswith(".json") or not Path(code_ref).is_file():
            slug = re.sub(r"[^A-Za-z0-9_\-]+", "_", self._taxonomy.name.strip()).strip("_") or "cpce_codes"
            companion_txt = out.parent / f"{slug}.txt"
            if not companion_txt.is_file():
                write_cpce_codefile(self._taxonomy, companion_txt, encoding="cp1252", line_ending="\r\n")
            code_override = str(companion_txt)
            self._annotation.code_file_path = str(companion_txt)

        write_cpc_file(
            self._annotation,
            out,
            encoding="cp1252",
            include_extended_shapes=True,
            line_ending="\r\n",
            code_file_override=code_override,
        )
        self._is_demo = False
        self._mark_dirty(False)
        self._record_recent_path(out)
        self._refresh_batch_list_badges()
        self._lbl_status_main.setText(tr("status.saved", path=out.name))
        return out

    def export_cpc_batch_to(
        self,
        folder: str | Path,
        *,
        codefile_name: str | None = None,
    ) -> tuple[Path, list[Path]]:
        """Export all batch quadrats (or active quadrat) as strict CPCe 4.1 `.cpc` files + `.txt` codefile."""
        anns = self.collect_batch_annotations()
        if not anns:
            raise ValueError("No quadrat annotations available to export as CPCe batch.")
        txt_path, cpc_paths = export_cpc_bundle(
            anns,
            self._taxonomy,
            folder,
            codefile_name=codefile_name,
            strict_cpce=True,
        )
        self._lbl_status_main.setText(
            tr("status.cpc_batch_saved", count=len(cpc_paths), txt=txt_path.name)
        )
        return txt_path, cpc_paths

    def collect_batch_annotations_with_paths(self) -> tuple[list[QuadratAnnotation], list[str]]:
        """Collect `(annotations, source_paths)` across the open batch folder or active quadrat."""
        if self._annotation is None:
            return [], []
        if not self._folder_paths:
            src = (
                str(self._current_save_path)
                if self._current_save_path is not None
                else self._annotation.image_path
            )
            return [self._annotation], [src]

        active_img_stem = Path(self._annotation.image_path).stem.lower()
        seen_stems: set[str] = set()
        collected: list[QuadratAnnotation] = []
        sources: list[str] = []

        for p in self._folder_paths:
            ann_candidate: Path | None = None
            if p.suffix.lower() in _SUPPORTED_ANNOTATION_EXTS:
                ann_candidate = p
            elif p.suffix.lower() in _SUPPORTED_IMAGE_EXTS:
                if p.with_suffix(".lquad.json").is_file():
                    ann_candidate = p.with_suffix(".lquad.json")
                elif p.with_suffix(".cpc").is_file():
                    ann_candidate = p.with_suffix(".cpc")

            stem_key = (
                p.name[: -len(".lquad.json")].lower()
                if p.name.lower().endswith(".lquad.json")
                else p.stem.lower()
            )
            if stem_key in seen_stems:
                continue

            if stem_key == active_img_stem:
                seen_stems.add(stem_key)
                collected.append(self._annotation)
                sources.append(str(ann_candidate or p))
                continue

            if ann_candidate is not None and ann_candidate.is_file():
                try:
                    loaded = load_quadrat(ann_candidate)
                    seen_stems.add(stem_key)
                    collected.append(loaded)
                    sources.append(str(ann_candidate))
                except Exception:
                    continue

        if not collected:
            collected.append(self._annotation)
            sources.append(self._annotation.image_path)
        return collected, sources

    def collect_batch_annotations(self) -> list[QuadratAnnotation]:
        """Collect all annotated quadrats in the open folder (substituting active in-memory edits), or single active quadrat."""
        anns, _ = self.collect_batch_annotations_with_paths()
        return anns

    def compute_current_batch_stats(self, *, batch_mode: bool = True) -> BatchStats:
        anns = (
            self.collect_batch_annotations()
            if batch_mode
            else ([self._annotation] if self._annotation is not None else [])
        )
        if not anns:
            raise ValueError("No quadrat annotations available for statistical export.")
        return analyze_batch(anns, self._taxonomy)

    def export_calc_ods_to(
        self,
        path: str | Path,
        *,
        batch_mode: bool = True,
        launch_calc: bool = False,
    ) -> Path:
        anns = (
            self.collect_batch_annotations()
            if batch_mode
            else ([self._annotation] if self._annotation is not None else [])
        )
        if not anns:
            raise ValueError("No quadrat annotations available for statistical export.")
        batch = analyze_batch(anns, self._taxonomy)
        out = export_batch_to_ods(
            batch,
            path,
            lang=get_language(),
            annotations=anns,
            catalog=self._taxonomy,
            dataset_name=Path(path).stem,
        )
        self._lbl_status_main.setText(tr("status.saved", path=out.name))
        if launch_calc:
            open_in_libreoffice_calc(out)
        return out

    def export_r_suite_to(
        self,
        folder: str | Path,
        *,
        prefix: str = "librequad",
        batch_mode: bool = True,
    ) -> dict[str, Path]:
        batch = self.compute_current_batch_stats(batch_mode=batch_mode)
        files = export_r_vegan_suite(batch, folder, prefix=prefix)
        self._lbl_status_main.setText(tr("status.saved", path=str(Path(folder).name)))
        return files

    def export_xlsx_to(self, path: str | Path, *, batch_mode: bool = True) -> Path:
        anns = (
            self.collect_batch_annotations()
            if batch_mode
            else ([self._annotation] if self._annotation is not None else [])
        )
        if not anns:
            raise ValueError("No quadrat annotations available for statistical export.")
        batch = analyze_batch(anns, self._taxonomy)
        out = export_batch_to_xlsx(
            batch,
            path,
            annotations=anns,
            catalog=self._taxonomy,
            dataset_name=Path(path).stem,
        )
        self._lbl_status_main.setText(tr("status.saved", path=out.name))
        return out

    def _default_export_dir_and_stem(self) -> tuple[Path, str]:
        """Return `(target_dir, default_stem)` based on the active batch folder or loaded file."""
        if self._folder_paths:
            base_dir = self._folder_paths[0].parent
            if base_dir.is_dir():
                return base_dir, (base_dir.name or "reporte_librequad")
        if self._current_save_path is not None and self._current_save_path.parent.is_dir():
            stem = self._current_save_path.name
            for suf in (".lquad.json", ".cpc", ".json"):
                if stem.lower().endswith(suf):
                    stem = stem[: -len(suf)]
                    break
            return self._current_save_path.parent, (stem or "reporte_librequad")
        if self._annotation is not None and self._annotation.image_path:
            img_p = Path(self._annotation.image_path)
            if img_p.parent.is_dir():
                return img_p.parent, (img_p.stem or "reporte_librequad")
        return Path.home(), "reporte_librequad"

    def _confirm_export_if_unassigned(self) -> bool:
        """Warn gently (non-blocking) if batch quadrats still contain unassigned points."""
        anns = self.collect_batch_annotations()
        unassigned_pts = 0
        affected_quads = 0
        for ann in anns:
            u = sum(1 for pt in ann.points if not pt.code.strip())
            if u > 0:
                unassigned_pts += u
                affected_quads += 1
        if unassigned_pts <= 0:
            return True
        ans = QtWidgets.QMessageBox.question(
            self,
            tr("dialog.unassigned_export_title"),
            tr("dialog.unassigned_export_body", points=unassigned_pts, quadrats=affected_quads),
            qenum(QtWidgets.QMessageBox, "StandardButton", "Yes")
            | qenum(QtWidgets.QMessageBox, "StandardButton", "No"),
            qenum(QtWidgets.QMessageBox, "StandardButton", "Yes"),
        )
        return ans == qenum(QtWidgets.QMessageBox, "StandardButton", "Yes")

    def _notify_export_success(self, saved_path: Path) -> None:
        """Show a concise export confirmation dialog with a one-click 'Open Folder' button."""
        target_dir = saved_path if saved_path.is_dir() else saved_path.parent
        box = QtWidgets.QMessageBox(self)
        box.setIcon(qenum(QtWidgets.QMessageBox, "Icon", "Information"))
        box.setWindowTitle(tr("dialog.export_done_title"))
        box.setText(tr("dialog.export_done_body", path=str(saved_path)))
        btn_open = box.addButton(tr("dialog.open_folder_btn"), qenum(QtWidgets.QMessageBox, "ButtonRole", "ActionRole"))
        box.addButton(qenum(QtWidgets.QMessageBox, "StandardButton", "Ok"))
        exec_qt(box)
        if box.clickedButton() == btn_open:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(target_dir)))

    def _open_doc_file(self, filename: str) -> None:
        repo_docs = Path(__file__).resolve().parents[3] / "docs" / filename
        sys_docs = Path("/usr/share/doc/librequad") / filename
        for cand in (repo_docs, sys_docs):
            if cand.is_file():
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(cand)))
                return
        QtWidgets.QMessageBox.information(
            self,
            tr("menu.help"),
            tr("dialog.doc_not_found", filename=filename),
        )

    def open_shortcuts_dialog(self) -> None:
        QtWidgets.QMessageBox.information(
            self,
            tr("dialog.shortcuts_title"),
            tr("dialog.shortcuts_body"),
        )

    def open_about_dialog(self) -> None:
        from librequad import __version__

        QtWidgets.QMessageBox.about(
            self,
            tr("dialog.about_title"),
            tr("dialog.about_body", version=__version__),
        )

    def prompt_export_ods(self, *, launch_calc: bool = False) -> None:
        if self._annotation is None or not self._confirm_export_if_unassigned():
            return
        base_dir, stem = self._default_export_dir_and_stem()
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("dialog.export_ods_title"),
            str(base_dir / f"{stem}.ods"),
            "LibreOffice Calc Spreadsheet (*.ods)",
        )
        if chosen:
            target = chosen if chosen.lower().endswith(".ods") else f"{chosen}.ods"
            out = self.export_calc_ods_to(target, batch_mode=True, launch_calc=launch_calc)
            if not launch_calc:
                self._notify_export_success(out)

    def prompt_export_r_suite(self) -> None:
        if self._annotation is None or not self._confirm_export_if_unassigned():
            return
        base_dir, _ = self._default_export_dir_and_stem()
        chosen = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            tr("dialog.export_r_title"),
            str(base_dir),
        )
        if chosen:
            self.export_r_suite_to(chosen, batch_mode=True)
            self._notify_export_success(Path(chosen))

    def prompt_export_xlsx(self) -> None:
        if self._annotation is None or not self._confirm_export_if_unassigned():
            return
        base_dir, stem = self._default_export_dir_and_stem()
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("dialog.export_xlsx_title"),
            str(base_dir / f"{stem}.xlsx"),
            "OpenXML Spreadsheet (*.xlsx)",
        )
        if chosen:
            target = chosen if chosen.lower().endswith(".xlsx") else f"{chosen}.xlsx"
            out = self.export_xlsx_to(target, batch_mode=True)
            self._notify_export_success(out)

    def export_figure_to(
        self,
        path: str | Path,
        *,
        include_legend: bool = True,
        include_scale_bar: bool = True,
        dpi: float = 300.0,
    ) -> Path:
        if self._annotation is None:
            raise ValueError("No active quadrat loaded to export figure.")
        out = export_annotated_figure(
            self._annotation,
            self._taxonomy,
            path,
            source_rgb=self._raw_rgb,
            include_legend=include_legend,
            include_scale_bar=include_scale_bar,
            include_grid=self._canvas.show_grid,
            dpi=dpi,
            lang=get_language(),
        )
        self._lbl_status_main.setText(tr("status.saved", path=out.name))
        return out

    def prompt_export_figure(self) -> None:
        if self._annotation is None:
            return
        base_dir, _ = self._default_export_dir_and_stem()
        stem = Path(self._annotation.image_path).stem or "quadrat"
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("dialog.export_figure_title"),
            str(base_dir / f"{stem}_lamina.png"),
            "Publication Figures (*.png *.tif *.tiff *.pdf)",
        )
        if chosen:
            out = self.export_figure_to(chosen)
            self._notify_export_success(out)

    def open_stats_preview_dialog(self) -> None:
        if self._annotation is None:
            return
        batch_anns = self.collect_batch_annotations()
        dlg = StatsPreviewDialog(self._annotation, batch_anns, self._taxonomy, self)
        dlg.exportOdsRequested.connect(lambda: self.prompt_export_ods(launch_calc=True))
        dlg.exportXlsxRequested.connect(self.prompt_export_xlsx)
        dlg.exportRRequested.connect(self.prompt_export_r_suite)
        dlg.exportFigureRequested.connect(self.prompt_export_figure)
        dlg.multivariateRequested.connect(self.open_multivariate_dialog)
        exec_qt(dlg)

    def open_multivariate_dialog(self) -> None:
        anns, paths = self.collect_batch_annotations_with_paths()
        dlg = MultivariateAnalysisDialog(
            self._taxonomy,
            initial_annotations=anns if (not self._is_demo or len(anns) > 1) else None,
            initial_paths=paths if (not self._is_demo or len(anns) > 1) else None,
            theme_name=self._theme_name,
            parent=self,
        )
        exec_qt(dlg)

    def open_inter_observer_dialog(self) -> None:
        dlg = InterObserverDialog(self._taxonomy, self)
        exec_qt(dlg)

    def open_timeseries_dialog(self) -> None:
        dlg = TimeSeriesDialog(self._taxonomy, self)
        exec_qt(dlg)

    def collect_batch_training_pairs(self) -> list[tuple[QuadratAnnotation, np.ndarray]]:
        """Collect `(QuadratAnnotation, rgb)` pairs across the open batch folder (or active quadrat)."""
        if self._annotation is None or self._raw_rgb is None:
            return []
        anns = self.collect_batch_annotations()
        pairs: list[tuple[QuadratAnnotation, np.ndarray]] = []
        for ann in anns:
            if ann is self._annotation:
                pairs.append((ann, self._raw_rgb))
                continue
            img_p = Path(ann.image_path)
            if img_p.is_file():
                try:
                    rgb = undistort_rgb_image(load_rgb_image(img_p), ann.lens_correction)
                    pairs.append((ann, rgb))
                except Exception:
                    continue
        return pairs

    def train_ai_from_current_batch(self) -> TrainingSummary:
        if self._ai_assistant is None:
            raise RuntimeError("Local AI Assistant plugin is disabled.")
        pairs = self.collect_batch_training_pairs()
        summary = self._ai_assistant.train_from_quadrats(pairs)
        self._lbl_status_main.setText(
            tr(
                "ai.trained_status",
                backend=summary.backend_name,
                samples=summary.sample_count,
                classes=summary.class_count,
                acc=f"{summary.leave_one_out_accuracy * 100.0:.1f}",
            )
        )
        return summary

    def auto_classify_points_with_ai(
        self,
        *,
        min_confidence: float = 0.65,
        overwrite_existing: bool = False,
    ) -> int:
        if self._ai_assistant is None:
            raise RuntimeError("Local AI Assistant plugin is disabled.")
        if self._annotation is None or self._raw_rgb is None:
            return 0

        self._push_undo_snapshot()
        filled = self._ai_assistant.auto_fill_unassigned_points(
            self._annotation,
            self._raw_rgb,
            min_confidence=min_confidence,
            overwrite_existing=overwrite_existing,
        )
        active_idx = self._canvas.active_point_index
        self._canvas.set_annotations(
            self._annotation.active_bounds,
            self._annotation.points,
            active_point_idx=active_idx,
            shapes=self._annotation.shapes,
            active_shape_idx=self._canvas.active_shape_index,
        )
        self._on_point_selected(active_idx)
        self._refresh_metadata_and_status()
        self._lbl_status_main.setText(
            tr("ai.autofilled_status", filled=filled, conf=f"{min_confidence * 100.0:.0f}")
        )
        return filled

    def start_ai_click_segmentation_tool(
        self,
        *,
        tolerance: float | None = None,
        max_radius_px: int | None = None,
    ) -> None:
        if self._ai_assistant is None:
            return
        if tolerance is not None:
            self._ai_seg_tolerance = float(tolerance)
        if max_radius_px is not None:
            self._ai_seg_max_radius = int(max_radius_px)
        self._canvas.set_tool_mode(CanvasToolMode.AI_CLICK_SEGMENT)
        self._lbl_status_main.setText(tr("ai.click_segment_hint"))

    def segment_colony_at_click(
        self,
        x_px: float,
        y_px: float,
        *,
        tolerance: float | None = None,
        max_radius_px: int | None = None,
    ) -> ShapeAnnotation:
        if self._ai_assistant is None:
            raise RuntimeError("Local AI Assistant plugin is disabled.")
        if self._annotation is None or self._raw_rgb is None:
            raise ValueError("No active quadrat loaded.")

        tol = self._ai_seg_tolerance if tolerance is None else float(tolerance)
        rad = self._ai_seg_max_radius if max_radius_px is None else int(max_radius_px)
        vertices = self._ai_assistant.segment_patch_at_click(
            self._raw_rgb,
            x_px,
            y_px,
            tolerance=tol,
            max_radius_px=rad,
        )

        predicted_code = ""
        if self._ai_assistant.is_trained:
            probe = PointAnnotation(id=0, label="AI", x_px=x_px, y_px=y_px)
            sugs = self._ai_assistant.suggest_point_codes(self._raw_rgb, [probe])
            if sugs and sugs[0].confidence >= 0.50:
                predicted_code = sugs[0].suggested_code

        shp = self.add_shape_annotation(ShapeType.POLYGON, vertices, code=predicted_code)
        self._lbl_status_main.setText(
            tr("ai.segmented_status", verts=len(vertices), code=shp.code or "—")
        )
        return shp

    def open_ai_assistant_dialog(self) -> None:
        if self._ai_assistant is None:
            return
        from librequad.ui.dialogs.ai_dialog import AIAssistantDialog

        dlg = AIAssistantDialog(
            self._ai_assistant,
            self._annotation,
            self._raw_rgb,
            self.collect_batch_training_pairs,
            self._taxonomy,
            initial_tolerance=self._ai_seg_tolerance,
            initial_max_radius=self._ai_seg_max_radius,
            parent=self,
        )
        dlg.autoFillRequested.connect(
            lambda conf, ow: self.auto_classify_points_with_ai(min_confidence=conf, overwrite_existing=ow)
        )
        dlg.activateClickSegmentRequested.connect(
            lambda tol, rad: self.start_ai_click_segmentation_tool(tolerance=tol, max_radius_px=rad)
        )
        exec_qt(dlg)

    def save_current_as_fixed_matrix(self, path: str | Path) -> Path:
        if self._annotation is None or not self._annotation.points:
            raise ValueError("Active quadrat has no points to save as a fixed matrix.")
        out = Path(path).resolve()
        mat = FixedPointMatrix.from_annotation(self._annotation, name=out.stem)
        save_point_matrix(mat, out)
        self._lbl_status_main.setText(tr("status.saved", path=out.name))
        return out

    def prompt_save_native(self) -> None:
        if self._annotation is None:
            return
        default_dir = (
            self._current_save_path.parent
            if self._current_save_path is not None
            else Path(self._annotation.image_path).parent
            if Path(self._annotation.image_path).is_absolute()
            else Path.home()
        )
        stem = Path(self._annotation.image_path).stem or "quadrat"
        default_file = default_dir / f"{stem}.lquad.json"
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("dialog.save_lquad_title"),
            str(default_file),
            "LibreQuad Native (*.lquad.json *.json)",
        )
        if chosen:
            self.save_native_to(chosen)

    def prompt_export_cpc(self) -> None:
        if self._annotation is None:
            return
        default_dir = (
            Path(self._annotation.image_path).parent
            if Path(self._annotation.image_path).is_absolute()
            else Path.home()
        )
        stem = Path(self._annotation.image_path).stem or "quadrat"
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("dialog.save_cpc_title"),
            str(default_dir / f"{stem}.cpc"),
            "CPCe 4.1 Annotation (*.cpc)",
        )
        if chosen:
            target = chosen if chosen.lower().endswith(".cpc") else f"{chosen}.cpc"
            self.export_cpc_to(target)

    def prompt_export_cpc_batch(self) -> None:
        if self._annotation is None:
            return
        chosen = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            tr("dialog.export_cpc_batch_title"),
            str(Path.home()),
        )
        if chosen:
            self.export_cpc_batch_to(chosen)

    def prompt_save_fixed_matrix(self) -> None:
        if self._annotation is None or not self._annotation.points:
            return
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            tr("menu.save_matrix"),
            str(Path.home() / "parcela_fija.lqmatrix.json"),
            "LibreQuad Fixed Matrix (*.lqmatrix.json)",
        )
        if chosen:
            self.save_current_as_fixed_matrix(chosen)

    def open_sampling_dialog(self) -> None:
        if self._annotation is None:
            return
        b = self._annotation.effective_bounds()
        dlg = SamplingDialog(self, initial_rows=b.grid_rows, initial_cols=b.grid_cols)
        if exec_qt(dlg) == int(qenum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            self._push_undo_snapshot()
            dlg.apply_to_annotation(self._annotation)
            self._controls.set_bounds_state(self._annotation.active_bounds)
            first_idx = 0 if self._annotation.points else -1
            self._canvas.set_annotations(self._annotation.active_bounds, self._annotation.points, first_idx)
            self._on_point_selected(first_idx)
            self._refresh_metadata_and_status()

    def open_taxonomy_editor(self) -> None:
        dlg = TaxonomyEditorDialog(self._taxonomy, self)
        if exec_qt(dlg) == int(qenum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            self.set_taxonomy_catalog(dlg.result_catalog)

    def prompt_load_taxonomy_file(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            tr("menu.load_taxonomy"),
            str(Path.home()),
            "CPCe & Species Lists (*.txt *.csv *.tsv *.lqcodes.json *.json);;All Files (*)",
        )
        if chosen:
            self.load_taxonomy_path(chosen)

    @staticmethod
    def _is_taxonomy_file(file_path: Path) -> bool:
        low = file_path.name.lower()
        if low.endswith(".lqcodes.json"):
            return True
        if low.endswith(".lquad.json") or low.endswith(".lqmatrix.json") or low.endswith(".lqproj"):
            return False
        return file_path.suffix.lower() in _SUPPORTED_TAXONOMY_EXTS

    def load_taxonomy_path(self, path: str | Path) -> TaxonomyCatalog:
        """Load a `.txt` / `.lqcodes.json` species list or CPCe codefile and apply it to the active project."""
        tf = Path(path).resolve()
        cat = load_taxonomy(tf)
        if self._annotation is not None and tf.suffix.lower() == ".txt":
            self._annotation.code_file_path = str(tf)
        self.set_taxonomy_catalog(cat)
        self._record_recent_path(tf)
        self._lbl_status_main.setText(
            tr(
                "status.taxonomy_loaded",
                name=tf.name,
                subs=len(cat.subcategories),
                majors=len(cat.major_groups),
            )
        )
        return cat

    def load_demo_quadrat(self) -> None:
        if not self._maybe_persist_dirty_before_switch():
            return
        self._folder_paths.clear()
        self._active_batch_row = -1
        self._file_list.clear()
        self._file_list.setVisible(False)
        rgb, ann, catalog = build_synthetic_underwater_demo()
        self.set_taxonomy_catalog(catalog)
        self._current_save_path = None
        self._is_demo = True
        self._set_loaded_quadrat(rgb, ann)
        self._update_batch_header()

    def load_path(self, path: str | Path) -> None:
        file_path = Path(path).resolve()
        if self._is_taxonomy_file(file_path):
            self.load_taxonomy_path(file_path)
            return

        suffix = file_path.suffix.lower()
        self._is_demo = False
        self._record_recent_path(file_path)

        if suffix in _SUPPORTED_ANNOTATION_EXTS:
            ann = load_quadrat(file_path)
            self._current_save_path = file_path if file_path.name.endswith(".json") else None
            if ann.code_file_path and Path(ann.code_file_path).is_file():
                try:
                    self.set_taxonomy_catalog(load_taxonomy(ann.code_file_path))
                except Exception as exc:
                    self.statusBar().showMessage(
                        f"Codefile '{Path(ann.code_file_path).name}' could not be loaded: {exc}",
                        6000,
                    )

            img_candidate = Path(ann.image_path)
            if img_candidate.is_file():
                rgb = load_rgb_image(img_candidate)
                if not ann.exif.datetime and not ann.exif.camera_model and ann.exif.gps_lat is None:
                    ann.exif = extract_exif_metadata(img_candidate)
            else:
                w = max(100, ann.image_width_px)
                h = max(100, ann.image_height_px)
                rgb = np.full((h, w, 3), 30, dtype=np.uint8)
            self._set_loaded_quadrat(rgb, ann)
            return

        if suffix in _SUPPORTED_IMAGE_EXTS:
            sibling_lquad = file_path.with_suffix(".lquad.json")
            sibling_cpc = file_path.with_suffix(".cpc")
            if sibling_lquad.is_file():
                self.load_path(sibling_lquad)
                return
            if sibling_cpc.is_file():
                self.load_path(sibling_cpc)
                return

            self._current_save_path = None
            rgb = load_rgb_image(file_path)
            h, w = rgb.shape[:2]
            exif = extract_exif_metadata(file_path)
            mx = round(w * 0.05, 1)
            my = round(h * 0.05, 1)
            ann = QuadratAnnotation(
                image_path=str(file_path),
                image_width_px=w,
                image_height_px=h,
                active_bounds=ActiveBounds(mx, my, w - mx, h - my, grid_rows=5, grid_cols=5),
                exif=exif,
            )
            self._set_loaded_quadrat(rgb, ann)

    def _canonical_quadrat_stem(self, p: Path) -> str:
        low = p.name.lower()
        if low.endswith(".lquad.json"):
            return p.name[: -len(".lquad.json")].lower()
        return p.stem.lower()

    def _set_batch_entries(self, entries: list[Path]) -> None:
        self._folder_paths = list(entries)
        self._active_batch_row = 0 if entries else -1
        self._file_list.blockSignals(True)
        self._file_list.clear()
        for p in entries:
            self._file_list.addItem(p.name)
        self._file_list.blockSignals(False)
        self._file_list.setVisible(bool(entries))

        if entries:
            self._file_list.blockSignals(True)
            self._file_list.setCurrentRow(0)
            self._file_list.blockSignals(False)
            self.load_path(entries[0])
        self._refresh_batch_list_badges()
        self._update_batch_header()

    def open_folder(self, folder: str | Path) -> None:
        folder_path = Path(folder).resolve()
        if not folder_path.is_dir():
            return
        if not self._maybe_persist_dirty_before_switch():
            return
        self._record_recent_path(folder_path)

        raw_children: list[Path] = []
        tax_candidates: list[Path] = []
        image_stems: set[str] = set()
        for child in sorted(folder_path.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_file():
                continue
            low_name = child.name.lower()
            if low_name.endswith(".lqcodes.json"):
                tax_candidates.insert(0, child)
                continue
            if low_name.endswith(".lqmatrix.json") or low_name.endswith(".lqproj"):
                continue
            ext = child.suffix.lower()
            if ext in _SUPPORTED_TAXONOMY_EXTS:
                tax_candidates.append(child)
                continue
            if ext in _SUPPORTED_IMAGE_EXTS:
                image_stems.add(child.stem.lower())
                raw_children.append(child)
            elif ext in _SUPPORTED_ANNOTATION_EXTS:
                raw_children.append(child)

        for tc in tax_candidates:
            try:
                cat = load_taxonomy(tc)
                if cat.subcategories:
                    self.set_taxonomy_catalog(cat)
                    break
            except Exception:
                continue

        # Deduplicate sidecar .lquad.json / .cpc when the primary photo exists in the same folder
        entries: list[Path] = []
        seen_ann_stems: set[str] = set()
        for child in raw_children:
            ext = child.suffix.lower()
            if ext in _SUPPORTED_IMAGE_EXTS:
                entries.append(child)
            else:
                stem = self._canonical_quadrat_stem(child)
                if stem in image_stems or stem in seen_ann_stems:
                    continue
                seen_ann_stems.add(stem)
                entries.append(child)

        self._set_batch_entries(entries)

    def prompt_open_file(self) -> None:
        if not self._maybe_persist_dirty_before_switch():
            return
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            tr("dialog.open_title"),
            str(Path.home()),
            tr("dialog.open_filter"),
        )
        if chosen:
            if not self._is_taxonomy_file(Path(chosen)):
                self._folder_paths.clear()
                self._active_batch_row = -1
                self._file_list.clear()
                self._file_list.setVisible(False)
            self.load_path(chosen)

    def prompt_open_folder(self) -> None:
        chosen = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            tr("dialog.folder_title"),
            str(Path.home()),
        )
        if chosen:
            self.open_folder(chosen)

    def select_next_point(self) -> None:
        if self._annotation is None or not self._annotation.points:
            return
        nxt = (self._canvas.active_point_index + 1) % len(self._annotation.points)
        self._canvas.set_active_point_index(nxt)
        self._on_point_selected(nxt)

    def select_previous_point(self) -> None:
        if self._annotation is None or not self._annotation.points:
            return
        prv = (self._canvas.active_point_index - 1) % len(self._annotation.points)
        self._canvas.set_active_point_index(prv)
        self._on_point_selected(prv)

    def _set_loaded_quadrat(self, raw_rgb: np.ndarray, ann: QuadratAnnotation) -> None:
        self._sensor_rgb = raw_rgb
        self._raw_rgb = undistort_rgb_image(raw_rgb, ann.lens_correction)
        self._unwarped_raw_rgb = None
        self._annotation = ann
        recompute_all_shape_metrics(ann)
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._mark_dirty(False)
        self._controls.set_filter_settings(ann.visual_filters)
        self._controls.set_bounds_state(ann.active_bounds)

        self._filtered_rgb = apply_visual_filters(self._raw_rgb, ann.visual_filters)
        self._canvas.set_image_rgb(self._filtered_rgb, reset_view=True)

        # Start on first unassigned point if any, else point 0
        first_idx = -1
        if ann.points:
            first_idx = next((i for i, p in enumerate(ann.points) if not p.code), 0)
        self._canvas.set_annotations(
            ann.active_bounds,
            ann.points,
            active_point_idx=first_idx,
            shapes=ann.shapes,
        )

        self._loupe.set_image_rgb(self._filtered_rgb)
        active_pt = ann.points[first_idx] if first_idx >= 0 else None
        self._loupe.set_active_point(active_pt)
        self._assigner.sync_active_point(active_pt)
        self._refresh_metadata_and_status()

    def _refresh_metadata_and_status(self) -> None:
        if self._annotation is None:
            self._lbl_status_main.setText(tr("status.ready"))
            self._controls.update_metadata_display(0, 0, ExifMetadata(), 0, 0)
            self._controls.update_shapes_list([], self._taxonomy, -1, None)
            self._assigner.update_progress([])
            return

        ann = self._annotation
        assigned = sum(1 for p in ann.points if p.code)
        self._controls.update_metadata_display(
            ann.image_width_px,
            ann.image_height_px,
            ann.exif,
            assigned_points=assigned,
            total_points=len(ann.points),
            pixels_per_cm=ann.pixels_per_cm,
            total_shapes=len(ann.shapes),
        )
        self._controls.update_shapes_list(
            ann.shapes,
            self._taxonomy,
            active_shape_idx=self._canvas.active_shape_index,
            pixels_per_cm=ann.pixels_per_cm,
        )
        self._assigner.update_progress(ann.points)
        self._refresh_batch_list_badges()
        self._update_batch_header()
        name = Path(ann.image_path).name
        self._lbl_status_main.setText(
            tr("status.loaded", name=name, w=ann.image_width_px, h=ann.image_height_px, pts=len(ann.points))
        )

    def _on_filters_changed(self, settings: VisualFilterSettings) -> None:
        if self._raw_rgb is None or self._annotation is None:
            return
        self._annotation.visual_filters = settings
        self._filtered_rgb = apply_visual_filters(self._raw_rgb, settings)
        self._canvas.set_image_rgb(self._filtered_rgb, reset_view=False)
        self._loupe.set_image_rgb(self._filtered_rgb)

    def _on_grid_config_changed(self, rows: int, cols: int) -> None:
        if self._annotation is None:
            return
        self._push_undo_snapshot()
        bounds = self._annotation.effective_bounds()
        bounds.grid_rows = rows
        bounds.grid_cols = cols
        self._annotation.active_bounds = bounds
        self._canvas.set_annotations(bounds, self._annotation.points, self._canvas.active_point_index)

    def _on_inset_margin_requested(self, margin_pct: float) -> None:
        if self._annotation is None:
            return
        self._push_undo_snapshot()
        w = float(self._annotation.image_width_px)
        h = float(self._annotation.image_height_px)
        mx = w * (margin_pct / 100.0)
        my = h * (margin_pct / 100.0)
        old = self._annotation.effective_bounds()
        new_bounds = ActiveBounds(
            mx, my, max(mx + 10.0, w - mx), max(my + 10.0, h - my), old.grid_rows, old.grid_cols
        )
        self._annotation.active_bounds = new_bounds
        self._canvas.set_annotations(new_bounds, self._annotation.points, self._canvas.active_point_index)

    def _on_draw_bounds_toggled(self, checked: bool) -> None:
        self._canvas.set_draw_bounds_mode(checked)
        if checked:
            self._lbl_status_main.setText(tr("bounds.draw_hint"))

    def _on_active_bounds_drawn(self, bounds: ActiveBounds) -> None:
        self._tb_draw_bounds.blockSignals(True)
        self._tb_draw_bounds.setChecked(False)
        self._tb_draw_bounds.blockSignals(False)
        if self._annotation is not None:
            self._push_undo_snapshot()
            self._annotation.active_bounds = bounds
            self._controls.set_bounds_state(bounds)
            self._refresh_metadata_and_status()

    def _on_point_selected(self, point_idx: int) -> None:
        if self._annotation is None or not (0 <= point_idx < len(self._annotation.points)):
            self._loupe.set_active_point(None)
            self._assigner.sync_active_point(None)
            return
        pt = self._annotation.points[point_idx]
        self._loupe.set_active_point(pt)
        self._assigner.sync_active_point(pt)

    def _on_shape_selected(self, shape_idx: int) -> None:
        if self._annotation is None or not (0 <= shape_idx < len(self._annotation.shapes)):
            return
        shp = self._annotation.shapes[shape_idx]
        if shp.vertices_px:
            cx = sum(v[0] for v in shp.vertices_px) / len(shp.vertices_px)
            cy = sum(v[1] for v in shp.vertices_px) / len(shp.vertices_px)
            self._loupe.update_cursor_position(cx, cy)
        self._controls.update_shapes_list(
            self._annotation.shapes,
            self._taxonomy,
            active_shape_idx=shape_idx,
            pixels_per_cm=self._annotation.pixels_per_cm,
        )

    def _on_scale_line_measured(
        self,
        p1_px: tuple[float, float],
        p2_px: tuple[float, float],
    ) -> None:
        val, ok = QtWidgets.QInputDialog.getDouble(
            self,
            tr("geom.scale_dlg_title"),
            tr("geom.scale_dlg_prompt"),
            25.0,
            0.1,
            10000.0,
            2,
        )
        if ok and val > 0.0:
            self.apply_scale_calibration(p1_px, p2_px, val)

    def _on_perspective_corners_picked(
        self,
        corners_px: list[tuple[float, float]],
    ) -> None:
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(tr("geom.persp_dlg_title"))
        lay = QtWidgets.QFormLayout(dlg)
        spn_w = QtWidgets.QDoubleSpinBox()
        spn_w.setRange(1.0, 5000.0)
        spn_w.setDecimals(1)
        spn_w.setValue(50.0)
        spn_w.setSuffix(" cm")

        spn_h = QtWidgets.QDoubleSpinBox()
        spn_h.setRange(1.0, 5000.0)
        spn_h.setDecimals(1)
        spn_h.setValue(50.0)
        spn_h.setSuffix(" cm")

        lay.addRow(tr("geom.persp_width"), spn_w)
        lay.addRow(tr("geom.persp_height"), spn_h)

        btns = QtWidgets.QHBoxLayout()
        btn_cancel = QtWidgets.QPushButton(tr("sampling_dlg.cancel"))
        btn_cancel.clicked.connect(dlg.reject)
        btn_ok = QtWidgets.QPushButton("OK")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(dlg.accept)
        btns.addStretch(1)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addRow(btns)

        if exec_qt(dlg) == int(qenum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            self.apply_perspective_rectification(
                corners_px,
                frame_width_cm=float(spn_w.value()),
                frame_height_cm=float(spn_h.value()),
            )

    def _on_shape_created_on_canvas(
        self,
        shape_type: ShapeType,
        vertices_px: list[tuple[float, float]],
    ) -> None:
        self.add_shape_annotation(shape_type, vertices_px)

    def _on_ai_segment_clicked(self, x_px: float, y_px: float) -> None:
        if self._ai_assistant is not None and self._annotation is not None:
            self.segment_colony_at_click(x_px, y_px)

    def _on_canvas_cursor_moved(self, x_px: float, y_px: float, zoom_pct: float) -> None:
        self._lbl_status_coords.setText(
            tr("status.coords", x=int(round(x_px)), y=int(round(y_px)), zoom=f"{zoom_pct:.0f}")
        )
        self._loupe.update_cursor_position(x_px, y_px)

    def _make_batch_status_icon(self, state: str) -> QtGui.QIcon:
        palette = get_palette(self._theme_name)
        pix = QtGui.QPixmap(24, 24)
        pix.setDevicePixelRatio(2.0)
        pix.fill(QtGui.QColor(0, 0, 0, 0))
        painter = QtGui.QPainter(pix)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)

        if state == "done":
            col = QtGui.QColor(palette.success)
            painter.setPen(QtCore.Qt.NoPen if hasattr(QtCore.Qt, "NoPen") else qenum(QtCore.Qt, "PenStyle", "NoPen"))
            painter.setBrush(QtGui.QBrush(col))
            painter.drawEllipse(QtCore.QRectF(1.5, 1.5, 9.0, 9.0))
            chk_pen = QtGui.QPen(QtGui.QColor("#FFFFFF"), 1.5)
            painter.setPen(chk_pen)
            painter.drawLine(QtCore.QPointF(3.6, 6.2), QtCore.QPointF(5.4, 8.0))
            painter.drawLine(QtCore.QPointF(5.4, 8.0), QtCore.QPointF(8.6, 4.3))
        elif state == "partial":
            col = QtGui.QColor(palette.warning)
            painter.setPen(QtGui.QPen(col, 1.4))
            painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
            painter.drawEllipse(QtCore.QRectF(1.8, 1.8, 8.4, 8.4))
            painter.setBrush(QtGui.QBrush(col))
            painter.drawPie(QtCore.QRectF(1.8, 1.8, 8.4, 8.4), 90 * 16, -180 * 16)
        else:
            col = QtGui.QColor(palette.text_muted)
            painter.setPen(QtGui.QPen(col, 1.3))
            painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
            painter.drawEllipse(QtCore.QRectF(2.0, 2.0, 8.0, 8.0))

        painter.end()
        return QtGui.QIcon(pix)

    def _inspect_entry_progress(self, entry: Path, row_idx: int) -> tuple[int, int]:
        if row_idx == self._active_batch_row and self._annotation is not None:
            pts = self._annotation.points
            return sum(1 for p in pts if p.code), len(pts)

        ann_cand: Path | None = None
        if entry.suffix.lower() in _SUPPORTED_ANNOTATION_EXTS:
            ann_cand = entry
        elif entry.with_suffix(".lquad.json").is_file():
            ann_cand = entry.with_suffix(".lquad.json")
        elif entry.with_suffix(".cpc").is_file():
            ann_cand = entry.with_suffix(".cpc")

        if ann_cand is not None and ann_cand.is_file():
            try:
                loaded = load_quadrat(ann_cand)
                return sum(1 for p in loaded.points if p.code), len(loaded.points)
            except Exception:
                return 0, 0
        return 0, 0

    def _refresh_batch_list_badges(self) -> None:
        if not self._folder_paths or self._file_list.count() != len(self._folder_paths):
            return
        for idx, entry in enumerate(self._folder_paths):
            item = self._file_list.item(idx)
            if item is None:
                continue
            assigned, total = self._inspect_entry_progress(entry, idx)
            if total > 0 and assigned == total:
                state = "done"
                suffix = f"  [{assigned}/{total}]"
            elif assigned > 0:
                state = "partial"
                suffix = f"  [{assigned}/{total}]"
            elif total > 0:
                state = "empty"
                suffix = f"  [0/{total}]"
            else:
                state = "empty"
                suffix = ""
            dirty_star = " ●" if (idx == self._active_batch_row and self._is_dirty) else ""
            item.setText(f"{entry.name}{suffix}{dirty_star}")
            item.setIcon(self._make_batch_status_icon(state))

    def _on_file_list_row_changed(self, row: int) -> None:
        if not (0 <= row < len(self._folder_paths)):
            return
        if row == self._active_batch_row:
            return
        if not self._maybe_persist_dirty_before_switch():
            self._file_list.blockSignals(True)
            self._file_list.setCurrentRow(self._active_batch_row)
            self._file_list.blockSignals(False)
            return
        self._active_batch_row = row
        self.load_path(self._folder_paths[row])
        self._refresh_batch_list_badges()
        self._update_batch_header()

    def _step_batch_file(self, delta: int) -> None:
        if not self._folder_paths:
            return
        cur = max(0, self._file_list.currentRow())
        nxt = (cur + delta) % len(self._folder_paths)
        self._file_list.setCurrentRow(nxt)

    def _update_batch_header(self) -> None:
        has_batch = len(self._folder_paths) > 0
        self._btn_batch_prev.setVisible(has_batch)
        self._btn_batch_next.setVisible(has_batch)
        self._file_list.setVisible(has_batch)
        self._file_list.setMinimumHeight(112 if has_batch else 0)
        self._dock_files.setMinimumHeight(165 if has_batch else 0)
        self._dock_files.setMaximumHeight(235 if has_batch else 70)
        if self._last_batch_visible != has_batch:
            self._last_batch_visible = has_batch
            vert = qenum(QtCore.Qt, "Orientation", "Vertical")
            self.resizeDocks(
                [self._dock_files, self._dock_assigner],
                [190, 680] if has_batch else [66, 800],
                vert,
            )
        if has_batch:
            idx = max(0, self._file_list.currentRow()) + 1
            self._lbl_batch_info.setText(tr("batch.count", idx=idx, total=len(self._folder_paths)))
        else:
            name = Path(self._annotation.image_path).name if self._annotation else tr("batch.single_mode")
            self._lbl_batch_info.setText(name)
            self._lbl_batch_info.setToolTip(name)

    def _refresh_batch_header_style(self, palette) -> None:
        self._lbl_batch_info.setStyleSheet(
            f"color: {palette.text_secondary}; font-weight: 600; font-size: 11px;"
        )

    def _refresh_toolbar_icons(self, palette) -> None:
        fg = palette.icon_fg
        ac = palette.accent
        self._tb_open.setIcon(make_vector_icon("open", fg, ac))
        self._tb_folder.setIcon(make_vector_icon("folder", fg, ac))
        self._tb_save_native.setIcon(make_vector_icon("save", fg, ac))
        self._btn_export_menu.setIcon(make_vector_icon("export", fg, ac))
        self._tb_sampling.setIcon(make_vector_icon("sampling", fg, ac))
        self._tb_taxonomy.setIcon(make_vector_icon("taxonomy", fg, ac))
        self._tb_stats.setIcon(make_vector_icon("stats", fg, ac))
        self._act_multivariate.setIcon(make_vector_icon("multivariate", fg, ac))
        self._tb_pan.setIcon(make_vector_icon("pan", fg, ac))
        self._tb_draw_bounds.setIcon(make_vector_icon("bounds", fg, ac))
        self._btn_calib_menu.setIcon(make_vector_icon("calibrate", fg, ac))
        self._btn_shapes_menu.setIcon(make_vector_icon("shapes", fg, ac))
        self._btn_ai_menu.setIcon(make_vector_icon("ai", fg, ac))
        self._tb_fit.setIcon(make_vector_icon("fit", fg, ac))
        self._act_toggle_grid.setIcon(make_vector_icon("grid", fg, ac))
        self._tb_prev_pt.setIcon(make_vector_icon("prev", fg, ac))
        self._tb_next_pt.setIcon(make_vector_icon("next", fg, ac))
        self._btn_batch_prev.setIcon(make_vector_icon("prev", fg, ac))
        self._btn_batch_next.setIcon(make_vector_icon("next", fg, ac))
        self._tb_demo.setIcon(make_vector_icon("demo", fg, ac))
        self._tb_theme.setIcon(make_vector_icon("theme", fg, ac))

    def _on_canvas_tool_mode_changed(self, mode: CanvasToolMode) -> None:
        self._tb_pan.blockSignals(True)
        self._tb_pan.setChecked(mode == CanvasToolMode.PAN_SELECT)
        self._tb_pan.blockSignals(False)

        self._tb_draw_bounds.blockSignals(True)
        self._tb_draw_bounds.setChecked(mode == CanvasToolMode.DRAW_BOUNDS)
        self._tb_draw_bounds.blockSignals(False)

        self._btn_calib_menu.setChecked(
            mode in (CanvasToolMode.CALIBRATE_SCALE, CanvasToolMode.PICK_4_CORNERS)
        )
        self._btn_shapes_menu.setChecked(
            mode
            in (
                CanvasToolMode.DRAW_POLYGON,
                CanvasToolMode.DRAW_FREEHAND,
                CanvasToolMode.DRAW_ELLIPSE,
                CanvasToolMode.DRAW_POLYLINE,
            )
        )
        self._btn_ai_menu.setChecked(mode == CanvasToolMode.AI_CLICK_SEGMENT)

    def _on_toolbar_lang_changed(self) -> None:
        lang = self._cmb_lang.currentData()
        if isinstance(lang, str):
            set_language(lang)
