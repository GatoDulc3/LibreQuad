"""Unit tests for expanded exploratory multivariate analyses: NMDS (+Shepard), CA, Rank-Abundance/k-Dominance, and live global transforms."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from librequad.core.models import PointAnnotation, QuadratAnnotation
from librequad.core.multivariate import (
    apply_matrix_transform,
    build_multivariate_matrix,
    compute_ca,
    compute_dissimilarity_matrix,
    compute_nmds,
    compute_rank_abundance,
    run_multivariate_suite,
    samples_from_annotations,
)
from librequad.core.templates import create_template_catalog
from librequad.ui.dialogs.multivariate_dialog import MultivariateAnalysisDialog
from librequad.ui.qt_compat import QtWidgets


def _make_pts(spec: list[tuple[str, int]]) -> list[PointAnnotation]:
    pts: list[PointAnnotation] = []
    for code, count in spec:
        for _ in range(count):
            idx = len(pts) + 1
            pts.append(
                PointAnnotation(
                    id=idx,
                    label=str(idx),
                    x_px=float(20 + (idx % 10) * 50),
                    y_px=float(30 + (idx // 10) * 50),
                    code=code,
                )
            )
    return pts


def _build_two_site_dataset():
    cat = create_template_catalog("rocky_intertidal", lang="es")
    anns = [
        QuadratAnnotation("n1.jpg", 800, 600, points=_make_pts([("ULVA", 14), ("CORA", 6), ("MYT", 1), ("SAND", 4)])),
        QuadratAnnotation("n2.jpg", 800, 600, points=_make_pts([("ULVA", 11), ("CORA", 9), ("MYT", 1), ("SAND", 4)])),
        QuadratAnnotation("n3.jpg", 800, 600, points=_make_pts([("ULVA", 16), ("CORA", 4), ("BAL", 1), ("HARD", 4)])),
        QuadratAnnotation("s1.jpg", 800, 600, points=_make_pts([("MYT", 13), ("BAL", 7), ("ULVA", 1), ("HARD", 4)])),
        QuadratAnnotation("s2.jpg", 800, 600, points=_make_pts([("MYT", 10), ("BAL", 10), ("CORA", 1), ("HARD", 4)])),
        QuadratAnnotation("s3.jpg", 800, 600, points=_make_pts([("MYT", 15), ("BAL", 5), ("ULVA", 1), ("SAND", 4)])),
    ]
    samples = samples_from_annotations(anns)
    for i in range(3):
        samples[i].group = "Norte"
        samples[i + 3].group = "Sur"
    return cat, anns, samples


class TestExploratoryNmdsCaRank(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_new_ecological_transforms(self) -> None:
        X = np.array(
            [
                [16.0, 0.0, 4.0],
                [0.0, 81.0, 1.0],
                [4.0, 16.0, 0.0],
            ],
            dtype=np.float64,
        )
        np.testing.assert_allclose(apply_matrix_transform(X, "sqrt"), np.sqrt(X), atol=1e-12)
        np.testing.assert_allclose(apply_matrix_transform(X, "fourth_root"), np.power(X, 0.25), atol=1e-12)

        pa = apply_matrix_transform(X, "presence_absence")
        np.testing.assert_allclose(pa, np.array([[1, 0, 1], [0, 1, 1], [1, 1, 0]], dtype=np.float64))

        wisc = apply_matrix_transform(X, "wisconsin")
        np.testing.assert_allclose(wisc.sum(axis=1), np.ones(3), atol=1e-12)
        self.assertTrue(np.all(wisc >= 0.0))

    def test_nmds_kruskal_stress_shepard_and_reproducibility(self) -> None:
        cat, _anns, samples = _build_two_site_dataset()
        mat = build_multivariate_matrix(samples, cat, domain_scope="biotic", metric="pct_biotic")
        dist = compute_dissimilarity_matrix(mat.values, "bray_curtis")

        nmds_2d = compute_nmds(
            dist,
            sample_ids=mat.sample_ids,
            groups=mat.groups,
            n_components=2,
            distance_method="bray_curtis",
            raw_matrix=mat,
        )
        self.assertEqual(nmds_2d.scores.shape, (6, 2))
        self.assertLess(nmds_2d.stress, 0.08)
        self.assertAlmostEqual(nmds_2d.nonmetric_r2, 1.0 - nmds_2d.stress**2, places=10)
        self.assertGreater(nmds_2d.linear_r2, 0.85)
        # Shepard fitted disparities must be non-decreasing
        self.assertTrue(np.all(np.diff(nmds_2d.shepard_fitted) >= -1e-12))
        self.assertTrue(np.all(np.diff(nmds_2d.shepard_observed) >= -1e-12))
        self.assertIsNotNone(nmds_2d.wa_scores)
        assert nmds_2d.wa_scores is not None
        self.assertEqual(nmds_2d.wa_scores.shape, (mat.n_variables, 2))

        # Deterministic reproducibility
        nmds_2d_repeat = compute_nmds(
            dist,
            sample_ids=mat.sample_ids,
            groups=mat.groups,
            n_components=2,
            distance_method="bray_curtis",
            raw_matrix=mat,
        )
        np.testing.assert_allclose(nmds_2d.scores, nmds_2d_repeat.scores, atol=1e-12)

        # 3D NMDS
        nmds_3d = compute_nmds(
            dist,
            sample_ids=mat.sample_ids,
            groups=mat.groups,
            n_components=3,
            distance_method="bray_curtis",
            raw_matrix=mat,
        )
        self.assertEqual(nmds_3d.scores.shape, (6, 3))
        self.assertLessEqual(nmds_3d.stress, nmds_2d.stress + 0.02)

        # Degenerate zero-dissimilarity matrix
        d_zero = np.zeros((3, 3), dtype=np.float64)
        nmds_zero = compute_nmds(d_zero, sample_ids=["a", "b", "c"], groups=["G", "G", "G"])
        self.assertEqual(nmds_zero.stress, 0.0)
        self.assertTrue(nmds_zero.converged)

    def test_ca_inertia_separation_and_zscore_fallback(self) -> None:
        cat, _anns, samples = _build_two_site_dataset()
        mat = build_multivariate_matrix(samples, cat, domain_scope="biotic", metric="count")

        ca = compute_ca(mat, transform="raw")
        self.assertFalse(ca.used_fallback_raw)
        self.assertGreater(ca.total_inertia, 0.1)
        self.assertAlmostEqual(float(np.sum(ca.explained_inertia_pct)), 100.0, places=6)
        self.assertGreater(float(ca.explained_inertia_pct[0]), 70.0)
        north_ca1 = ca.sample_scores[:3, 0]
        south_ca1 = ca.sample_scores[3:, 0]
        self.assertTrue(
            (np.all(north_ca1 > 0) and np.all(south_ca1 < 0))
            or (np.all(north_ca1 < 0) and np.all(south_ca1 > 0))
        )

        # Z-score fallback must never crash and must flag used_fallback_raw
        ca_z = compute_ca(mat, transform="zscore")
        self.assertTrue(ca_z.used_fallback_raw)
        np.testing.assert_allclose(ca_z.eigenvalues, ca.eigenvalues, atol=1e-12)

    def test_rank_abundance_and_k_dominance(self) -> None:
        cat, _anns, samples = _build_two_site_dataset()
        mat = build_multivariate_matrix(samples, cat, domain_scope="biotic", metric="count")
        ra = compute_rank_abundance(mat)

        self.assertEqual(len(ra.group_curves), 2)
        self.assertIsNotNone(ra.global_curve)
        for curve in ra.group_curves:
            self.assertEqual(curve.sample_count, 3)
            self.assertAlmostEqual(float(np.sum(curve.relative_abundance_pct)), 100.0, places=6)
            self.assertAlmostEqual(float(curve.cumulative_pct[-1]), 100.0, places=6)
            # Descending relative abundance, ascending cumulative k-dominance
            self.assertTrue(np.all(np.diff(curve.relative_abundance_pct) <= 1e-12))
            self.assertTrue(np.all(np.diff(curve.cumulative_pct) >= -1e-12))

    def test_global_transform_suite_and_zscore_distance_fallback(self) -> None:
        cat, _anns, samples = _build_two_site_dataset()

        for transf in ("hellinger", "raw", "sqrt", "fourth_root", "log1p", "wisconsin", "presence_absence"):
            rep = run_multivariate_suite(
                samples,
                cat,
                domain_scope="biotic",
                metric="count",
                pca_transform=transf,
                dissimilarity_method="bray_curtis",
                nmds_dimensions=2,
            )
            self.assertFalse(rep.zscore_distance_fallback)
            self.assertIsNotNone(rep.nmds)
            self.assertIsNotNone(rep.ca)
            self.assertIsNotNone(rep.rank_abundance)

        rep_z = run_multivariate_suite(
            samples,
            cat,
            domain_scope="biotic",
            metric="count",
            pca_transform="zscore",
            dissimilarity_method="bray_curtis",
        )
        self.assertTrue(rep_z.zscore_distance_fallback)
        self.assertEqual(rep_z.effective_dissimilarity_method, "euclidean")
        self.assertIsNotNone(rep_z.nmds)
        assert rep_z.ca is not None
        self.assertTrue(rep_z.ca.used_fallback_raw)

    def test_dialog_live_transforms_all_7_tabs_and_exports(self) -> None:
        cat, anns, _samples = _build_two_site_dataset()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dlg = MultivariateAnalysisDialog(cat, initial_annotations=anns, theme_name="dark")
            try:
                # Assign two groups manually to exercise multi-group hulls & rank curves
                for i in range(3):
                    dlg._samples[i].group = "Norte"
                    dlg._samples[i + 3].group = "Sur"
                dlg.recompute()
                self.assertIsNotNone(dlg.report)
                self.assertEqual(dlg._tabs.count(), 7)

                # Switch global transform live (sqrt -> wisconsin -> zscore)
                for key in ("sqrt", "wisconsin", "zscore", "hellinger"):
                    idx = dlg._cmb_transform.findData(key)
                    self.assertGreaterEqual(idx, 0)
                    dlg._cmb_transform.setCurrentIndex(idx)
                    assert dlg.report is not None
                    self.assertEqual(dlg.report.transform_applied, key)

                # Switch NMDS dimensions live (2D -> 3D)
                idx_3d = dlg._cmb_nmds_k.findData(3)
                self.assertGreaterEqual(idx_3d, 0)
                dlg._cmb_nmds_k.setCurrentIndex(idx_3d)
                assert dlg.report is not None and dlg.report.nmds is not None
                self.assertEqual(dlg.report.nmds.n_components, 3)

                # Toggle Rank-Abundance scale and global curve
                dlg._chk_rank_log.setChecked(False)
                dlg._chk_rank_global.setChecked(True)

                # Render & export every single tab (0..6) to PNG/TIFF/PDF
                exts = ("png", "png", "png", "tiff", "png", "pdf", "png")
                for tab_i, ext in enumerate(exts):
                    dlg._tabs.setCurrentIndex(tab_i)
                    pix = dlg.grab()
                    self.assertGreater(pix.width(), 200)
                    out_p = dlg.export_active_plot_to(root / f"tab_{tab_i}.{ext}", dpi=300.0)
                    self.assertTrue(out_p.is_file())
                    self.assertGreater(out_p.stat().st_size, 1500)
            finally:
                dlg.close()


if __name__ == "__main__":
    unittest.main()
