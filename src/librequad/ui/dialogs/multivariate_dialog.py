"""Interactive Multivariate Ecological Analysis dialog (PCA Biplot, PCoA, UPGMA Dendrogram & Dissimilarity Heatmap)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from librequad.core.exporters.ods_exporter import open_in_libreoffice_calc
from librequad.core.models import EcologicalDomain, QuadratAnnotation, TaxonomyCatalog
from librequad.core.multivariate import (
    MultivariateSample,
    MultivariateSuiteReport,
    SampleVariableInfo,
    apply_sample_grouping,
    discover_and_merge_taxonomy,
    ensure_unique_sample_ids,
    export_multivariate_to_csv,
    export_multivariate_to_ods,
    extract_species_whitelist,
    inspect_sample_variables,
    load_multivariate_samples,
    run_multivariate_suite,
    samples_from_annotations,
)
from librequad.i18n import get_language, tr
from librequad.ui.dialogs.multivariate_plots import (
    DendrogramHeatmapWidget,
    NmdsCompositeWidget,
    OrdinationBiplotWidget,
    RankAbundanceKDomWidget,
    ScreePlotWidget,
    _ExportablePlotWidget,
)
from librequad.ui.qt_compat import QtCore, QtWidgets, exec_qt, qenum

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
        self._domain_overrides: dict[str, EcologicalDomain] = {}
        self._species_whitelist: set[str] | None = None
        self._strict_whitelist_enabled: bool = False
        self._report: MultivariateSuiteReport | None = None
        self._syncing_table: bool = False
        self._syncing_vars: bool = False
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

        # ================= LEFT PANEL: Samples (Tab 1) & Species/Variables Filter (Tab 2) =================
        self._left_tabs = QtWidgets.QTabWidget(self)
        self._left_tabs.setElideMode(qenum(QtCore.Qt, "TextElideMode", "ElideNone"))

        left_box = QtWidgets.QWidget()
        left_lay = QtWidgets.QVBoxLayout(left_box)
        left_lay.setContentsMargins(6, 6, 6, 6)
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

        # --- Left Tab 2: Visible Species / Variables Checklist & 1-Click Domain Assignment ---
        vars_box = QtWidgets.QWidget()
        vars_lay = QtWidgets.QVBoxLayout(vars_box)
        vars_lay.setContentsMargins(6, 6, 6, 6)
        vars_lay.setSpacing(6)

        row_vtop = QtWidgets.QHBoxLayout()
        self._btn_load_codes_vars = QtWidgets.QPushButton(tr("mv.load_codes"))
        self._btn_load_codes_vars.setToolTip(tr("mv.load_codes_tip"))
        self._btn_load_codes_vars.clicked.connect(self._on_load_codes_clicked)
        self._btn_paste_species = QtWidgets.QPushButton(tr("mv.paste_species_btn"))
        self._btn_paste_species.clicked.connect(self._on_paste_species_clicked)
        row_vtop.addWidget(self._btn_load_codes_vars)
        row_vtop.addWidget(self._btn_paste_species)
        vars_lay.addLayout(row_vtop)

        self._chk_strict_whitelist = QtWidgets.QCheckBox(tr("mv.strict_whitelist"))
        self._chk_strict_whitelist.setToolTip(tr("mv.strict_whitelist_tip"))
        self._chk_strict_whitelist.setEnabled(False)
        self._chk_strict_whitelist.toggled.connect(self.set_strict_whitelist)
        vars_lay.addWidget(self._chk_strict_whitelist)

        self._tbl_variables = QtWidgets.QTableWidget(0, 4)
        self._tbl_variables.verticalHeader().setVisible(False)
        self._tbl_variables.setHorizontalHeaderLabels(
            [tr("assign.col_code"), tr("assign.col_name"), tr("assign.col_domain"), tr("mv.col_occ")]
        )
        self._tbl_variables.horizontalHeader().setSectionResizeMode(0, resize_contents)
        self._tbl_variables.horizontalHeader().setSectionResizeMode(1, stretch)
        self._tbl_variables.horizontalHeader().setSectionResizeMode(2, resize_contents)
        self._tbl_variables.horizontalHeader().setSectionResizeMode(3, resize_contents)
        self._tbl_variables.itemChanged.connect(self._on_variable_item_changed)
        vars_lay.addWidget(self._tbl_variables, 1)

        row_vsel = QtWidgets.QHBoxLayout()
        btn_v_bio = QtWidgets.QPushButton(tr("mv.vars_only_biotic"))
        btn_v_bio.clicked.connect(self.select_only_biotic_variables)
        btn_v_all = QtWidgets.QPushButton(tr("mv.select_all"))
        btn_v_all.clicked.connect(lambda: self._set_all_variables_enabled(True))
        btn_v_none = QtWidgets.QPushButton(tr("mv.select_none"))
        btn_v_none.clicked.connect(lambda: self._set_all_variables_enabled(False))
        btn_v_rst = QtWidgets.QPushButton(tr("mv.vars_reset"))
        btn_v_rst.clicked.connect(self.reset_variable_filters)
        row_vsel.addWidget(btn_v_bio)
        row_vsel.addWidget(btn_v_all)
        row_vsel.addWidget(btn_v_none)
        row_vsel.addWidget(btn_v_rst)
        vars_lay.addLayout(row_vsel)

        self._left_tabs.addTab(left_box, tr("mv.left_tab_samples", n=0))
        self._left_tabs.addTab(vars_box, tr("mv.left_tab_vars", n=0))
        splitter.addWidget(self._left_tabs)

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
        self._cmb_transform.addItem(tr("mv.transf_sqrt"), "sqrt")
        self._cmb_transform.addItem(tr("mv.transf_fourth_root"), "fourth_root")
        self._cmb_transform.addItem(tr("mv.transf_log1p"), "log1p")
        self._cmb_transform.addItem(tr("mv.transf_wisconsin"), "wisconsin")
        self._cmb_transform.addItem(tr("mv.transf_pa"), "presence_absence")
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

        params_grid.addWidget(QtWidgets.QLabel(tr("mv.lbl_transform")), 1, 0)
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

        # Amber warning bar when sample .cpc/.csv codes are missing from active taxonomy catalog
        self._bar_unlisted_warn = QtWidgets.QFrame()
        self._bar_unlisted_warn.setStyleSheet(
            "QFrame { background-color: #78350F; border: 1px solid #F59E0B; border-radius: 4px; }"
        )
        warn_lay = QtWidgets.QHBoxLayout(self._bar_unlisted_warn)
        warn_lay.setContentsMargins(8, 5, 8, 5)
        warn_lay.setSpacing(6)
        self._lbl_unlisted_warn = QtWidgets.QLabel("")
        self._lbl_unlisted_warn.setWordWrap(True)
        self._lbl_unlisted_warn.setStyleSheet("color: #FEF3C7; font-weight: 600; border: none;")
        btn_warn_load = QtWidgets.QPushButton(tr("mv.load_codes"))
        btn_warn_load.clicked.connect(self._on_load_codes_clicked)
        btn_warn_paste = QtWidgets.QPushButton(tr("mv.paste_species_btn"))
        btn_warn_paste.clicked.connect(self._on_paste_species_clicked)
        warn_lay.addWidget(self._lbl_unlisted_warn, 1)
        warn_lay.addWidget(btn_warn_load)
        warn_lay.addWidget(btn_warn_paste)
        self._bar_unlisted_warn.setVisible(False)
        right_lay.addWidget(self._bar_unlisted_warn)

        self._lbl_kpi = QtWidgets.QLabel("—")
        self._lbl_kpi.setStyleSheet(
            "background-color: #1D3557; color: #FFFFFF; font-weight: bold; padding: 8px; border-radius: 4px;"
        )
        right_lay.addWidget(self._lbl_kpi)

        self._tabs = QtWidgets.QTabWidget()
        self._tabs.setElideMode(qenum(QtCore.Qt, "TextElideMode", "ElideNone"))
        self._pca_plot = OrdinationBiplotWidget(self)
        self._pca_plot.set_dark_mode(self._dark_mode)
        self._pcoa_plot = OrdinationBiplotWidget(self)
        self._pcoa_plot.set_dark_mode(self._dark_mode)

        # NMDS tab: compact dimension selector (k=2 / k=3) + NMDS Biplot & Shepard Diagram
        nmds_page = QtWidgets.QWidget()
        nmds_lay = QtWidgets.QVBoxLayout(nmds_page)
        nmds_lay.setContentsMargins(0, 4, 0, 0)
        nmds_lay.setSpacing(4)
        nmds_bar = QtWidgets.QHBoxLayout()
        nmds_bar.setContentsMargins(6, 0, 6, 0)
        nmds_bar.addWidget(QtWidgets.QLabel(tr("mv.nmds_dims_lbl")))
        self._cmb_nmds_k = QtWidgets.QComboBox()
        self._cmb_nmds_k.addItem("2D (k = 2)", 2)
        self._cmb_nmds_k.addItem("3D (k = 3)", 3)
        self._cmb_nmds_k.currentIndexChanged.connect(lambda _idx: self.recompute())
        nmds_bar.addWidget(self._cmb_nmds_k)
        nmds_bar.addStretch(1)
        nmds_lay.addLayout(nmds_bar)
        self._nmds_plot = NmdsCompositeWidget(nmds_page)
        self._nmds_plot.set_dark_mode(self._dark_mode)
        nmds_lay.addWidget(self._nmds_plot, 1)

        # CA tab: Correspondence Analysis biplot
        self._ca_plot = OrdinationBiplotWidget(self)
        self._ca_plot.set_dark_mode(self._dark_mode)

        # UPGMA cluster & dissimilarity heatmap
        self._cluster_plot = DendrogramHeatmapWidget(self)
        self._cluster_plot.set_dark_mode(self._dark_mode)

        # Rank-Abundance (Whittaker) & k-Dominance tab
        rank_page = QtWidgets.QWidget()
        rank_lay = QtWidgets.QVBoxLayout(rank_page)
        rank_lay.setContentsMargins(0, 4, 0, 0)
        rank_lay.setSpacing(4)
        rank_bar = QtWidgets.QHBoxLayout()
        rank_bar.setContentsMargins(6, 0, 6, 0)
        self._chk_rank_log = QtWidgets.QCheckBox(tr("mv.rank_log_scale"))
        self._chk_rank_log.setChecked(True)
        self._chk_rank_log.toggled.connect(lambda _v: self._refresh_visuals_only())
        self._chk_rank_global = QtWidgets.QCheckBox(tr("mv.rank_show_global"))
        self._chk_rank_global.setChecked(False)
        self._chk_rank_global.toggled.connect(lambda _v: self._refresh_visuals_only())
        rank_bar.addWidget(self._chk_rank_log)
        rank_bar.addWidget(self._chk_rank_global)
        rank_bar.addStretch(1)
        rank_lay.addLayout(rank_bar)
        self._rank_plot = RankAbundanceKDomWidget(rank_page)
        self._rank_plot.set_dark_mode(self._dark_mode)
        rank_lay.addWidget(self._rank_plot, 1)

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
        self._tabs.addTab(nmds_page, tr("mv.tab_nmds"))
        self._tabs.addTab(self._ca_plot, tr("mv.tab_ca"))
        self._tabs.addTab(self._cluster_plot, tr("mv.tab_cluster"))
        self._tabs.addTab(rank_page, tr("mv.tab_rank"))
        self._tabs.addTab(var_page, tr("mv.tab_variance"))
        right_lay.addWidget(self._tabs, 1)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 800])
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

    def load_taxonomy_file(self, path: str | Path, *, strict_only: bool = True) -> None:
        """Explicitly load/merge a CPCe `.txt`, `.csv`, or `.lqcodes.json` codefile for accurate 3-domain filtering."""
        merged_cat, biotic_set = extract_species_whitelist(path, base_catalog=self._catalog)
        self._catalog = discover_and_merge_taxonomy(merged_cat, self._samples, extra_paths=[path])
        self._excluded_codes.clear()
        if biotic_set:
            self._species_whitelist = biotic_set
            self._chk_strict_whitelist.setEnabled(True)
            self._chk_strict_whitelist.blockSignals(True)
            self._chk_strict_whitelist.setChecked(bool(strict_only))
            self._chk_strict_whitelist.blockSignals(False)
            self._strict_whitelist_enabled = bool(strict_only)
        self._refresh_samples_table()
        self.recompute()

    def apply_pasted_species_list(self, raw_text: str, *, strict_only: bool = True) -> int:
        """Parse pasted species list/codes, update active catalog & whitelist, and recompute."""
        merged_cat, biotic_set = extract_species_whitelist(raw_text, base_catalog=self._catalog)
        self._catalog = merged_cat
        self._excluded_codes.clear()
        self._species_whitelist = biotic_set if biotic_set else None
        self._strict_whitelist_enabled = bool(strict_only and biotic_set)
        self._chk_strict_whitelist.setEnabled(bool(biotic_set))
        self._chk_strict_whitelist.blockSignals(True)
        self._chk_strict_whitelist.setChecked(self._strict_whitelist_enabled)
        self._chk_strict_whitelist.blockSignals(False)
        self._refresh_samples_table()
        self.recompute()
        return len(biotic_set)

    def set_strict_whitelist(self, enabled: bool) -> None:
        self._strict_whitelist_enabled = bool(enabled and self._species_whitelist)
        if self._chk_strict_whitelist.isChecked() != self._strict_whitelist_enabled:
            self._chk_strict_whitelist.blockSignals(True)
            self._chk_strict_whitelist.setChecked(self._strict_whitelist_enabled)
            self._chk_strict_whitelist.blockSignals(False)
        self.recompute()

    def set_variable_domain(self, code: str, domain: EcologicalDomain) -> None:
        key = code.strip().upper()
        if not key:
            return
        self._domain_overrides[key] = domain
        if self._species_whitelist is not None and domain == EcologicalDomain.BIOTIC:
            self._species_whitelist.add(key)
        self.recompute()

    def set_variable_enabled(self, code: str, enabled: bool) -> None:
        key = code.strip().upper()
        if not key:
            return
        if enabled:
            self._excluded_codes.discard(key)
            if self._strict_whitelist_enabled and self._species_whitelist is not None:
                self._species_whitelist.add(key)
        else:
            self._excluded_codes.add(key)
        self.recompute()

    def select_only_biotic_variables(self) -> None:
        tax_level = str(self._cmb_level.currentData())
        infos = inspect_sample_variables(
            self._samples,
            self._catalog,
            tax_level=tax_level,
            domain_overrides=self._domain_overrides,
        )
        self._excluded_codes = {v.code.upper() for v in infos if v.domain != EcologicalDomain.BIOTIC}
        self.recompute()

    def _set_all_variables_enabled(self, enabled: bool) -> None:
        tax_level = str(self._cmb_level.currentData())
        infos = inspect_sample_variables(
            self._samples,
            self._catalog,
            tax_level=tax_level,
            domain_overrides=self._domain_overrides,
        )
        if enabled:
            self._excluded_codes.clear()
        else:
            self._excluded_codes = {v.code.upper() for v in infos}
        self.recompute()

    def reset_variable_filters(self) -> None:
        self._excluded_codes.clear()
        self._domain_overrides.clear()
        self._strict_whitelist_enabled = False
        self._chk_strict_whitelist.blockSignals(True)
        self._chk_strict_whitelist.setChecked(False)
        self._chk_strict_whitelist.blockSignals(False)
        self.recompute()

    def _on_paste_species_clicked(self) -> None:
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(tr("tax_dlg.paste_title"))
        dlg.resize(540, 380)
        lay = QtWidgets.QVBoxLayout(dlg)
        lbl = QtWidgets.QLabel(tr("tax_dlg.paste_hint"))
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

        txt_edit = QtWidgets.QPlainTextEdit(dlg)
        txt_edit.setPlaceholderText('Gel, Des, CRC, Kall\n"Les","Lessonia trabeculata","Pha"')
        lay.addWidget(txt_edit, 1)

        btns = QtWidgets.QHBoxLayout()
        btns.addStretch(1)
        b_cancel = QtWidgets.QPushButton(tr("tax_dlg.cancel"))
        b_cancel.clicked.connect(dlg.reject)
        b_ok = QtWidgets.QPushButton(tr("tax_dlg.paste_apply"))
        b_ok.setDefault(True)
        b_ok.clicked.connect(dlg.accept)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

        if exec_qt(dlg) == int(qenum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            raw = txt_edit.toPlainText().strip()
            if raw:
                try:
                    self.apply_pasted_species_list(raw, strict_only=True)
                except Exception as exc:
                    QtWidgets.QMessageBox.warning(self, tr("tax_dlg.paste_title"), str(exc))

    def _refresh_variables_panel_and_warnings(self) -> list[SampleVariableInfo]:
        tax_level = str(self._cmb_level.currentData())
        domain_scope = str(self._cmb_domain.currentData())
        allowed_domains = (
            {EcologicalDomain.BIOTIC}
            if domain_scope == "biotic"
            else {EcologicalDomain.BIOTIC, EcologicalDomain.SUBSTRATE}
        )
        infos = inspect_sample_variables(
            self._samples,
            self._catalog,
            tax_level=tax_level,
            domain_overrides=self._domain_overrides,
        )

        # Unlisted warning banner: alert whenever unrecognized codes could sneak into BIOTIC without a loaded whitelist
        unlisted_biotic = [
            v.code for v in infos if v.is_unlisted and v.domain == EcologicalDomain.BIOTIC
        ]
        if unlisted_biotic and not self._strict_whitelist_enabled:
            preview = ", ".join(unlisted_biotic[:6]) + ("…" if len(unlisted_biotic) > 6 else "")
            self._lbl_unlisted_warn.setText(
                tr("mv.unlisted_warn", count=len(unlisted_biotic), preview=preview)
            )
            self._bar_unlisted_warn.setVisible(True)
        else:
            self._bar_unlisted_warn.setVisible(False)

        self._syncing_vars = True
        try:
            checked_flag = qenum(QtCore.Qt, "CheckState", "Checked")
            unchecked_flag = qenum(QtCore.Qt, "CheckState", "Unchecked")
            checkable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsUserCheckable")
            enabled_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsEnabled")
            selectable_flag = qenum(QtCore.Qt, "ItemFlag", "ItemIsSelectable")

            self._tbl_variables.setRowCount(len(infos))
            active_var_count = 0
            for r_idx, info in enumerate(infos):
                ckey = info.code.upper()
                in_whitelist = (
                    True
                    if (not self._strict_whitelist_enabled or self._species_whitelist is None)
                    else (ckey in self._species_whitelist)
                )
                is_active = (
                    (ckey not in self._excluded_codes)
                    and in_whitelist
                    and (info.domain in allowed_domains)
                )
                if is_active:
                    active_var_count += 1

                it_code = QtWidgets.QTableWidgetItem(info.code)
                it_code.setFlags(enabled_flag | selectable_flag | checkable_flag)
                it_code.setCheckState(checked_flag if is_active else unchecked_flag)

                disp_name = f"{info.name} (?)" if info.is_unlisted and info.name == info.code else info.name
                it_name = QtWidgets.QTableWidgetItem(disp_name)
                it_name.setFlags(enabled_flag | selectable_flag)

                cmb_dom = QtWidgets.QComboBox(self._tbl_variables)
                cmb_dom.addItem(tr("domain.biotic.short"), EcologicalDomain.BIOTIC.value)
                cmb_dom.addItem(tr("domain.substrate.short"), EcologicalDomain.SUBSTRATE.value)
                cmb_dom.addItem(tr("domain.excluded.short"), EcologicalDomain.EXCLUDED.value)
                d_idx = cmb_dom.findData(info.domain.value)
                if d_idx >= 0:
                    cmb_dom.setCurrentIndex(d_idx)
                cmb_dom.currentIndexChanged.connect(
                    lambda _i, code_ref=info.code, w=cmb_dom: self.set_variable_domain(
                        code_ref, EcologicalDomain(str(w.currentData()))
                    )
                )

                occ_txt = (
                    str(int(round(info.occurrence_sum)))
                    if abs(info.occurrence_sum - round(info.occurrence_sum)) < 1e-4
                    else f"{info.occurrence_sum:.1f}"
                )
                it_occ = QtWidgets.QTableWidgetItem(occ_txt)
                it_occ.setFlags(enabled_flag | selectable_flag)

                self._tbl_variables.setItem(r_idx, 0, it_code)
                self._tbl_variables.setItem(r_idx, 1, it_name)
                self._tbl_variables.setCellWidget(r_idx, 2, cmb_dom)
                self._tbl_variables.setItem(r_idx, 3, it_occ)

            active_samples_n = sum(1 for s in self._samples if s.enabled)
            self._left_tabs.setTabText(0, tr("mv.left_tab_samples", n=active_samples_n))
            self._left_tabs.setTabText(1, tr("mv.left_tab_vars", n=active_var_count))
        finally:
            self._syncing_vars = False
        return infos

    def _on_variable_item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._syncing_vars or item.column() != 0:
            return
        code_txt = item.text().strip()
        if not code_txt:
            return
        checked_flag = qenum(QtCore.Qt, "CheckState", "Checked")
        is_checked = item.checkState() == checked_flag
        # If user checks a variable currently classified as SUBSTRATE/EXCLUDED while in Biotic Only mode, promote to BIOTIC
        if is_checked and str(self._cmb_domain.currentData()) == "biotic":
            ckey = code_txt.upper()
            w = self._tbl_variables.cellWidget(item.row(), 2)
            cur_dom = EcologicalDomain(str(w.currentData())) if isinstance(w, QtWidgets.QComboBox) else EcologicalDomain.BIOTIC
            if cur_dom != EcologicalDomain.BIOTIC:
                self._domain_overrides[ckey] = EcologicalDomain.BIOTIC
        self.set_variable_enabled(code_txt, is_checked)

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
            "CPCe & Species Lists (*.txt *.csv *.tsv *.lqcodes.json *.json);;All Files (*)",
        )
        if chosen:
            self.load_taxonomy_file(chosen)

    def recompute(self) -> MultivariateSuiteReport | None:
        """Rebuild matrix and run PCA, Dissimilarity, PCoA, and UPGMA across checked samples."""
        self._refresh_variables_panel_and_warnings()
        domain_scope = str(self._cmb_domain.currentData())
        tax_level = str(self._cmb_level.currentData())
        metric = str(self._cmb_metric.currentData())
        pca_transf = str(self._cmb_transform.currentData())
        dist_method = str(self._cmb_distance.currentData())
        nmds_k = int(self._cmb_nmds_k.currentData() or 2)
        active_whitelist = (
            self._species_whitelist
            if (self._strict_whitelist_enabled and self._species_whitelist is not None)
            else None
        )

        try:
            rep = run_multivariate_suite(
                self._samples,
                self._catalog,
                domain_scope=domain_scope,
                tax_level=tax_level,
                metric=metric,
                pca_transform=pca_transf,
                dissimilarity_method=dist_method,
                nmds_dimensions=nmds_k,
                excluded_codes=self._excluded_codes,
                species_whitelist=active_whitelist,
                domain_overrides=self._domain_overrides,
            )
        except ValueError:
            self._report = None
            msg = tr("mv.empty_hint")
            self._lbl_kpi.setText(msg)
            self._pca_plot.clear_plot(msg)
            self._pcoa_plot.clear_plot(msg)
            self._nmds_plot.clear_plot(msg)
            self._ca_plot.clear_plot(msg)
            self._cluster_plot.clear_plot(msg)
            self._rank_plot.clear_plot(msg)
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
        dist_label = (
            f"{tr('mv.dist_euclidean')} ({tr('mv.zscore_auto_note')})"
            if rep.zscore_distance_fallback
            else self._cmb_distance.currentText()
        )
        nmds_stress_str = f"{rep.nmds.stress:.4f}" if rep.nmds is not None else "—"
        ca_12 = (
            float(rep.ca.cumulative_inertia_pct[min(1, len(rep.ca.cumulative_inertia_pct) - 1)])
            if rep.ca is not None and len(rep.ca.cumulative_inertia_pct) > 0
            else 0.0
        )
        self._lbl_kpi.setText(
            tr(
                "mv.kpi_summary_ext",
                n=rep.matrix.n_samples,
                p=rep.matrix.n_variables,
                pca_var=f"{pca_12:.1f}",
                pcoa_var=f"{pcoa_12:.1f}",
                nmds_stress=nmds_stress_str,
                ca_var=f"{ca_12:.1f}",
                dist=dist_label,
                coph=f"{rep.upgma.cophenetic_correlation:.3f}",
            )
        )

        sub_meta = (
            f"{self._cmb_domain.currentText()} · {self._cmb_level.currentText()} · "
            f"{self._cmb_metric.currentText()} · {self._cmb_transform.currentText()} "
            f"(N={rep.matrix.n_samples}, P={rep.matrix.n_variables})"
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
            title=f"PCoA — {dist_label}",
            subtitle=sub_meta,
        )
        if rep.nmds is not None:
            self._nmds_plot.set_nmds_data(
                rep.nmds,
                axis_x=ax,
                axis_y=ay,
                top_n_vectors=top_n,
                show_vectors=show_vec,
                show_hulls=show_hulls,
                show_labels=show_lbl,
                title=f"NMDS ({rep.nmds.n_components}D) — {dist_label}",
                subtitle=sub_meta,
            )
        else:
            self._nmds_plot.clear_plot(tr("mv.empty_hint"))

        if rep.ca is not None:
            ca_title = (
                f"CA — {tr('mv.ca_fallback_note')}"
                if rep.ca.used_fallback_raw
                else f"CA — {self._cmb_transform.currentText()}"
            )
            self._ca_plot.set_ca_data(
                rep.ca,
                axis_x=ax,
                axis_y=ay,
                top_n_vectors=top_n,
                show_vectors=show_vec,
                show_hulls=show_hulls,
                show_labels=show_lbl,
                title=ca_title,
                subtitle=f"{sub_meta} · {tr('mv.ca_inertia_lbl')}: {rep.ca.total_inertia:.3f}",
            )
        else:
            self._ca_plot.clear_plot(tr("mv.empty_hint"))

        self._cluster_plot.set_upgma_data(
            rep.upgma,
            title=f"{tr('mv.cluster_title')} ({dist_label})",
        )
        if rep.rank_abundance is not None:
            self._rank_plot.set_rank_data(
                rep.rank_abundance,
                log_scale=self._chk_rank_log.isChecked(),
                show_labels=show_lbl,
                show_global=self._chk_rank_global.isChecked(),
                top_n_labels=min(top_n, 8),
                title=tr("mv.rank_title"),
                subtitle=(
                    f"{self._cmb_domain.currentText()} · {self._cmb_level.currentText()} · "
                    f"{self._cmb_metric.currentText()} (N={rep.matrix.n_samples}, P={rep.matrix.n_variables})"
                ),
            )
        else:
            self._rank_plot.clear_plot(tr("mv.empty_hint"))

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
            return self._nmds_plot
        if idx == 3:
            return self._ca_plot
        if idx == 4:
            return self._cluster_plot
        if idx == 5:
            return self._rank_plot
        if idx == 6:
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
        slugs = ("pca", "pcoa", "nmds", "ca", "upgma_heatmap", "rank_kdom", "scree")
        tab_slug = slugs[min(len(slugs) - 1, max(0, self._tabs.currentIndex()))]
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
