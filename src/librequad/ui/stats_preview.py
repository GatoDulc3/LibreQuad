"""In-app live 3-domain statistical summary and species accumulation/stabilization curve viewer."""

from __future__ import annotations

from librequad.core.models import (
    EcologicalDomain,
    QuadratAnnotation,
    TaxonomyCatalog,
)
from librequad.core.stats import (
    AccumulationCurvePoint,
    BatchStats,
    analyze_batch,
    compute_point_accumulation_curve,
    compute_quadrat_accumulation_curve,
)
from librequad.i18n import get_language, tr
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, Signal, qenum


class AccumulationPlotWidget(QtWidgets.QWidget):
    """Native anti-aliased QPainter scientific plot for S(n) and H'(n) +/- SD accumulation curves."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 320)
        self._curve: list[AccumulationCurvePoint] = []
        self._metric: str = "richness"  # "richness" | "shannon"
        self._x_label: str = "Puntos bióticos (n)"
        self._y_label: str = "Riqueza acumulada (S ± DE)"

    def set_curve_data(
        self,
        curve: list[AccumulationCurvePoint],
        *,
        metric: str = "richness",
        x_label: str = "",
        y_label: str = "",
    ) -> None:
        self._curve = list(curve)
        self._metric = metric
        if x_label:
            self._x_label = x_label
        if y_label:
            self._y_label = y_label
        self.update()

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"), True)

        w = self.width()
        h = self.height()
        painter.fillRect(0, 0, w, h, QtGui.QColor("#141922"))

        ml, mr, mt, mb = 64, 24, 24, 48
        pw = max(40, w - ml - mr)
        ph = max(40, h - mt - mb)

        axis_pen = QtGui.QPen(QtGui.QColor("#8B949E"), 1.3)
        grid_pen = QtGui.QPen(QtGui.QColor(139, 148, 158, 45), 1.0)
        text_pen = QtGui.QPen(QtGui.QColor("#E6EDF3"), 1.0)

        if not self._curve:
            painter.setPen(text_pen)
            msg = (
                "Asigna puntos bióticos para visualizar la curva de acumulación / estabilización."
                if get_language() == "es"
                else "Assign biotic points to display the accumulation / stabilization curve."
            )
            painter.drawText(
                QtCore.QRect(ml, mt, pw, ph),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                msg,
            )
            painter.end()
            return

        xs = [pt.effort for pt in self._curve]
        if self._metric == "shannon":
            means = [pt.mean_shannon_ln for pt in self._curve]
            sds = [pt.sd_shannon_ln for pt in self._curve]
        else:
            means = [pt.mean_richness for pt in self._curve]
            sds = [pt.sd_richness for pt in self._curve]

        x_min = 1.0
        x_max = float(max(max(xs), 2))
        y_max = max((m + s for m, s in zip(means, sds)), default=1.0)
        y_max = max(y_max * 1.12, 1.0)

        def _map_pt(xv: float, yv: float) -> QtCore.QPointF:
            nx = (xv - x_min) / max(x_max - x_min, 1.0)
            ny = yv / y_max
            return QtCore.QPointF(ml + nx * pw, mt + ph - ny * ph)

        # Horizontal & vertical grid ticks
        font = QtGui.QFont("Sans Serif", 9)
        painter.setFont(font)
        for tick_i in range(5):
            yv = y_max * (tick_i / 4.0)
            py = mt + ph - (tick_i / 4.0) * ph
            painter.setPen(grid_pen)
            painter.drawLine(int(ml), int(py), int(ml + pw), int(py))
            painter.setPen(text_pen)
            lbl = f"{yv:.2f}" if self._metric == "shannon" else f"{yv:.1f}"
            painter.drawText(
                QtCore.QRect(4, int(py) - 10, ml - 10, 20),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignRight")
                | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
                lbl,
            )

        x_ticks = min(len(xs), 6)
        for ti in range(x_ticks):
            idx = int(round(ti * (len(xs) - 1) / max(1, x_ticks - 1)))
            xv = float(xs[idx])
            pt_mapped = _map_pt(xv, 0.0)
            painter.setPen(grid_pen)
            painter.drawLine(int(pt_mapped.x()), mt, int(pt_mapped.x()), mt + ph)
            painter.setPen(text_pen)
            painter.drawText(
                QtCore.QRect(int(pt_mapped.x()) - 22, mt + ph + 4, 44, 18),
                qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
                str(int(xv)),
            )

        # Confidence ribbon (mean +/- SD)
        if len(self._curve) >= 2:
            ribbon = QtGui.QPolygonF()
            for x_val, m_val, s_val in zip(xs, means, sds):
                ribbon.append(_map_pt(float(x_val), min(y_max, m_val + s_val)))
            for x_val, m_val, s_val in reversed(list(zip(xs, means, sds))):
                ribbon.append(_map_pt(float(x_val), max(0.0, m_val - s_val)))
            painter.setPen(qenum(QtCore.Qt, "PenStyle", "NoPen"))
            painter.setBrush(QtGui.QBrush(QtGui.QColor(0, 245, 212, 55)))
            painter.drawPolygon(ribbon)

        # Mean curve polyline + vertices
        curve_pen = QtGui.QPen(QtGui.QColor("#00F5D4"), 2.4)
        painter.setPen(curve_pen)
        pts_screen = [_map_pt(float(xv), mv) for xv, mv in zip(xs, means)]
        for i in range(len(pts_screen) - 1):
            painter.drawLine(pts_screen[i], pts_screen[i + 1])

        painter.setBrush(QtGui.QBrush(QtGui.QColor("#00E5FF")))
        if len(pts_screen) <= 40:
            for sp in pts_screen:
                painter.drawEllipse(sp, 3.0, 3.0)

        # Axes & Titles
        painter.setPen(axis_pen)
        painter.drawLine(ml, mt, ml, mt + ph)
        painter.drawLine(ml, mt + ph, ml + pw, mt + ph)

        bold_font = QtGui.QFont("Sans Serif", 9)
        bold_font.setBold(True)
        painter.setFont(bold_font)
        painter.setPen(text_pen)
        painter.drawText(
            QtCore.QRect(ml, h - 22, pw, 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignCenter"),
            self._x_label,
        )
        painter.drawText(
            QtCore.QRect(ml, 4, pw, 18),
            qenum(QtCore.Qt, "AlignmentFlag", "AlignLeft")
            | qenum(QtCore.Qt, "AlignmentFlag", "AlignVCenter"),
            self._y_label,
        )
        painter.end()


class _NumericTableItem(QtWidgets.QTableWidgetItem):
    """Table item that sorts numerically by `sort_value` when provided."""

    def __init__(self, text: str, sort_value: float | None = None) -> None:
        super().__init__(text)
        self._sort_value = sort_value

    def __lt__(self, other: QtWidgets.QTableWidgetItem) -> bool:
        if isinstance(other, _NumericTableItem) and self._sort_value is not None and other._sort_value is not None:
            return self._sort_value < other._sort_value
        return super().__lt__(other)


class StatsPreviewDialog(QtWidgets.QDialog):
    """Modal/non-modal live 3-Domain summary table and species stabilization curve dialog."""

    exportOdsRequested = Signal()
    exportXlsxRequested = Signal()
    exportRRequested = Signal()
    exportFigureRequested = Signal()
    multivariateRequested = Signal()

    def __init__(
        self,
        active_annotation: QuadratAnnotation,
        batch_annotations: list[QuadratAnnotation],
        catalog: TaxonomyCatalog,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._active_ann = active_annotation
        self._batch_anns = batch_annotations if batch_annotations else [active_annotation]
        self._catalog = catalog
        self._batch_stats: BatchStats = analyze_batch(self._batch_anns, catalog)

        es = get_language() == "es"
        self.setWindowTitle(
            "Resumen Estadístico (3 Dominios) y Curva de Acumulación"
            if es
            else "3-Domain Statistical Summary & Accumulation Curve"
        )
        self.resize(900, 600)
        self._build_ui()
        self._refresh_curve()

    @property
    def batch_stats(self) -> BatchStats:
        return self._batch_stats

    def _build_ui(self) -> None:
        es = get_language() == "es"
        root = QtWidgets.QVBoxLayout(self)

        # Headline KPI banner (3-Domain cover + full biotic biodiversity suite)
        bs = self._batch_stats
        j_str = f"{bs.pooled_pielou_j:.3f}" if bs.pooled_pielou_j is not None else "N/A"
        kpi_text = (
            f"Cuadrantes: {bs.quadrat_count}   |   "
            f"Biota Media: {bs.mean_biotic_valid_pct:.1f}%   |   "
            f"Sustrato Libre: {bs.mean_substrate_valid_pct:.1f}%   |   "
            f"TWS: {bs.mean_tws_total_pct:.1f}%\n"
            f"S = {bs.pooled_richness_s}   |   "
            f"H'(ln) = {bs.pooled_shannon_ln:.3f}   |   "
            f"1-D = {bs.pooled_simpson_1_minus_d:.3f}   |   "
            f"J' = {j_str}   |   "
            f"Hill q1 = {bs.pooled_hill_q1:.2f}   |   "
            f"Hill q2 = {bs.pooled_hill_q2:.2f}   |   "
            f"Berger-Parker d = {bs.pooled_berger_parker_d:.3f}   |   "
            f"Margalef D_Mg = {bs.pooled_margalef_dmg:.3f}"
            if es
            else f"Quadrats: {bs.quadrat_count}   |   "
            f"Mean Biota: {bs.mean_biotic_valid_pct:.1f}%   |   "
            f"Free Substrate: {bs.mean_substrate_valid_pct:.1f}%   |   "
            f"TWS: {bs.mean_tws_total_pct:.1f}%\n"
            f"S = {bs.pooled_richness_s}   |   "
            f"H'(ln) = {bs.pooled_shannon_ln:.3f}   |   "
            f"1-D = {bs.pooled_simpson_1_minus_d:.3f}   |   "
            f"J' = {j_str}   |   "
            f"Hill q1 = {bs.pooled_hill_q1:.2f}   |   "
            f"Hill q2 = {bs.pooled_hill_q2:.2f}   |   "
            f"Berger-Parker d = {bs.pooled_berger_parker_d:.3f}   |   "
            f"Margalef D_Mg = {bs.pooled_margalef_dmg:.3f}"
        )
        self._lbl_kpi = QtWidgets.QLabel(kpi_text)
        self._lbl_kpi.setWordWrap(True)
        self._lbl_kpi.setStyleSheet(
            "background-color: #1D3557; color: #FFFFFF; font-weight: bold; padding: 8px; border-radius: 4px;"
        )
        root.addWidget(self._lbl_kpi)

        # Optional QA/QC TWS warning banner (>10% yellow, >20% red)
        tws_crit = [q for q in bs.quadrat_stats if q.excluded_tws_total_pct > 20.0]
        tws_warn = [q for q in bs.quadrat_stats if 10.0 < q.excluded_tws_total_pct <= 20.0]
        self._lbl_qaqc: QtWidgets.QLabel | None = None
        if tws_crit or tws_warn:
            flagged = tws_crit if tws_crit else tws_warn
            names_str = ", ".join(f"{q.quadrat_id} ({q.excluded_tws_total_pct:.1f}%)" for q in flagged[:5])
            if len(flagged) > 5:
                names_str += f" (+{len(flagged) - 5})"
            if tws_crit:
                q_msg = (
                    f"QA/QC Crítico — TWS > 20% en {len(tws_crit)} cuadrante(s): {names_str}"
                    if es
                    else f"QA/QC Critical — TWS > 20% in {len(tws_crit)} quadrat(s): {names_str}"
                )
                q_style = "background-color: #F8D7DA; color: #721C24; font-weight: bold; padding: 6px 8px; border-radius: 4px;"
            else:
                q_msg = (
                    f"QA/QC Aviso — TWS entre 10% y 20% en {len(tws_warn)} cuadrante(s): {names_str}"
                    if es
                    else f"QA/QC Warning — TWS between 10% and 20% in {len(tws_warn)} quadrat(s): {names_str}"
                )
                q_style = "background-color: #FFF3CD; color: #856404; font-weight: bold; padding: 6px 8px; border-radius: 4px;"
            self._lbl_qaqc = QtWidgets.QLabel(q_msg)
            self._lbl_qaqc.setWordWrap(True)
            self._lbl_qaqc.setStyleSheet(q_style)
            root.addWidget(self._lbl_qaqc)

        tabs = QtWidgets.QTabWidget()

        # Tab 1: 3-Domain Summary Table (read-only, sortable, with Freq. Occ. %)
        tbl = QtWidgets.QTableWidget(0, 8)
        self._tbl = tbl
        tbl.setEditTriggers(qenum(QtWidgets.QAbstractItemView, "EditTrigger", "NoEditTriggers"))
        tbl.setAlternatingRowColors(True)
        tbl.setHorizontalHeaderLabels(
            [
                "Código" if es else "Code",
                "Categoría / Especie" if es else "Category / Species",
                "Dominio" if es else "Domain",
                "Puntos" if es else "Points",
                "Media % Fondo" if es else "Mean % Bottom",
                "DE (SD)",
                "Frec. Ocurrencia %" if es else "Freq. Occ. %",
                "Media % Biótico" if es else "Mean % Biotic",
            ]
        )
        stretch = qenum(QtWidgets.QHeaderView, "ResizeMode", "Stretch")
        tbl.horizontalHeader().setSectionResizeMode(1, stretch)

        active_rows = [
            s
            for s in bs.subcategory_summaries
            if s.total_count > 0 or s.domain == EcologicalDomain.SUBSTRATE
        ]
        for row_s in active_rows:
            r = tbl.rowCount()
            tbl.insertRow(r)
            dom_txt = (
                "BIOTA"
                if row_s.domain == EcologicalDomain.BIOTIC
                else ("SUSTRATO" if es else "SUBSTRATE")
                if row_s.domain == EcologicalDomain.SUBSTRATE
                else "TWS"
            )
            items = [
                _NumericTableItem(row_s.code),
                _NumericTableItem(row_s.name),
                _NumericTableItem(dom_txt),
                _NumericTableItem(str(row_s.total_count), float(row_s.total_count)),
                _NumericTableItem(
                    f"{row_s.mean_valid_pct:.2f}%" if row_s.domain != EcologicalDomain.EXCLUDED else "—",
                    row_s.mean_valid_pct if row_s.domain != EcologicalDomain.EXCLUDED else -1.0,
                ),
                _NumericTableItem(
                    f"{row_s.sd_valid_pct:.2f}" if row_s.domain != EcologicalDomain.EXCLUDED else "—",
                    row_s.sd_valid_pct if row_s.domain != EcologicalDomain.EXCLUDED else -1.0,
                ),
                _NumericTableItem(f"{row_s.freq_occ_pct:.1f}%", row_s.freq_occ_pct),
                _NumericTableItem(
                    f"{row_s.mean_biotic_pct:.2f}%" if row_s.domain == EcologicalDomain.BIOTIC else "—",
                    row_s.mean_biotic_pct if row_s.domain == EcologicalDomain.BIOTIC else -1.0,
                ),
            ]
            for c_idx, item in enumerate(items):
                tbl.setItem(r, c_idx, item)
        tbl.setSortingEnabled(True)

        tabs.addTab(tbl, "Tabla de 3 Dominios" if es else "3-Domain Summary Table")

        # Tab 2: Accumulation / Stabilization Plot
        curve_page = QtWidgets.QWidget()
        c_lay = QtWidgets.QVBoxLayout(curve_page)
        ctrl_bar = QtWidgets.QHBoxLayout()

        self._cmb_scope = QtWidgets.QComboBox()
        self._cmb_scope.addItem(
            "Estabilización por Puntos (Cuadrante actual)" if es else "Point Stabilization (Active Quadrat)",
            "points",
        )
        if len(self._batch_anns) >= 2:
            self._cmb_scope.addItem(
                f"{'Acumulación por Cuadrantes (Lote N=' if es else 'Quadrat Accumulation (Batch N='}{len(self._batch_anns)})",
                "quadrats",
            )
        self._cmb_scope.currentIndexChanged.connect(self._refresh_curve)

        self._cmb_metric = QtWidgets.QComboBox()
        self._cmb_metric.addItem("Riqueza de especies vivas (S ± DE)" if es else "Living Species Richness (S ± SD)", "richness")
        self._cmb_metric.addItem("Diversidad Shannon-Wiener (H' ln ± DE)" if es else "Shannon-Wiener Diversity (H' ln ± SD)", "shannon")
        self._cmb_metric.currentIndexChanged.connect(self._refresh_curve)

        ctrl_bar.addWidget(self._cmb_scope, 1)
        ctrl_bar.addWidget(self._cmb_metric, 1)
        c_lay.addLayout(ctrl_bar)

        self._plot = AccumulationPlotWidget(curve_page)
        c_lay.addWidget(self._plot, 1)
        tabs.addTab(
            curve_page,
            "Curva de Acumulación / Estabilización" if es else "Accumulation / Stabilization Curve",
        )

        root.addWidget(tabs, 1)

        # Quick action buttons
        btns = QtWidgets.QHBoxLayout()
        b_ods = QtWidgets.QPushButton("Exportar Calc (.ods)" if es else "Export Calc (.ods)")
        b_ods.clicked.connect(self.exportOdsRequested.emit)
        b_xlsx = QtWidgets.QPushButton("Exportar Excel (.xlsx)" if es else "Export Excel (.xlsx)")
        b_xlsx.clicked.connect(self.exportXlsxRequested.emit)
        b_r = QtWidgets.QPushButton("Matrices R (vegan)" if es else "R Matrices (vegan)")
        b_r.clicked.connect(self.exportRRequested.emit)
        b_fig = QtWidgets.QPushButton("Lámina PNG/TIFF/PDF" if es else "Figure PNG/TIFF/PDF")
        b_fig.clicked.connect(self.exportFigureRequested.emit)
        b_mv = QtWidgets.QPushButton(tr("stats.open_multivariate"))
        b_mv.clicked.connect(self._on_multivariate_clicked)
        b_copy = QtWidgets.QPushButton("Copiar TSV" if es else "Copy TSV")
        b_copy.clicked.connect(self.copy_table_to_clipboard)
        b_close = QtWidgets.QPushButton("Cerrar" if es else "Close")
        b_close.setDefault(True)
        b_close.clicked.connect(self.accept)

        btns.addWidget(b_ods)
        btns.addWidget(b_xlsx)
        btns.addWidget(b_r)
        btns.addWidget(b_fig)
        btns.addWidget(b_mv)
        btns.addWidget(b_copy)
        btns.addStretch(1)
        btns.addWidget(b_close)
        root.addLayout(btns)

    def table_to_tsv(self) -> str:
        """Serialize the 3-Domain summary table to tab-separated text for clipboard/R/reports."""
        headers = [
            self._tbl.horizontalHeaderItem(c).text() if self._tbl.horizontalHeaderItem(c) else ""
            for c in range(self._tbl.columnCount())
        ]
        lines = ["\t".join(headers)]
        for r in range(self._tbl.rowCount()):
            row_vals = [
                self._tbl.item(r, c).text() if self._tbl.item(r, c) else ""
                for c in range(self._tbl.columnCount())
            ]
            lines.append("\t".join(row_vals))
        return "\n".join(lines)

    def copy_table_to_clipboard(self) -> None:
        cb = QtWidgets.QApplication.clipboard()
        if cb is not None:
            cb.setText(self.table_to_tsv())

    def _on_multivariate_clicked(self) -> None:
        self.accept()
        self.multivariateRequested.emit()

    def _refresh_curve(self) -> None:
        es = get_language() == "es"
        scope = str(self._cmb_scope.currentData())
        metric = str(self._cmb_metric.currentData())

        if scope == "quadrats":
            curve = compute_quadrat_accumulation_curve(self._batch_anns, self._catalog)
            x_lbl = "Número de Fotocuadrantes (k)" if es else "Number of Photoquadrats (k)"
        else:
            curve = compute_point_accumulation_curve(self._active_ann, self._catalog)
            x_lbl = "Puntos Bióticos Muestreados (n)" if es else "Sampled Biotic Points (n)"

        y_lbl = (
            ("Shannon-Wiener H'(ln) ± DE" if es else "Shannon-Wiener H'(ln) ± SD")
            if metric == "shannon"
            else ("Riqueza de Especies Vivas (S ± DE)" if es else "Living Species Richness (S ± SD)")
        )
        self._plot.set_curve_data(curve, metric=metric, x_label=x_lbl, y_label=y_lbl)
