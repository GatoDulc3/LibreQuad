"""Automated tests for Phase 12: Multivariate Ecological Analysis (PCA, PCoA, Dissimilarity, UPGMA, multi-folder/CSV IO, and Qt Dialog)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image

from librequad.core.cpc_io import write_cpc_file
from librequad.core.exporters.r_csv_exporter import export_r_vegan_suite
from librequad.core.models import (
    PointAnnotation,
    QuadratAnnotation,
    QuadratTracking,
)
from librequad.core.multivariate import (
    apply_matrix_transform,
    build_multivariate_matrix,
    compute_convex_hull,
    compute_dissimilarity_matrix,
    compute_pca,
    compute_pcoa,
    compute_upgma,
    load_multivariate_samples,
    run_multivariate_suite,
    samples_from_annotations,
)
from librequad.core.native_io import write_native_quadrat
from librequad.core.stats import analyze_batch
from librequad.core.templates import create_template_catalog
from librequad.ui.dialogs.multivariate_dialog import MultivariateAnalysisDialog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtCore, QtWidgets, qenum
from librequad.ui.stats_preview import StatsPreviewDialog


def _make_pts(spec: list[tuple[str, int]]) -> list[PointAnnotation]:
    pts: list[PointAnnotation] = []
    for code, count in spec:
        for _ in range(count):
            idx = len(pts) + 1
            pts.append(
                PointAnnotation(
                    id=idx,
                    label=str(idx),
                    x_px=float(30 + (idx % 10) * 55),
                    y_px=float(40 + (idx // 10) * 55),
                    code=code,
                )
            )
    return pts


class TestPhase12MultivariateAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_i18n_es_en_exact_key_parity(self) -> None:
        i18n_dir = Path(__file__).resolve().parents[1] / "src" / "librequad" / "i18n"
        es_keys = set(json.loads((i18n_dir / "es.json").read_text(encoding="utf-8")).keys())
        en_keys = set(json.loads((i18n_dir / "en.json").read_text(encoding="utf-8")).keys())
        self.assertEqual(es_keys, en_keys)

    def test_legacy_cpce_unlisted_tws_tape_wand_and_abiotic_excluded_from_biotic_pca(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        # Legacy CPCe points with unlisted TWS, TW, SHADOW, UNK, ROCK, PAV, RUB + custom .txt without comma in "Tape wand"
        anns = [
            QuadratAnnotation(
                "cpc1.jpg",
                800,
                600,
                points=_make_pts([("ULVA", 10), ("MYT", 4), ("TWS", 5), ("TW", 3), ("WAND", 2), ("ROCK", 6), ("PAV", 4)]),
            ),
            QuadratAnnotation(
                "cpc2.jpg",
                800,
                600,
                points=_make_pts([("ULVA", 3), ("MYT", 11), ("TAPE", 4), ("SHADOW", 3), ("UNK", 2), ("RUB", 5), ("DC", 3)]),
            ),
        ]
        samples = samples_from_annotations(anns)
        mat_bio = build_multivariate_matrix(samples, cat, domain_scope="biotic", metric="pct_biotic")
        self.assertEqual(set(mat_bio.variable_codes), {"ULVA", "MYT"})

        # Even in valid_bottom (Biota + Substrate), ROCK/PAV/RUB/DC enter as substrates while TWS/TW/TAPE/WAND/SHADOW/UNK stay excluded!
        mat_val = build_multivariate_matrix(samples, cat, domain_scope="valid_bottom", metric="pct_valid")
        self.assertTrue({"ULVA", "MYT", "ROCK", "PAV", "RUB", "DC"}.issubset(set(mat_val.variable_codes)))
        for artifact in ("TWS", "TW", "TAPE", "WAND", "SHADOW", "UNK"):
            self.assertNotIn(artifact, mat_val.variable_codes)

    def test_3domain_matrix_transforms_and_pca_exactness(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")

        # 3 algal-dominated quadrats (North) + 3 barnacle/mussel-dominated quadrats (South)
        anns = [
            QuadratAnnotation("n1.jpg", 800, 600, points=_make_pts([("ULVA", 12), ("CORA", 6), ("MYT", 2), ("SAND", 5), ("SHAD", 3)])),
            QuadratAnnotation("n2.jpg", 800, 600, points=_make_pts([("ULVA", 10), ("CORA", 8), ("MYT", 2), ("SAND", 4), ("TAPE", 2)])),
            QuadratAnnotation("n3.jpg", 800, 600, points=_make_pts([("ULVA", 14), ("CORA", 5), ("BAL", 1), ("HARD", 5)])),
            QuadratAnnotation("s1.jpg", 800, 600, points=_make_pts([("MYT", 11), ("BAL", 7), ("ULVA", 2), ("HARD", 5), ("SHAD", 4)])),
            QuadratAnnotation("s2.jpg", 800, 600, points=_make_pts([("MYT", 9), ("BAL", 9), ("CORA", 2), ("HARD", 6)])),
            QuadratAnnotation("s3.jpg", 800, 600, points=_make_pts([("MYT", 13), ("BAL", 6), ("ULVA", 1), ("SAND", 5)])),
        ]
        samples = samples_from_annotations(anns)
        for i in range(3):
            samples[i].group = "Norte"
            samples[i + 3].group = "Sur"

        # 1. Biotic-only matrix excludes SAND, HARD, SHAD, and TAPE
        mat_bio = build_multivariate_matrix(samples, cat, domain_scope="biotic", metric="pct_biotic")
        self.assertEqual(mat_bio.n_samples, 6)
        self.assertEqual(set(mat_bio.variable_codes), {"ULVA", "CORA", "MYT", "BAL"})

        # 2. Valid-bottom matrix includes SAND & HARD, still excludes SHAD & TAPE (TWS)
        mat_val = build_multivariate_matrix(samples, cat, domain_scope="valid_bottom", metric="pct_valid")
        self.assertIn("SAND", mat_val.variable_codes)
        self.assertIn("HARD", mat_val.variable_codes)
        self.assertNotIn("SHAD", mat_val.variable_codes)
        self.assertNotIn("TAPE", mat_val.variable_codes)

        # 3. Hellinger transform gives unit L2 row norm on every non-empty sample
        yh = apply_matrix_transform(mat_bio.values, "hellinger")
        row_norms = np.linalg.norm(yh, axis=1)
        np.testing.assert_allclose(row_norms, np.ones(6), atol=1e-12)

        # 4. Z-score gives 0 mean and unit sample SD
        yz = apply_matrix_transform(mat_bio.values, "zscore")
        np.testing.assert_allclose(yz.mean(axis=0), np.zeros(mat_bio.n_variables), atol=1e-12)
        np.testing.assert_allclose(yz.std(axis=0, ddof=1), np.ones(mat_bio.n_variables), atol=1e-12)

        # 5. PCA properties: total variance = 100%, orthonormal loadings, clear North vs South separation on PC1
        pca = compute_pca(mat_bio, transform="hellinger", scaling=1)
        self.assertAlmostEqual(float(np.sum(pca.explained_variance_pct)), 100.0, places=6)
        self.assertGreater(float(pca.explained_variance_pct[0]), 80.0)
        np.testing.assert_allclose(pca.loadings.T @ pca.loadings, np.eye(pca.n_axes), atol=1e-10)

        # Scaling 1 preserves exact Hellinger distances among samples across all axes
        yc = yh - yh.mean(axis=0, keepdims=True)
        d_orig = compute_dissimilarity_matrix(yc, "euclidean")
        d_scores = compute_dissimilarity_matrix(pca.scores, "euclidean")
        np.testing.assert_allclose(d_scores, d_orig, atol=1e-10)

        north_pc1 = pca.scores[:3, 0]
        south_pc1 = pca.scores[3:, 0]
        self.assertTrue(
            (np.all(north_pc1 > 0) and np.all(south_pc1 < 0))
            or (np.all(north_pc1 < 0) and np.all(south_pc1 > 0))
        )

    def test_dissimilarity_pcoa_upgma_and_convex_hull(self) -> None:
        X = np.array(
            [
                [50.0, 30.0, 0.0, 0.0],
                [45.0, 35.0, 0.0, 0.0],
                [0.0, 0.0, 60.0, 20.0],
                [0.0, 0.0, 55.0, 25.0],
            ],
            dtype=np.float64,
        )
        bc = compute_dissimilarity_matrix(X, "bray_curtis")
        jac = compute_dissimilarity_matrix(X, "jaccard")
        jac_pa = compute_dissimilarity_matrix(X, "jaccard_binary")

        np.testing.assert_allclose(np.diag(bc), np.zeros(4), atol=1e-12)
        np.testing.assert_allclose(bc, bc.T, atol=1e-12)
        # Disjoint communities (row 0 vs row 2) have Bray-Curtis = 1.0 and Jaccard = 1.0
        self.assertAlmostEqual(float(bc[0, 2]), 1.0, places=8)
        self.assertAlmostEqual(float(jac[0, 2]), 1.0, places=8)
        self.assertAlmostEqual(float(jac_pa[0, 2]), 1.0, places=8)
        self.assertAlmostEqual(float(jac_pa[0, 1]), 0.0, places=8)
        # Quantitative Jaccard identity: J = 2*BC / (1 + BC)
        np.testing.assert_allclose(jac, (2.0 * bc) / (1.0 + bc), atol=1e-12)

        # Euclidean PCoA matches centered Euclidean distances exactly
        d_euc = compute_dissimilarity_matrix(X, "euclidean")
        pcoa_euc = compute_pcoa(d_euc, sample_ids=["A1", "A2", "B1", "B2"], groups=["A", "A", "B", "B"], distance_method="euclidean")
        d_pcoa = compute_dissimilarity_matrix(pcoa_euc.scores, "euclidean")
        np.testing.assert_allclose(d_pcoa, d_euc, atol=1e-9)

        # UPGMA merges A1+A2 first, B1+B2 second, and A+B last at Bray-Curtis = 1.0 with high cophenetic r
        upgma = compute_upgma(bc, sample_ids=["A1", "A2", "B1", "B2"], groups=["A", "A", "B", "B"])
        self.assertEqual(sorted(upgma.leaf_order), [0, 1, 2, 3])
        self.assertEqual(len(upgma.merges), 3)
        self.assertAlmostEqual(upgma.merges[-1].distance, 1.0, places=6)
        self.assertGreater(upgma.cophenetic_correlation, 0.98)

        hull = compute_convex_hull([(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0), (1.0, 1.0)])
        self.assertEqual(len(hull), 4)

    def test_multi_folder_cpc_lquad_and_csv_roundtrip_ingestion(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dir_north = root / "Bahia_Norte"
            dir_south = root / "Punta_Sur"
            dir_north.mkdir()
            dir_south.mkdir()

            # Write .lquad.json in Bahia_Norte and .cpc with IDENTICAL stem names (Q01, Q02) in Punta_Sur!
            for idx, ulva_n in enumerate((14, 11), start=1):
                ann_n = QuadratAnnotation(
                    image_path=f"Q0{idx}.jpg",
                    image_width_px=800,
                    image_height_px=600,
                    points=_make_pts([("ULVA", ulva_n), ("CORA", 6), ("SAND", 5)]),
                    tracking=QuadratTracking(site_id="NORTE"),
                )
                write_native_quadrat(ann_n, dir_north / f"Q0{idx}.lquad.json")

            for idx, myt_n in enumerate((13, 10), start=1):
                ann_s = QuadratAnnotation(
                    image_path=f"Q0{idx}.jpg",
                    image_width_px=800,
                    image_height_px=600,
                    points=_make_pts([("MYT", myt_n), ("BAL", 7), ("HARD", 5)]),
                    tracking=QuadratTracking(site_id="SUR"),
                )
                write_cpc_file(ann_s, dir_south / f"Q0{idx}.cpc")

            # Load both folders together (or parent root folder containing subfolders!)
            samples = load_multivariate_samples([dir_north, dir_south], group_by="folder")
            self.assertEqual(len(samples), 4)
            self.assertEqual([s.group for s in samples], ["Bahia_Norte", "Bahia_Norte", "Punta_Sur", "Punta_Sur"])
            # Duplicate stems Q01/Q02 across folders must be cleanly deduplicated
            self.assertEqual(len(set(s.sample_id for s in samples)), 4)

            rep_folders = run_multivariate_suite(samples, cat, domain_scope="biotic", metric="count")
            self.assertEqual(rep_folders.matrix.n_samples, 4)

            # Export to R vegan CSV suite and re-import `*_community_matrix.csv` directly!
            all_anns = [s.annotation for s in samples if s.annotation is not None]
            batch_stats = analyze_batch(all_anns, cat)
            r_files = export_r_vegan_suite(batch_stats, root / "r_out", prefix="camp2026", community_metric="count")

            csv_samples = load_multivariate_samples([r_files["community_matrix"]])
            self.assertEqual(len(csv_samples), 4)
            rep_csv = run_multivariate_suite(csv_samples, cat, domain_scope="biotic", metric="count")
            np.testing.assert_allclose(
                rep_csv.pca.explained_variance_pct,
                rep_folders.pca.explained_variance_pct,
                atol=1e-6,
            )

    def test_multivariate_dialog_ui_tabs_exports_and_mainwindow_integration(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            batch_dir = root / "Sitio_A"
            extra_dir = root / "Sitio_B"
            batch_dir.mkdir()
            extra_dir.mkdir()

            for idx, (u_cnt, c_cnt) in enumerate(((12, 5), (10, 7), (14, 4)), start=1):
                img_p = batch_dir / f"a_{idx:02d}.jpg"
                Image.new("RGB", (400, 300), color=(25, 90, 120)).save(img_p)
                ann = QuadratAnnotation(
                    image_path=str(img_p),
                    image_width_px=400,
                    image_height_px=300,
                    points=_make_pts([("ULVA", u_cnt), ("CORA", c_cnt), ("SAND", 4)]),
                )
                write_native_quadrat(ann, img_p.with_suffix(".lquad.json"))

            for idx, (m_cnt, b_cnt) in enumerate(((11, 8), (13, 6), (9, 10)), start=1):
                ann_b = QuadratAnnotation(
                    image_path=f"b_{idx:02d}.jpg",
                    image_width_px=400,
                    image_height_px=300,
                    points=_make_pts([("MYT", m_cnt), ("BAL", b_cnt), ("HARD", 4)]),
                )
                write_native_quadrat(ann_b, extra_dir / f"b_{idx:02d}.lquad.json")

            win = LibreQuadMainWindow(initial_path=batch_dir)
            try:
                anns, paths = win.collect_batch_annotations_with_paths()
                self.assertEqual(len(anns), 3)

                # Verify StatsPreviewDialog includes the new PCA/Multivariate signal button
                sp_dlg = StatsPreviewDialog(anns[0], anns, win.taxonomy, win)
                try:
                    triggered: list[bool] = []
                    sp_dlg.multivariateRequested.connect(lambda: triggered.append(True))
                    sp_dlg._on_multivariate_clicked()
                    self.assertEqual(triggered, [True])
                finally:
                    sp_dlg.close()

                # Launch MultivariateAnalysisDialog seeded with Sitio_A, then add Sitio_B folder!
                dlg = MultivariateAnalysisDialog(
                    cat,
                    initial_annotations=anns,
                    initial_paths=paths,
                    theme_name="dark",
                    parent=win,
                )
                try:
                    self.assertIsNotNone(dlg.report)
                    assert dlg.report is not None
                    self.assertEqual(dlg.report.matrix.n_samples, 3)

                    added = dlg.add_paths([extra_dir])
                    self.assertEqual(added, 3)
                    assert dlg.report is not None
                    self.assertEqual(dlg.report.matrix.n_samples, 6)
                    self.assertEqual(set(dlg.report.matrix.groups), {"Sitio_A", "Sitio_B"})

                    # Render all 4 tabs in offscreen mode and export 300 DPI plots
                    for tab_i, ext in ((0, "png"), (1, "tiff"), (2, "pdf"), (3, "png")):
                        dlg._tabs.setCurrentIndex(tab_i)
                        pix = dlg.grab()
                        self.assertGreater(pix.width(), 200)
                        out_fig = dlg.export_active_plot_to(root / f"plot_tab{tab_i}.{ext}", dpi=300.0)
                        self.assertTrue(out_fig.is_file())
                        self.assertGreater(out_fig.stat().st_size, 1500)

                    # Export .ods workbook and verify valid OASIS ODF structure
                    ods_file = dlg.export_ods_to(root / "multivariado.ods", launch_calc=False)
                    self.assertTrue(ods_file.is_file())
                    with zipfile.ZipFile(ods_file, "r") as zf:
                        names = zf.namelist()
                        self.assertEqual(names[0], "mimetype")
                        content_xml = zf.read("content.xml").decode("utf-8")
                        self.assertIn("Scores_Cuadrantes", content_xml)
                        self.assertIn("Disimilitud_UPGMA", content_xml)

                    # Export R CSV suite
                    csv_map = dlg.export_csv_to(root / "mv_csv")
                    self.assertEqual(len(csv_map), 5)
                    for csv_p in csv_map.values():
                        self.assertTrue(csv_p.is_file())

                    # Uncheck 5 of 6 samples -> N=1 gracefully displays empty hint without crashing
                    unchecked = qenum(QtCore.Qt, "CheckState", "Unchecked")
                    for r in range(5):
                        it = dlg._tbl_samples.item(r, 0)
                        assert it is not None
                        it.setCheckState(unchecked)
                    self.assertIsNone(dlg.report)
                    self.assertFalse(dlg._btn_export_fig.isEnabled())
                finally:
                    dlg.close()
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
