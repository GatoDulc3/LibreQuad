"""Automated tests for Phase 8: Multi-level Cohen's Kappa QA/QC, T0 -> T1 permanent quadrat transitions, .ods/CSV exports, and Qt dialogs."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from librequad.core.models import (
    ActiveBounds,
    PointAnnotation,
    QuadratAnnotation,
    QuadratTracking,
    ShapeAnnotation,
    ShapeType,
)
from librequad.core.native_io import write_native_quadrat
from librequad.core.qaqc_timeseries import (
    compare_observers,
    compare_time_series,
    export_qaqc_to_csv,
    export_qaqc_to_ods,
    export_timeseries_to_csv,
    export_timeseries_to_ods,
)
from librequad.core.templates import create_template_catalog
from librequad.ui.dialogs.lab_dialogs import InterObserverDialog, TimeSeriesDialog
from librequad.ui.qt_compat import QtWidgets


class TestPhase8QaQcAndTimeSeries(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_inter_observer_cohen_kappa_species_major_and_3domains(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")

        # 10 paired points:
        # 4 ULVA==ULVA, 4 SAND==SAND, 1 ULVA vs PYRO, 1 PYRO vs ULVA (both ULVA and PYRO are in major group MAF!)
        obs1_codes = ["ULVA"] * 4 + ["SAND"] * 4 + ["ULVA", "PYRO"]
        obs2_codes = ["ULVA"] * 4 + ["SAND"] * 4 + ["PYRO", "ULVA"]

        a1 = QuadratAnnotation(
            image_path="q01.jpg",
            image_width_px=1000,
            image_height_px=1000,
            points=[
                PointAnnotation(id=i + 1, label=str(i + 1), x_px=float(50 + i * 80), y_px=200.0, code=c)
                for i, c in enumerate(obs1_codes)
            ],
        )
        a2 = QuadratAnnotation(
            image_path="q01.jpg",
            image_width_px=1000,
            image_height_px=1000,
            points=[
                PointAnnotation(id=i + 1, label=str(i + 1), x_px=float(50 + i * 80), y_px=200.0, code=c)
                for i, c in enumerate(obs2_codes)
            ],
        )

        rep = compare_observers([a1], [a2], cat, obs1_name="Ana", obs2_name="Bruno")
        self.assertEqual(rep.total_paired_points, 10)
        self.assertEqual(rep.exact_agreements, 8)
        self.assertAlmostEqual(rep.overall_agreement_pct, 80.0)
        # Analytical Kappa: Po=0.80, Pe = 0.5^2 + 0.1^2 + 0.4^2 = 0.42 -> (0.80-0.42)/(1-0.42) = 0.38/0.58
        self.assertAlmostEqual(rep.cohen_kappa_species, 0.38 / 0.58, places=6)
        # Major group & 3-domain Kappa must both be 1.0 because ULVA and PYRO share major group MAF (BIOTIC)
        self.assertAlmostEqual(rep.cohen_kappa_major, 1.0, places=6)
        self.assertAlmostEqual(rep.cohen_kappa_domain, 1.0, places=6)
        self.assertEqual(len(rep.discrepancies), 2)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ods = export_qaqc_to_ods(rep, root / "kappa.ods")
            csvs = export_qaqc_to_csv(rep, root / "csv")
            self.assertTrue(ods.is_file())
            self.assertTrue(csvs["confusion_matrix"].is_file())
            self.assertTrue(csvs["discrepancies"].is_file())

    def test_permanent_quadrat_timeseries_transitions_across_resolutions_and_dialogs(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")

        # T0 shot at 1000x1000 (10 px/cm), T1 shot at 2000x2000 (20 px/cm) on permanent plot LC-P01
        t0_codes = ["MYT", "MYT", "MYT", "MYT", "HARD", "HARD", "HARD", "HARD", "TAPE", "TAPE"]
        t1_codes = ["MYT", "MYT", "HARD", "HARD", "ULVA", "ULVA", "ULVA", "HARD", "TAPE", "TAPE"]

        q_t0 = QuadratAnnotation(
            image_path="p01_2025.jpg",
            image_width_px=1000,
            image_height_px=1000,
            active_bounds=ActiveBounds(0.0, 0.0, 1000.0, 1000.0),
            pixels_per_cm=10.0,
            points=[
                PointAnnotation(id=i + 1, label=str(i + 1), x_px=float(50 + i * 90), y_px=500.0, code=c)
                for i, c in enumerate(t0_codes)
            ],
            shapes=[
                ShapeAnnotation(
                    id=1,
                    shape_type=ShapeType.POLYGON,
                    vertices_px=[(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)],  # 10x10 cm = 100 cm²
                    code="MYT",
                )
            ],
            tracking=QuadratTracking(permanent_plot_id="LC-P01", campaign_timepoint="2025"),
        )

        q_t1 = QuadratAnnotation(
            image_path="p01_2026.jpg",
            image_width_px=2000,
            image_height_px=2000,
            active_bounds=ActiveBounds(0.0, 0.0, 2000.0, 2000.0),
            pixels_per_cm=20.0,
            points=[
                PointAnnotation(id=i + 1, label=str(i + 1), x_px=float(100 + i * 180), y_px=1000.0, code=c)
                for i, c in enumerate(t1_codes)
            ],
            shapes=[
                ShapeAnnotation(
                    id=1,
                    shape_type=ShapeType.POLYGON,
                    vertices_px=[(0.0, 0.0), (200.0, 0.0), (200.0, 100.0), (0.0, 100.0)],  # 10x5 cm = 50 cm²
                    code="MYT",
                )
            ],
            tracking=QuadratTracking(permanent_plot_id="LC-P01", campaign_timepoint="2026"),
        )

        ts = compare_time_series([q_t0], [q_t1], cat, t0_label="2025", t1_label="2026")
        self.assertEqual(ts.valid_paired_points, 8)  # 2 TAPE points excluded
        self.assertEqual(ts.persisting_points, 3)  # 2 MYT->MYT + 1 HARD->HARD
        self.assertAlmostEqual(ts.persistence_pct, 37.5)
        self.assertAlmostEqual(ts.colonization_recruitment_pct, 37.5)  # 3 HARD -> ULVA
        self.assertAlmostEqual(ts.mortality_loss_pct, 25.0)  # 2 MYT -> HARD

        # Verify MYT transition probabilities: 50% -> MYT, 50% -> HARD
        myt_idx = ts.codes_ordered.index("MYT")
        hard_idx = ts.codes_ordered.index("HARD")
        ulva_idx = ts.codes_ordered.index("ULVA")
        self.assertAlmostEqual(ts.transition_probs_pct[myt_idx][myt_idx], 50.0)
        self.assertAlmostEqual(ts.transition_probs_pct[myt_idx][hard_idx], 50.0)
        self.assertAlmostEqual(ts.transition_probs_pct[hard_idx][ulva_idx], 75.0)

        # Verify MYT net delta cover (-25%) and net delta area (-50 cm²)
        myt_net = next(r for r in ts.net_changes if r.code == "MYT")
        self.assertAlmostEqual(myt_net.delta_cover_pct, -25.0)
        self.assertAlmostEqual(myt_net.delta_area_cm2, -50.0, places=3)

        # Headless Qt Dialogs + .ods / CSV exports
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f0 = root / "t0.lquad.json"
            f1 = root / "t1.lquad.json"
            write_native_quadrat(q_t0, f0)
            write_native_quadrat(q_t1, f1)

            ts_ods = export_timeseries_to_ods(ts, root / "ts.ods")
            ts_csvs = export_timeseries_to_csv(ts, root / "ts_csv")
            self.assertTrue(ts_ods.is_file())
            self.assertTrue(ts_csvs["transition_probs"].is_file())

            dlg_ts = TimeSeriesDialog(cat)
            try:
                rep_ui = dlg_ts.run_timeseries_paths(f0, f1)
                self.assertEqual(rep_ui.valid_paired_points, 8)
            finally:
                dlg_ts.close()

            dlg_qa = InterObserverDialog(cat)
            try:
                rep_qa = dlg_qa.run_comparison_paths(f0, f1)
                self.assertEqual(rep_qa.total_paired_points, 10)
            finally:
                dlg_qa.close()


if __name__ == "__main__":
    unittest.main()
