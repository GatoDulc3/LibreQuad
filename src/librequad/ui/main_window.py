"""Main bilingual desktop window for LibreQuad (Phase 3: Viewer, Loupe, Underwater Filters & EXIF)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from librequad import __version__
from librequad.core.image_pipeline import (
    apply_visual_filters,
    extract_exif_metadata,
    load_rgb_image,
)
from librequad.core.models import (
    ActiveBounds,
    ExifMetadata,
    QuadratAnnotation,
    SamplingMethod,
    TaxonomyCatalog,
    VisualFilterSettings,
)
from librequad.core.native_io import load_quadrat
from librequad.core.sampling import apply_sampling_to_quadrat
from librequad.core.taxonomy_io import load_taxonomy
from librequad.core.templates import create_template_catalog
from librequad.i18n import get_i18n, get_language, set_language, tr
from librequad.ui.canvas_view import QuadratCanvasView
from librequad.ui.image_controls import ImageControlsPanel
from librequad.ui.loupe_widget import LoupeWidget
from librequad.ui.qt_compat import QAction, QtCore, QtGui, QtWidgets, qenum

_SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
_SUPPORTED_ANNOTATION_EXTS = {".cpc", ".json"}


def build_synthetic_underwater_demo() -> tuple[np.ndarray, QuadratAnnotation, TaxonomyCatalog]:
    """Generate a realistic 1200x900 synthetic underwater quadrat for instant testing."""
    h, w = 900, 1200
    rng = np.random.default_rng(2026)

    # Base rocky/sandy gradient with realistic underwater cyan-green cast
    yy, xx = np.mgrid[0:h, 0:w]
    rock_tex = (
        45.0
        + 18.0 * np.sin(xx / 43.0) * np.cos(yy / 37.0)
        + rng.normal(0.0, 9.0, size=(h, w))
    )
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = np.clip(rock_tex * 0.72, 15, 220)  # Attenuated Red underwater
    rgb[:, :, 1] = np.clip(rock_tex * 1.45 + 32.0, 30, 240)  # Strong Green
    rgb[:, :, 2] = np.clip(rock_tex * 1.65 + 48.0, 40, 250)  # Strong Blue

    # Sandy patches (SUB: SAND)
    sand_mask = ((xx - 860) ** 2) / (230**2) + ((yy - 610) ** 2) / (170**2) < 1.0
    rgb[sand_mask, 0] = np.clip(138 + rng.normal(0, 8, np.count_nonzero(sand_mask)), 80, 230)
    rgb[sand_mask, 1] = np.clip(175 + rng.normal(0, 8, np.count_nonzero(sand_mask)), 100, 245)
    rgb[sand_mask, 2] = np.clip(168 + rng.normal(0, 8, np.count_nonzero(sand_mask)), 100, 245)

    # Green macroalgae patches (BIOTIC: ULVA)
    for cx, cy, rx, ry in ((340, 290, 145, 95), (420, 620, 120, 85)):
        m = ((xx - cx) ** 2) / (rx**2) + ((yy - cy) ** 2) / (ry**2) < 1.0
        rgb[m, 0] = np.clip(35 + rng.normal(0, 6, np.count_nonzero(m)), 10, 120)
        rgb[m, 1] = np.clip(165 + rng.normal(0, 12, np.count_nonzero(m)), 90, 240)
        rgb[m, 2] = np.clip(95 + rng.normal(0, 8, np.count_nonzero(m)), 40, 180)

    # Mussel bed patches (BIOTIC: MYT)
    for cx, cy, r in ((670, 310, 115), (620, 440, 85)):
        m = (xx - cx) ** 2 + (yy - cy) ** 2 < r**2
        rgb[m, 0] = np.clip(28 + rng.normal(0, 7, np.count_nonzero(m)), 10, 90)
        rgb[m, 1] = np.clip(52 + rng.normal(0, 8, np.count_nonzero(m)), 20, 115)
        rgb[m, 2] = np.clip(88 + rng.normal(0, 9, np.count_nonzero(m)), 35, 145)

    # White PVC quadrat frame along outer 45 px border (EXCLUDED: TAPE)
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

    # Pre-assign several points across BIOTIC, SUBSTRATE, and EXCLUDED domains + leave some unassigned
    sample_codes = ["ULVA", "MYT", "HARD", "SAND", "BAL", "CORA", "MIXD", "SHAD", "HARD", "ULVA"]
    for i, code in enumerate(sample_codes):
        if i < len(ann.points):
            ann.points[i].code = code

    return demo_rgb, ann, catalog


class LibreQuadMainWindow(QtWidgets.QMainWindow):
    """Main desktop window integrating Batch Explorer, Photoquadrat Canvas, Loupe, and Underwater Filters."""

    def __init__(self, initial_path: str | Path | None = None) -> None:
        super().__init__()
        self.resize(1420, 880)

        self._raw_rgb: np.ndarray | None = None
        self._filtered_rgb: np.ndarray | None = None
        self._annotation: QuadratAnnotation | None = None
        self._taxonomy: TaxonomyCatalog = create_template_catalog("rocky_intertidal", lang=get_language())
        self._folder_paths: list[Path] = []

        self._build_ui()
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

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self._unsub_i18n()
        super().closeEvent(event)

    def _build_ui(self) -> None:
        # Center canvas
        self._canvas = QuadratCanvasView(self)
        self._canvas.set_taxonomy(self._taxonomy)
        self._canvas.cursorMoved.connect(self._on_canvas_cursor_moved)
        self._canvas.pointSelected.connect(self._on_point_selected)
        self._canvas.activeBoundsDrawn.connect(self._on_active_bounds_drawn)
        self.setCentralWidget(self._canvas)

        # Left Dock: Folder / Batch explorer
        self._dock_files = QtWidgets.QDockWidget(self)
        self._dock_files.setAllowedAreas(
            qenum(QtCore.Qt, "DockWidgetArea", "LeftDockWidgetArea")
            | qenum(QtCore.Qt, "DockWidgetArea", "RightDockWidgetArea")
        )
        self._file_list = QtWidgets.QListWidget()
        self._file_list.currentRowChanged.connect(self._on_file_list_row_changed)
        self._dock_files.setWidget(self._file_list)
        self.addDockWidget(qenum(QtCore.Qt, "DockWidgetArea", "LeftDockWidgetArea"), self._dock_files)

        # Right Top Dock: Dynamic Loupe
        self._dock_loupe = QtWidgets.QDockWidget(self)
        self._loupe = LoupeWidget(self)
        self._dock_loupe.setWidget(self._loupe)
        self.addDockWidget(qenum(QtCore.Qt, "DockWidgetArea", "RightDockWidgetArea"), self._dock_loupe)

        # Right Bottom Dock: Underwater Visual Filters, Virtual Grid & EXIF
        self._dock_controls = QtWidgets.QDockWidget(self)
        self._controls = ImageControlsPanel(self)
        self._controls.filtersChanged.connect(self._on_filters_changed)
        self._controls.gridConfigChanged.connect(self._on_grid_config_changed)
        self._controls.insetMarginRequested.connect(self._on_inset_margin_requested)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._controls)
        self._dock_controls.setWidget(scroll)
        self.addDockWidget(qenum(QtCore.Qt, "DockWidgetArea", "RightDockWidgetArea"), self._dock_controls)

        # Menus & Toolbar
        self._build_menus_and_toolbar()

        # Status bar
        self._lbl_status_main = QtWidgets.QLabel()
        self._lbl_status_coords = QtWidgets.QLabel()
        self.statusBar().addWidget(self._lbl_status_main, 1)
        self.statusBar().addPermanentWidget(self._lbl_status_coords)

    def _build_menus_and_toolbar(self) -> None:
        menubar = self.menuBar()

        self._menu_file = menubar.addMenu("")
        self._act_open = QAction("", self)
        self._act_open.setShortcut(QtGui.QKeySequence("Ctrl+O"))
        self._act_open.triggered.connect(self.prompt_open_file)

        self._act_open_folder = QAction("", self)
        self._act_open_folder.setShortcut(QtGui.QKeySequence("Ctrl+Shift+O"))
        self._act_open_folder.triggered.connect(self.prompt_open_folder)

        self._act_demo = QAction("", self)
        self._act_demo.triggered.connect(self.load_demo_quadrat)

        self._act_quit = QAction("", self)
        self._act_quit.setShortcut(QtGui.QKeySequence("Ctrl+Q"))
        self._act_quit.triggered.connect(self.close)

        self._menu_file.addAction(self._act_open)
        self._menu_file.addAction(self._act_open_folder)
        self._menu_file.addAction(self._act_demo)
        self._menu_file.addSeparator()
        self._menu_file.addAction(self._act_quit)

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
        self._act_toggle_grid.setShortcut(QtGui.QKeySequence("G"))
        self._act_toggle_grid.toggled.connect(self._canvas.set_show_grid)

        self._menu_view.addAction(self._act_zoom_in)
        self._menu_view.addAction(self._act_zoom_out)
        self._menu_view.addAction(self._act_zoom_fit)
        self._menu_view.addAction(self._act_zoom_100)
        self._menu_view.addSeparator()
        self._menu_view.addAction(self._act_toggle_grid)

        self._menu_lang = menubar.addMenu("")
        self._act_lang_es = QAction("Español (ES)", self)
        self._act_lang_es.setCheckable(True)
        self._act_lang_es.triggered.connect(lambda: set_language("es"))

        self._act_lang_en = QAction("English (EN)", self)
        self._act_lang_en.setCheckable(True)
        self._act_lang_en.triggered.connect(lambda: set_language("en"))

        self._menu_lang.addAction(self._act_lang_es)
        self._menu_lang.addAction(self._act_lang_en)

        # Top Toolbar
        tb = self.addToolBar("MainToolbar")
        tb.setMovable(False)

        self._tb_open = QAction("", self)
        self._tb_open.triggered.connect(self.prompt_open_file)
        self._tb_folder = QAction("", self)
        self._tb_folder.triggered.connect(self.prompt_open_folder)
        self._tb_demo = QAction("", self)
        self._tb_demo.triggered.connect(self.load_demo_quadrat)

        self._tb_fit = QAction("", self)
        self._tb_fit.triggered.connect(self._canvas.zoom_fit)
        self._tb_100 = QAction("", self)
        self._tb_100.triggered.connect(self._canvas.zoom_100)

        self._tb_draw_bounds = QAction("", self)
        self._tb_draw_bounds.setCheckable(True)
        self._tb_draw_bounds.toggled.connect(self._on_draw_bounds_toggled)

        self._tb_prev_pt = QAction("", self)
        self._tb_prev_pt.setShortcut(QtGui.QKeySequence("PgUp"))
        self._tb_prev_pt.triggered.connect(self.select_previous_point)

        self._tb_next_pt = QAction("", self)
        self._tb_next_pt.setShortcut(QtGui.QKeySequence("PgDown"))
        self._tb_next_pt.triggered.connect(self.select_next_point)

        self._cmb_lang = QtWidgets.QComboBox()
        self._cmb_lang.addItem("ES — Español", "es")
        self._cmb_lang.addItem("EN — English", "en")
        self._cmb_lang.currentIndexChanged.connect(self._on_toolbar_lang_changed)

        for act in (
            self._tb_open,
            self._tb_folder,
            self._tb_demo,
        ):
            tb.addAction(act)
        tb.addSeparator()
        for act in (self._tb_fit, self._tb_100, self._tb_draw_bounds):
            tb.addAction(act)
        tb.addSeparator()
        tb.addAction(self._tb_prev_pt)
        tb.addAction(self._tb_next_pt)
        tb.addSeparator()
        tb.addWidget(self._cmb_lang)

    def retranslate_ui(self) -> None:
        lang = get_language()
        self.setWindowTitle(f"{tr('app.title')} v{__version__} — {tr('app.subtitle')}")

        self._menu_file.setTitle(tr("menu.file"))
        self._act_open.setText(tr("menu.open"))
        self._act_open_folder.setText(tr("menu.open_folder"))
        self._act_demo.setText(tr("menu.load_demo"))
        self._act_quit.setText(tr("menu.quit"))

        self._menu_view.setTitle(tr("menu.view"))
        self._act_zoom_in.setText(tr("menu.zoom_in"))
        self._act_zoom_out.setText(tr("menu.zoom_out"))
        self._act_zoom_fit.setText(tr("menu.zoom_fit"))
        self._act_zoom_100.setText(tr("menu.zoom_100"))
        self._act_toggle_grid.setText(tr("menu.toggle_grid"))
        self._menu_lang.setTitle(tr("menu.language"))

        self._act_lang_es.setChecked(lang == "es")
        self._act_lang_en.setChecked(lang == "en")
        self._cmb_lang.blockSignals(True)
        self._cmb_lang.setCurrentIndex(0 if lang == "es" else 1)
        self._cmb_lang.blockSignals(False)

        self._tb_open.setText(tr("toolbar.open"))
        self._tb_folder.setText(tr("toolbar.open_folder"))
        self._tb_demo.setText(tr("toolbar.demo"))
        self._tb_fit.setText(tr("toolbar.fit"))
        self._tb_100.setText(tr("toolbar.zoom_100"))
        self._tb_draw_bounds.setText(tr("toolbar.draw_bounds"))
        self._tb_prev_pt.setText(tr("toolbar.prev_point"))
        self._tb_next_pt.setText(tr("toolbar.next_point"))

        self._dock_files.setWindowTitle(tr("dock.files"))
        self._dock_loupe.setWindowTitle(tr("dock.loupe"))
        self._dock_controls.setWindowTitle(tr("dock.controls"))

        self._loupe.retranslate_ui()
        self._controls.retranslate_ui()
        self._refresh_metadata_and_status()

    @property
    def current_annotation(self) -> QuadratAnnotation | None:
        return self._annotation

    @property
    def canvas(self) -> QuadratCanvasView:
        return self._canvas

    @property
    def loupe(self) -> LoupeWidget:
        return self._loupe

    @property
    def controls(self) -> ImageControlsPanel:
        return self._controls

    def load_demo_quadrat(self) -> None:
        rgb, ann, catalog = build_synthetic_underwater_demo()
        self._taxonomy = catalog
        self._canvas.set_taxonomy(self._taxonomy)
        self._set_loaded_quadrat(rgb, ann)

    def load_path(self, path: str | Path) -> None:
        file_path = Path(path).resolve()
        suffix = file_path.suffix.lower()

        if suffix in _SUPPORTED_ANNOTATION_EXTS:
            ann = load_quadrat(file_path)
            if ann.code_file_path and Path(ann.code_file_path).is_file():
                try:
                    self._taxonomy = load_taxonomy(ann.code_file_path)
                    self._canvas.set_taxonomy(self._taxonomy)
                except Exception:
                    pass

            img_candidate = Path(ann.image_path)
            if img_candidate.is_file():
                rgb = load_rgb_image(img_candidate)
                if not ann.exif.datetime and not ann.exif.camera_model and ann.exif.gps_lat is None:
                    ann.exif = extract_exif_metadata(img_candidate)
            else:
                # Offline .cpc / .lquad without source photo yet: render clean coordinate canvas
                w = max(100, ann.image_width_px)
                h = max(100, ann.image_height_px)
                rgb = np.full((h, w, 3), 30, dtype=np.uint8)
            self._set_loaded_quadrat(rgb, ann)
            return

        if suffix in _SUPPORTED_IMAGE_EXTS:
            # Auto-detect sibling .lquad.json or .cpc annotation next to the image
            sibling_lquad = file_path.with_suffix(".lquad.json")
            sibling_cpc = file_path.with_suffix(".cpc")
            if sibling_lquad.is_file():
                self.load_path(sibling_lquad)
                return
            if sibling_cpc.is_file():
                self.load_path(sibling_cpc)
                return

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

    def open_folder(self, folder: str | Path) -> None:
        folder_path = Path(folder).resolve()
        if not folder_path.is_dir():
            return

        entries: list[Path] = []
        for child in sorted(folder_path.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_file():
                continue
            if child.name.endswith(".lqcodes.json") or child.name.endswith(".lqmatrix.json"):
                continue
            if child.suffix.lower() in (_SUPPORTED_IMAGE_EXTS | _SUPPORTED_ANNOTATION_EXTS):
                entries.append(child)

        self._folder_paths = entries
        self._file_list.blockSignals(True)
        self._file_list.clear()
        for p in entries:
            self._file_list.addItem(p.name)
        self._file_list.blockSignals(False)

        if entries:
            self._file_list.setCurrentRow(0)
            self.load_path(entries[0])

    def prompt_open_file(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            tr("dialog.open_title"),
            str(Path.home()),
            tr("dialog.open_filter"),
        )
        if chosen:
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
        self._raw_rgb = raw_rgb
        self._annotation = ann
        self._controls.set_filter_settings(ann.visual_filters)
        self._controls.set_bounds_state(ann.active_bounds)

        self._filtered_rgb = apply_visual_filters(raw_rgb, ann.visual_filters)
        self._canvas.set_image_rgb(self._filtered_rgb, reset_view=True)
        first_idx = 0 if ann.points else -1
        self._canvas.set_annotations(ann.active_bounds, ann.points, active_point_idx=first_idx)

        self._loupe.set_image_rgb(self._filtered_rgb)
        self._loupe.set_active_point(ann.points[first_idx] if first_idx >= 0 else None)
        self._refresh_metadata_and_status()

    def _refresh_metadata_and_status(self) -> None:
        if self._annotation is None:
            self._lbl_status_main.setText(tr("status.ready"))
            self._controls.update_metadata_display(0, 0, ExifMetadata(), 0, 0)
            return

        ann = self._annotation
        assigned = sum(1 for p in ann.points if p.code)
        self._controls.update_metadata_display(
            ann.image_width_px,
            ann.image_height_px,
            ann.exif,
            assigned_points=assigned,
            total_points=len(ann.points),
        )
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
        bounds = self._annotation.effective_bounds()
        bounds.grid_rows = rows
        bounds.grid_cols = cols
        self._annotation.active_bounds = bounds
        self._canvas.set_annotations(bounds, self._annotation.points, self._canvas.active_point_index)

    def _on_inset_margin_requested(self, margin_pct: float) -> None:
        if self._annotation is None:
            return
        w = float(self._annotation.image_width_px)
        h = float(self._annotation.image_height_px)
        mx = w * (margin_pct / 100.0)
        my = h * (margin_pct / 100.0)
        old = self._annotation.effective_bounds()
        new_bounds = ActiveBounds(mx, my, max(mx + 10.0, w - mx), max(my + 10.0, h - my), old.grid_rows, old.grid_cols)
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
            self._annotation.active_bounds = bounds
            self._controls.set_bounds_state(bounds)
            self._refresh_metadata_and_status()

    def _on_point_selected(self, point_idx: int) -> None:
        if self._annotation is None or not (0 <= point_idx < len(self._annotation.points)):
            self._loupe.set_active_point(None)
            return
        self._loupe.set_active_point(self._annotation.points[point_idx])

    def _on_canvas_cursor_moved(self, x_px: float, y_px: float, zoom_pct: float) -> None:
        self._lbl_status_coords.setText(
            tr("status.coords", x=int(round(x_px)), y=int(round(y_px)), zoom=f"{zoom_pct:.0f}")
        )
        self._loupe.update_cursor_position(x_px, y_px)

    def _on_file_list_row_changed(self, row: int) -> None:
        if 0 <= row < len(self._folder_paths):
            self.load_path(self._folder_paths[row])

    def _on_toolbar_lang_changed(self) -> None:
        lang = self._cmb_lang.currentData()
        if isinstance(lang, str):
            set_language(lang)
