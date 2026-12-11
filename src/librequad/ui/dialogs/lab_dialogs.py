"""Interactive scientific laboratory dialogs: Inter-Observer QA/QC (Cohen's Kappa) and Time-Series (T0 -> T1)."""

from __future__ import annotations

from pathlib import Path

from librequad.core.exporters.ods_exporter import open_in_libreoffice_calc
from librequad.core.models import QuadratAnnotation, TaxonomyCatalog
from librequad.core.native_io import load_quadrat
from librequad.core.qaqc_timeseries import (
    InterObserverReport,
    TimeSeriesReport,
    compare_observers,
    compare_time_series,
    export_qaqc_to_csv,
    export_qaqc_to_ods,
    export_timeseries_to_csv,
    export_timeseries_to_ods,
)
from librequad.i18n import get_language
from librequad.ui.qt_compat import QtWidgets, qenum


def load_annotations_from_target(target: str | Path) -> list[QuadratAnnotation]:
    """Load either a single .cpc/.lquad.json file or all annotation files inside a folder."""
    p = Path(target).resolve()
    if p.is_file():
        return [load_quadrat(p)]
    if not p.is_dir():
        return []

    out: list[QuadratAnnotation] = []
    for child in sorted(p.iterdir(), key=lambda c: c.name.lower()):
        if not child.is_file():
            continue
        if child.name.endswith(".lqcodes.json") or child.name.endswith(".lqmatrix.json"):
            continue
        if child.suffix.lower() in (".cpc", ".json"):
            try:
                out.append(load_quadrat(child))
            except Exception:
                continue
    return out


class InterObserverDialog(QtWidgets.QDialog):
    """Compare two observers (.cpc / .lquad.json files or batch folders) using Cohen's Kappa."""

    def __init__(self, catalog: TaxonomyCatalog, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._report: InterObserverReport | None = None
        es = get_language() == "es"
        self.setWindowTitle(
            "Control de Calidad entre Observadores (QA/QC — Kappa de Cohen)"
            if es
            else "Inter-Observer Quality Control (QA/QC — Cohen's Kappa)"
        )
        self.resize(920, 620)
        self._build_ui()

    @property
    def report(self) -> InterObserverReport | None:
        return self._report

    def _build_ui(self) -> None:
        es = get_language() == "es"
        root = QtWidgets.QVBoxLayout(self)

        form = QtWidgets.QGridLayout()
        self._txt_name1 = QtWidgets.QLineEdit("Observador 1" if es else "Observer 1")
        self._txt_path1 = QtWidgets.QLineEdit()
        btn_f1 = QtWidgets.QPushButton("Archivo..." if es else "File...")
        btn_f1.clicked.connect(lambda: self._pick_file(self._txt_path1))
        btn_d1 = QtWidgets.QPushButton("Carpeta..." if es else "Folder...")
        btn_d1.clicked.connect(lambda: self._pick_dir(self._txt_path1))

        self._txt_name2 = QtWidgets.QLineEdit("Observador 2" if es else "Observer 2")
        self._txt_path2 = QtWidgets.QLineEdit()
        btn_f2 = QtWidgets.QPushButton("Archivo..." if es else "File...")
        btn_f2.clicked.connect(lambda: self._pick_file(self._txt_path2))
        btn_d2 = QtWidgets.QPushButton("Carpeta..." if es else "Folder...")
        btn_d2.clicked.connect(lambda: self._pick_dir(self._txt_path2))

        form.addWidget(self._txt_name1, 0, 0)
        form.addWidget(self._txt_path1, 0, 1)
        form.addWidget(btn_f1, 0, 2)
        form.addWidget(btn_d1, 0, 3)

        form.addWidget(self._txt_name2, 1, 0)
        form.addWidget(self._txt_path2, 1, 1)
        form.addWidget(btn_f2, 1, 2)
        form.addWidget(btn_d2, 1, 3)

        btn_run = QtWidgets.QPushButton("Calcular Concordancia y Kappa (κ)" if es else "Compute Agreement & Kappa (κ)")
        btn_run.clicked.connect(self._on_run_clicked)
        form.addWidget(btn_run, 2, 0, 1, 4)
        root.addLayout(form)

        self._lbl_summary = QtWidgets.QLabel("—")
        self._lbl_summary.setStyleSheet(
            "background-color: #1D3557; color: #FFFFFF; font-weight: bold; padding: 8px; border-radius: 4px;"
        )
        root.addWidget(self._lbl_summary)

        tabs = QtWidgets.QTabWidget()
        self._tbl_conf = QtWidgets.QTableWidget()
        self._tbl_taxon = QtWidgets.QTableWidget()
        self._tbl_disc = QtWidgets.QTableWidget()
        tabs.addTab(self._tbl_conf, "Matriz de Confusión" if es else "Confusion Matrix")
        tabs.addTab(self._tbl_taxon, "Acuerdo por Taxón (F1)" if es else "Per-Taxon Agreement (F1)")
        tabs.addTab(self._tbl_disc, "Puntos Discrepantes" if es else "Discrepant Points")
        root.addWidget(tabs, 1)

        bottom = QtWidgets.QHBoxLayout()
        self._btn_ods = QtWidgets.QPushButton("Exportar LibreOffice Calc (.ods)" if es else "Export LibreOffice Calc (.ods)")
        self._btn_ods.setEnabled(False)
        self._btn_ods.clicked.connect(self._on_export_ods)

        self._btn_csv = QtWidgets.QPushButton("Exportar CSV para R" if es else "Export CSV for R")
        self._btn_csv.setEnabled(False)
        self._btn_csv.clicked.connect(self._on_export_csv)

        btn_close = QtWidgets.QPushButton("Cerrar" if es else "Close")
        btn_close.clicked.connect(self.accept)

        bottom.addWidget(self._btn_ods)
        bottom.addWidget(self._btn_csv)
        bottom.addStretch(1)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    def run_comparison_paths(self, path1: str | Path, path2: str | Path) -> InterObserverReport:
        self._txt_path1.setText(str(path1))
        self._txt_path2.setText(str(path2))
        anns1 = load_annotations_from_target(path1)
        anns2 = load_annotations_from_target(path2)
        rep = compare_observers(
            anns1,
            anns2,
            self._catalog,
            obs1_name=self._txt_name1.text().strip() or "Obs1",
            obs2_name=self._txt_name2.text().strip() or "Obs2",
            lang=get_language(),
        )
        self._populate_report(rep)
        return rep

    def _populate_report(self, rep: InterObserverReport) -> None:
        self._report = rep
        es = get_language() == "es"
        self._lbl_summary.setText(
            f"Puntos pareados: {rep.total_paired_points}  |  "
            f"Acuerdo: {rep.overall_agreement_pct:.1f}%  |  "
            f"κ Especie: {rep.cohen_kappa_species:.4f} ({rep.kappa_interpretation})  |  "
            f"κ Grupo: {rep.cohen_kappa_major:.4f}  |  "
            f"κ 3-Dominios: {rep.cohen_kappa_domain:.4f}"
            if es
            else f"Paired points: {rep.total_paired_points}  |  "
            f"Agreement: {rep.overall_agreement_pct:.1f}%  |  "
            f"κ Species: {rep.cohen_kappa_species:.4f} ({rep.kappa_interpretation})  |  "
            f"κ Major: {rep.cohen_kappa_major:.4f}  |  "
            f"κ 3-Domains: {rep.cohen_kappa_domain:.4f}"
        )

        m = len(rep.codes_ordered)
        self._tbl_conf.setRowCount(m)
        self._tbl_conf.setColumnCount(m)
        self._tbl_conf.setHorizontalHeaderLabels(rep.codes_ordered)
        self._tbl_conf.setVerticalHeaderLabels(rep.codes_ordered)
        for r in range(m):
            for c in range(m):
                self._tbl_conf.setItem(r, c, QtWidgets.QTableWidgetItem(str(rep.confusion_matrix[r][c])))

        self._tbl_taxon.setRowCount(len(rep.per_taxon))
        self._tbl_taxon.setColumnCount(6)
        self._tbl_taxon.setHorizontalHeaderLabels(
            ["Code", "Category", rep.obs1_name, rep.obs2_name, "Agreed", "Dice / F1"]
        )
        for r, pt in enumerate(rep.per_taxon):
            for c, val in enumerate(
                [pt.code, pt.name, str(pt.obs1_count), str(pt.obs2_count), str(pt.agreed_count), f"{pt.dice_f1:.3f}"]
            ):
                self._tbl_taxon.setItem(r, c, QtWidgets.QTableWidgetItem(val))

        self._tbl_disc.setRowCount(len(rep.discrepancies))
        self._tbl_disc.setColumnCount(6)
        self._tbl_disc.setHorizontalHeaderLabels(["Quadrat", "Point", "X", "Y", rep.obs1_name, rep.obs2_name])
        for r, d in enumerate(rep.discrepancies):
            for c, val in enumerate(
                [d.quadrat_id, d.point_label, f"{d.x_px:.0f}", f"{d.y_px:.0f}", d.obs1_code, d.obs2_code]
            ):
                self._tbl_disc.setItem(r, c, QtWidgets.QTableWidgetItem(val))

        self._btn_ods.setEnabled(True)
        self._btn_csv.setEnabled(True)

    def _pick_file(self, target_edit: QtWidgets.QLineEdit) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Select .cpc or .lquad.json", str(Path.home()), "Annotations (*.cpc *.json)"
        )
        if chosen:
            target_edit.setText(chosen)

    def _pick_dir(self, target_edit: QtWidgets.QLineEdit) -> None:
        chosen = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Folder", str(Path.home()))
        if chosen:
            target_edit.setText(chosen)

    def _on_run_clicked(self) -> None:
        p1 = self._txt_path1.text().strip()
        p2 = self._txt_path2.text().strip()
        if p1 and p2:
            self.run_comparison_paths(p1, p2)

    def _on_export_ods(self) -> None:
        if self._report is None:
            return
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export QA/QC .ods", str(Path.home() / "qaqc_kappa.ods"), "LibreOffice Calc (*.ods)"
        )
        if chosen:
            out = export_qaqc_to_ods(self._report, chosen if chosen.endswith(".ods") else f"{chosen}.ods")
            open_in_libreoffice_calc(out)

    def _on_export_csv(self) -> None:
        if self._report is None:
            return
        chosen = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Output Folder", str(Path.home()))
        if chosen:
            export_qaqc_to_csv(self._report, chosen)


class TimeSeriesDialog(QtWidgets.QDialog):
    """Analyze permanent quadrat ecological transitions (T0 -> T1) across single plots or batch folders."""

    def __init__(self, catalog: TaxonomyCatalog, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._report: TimeSeriesReport | None = None
        es = get_language() == "es"
        self.setWindowTitle(
            "Seguimiento Temporal de Cuadrantes Permanentes (Transiciones T0 → T1)"
            if es
            else "Permanent Quadrat Time-Series Analysis (T0 → T1 Transitions)"
        )
        self.resize(920, 620)
        self._build_ui()

    @property
    def report(self) -> TimeSeriesReport | None:
        return self._report

    def _build_ui(self) -> None:
        es = get_language() == "es"
        root = QtWidgets.QVBoxLayout(self)

        form = QtWidgets.QGridLayout()
        self._txt_t0_lbl = QtWidgets.QLineEdit("T0")
        self._txt_t0_path = QtWidgets.QLineEdit()
        b_f0 = QtWidgets.QPushButton("Archivo..." if es else "File...")
        b_f0.clicked.connect(lambda: self._pick_file(self._txt_t0_path))
        b_d0 = QtWidgets.QPushButton("Carpeta..." if es else "Folder...")
        b_d0.clicked.connect(lambda: self._pick_dir(self._txt_t0_path))

        self._txt_t1_lbl = QtWidgets.QLineEdit("T1")
        self._txt_t1_path = QtWidgets.QLineEdit()
        b_f1 = QtWidgets.QPushButton("Archivo..." if es else "File...")
        b_f1.clicked.connect(lambda: self._pick_file(self._txt_t1_path))
        b_d1 = QtWidgets.QPushButton("Carpeta..." if es else "Folder...")
        b_d1.clicked.connect(lambda: self._pick_dir(self._txt_t1_path))

        form.addWidget(self._txt_t0_lbl, 0, 0)
        form.addWidget(self._txt_t0_path, 0, 1)
        form.addWidget(b_f0, 0, 2)
        form.addWidget(b_d0, 0, 3)

        form.addWidget(self._txt_t1_lbl, 1, 0)
        form.addWidget(self._txt_t1_path, 1, 1)
        form.addWidget(b_f1, 1, 2)
        form.addWidget(b_d1, 1, 3)

        btn_run = QtWidgets.QPushButton("Analizar Transiciones T0 → T1" if es else "Analyze T0 → T1 Transitions")
        btn_run.clicked.connect(self._on_run_clicked)
        form.addWidget(btn_run, 2, 0, 1, 4)
        root.addLayout(form)

        self._lbl_summary = QtWidgets.QLabel("—")
        self._lbl_summary.setStyleSheet(
            "background-color: #2D6A4F; color: #FFFFFF; font-weight: bold; padding: 8px; border-radius: 4px;"
        )
        root.addWidget(self._lbl_summary)

        tabs = QtWidgets.QTabWidget()
        self._tbl_net = QtWidgets.QTableWidget()
        self._tbl_trans = QtWidgets.QTableWidget()
        tabs.addTab(self._tbl_net, "Cambio Neto (Δ Cobertura y Δ Área)" if es else "Net Change (Δ Cover & Δ Area)")
        tabs.addTab(self._tbl_trans, "Matriz de Transición (%)" if es else "Transition Matrix (%)")
        root.addWidget(tabs, 1)

        bottom = QtWidgets.QHBoxLayout()
        self._btn_ods = QtWidgets.QPushButton("Exportar LibreOffice Calc (.ods)" if es else "Export LibreOffice Calc (.ods)")
        self._btn_ods.setEnabled(False)
        self._btn_ods.clicked.connect(self._on_export_ods)

        self._btn_csv = QtWidgets.QPushButton("Exportar CSV para R" if es else "Export CSV for R")
        self._btn_csv.setEnabled(False)
        self._btn_csv.clicked.connect(self._on_export_csv)

        btn_close = QtWidgets.QPushButton("Cerrar" if es else "Close")
        btn_close.clicked.connect(self.accept)

        bottom.addWidget(self._btn_ods)
        bottom.addWidget(self._btn_csv)
        bottom.addStretch(1)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    def run_timeseries_paths(self, path_t0: str | Path, path_t1: str | Path) -> TimeSeriesReport:
        self._txt_t0_path.setText(str(path_t0))
        self._txt_t1_path.setText(str(path_t1))
        anns0 = load_annotations_from_target(path_t0)
        anns1 = load_annotations_from_target(path_t1)
        rep = compare_time_series(
            anns0,
            anns1,
            self._catalog,
            t0_label=self._txt_t0_lbl.text().strip() or "T0",
            t1_label=self._txt_t1_lbl.text().strip() or "T1",
        )
        self._populate_report(rep)
        return rep

    def _populate_report(self, rep: TimeSeriesReport) -> None:
        self._report = rep
        es = get_language() == "es"
        self._lbl_summary.setText(
            f"Parcelas: {rep.paired_plots} ({rep.valid_paired_points} pts válidos)  |  "
            f"Persistencia exacta: {rep.persistence_pct:.1f}%  |  "
            f"Reclutamiento (Sustrato→Biota): {rep.colonization_recruitment_pct:.1f}%  |  "
            f"Mortalidad (Biota→Sustrato): {rep.mortality_loss_pct:.1f}%"
            if es
            else f"Plots: {rep.paired_plots} ({rep.valid_paired_points} valid pts)  |  "
            f"Exact persistence: {rep.persistence_pct:.1f}%  |  "
            f"Recruitment (Substrate→Biota): {rep.colonization_recruitment_pct:.1f}%  |  "
            f"Mortality (Biota→Substrate): {rep.mortality_loss_pct:.1f}%"
        )

        self._tbl_net.setRowCount(len(rep.net_changes))
        self._tbl_net.setColumnCount(7)
        self._tbl_net.setHorizontalHeaderLabels(
            [
                "Code",
                "Category",
                "Domain",
                f"% {rep.t0_label}",
                f"% {rep.t1_label}",
                "Δ Cover (%)",
                "Δ Area (cm²)",
            ]
        )
        stretch = qenum(QtWidgets.QHeaderView, "ResizeMode", "Stretch")
        self._tbl_net.horizontalHeader().setSectionResizeMode(1, stretch)
        for r, nc in enumerate(rep.net_changes):
            vals = [
                nc.code,
                nc.name,
                nc.domain.value.upper(),
                f"{nc.cover_t0_pct:.2f}%",
                f"{nc.cover_t1_pct:.2f}%",
                f"{nc.delta_cover_pct:+.2f}%",
                f"{nc.delta_area_cm2:+.2f}",
            ]
            for c, v in enumerate(vals):
                self._tbl_net.setItem(r, c, QtWidgets.QTableWidgetItem(v))

        m = len(rep.codes_ordered)
        self._tbl_trans.setRowCount(m)
        self._tbl_trans.setColumnCount(m)
        self._tbl_trans.setHorizontalHeaderLabels(rep.codes_ordered)
        self._tbl_trans.setVerticalHeaderLabels(rep.codes_ordered)
        for r in range(m):
            for c in range(m):
                cnt = rep.transition_counts[r][c]
                prb = rep.transition_probs_pct[r][c]
                self._tbl_trans.setItem(r, c, QtWidgets.QTableWidgetItem(f"{prb:.1f}% ({cnt})"))

        self._btn_ods.setEnabled(True)
        self._btn_csv.setEnabled(True)

    def _pick_file(self, target_edit: QtWidgets.QLineEdit) -> None:
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Select .cpc or .lquad.json", str(Path.home()), "Annotations (*.cpc *.json)"
        )
        if chosen:
            target_edit.setText(chosen)

    def _pick_dir(self, target_edit: QtWidgets.QLineEdit) -> None:
        chosen = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Folder", str(Path.home()))
        if chosen:
            target_edit.setText(chosen)

    def _on_run_clicked(self) -> None:
        p0 = self._txt_t0_path.text().strip()
        p1 = self._txt_t1_path.text().strip()
        if p0 and p1:
            self.run_timeseries_paths(p0, p1)

    def _on_export_ods(self) -> None:
        if self._report is None:
            return
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export Time-Series .ods", str(Path.home() / "transiciones_t0_t1.ods"), "LibreOffice Calc (*.ods)"
        )
        if chosen:
            out = export_timeseries_to_ods(self._report, chosen if chosen.endswith(".ods") else f"{chosen}.ods")
            open_in_libreoffice_calc(out)

    def _on_export_csv(self) -> None:
        if self._report is None:
            return
        chosen = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Output Folder", str(Path.home()))
        if chosen:
            export_timeseries_to_csv(self._report, chosen)
