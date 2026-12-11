"""Dialog for generating reproducible point distributions on the active photoquadrat."""

from __future__ import annotations

from pathlib import Path

from librequad.core.models import QuadratAnnotation, SamplingMethod
from librequad.core.sampling import (
    apply_sampling_to_quadrat,
    generate_simple_random_points,
    load_point_matrix,
)
from librequad.i18n import tr
from librequad.ui.qt_compat import QtWidgets


class SamplingDialog(QtWidgets.QDialog):
    """Configure and apply Stratified Random, Simple Random, Uniform Grid, or Fixed Matrix points."""

    def __init__(self, parent: QtWidgets.QWidget | None = None, initial_rows: int = 5, initial_cols: int = 5) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("sampling_dlg.title"))
        self.resize(460, 340)
        self._initial_rows = max(1, initial_rows)
        self._initial_cols = max(1, initial_cols)
        self._build_ui()
        self._on_method_changed()

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self._cmb_method = QtWidgets.QComboBox()
        self._cmb_method.addItem(tr("sampling.stratified_random"), SamplingMethod.STRATIFIED_RANDOM.value)
        self._cmb_method.addItem(tr("sampling.simple_random"), SamplingMethod.SIMPLE_RANDOM.value)
        self._cmb_method.addItem(tr("sampling.uniform_grid"), SamplingMethod.UNIFORM_GRID.value)
        self._cmb_method.addItem(tr("sampling.fixed_matrix"), SamplingMethod.FIXED_MATRIX.value)
        self._cmb_method.currentIndexChanged.connect(self._on_method_changed)
        form.addRow(tr("sampling_dlg.method"), self._cmb_method)

        self._spn_count = QtWidgets.QSpinBox()
        self._spn_count.setRange(1, 5000)
        self._spn_count.setValue(50)
        form.addRow(tr("sampling_dlg.count"), self._spn_count)

        self._spn_min_dist = QtWidgets.QDoubleSpinBox()
        self._spn_min_dist.setRange(0.0, 500.0)
        self._spn_min_dist.setDecimals(1)
        self._spn_min_dist.setValue(0.0)
        form.addRow(tr("sampling_dlg.min_dist"), self._spn_min_dist)

        self._spn_rows = QtWidgets.QSpinBox()
        self._spn_rows.setRange(1, 50)
        self._spn_rows.setValue(self._initial_rows)
        form.addRow(tr("sampling_dlg.rows"), self._spn_rows)

        self._spn_cols = QtWidgets.QSpinBox()
        self._spn_cols.setRange(1, 50)
        self._spn_cols.setValue(self._initial_cols)
        form.addRow(tr("sampling_dlg.cols"), self._spn_cols)

        self._spn_ppc = QtWidgets.QSpinBox()
        self._spn_ppc.setRange(1, 100)
        self._spn_ppc.setValue(2)
        form.addRow(tr("sampling_dlg.ppc"), self._spn_ppc)

        self._chk_centered = QtWidgets.QCheckBox(tr("sampling_dlg.centered"))
        self._chk_centered.setChecked(True)
        form.addRow("", self._chk_centered)

        matrix_row = QtWidgets.QHBoxLayout()
        self._txt_matrix = QtWidgets.QLineEdit()
        self._btn_browse_matrix = QtWidgets.QPushButton(tr("sampling_dlg.browse"))
        self._btn_browse_matrix.clicked.connect(self._browse_matrix_file)
        matrix_row.addWidget(self._txt_matrix, 1)
        matrix_row.addWidget(self._btn_browse_matrix)
        form.addRow(tr("sampling_dlg.matrix_file"), matrix_row)

        self._cmb_labels = QtWidgets.QComboBox()
        self._cmb_labels.addItem(tr("sampling_dlg.labels_num"), "numeric")
        self._cmb_labels.addItem(tr("sampling_dlg.labels_alpha"), "alpha")
        form.addRow(tr("sampling_dlg.labels"), self._cmb_labels)

        seed_row = QtWidgets.QHBoxLayout()
        self._chk_seed = QtWidgets.QCheckBox()
        self._chk_seed.setChecked(False)
        self._spn_seed = QtWidgets.QSpinBox()
        self._spn_seed.setRange(0, 999_999_999)
        self._spn_seed.setValue(2026)
        self._spn_seed.setEnabled(False)
        self._chk_seed.toggled.connect(self._spn_seed.setEnabled)
        seed_row.addWidget(self._chk_seed)
        seed_row.addWidget(self._spn_seed, 1)
        form.addRow(tr("sampling_dlg.use_seed"), seed_row)

        root.addLayout(form)

        btns = QtWidgets.QHBoxLayout()
        btns.addStretch(1)
        btn_cancel = QtWidgets.QPushButton(tr("sampling_dlg.cancel"))
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QtWidgets.QPushButton(tr("sampling_dlg.generate"))
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        root.addLayout(btns)

    def selected_method(self) -> SamplingMethod:
        return SamplingMethod(str(self._cmb_method.currentData()))

    def set_parameters(
        self,
        method: SamplingMethod,
        *,
        count: int | None = None,
        rows: int | None = None,
        cols: int | None = None,
        points_per_cell: int | None = None,
        seed: int | None = None,
        label_style: str | None = None,
        matrix_path: str | None = None,
    ) -> None:
        idx = self._cmb_method.findData(method.value)
        if idx >= 0:
            self._cmb_method.setCurrentIndex(idx)
        if count is not None:
            self._spn_count.setValue(count)
        if rows is not None:
            self._spn_rows.setValue(rows)
        if cols is not None:
            self._spn_cols.setValue(cols)
        if points_per_cell is not None:
            self._spn_ppc.setValue(points_per_cell)
        if seed is not None:
            self._chk_seed.setChecked(True)
            self._spn_seed.setValue(seed)
        if label_style is not None:
            l_idx = self._cmb_labels.findData(label_style)
            if l_idx >= 0:
                self._cmb_labels.setCurrentIndex(l_idx)
        if matrix_path is not None:
            self._txt_matrix.setText(matrix_path)

    def apply_to_annotation(self, annotation: QuadratAnnotation) -> QuadratAnnotation:
        method = self.selected_method()
        seed = int(self._spn_seed.value()) if self._chk_seed.isChecked() else None
        lbl_style = str(self._cmb_labels.currentData())

        if method == SamplingMethod.SIMPLE_RANDOM and self._spn_min_dist.value() > 0.0:
            bounds = annotation.effective_bounds()
            pts, used_seed = generate_simple_random_points(
                bounds,
                count=int(self._spn_count.value()),
                seed=seed,
                min_distance_px=float(self._spn_min_dist.value()),
                label_style=lbl_style,
            )
            bounds.grid_rows = 1
            bounds.grid_cols = 1
            annotation.active_bounds = bounds
            annotation.points = pts
            annotation.random_seed = used_seed
            annotation.sampling_method = SamplingMethod.SIMPLE_RANDOM
            return annotation

        fixed_mat = None
        if method == SamplingMethod.FIXED_MATRIX:
            mpath = Path(self._txt_matrix.text().strip())
            if not mpath.is_file():
                raise ValueError(f"Fixed matrix file not found: '{mpath}'")
            fixed_mat = load_point_matrix(mpath)

        return apply_sampling_to_quadrat(
            annotation,
            method,
            count=int(self._spn_count.value()),
            rows=int(self._spn_rows.value()),
            cols=int(self._spn_cols.value()),
            points_per_cell=int(self._spn_ppc.value()),
            seed=seed,
            centered_grid=self._chk_centered.isChecked(),
            fixed_matrix=fixed_mat,
            label_style=lbl_style,
        )

    def _on_method_changed(self) -> None:
        m = self.selected_method()
        is_simple = m == SamplingMethod.SIMPLE_RANDOM
        is_strat = m == SamplingMethod.STRATIFIED_RANDOM
        is_grid = m == SamplingMethod.UNIFORM_GRID
        is_fixed = m == SamplingMethod.FIXED_MATRIX

        self._spn_count.setEnabled(is_simple)
        self._spn_min_dist.setEnabled(is_simple)
        self._spn_rows.setEnabled(is_strat or is_grid)
        self._spn_cols.setEnabled(is_strat or is_grid)
        self._spn_ppc.setEnabled(is_strat)
        self._chk_centered.setEnabled(is_grid)
        self._txt_matrix.setEnabled(is_fixed)
        self._btn_browse_matrix.setEnabled(is_fixed)
        self._chk_seed.setEnabled(is_simple or is_strat)
        self._spn_seed.setEnabled((is_simple or is_strat) and self._chk_seed.isChecked())

    def _browse_matrix_file(self) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            tr("sampling_dlg.matrix_file"),
            str(Path.home()),
            "LibreQuad Fixed Matrix (*.lqmatrix.json *.json);;All Files (*)",
        )
        if chosen:
            self._txt_matrix.setText(chosen)
