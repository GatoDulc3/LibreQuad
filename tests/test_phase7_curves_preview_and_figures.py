"""Automated tests for Phase 7: Point & quadrat accumulation curves, StatsPreviewDialog, and 300 DPI PNG/TIFF/PDF figure export."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from librequad.core.exporters.figure_exporter import (
    choose_nice_scale_bar_cm,
    export_annotated_figure,
    render_annotated_quadrat_plate,
)
from librequad.core.models import (
    PointAnnotation,
    QuadratAnnotation,
    ShapeAnnotation,
    ShapeType,
)
from librequad.core.stats import (
    compute_point_accumulation_curve,
    compute_quadrat_accumulation_curve,
)
from librequad.core.templates import create_template_catalog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets
from librequad.ui.stats_preview import StatsPreviewDialog


def _pts(spec: list[tuple[str, int]]) -> list[PointAnnotation]:
    out: list[PointAnnotation] = []
    for code, n in spec:
        for _ in range(n):
            idx = len(out) + 1
            out.append(PointAnnotation(id=idx, label=str(idx), x_px=float(40 + idx * 15), y_px=120.0, code=code))
    return out


class TestPhase7CurvesAndFigures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_point_and_quadrat_accumulation_curves_monotonic_and_biotic_only(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")

        # 12 biotic points across 3 species + 10 SAND substrate + 4 SHAD excluded
        q1 = QuadratAnnotation(
            image_path="q1.jpg",
            image_width_px=800,
            image_height_px=600,
            points=_pts([("ULVA", 5), ("MYT", 4), ("BAL", 3), ("SAND", 10), ("SHAD", 4)]),
        )
        pt_curve = compute_point_accumulation_curve(q1, cat, permutations=40, seed=7)
        # Only the 12 BIOTIC points enter the accumulation effort axis!
        self.assertEqual(len(pt_curve), 12)
        self.assertAlmostEqual(pt_curve[0].mean_richness, 1.0, places=5)
        self.assertAlmostEqual(pt_curve[-1].mean_richness, 3.0, places=5)
        self.assertAlmostEqual(pt_curve[-1].sd_richness, 0.0, places=5)
        # Monotonically non-decreasing richness
        for i in range(len(pt_curve) - 1):
            self.assertLessEqual(pt_curve[i].mean_richness, pt_curve[i + 1].mean_richness + 1e-9)

        # Across-quadrat specaccum across 3 quadrats adding distinct species (total pooled S = 4)
        q2 = QuadratAnnotation("q2.jpg", 800, 600, points=_pts([("ULVA", 6), ("CORA", 4), ("HARD", 5)]))
        q3 = QuadratAnnotation("q3.jpg", 800, 600, points=_pts([("MYT", 5), ("CORA", 5)]))
        q_curve = compute_quadrat_accumulation_curve([q1, q2, q3], cat, permutations=30, seed=11)
        self.assertEqual(len(q_curve), 3)
        self.assertAlmostEqual(q_curve[-1].mean_richness, 4.0, places=5)
        self.assertAlmostEqual(q_curve[-1].sd_richness, 0.0, places=5)

    def test_publication_figure_exporter_png_tiff_pdf_with_scale_bar_and_legend(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        bar_cm, bar_px = choose_nice_scale_bar_cm(1000, pixels_per_cm=20.0)
        self.assertEqual(bar_cm, 10.0)
        self.assertEqual(bar_px, 200)

        ann = QuadratAnnotation(
            image_path="missing_demo.jpg",
            image_width_px=800,
            image_height_px=600,
            pixels_per_cm=20.0,
            points=_pts([("ULVA", 3), ("SAND", 2), ("TAPE", 1)]),
            shapes=[
                ShapeAnnotation(
                    id=1,
                    shape_type=ShapeType.POLYGON,
                    vertices_px=[(100.0, 200.0), (260.0, 200.0), (260.0, 320.0), (100.0, 320.0)],
                    code="MYT",
                )
            ],
        )

        no_leg = render_annotated_quadrat_plate(ann, cat, include_legend=False)
        with_leg = render_annotated_quadrat_plate(ann, cat, include_legend=True)
        self.assertEqual(no_leg.size, (800, 600))
        self.assertGreater(with_leg.size[0], 1100)  # Includes right-hand legend sidebar

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for ext in ("png", "tiff", "pdf"):
                out_f = export_annotated_figure(ann, cat, root / f"plate.{ext}", dpi=300.0)
                self.assertTrue(out_f.is_file())
                self.assertGreater(out_f.stat().st_size, 1000)

    def test_stats_preview_dialog_and_mainwindow_figure_export(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        q1 = QuadratAnnotation("a.jpg", 600, 400, points=_pts([("ULVA", 4), ("MYT", 3), ("SAND", 3)]))
        q2 = QuadratAnnotation("b.jpg", 600, 400, points=_pts([("BAL", 5), ("HARD", 5)]))

        dlg = StatsPreviewDialog(q1, [q1, q2], cat)
        try:
            self.assertEqual(dlg.batch_stats.quadrat_count, 2)
            self.assertEqual(dlg._tbl.columnCount(), 8)
            self.assertTrue(dlg._tbl.isSortingEnabled())
            self.assertIsNone(dlg._lbl_qaqc)
            self.assertIn("Hill q1", dlg._lbl_kpi.text())
            self.assertIn("Margalef", dlg._lbl_kpi.text())
            tsv = dlg.table_to_tsv()
            self.assertIn("ULVA", tsv)
            self.assertIn("\t", tsv)
            # Trigger paintEvent of AccumulationPlotWidget in offscreen mode
            pix = dlg.grab()
            self.assertGreater(pix.width(), 100)
        finally:
            dlg.close()

        # High-TWS quadrat triggers QA/QC critical banner
        q_high_tws = QuadratAnnotation("c.jpg", 600, 400, points=_pts([("ULVA", 5), ("SHAD", 5)]))
        dlg_warn = StatsPreviewDialog(q_high_tws, [q_high_tws], cat)
        try:
            self.assertIsNotNone(dlg_warn._lbl_qaqc)
            assert dlg_warn._lbl_qaqc is not None
            self.assertIn("20%", dlg_warn._lbl_qaqc.text())
        finally:
            dlg_warn.close()

        win = LibreQuadMainWindow()
        try:
            assert win.current_annotation is not None
            win.current_annotation.pixels_per_cm = 24.0
            with tempfile.TemporaryDirectory() as tmp:
                fig_path = win.export_figure_to(Path(tmp) / "demo_paper.png")
                self.assertTrue(fig_path.is_file())
                with Image.open(fig_path) as im:
                    self.assertGreater(im.width, 1200)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
