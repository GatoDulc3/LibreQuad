"""Interactive Local AI Assistant dialog: patch classifier training, batch suggestion preview, and 1-click colony segmentation."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from librequad.core.models import QuadratAnnotation, TaxonomyCatalog
from librequad.i18n import get_language
from librequad.plugins.ai_assistant import (
    LocalBenthicAIAssistant,
    detect_ai_extras,
)
from librequad.plugins.base import TrainingSummary
from librequad.ui.qt_compat import (
    QtCore,
    QtWidgets,
    Signal,
    qenum,
)


class AIAssistantDialog(QtWidgets.QDialog):
    """Bilingual control center for the optional Local Benthic AI Assistant."""

    autoFillRequested = Signal(float, bool)  # min_confidence, overwrite_existing
    activateClickSegmentRequested = Signal(float, int)  # tolerance, max_radius_px

    def __init__(
        self,
        assistant: LocalBenthicAIAssistant,
        active_annotation: QuadratAnnotation | None,
        active_rgb: np.ndarray | None,
        batch_provider: Callable[[], list[tuple[QuadratAnnotation, np.ndarray]]],
        taxonomy: TaxonomyCatalog,
        *,
        initial_tolerance: float = 30.0,
        initial_max_radius: int = 260,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._assistant = assistant
        self._active_ann = active_annotation
        self._active_rgb = active_rgb
        self._batch_provider = batch_provider
        self._taxonomy = taxonomy
        self._last_summary: TrainingSummary | None = None

        es = get_language() == "es"
        self.setWindowTitle(
            "Asistente Local de IA — Clasificación de Puntos y Colonias 1-Clic"
            if es
            else "Local AI Assistant — Point Classifier & 1-Click Colony Tracer"
        )
        self.resize(820, 580)
        self._build_ui(initial_tolerance=initial_tolerance, initial_max_radius=initial_max_radius)
        self._refresh_status_and_preview()

    def _build_ui(self, *, initial_tolerance: float, initial_max_radius: int) -> None:
        es = get_language() == "es"
        root = QtWidgets.QVBoxLayout(self)

        # 1. Backend & [ai] extras status banner
        extras = detect_ai_extras()
        sk_tag = "OK" if extras["scikit_learn"] else ("No instalado (usa NumPy kNN)" if es else "Not installed (NumPy kNN active)")
        ox_tag = "OK" if extras["onnxruntime"] else ("Opcional no instalado" if es else "Optional not installed")
        self._lbl_backend = QtWidgets.QLabel()
        self._lbl_backend.setWordWrap(True)
        self._lbl_backend.setStyleSheet(
            "background-color: #16202A; color: #E6EDF3; padding: 8px; border: 1px solid #30363D; border-radius: 4px;"
        )
        self._extras_text = f"scikit-learn: {sk_tag}  |  onnxruntime: {ox_tag}"
        root.addWidget(self._lbl_backend)

        # 2. Training & Model Persistence Group
        grp_train = QtWidgets.QGroupBox(
            "1. Entrenamiento Local sobre tus Propios Cuadrantes (.cpc / .lquad.json)"
            if es
            else "1. Local Classifier Training on Your Own Quadrats (.cpc / .lquad.json)"
        )
        lay_train = QtWidgets.QVBoxLayout(grp_train)

        row_train_btns = QtWidgets.QHBoxLayout()
        self._btn_train_current = QtWidgets.QPushButton(
            "Entrenar con cuadrante actual" if es else "Train on Active Quadrat"
        )
        self._btn_train_current.clicked.connect(self.train_on_active_quadrat)

        self._btn_train_batch = QtWidgets.QPushButton(
            "Entrenar con lote/carpeta abierta" if es else "Train on Open Batch Folder"
        )
        self._btn_train_batch.clicked.connect(self.train_on_batch)

        self._btn_save_model = QtWidgets.QPushButton(
            "Guardar modelo (.lqai.json)..." if es else "Save Model (.lqai.json)..."
        )
        self._btn_save_model.clicked.connect(self.prompt_save_model)

        self._btn_load_model = QtWidgets.QPushButton(
            "Cargar modelo..." if es else "Load Model..."
        )
        self._btn_load_model.clicked.connect(self.prompt_load_model)

        for b in (self._btn_train_current, self._btn_train_batch, self._btn_save_model, self._btn_load_model):
            row_train_btns.addWidget(b)
        lay_train.addLayout(row_train_btns)

        self._lbl_train_summary = QtWidgets.QLabel()
        lay_train.addWidget(self._lbl_train_summary)
        root.addWidget(grp_train)

        # 3. Point Suggestions & Auto-Classification Group
        grp_pts = QtWidgets.QGroupBox(
            "2. Sugerencias y Clasificación Asistida de Puntos"
            if es
            else "2. Point Suggestions & Assisted Auto-Classification"
        )
        lay_pts = QtWidgets.QVBoxLayout(grp_pts)

        row_conf = QtWidgets.QHBoxLayout()
        row_conf.addWidget(
            QtWidgets.QLabel("Confianza mínima:" if es else "Minimum confidence:")
        )
        self._spn_conf = QtWidgets.QDoubleSpinBox()
        self._spn_conf.setRange(0.10, 0.99)
        self._spn_conf.setSingleStep(0.05)
        self._spn_conf.setDecimals(2)
        self._spn_conf.setValue(0.65)
        row_conf.addWidget(self._spn_conf)

        self._chk_overwrite = QtWidgets.QCheckBox(
            "Sobrescribir puntos ya asignados" if es else "Overwrite already assigned points"
        )
        self._chk_overwrite.setChecked(False)
        row_conf.addWidget(self._chk_overwrite)
        row_conf.addStretch(1)

        self._btn_autofill = QtWidgets.QPushButton(
            "Aplicar IA a puntos del cuadrante" if es else "Apply AI to Quadrat Points"
        )
        self._btn_autofill.clicked.connect(self._on_apply_autofill)
        row_conf.addWidget(self._btn_autofill)
        lay_pts.addLayout(row_conf)

        self._tbl_preview = QtWidgets.QTableWidget(0, 5)
        self._tbl_preview.setHorizontalHeaderLabels(
            ["Punto", "Actual", "Sugerencia IA", "Confianza", "2ª Opción"]
            if es
            else ["Point", "Current", "AI Suggestion", "Confidence", "Runner-up"]
        )
        self._tbl_preview.horizontalHeader().setStretchLastSection(True)
        self._tbl_preview.setEditTriggers(
            qenum(QtWidgets.QAbstractItemView, "EditTrigger", "NoEditTriggers")
        )
        lay_pts.addWidget(self._tbl_preview, 1)
        root.addWidget(grp_pts, 1)

        # 4. 1-Click Colony / Patch Boundary Tracer Group
        grp_seg = QtWidgets.QGroupBox(
            "3. Trazado Asistido de Colonias / Parches con 1 Clic (Área Planar)"
            if es
            else "3. 1-Click Assisted Colony / Patch Boundary Tracer (Planar Area)"
        )
        lay_seg = QtWidgets.QHBoxLayout(grp_seg)

        lay_seg.addWidget(QtWidgets.QLabel("Tolerancia espectral:" if es else "Spectral tolerance:"))
        self._spn_tol = QtWidgets.QDoubleSpinBox()
        self._spn_tol.setRange(4.0, 120.0)
        self._spn_tol.setSingleStep(2.0)
        self._spn_tol.setDecimals(1)
        self._spn_tol.setValue(initial_tolerance)
        lay_seg.addWidget(self._spn_tol)

        lay_seg.addWidget(QtWidgets.QLabel("Radio máx. (px):" if es else "Max radius (px):"))
        self._spn_radius = QtWidgets.QSpinBox()
        self._spn_radius.setRange(30, 1000)
        self._spn_radius.setSingleStep(20)
        self._spn_radius.setValue(initial_max_radius)
        lay_seg.addWidget(self._spn_radius)
        lay_seg.addStretch(1)

        self._btn_start_seg = QtWidgets.QPushButton(
            "Activar Herramienta 1-Clic en el Lienzo" if es else "Activate 1-Click Tool on Canvas"
        )
        self._btn_start_seg.clicked.connect(self._on_activate_click_segment)
        lay_seg.addWidget(self._btn_start_seg)
        root.addWidget(grp_seg)

        # Bottom Close row
        row_close = QtWidgets.QHBoxLayout()
        row_close.addStretch(1)
        btn_close = QtWidgets.QPushButton("Cerrar" if es else "Close")
        btn_close.clicked.connect(self.reject)
        row_close.addWidget(btn_close)
        root.addLayout(row_close)

    def train_on_active_quadrat(self) -> TrainingSummary | None:
        if self._active_ann is None or self._active_rgb is None:
            return None
        summary = self._assistant.train_from_quadrats([(self._active_ann, self._active_rgb)])
        self._last_summary = summary
        self._refresh_status_and_preview()
        return summary

    def train_on_batch(self) -> TrainingSummary | None:
        pairs = self._batch_provider()
        if not pairs:
            return None
        summary = self._assistant.train_from_quadrats(pairs)
        self._last_summary = summary
        self._refresh_status_and_preview()
        return summary

    def prompt_save_model(self) -> None:
        if not self._assistant.is_trained:
            return
        es = get_language() == "es"
        chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Guardar Modelo IA Local (.lqai.json)" if es else "Save Local AI Model (.lqai.json)",
            str(Path.home() / "clasificador_bentonico.lqai.json"),
            "LibreQuad AI Model (*.lqai.json *.json)",
        )
        if chosen:
            target = chosen if chosen.lower().endswith(".json") else f"{chosen}.lqai.json"
            self._assistant.save_model(target)

    def prompt_load_model(self) -> None:
        es = get_language() == "es"
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Cargar Modelo IA Local (.lqai.json)" if es else "Load Local AI Model (.lqai.json)",
            str(Path.home()),
            "LibreQuad AI Model (*.lqai.json *.json);;All Files (*)",
        )
        if chosen:
            self._assistant.load_model(chosen)
            self._refresh_status_and_preview()

    def _on_apply_autofill(self) -> None:
        if not self._assistant.is_trained:
            return
        self.autoFillRequested.emit(
            float(self._spn_conf.value()),
            bool(self._chk_overwrite.isChecked()),
        )
        self._refresh_status_and_preview()

    def _on_activate_click_segment(self) -> None:
        self.activateClickSegmentRequested.emit(
            float(self._spn_tol.value()),
            int(self._spn_radius.value()),
        )
        self.accept()

    def _refresh_status_and_preview(self) -> None:
        es = get_language() == "es"
        hdr = "Motor activo" if es else "Active backend"
        self._lbl_backend.setText(
            f"<b>{hdr}:</b> {self._assistant.backend_name} &nbsp;&nbsp;|&nbsp;&nbsp; {self._extras_text}"
        )

        self._btn_save_model.setEnabled(self._assistant.is_trained)
        self._btn_autofill.setEnabled(self._assistant.is_trained and self._active_ann is not None)

        if self._last_summary is not None:
            s = self._last_summary
            acc_pct = s.leave_one_out_accuracy * 100.0
            self._lbl_train_summary.setText(
                f"Muestras entrenadas: {s.sample_count} | Categorías ({s.class_count}): {', '.join(s.classes)} | "
                f"Validación cruzada LOO: {acc_pct:.1f}%"
                if es
                else f"Trained samples: {s.sample_count} | Classes ({s.class_count}): {', '.join(s.classes)} | "
                f"LOO cross-validation: {acc_pct:.1f}%"
            )
        elif self._assistant.is_trained:
            self._lbl_train_summary.setText(
                "Modelo cargado y listo para clasificar puntos."
                if es
                else "Model loaded and ready to classify points."
            )
        else:
            self._lbl_train_summary.setText(
                "Modelo aún no entrenado (requiere al menos 2 puntos anotados). El trazador de colonias 1-Clic funciona sin entrenamiento."
                if es
                else "Classifier not trained yet (needs ≥2 annotated points). The 1-Click Colony Tracer works immediately without training."
            )

        self._tbl_preview.setRowCount(0)
        if not self._assistant.is_trained or self._active_ann is None or self._active_rgb is None:
            return
        if not self._active_ann.points:
            return

        suggestions = self._assistant.suggest_point_codes(self._active_rgb, self._active_ann.points)
        self._tbl_preview.setRowCount(len(suggestions))
        for r, (pt, sug) in enumerate(zip(self._active_ann.points, suggestions)):
            sub = self._taxonomy.get_subcategory(sug.suggested_code)
            sug_label = f"{sug.suggested_code} ({sub.name})" if sub is not None else sug.suggested_code
            vals = [
                pt.label,
                pt.code or "—",
                sug_label,
                f"{sug.confidence * 100.0:.1f}%",
                sug.runner_up_code or "—",
            ]
            for c, txt in enumerate(vals):
                self._tbl_preview.setItem(r, c, QtWidgets.QTableWidgetItem(txt))
