"""Automated tests for Phase 10: Optional Local AI Assistant ([ai] + NumPy fallback), 1-Click Colony Tracer, and Desktop Installers."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from librequad import __version__
from librequad.core.models import (
    PointAnnotation,
    PointSource,
    QuadratAnnotation,
    ShapeType,
)
from librequad.i18n import set_language
from librequad.plugins.ai_assistant import (
    LocalBenthicAIAssistant,
    detect_ai_extras,
)
from librequad.ui.canvas_view import CanvasToolMode
from librequad.ui.dialogs.ai_dialog import AIAssistantDialog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPhase10AIAndPackaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_base_app_runs_100_percent_without_ai_plugin(self) -> None:
        """Verify acceptance criterion: base app operates at 100% when optional AI plugin is absent/disabled."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            win = LibreQuadMainWindow(enable_ai_plugin=False)
            try:
                self.assertIsNone(win.ai_assistant)
                ann = win.current_annotation
                self.assertIsNotNone(ann)
                assert ann is not None

                # Core keyboard assignment, bilingual switch, stats, and .lquad/.cpc persistence all work cleanly
                set_language("en")
                set_language("es")
                win.assign_code_to_active_point("ULVA")
                batch_stats = win.compute_current_batch_stats(batch_mode=False)
                self.assertEqual(batch_stats.quadrat_count, 1)
                self.assertEqual(len(batch_stats.quadrat_stats), 1)

                lquad_out = win.save_native_to(root / "no_ai.lquad.json")
                cpc_out = win.export_cpc_to(root / "no_ai.cpc")
                self.assertTrue(lquad_out.is_file())
                self.assertTrue(cpc_out.is_file())
            finally:
                win.close()

    def test_local_ai_classifier_backends_and_model_roundtrip(self) -> None:
        """Verify multiscale patch classifier in pure-NumPy and [ai] modes, plus .lqai.json persistence."""
        h, w = 300, 450
        rgb = np.zeros((h, w, 3), dtype=np.uint8)
        # Left third: bright green macroalgae (ULVA)
        rgb[:, :150] = [30, 195, 75]
        # Middle third: dark blue-grey rock (HARD)
        rgb[:, 150:300] = [42, 54, 72]
        # Right third: warm beige sand (SAND)
        rgb[:, 300:] = [215, 198, 152]

        train_pts = [
            PointAnnotation(id=1, label="1", x_px=50.0, y_px=80.0, code="ULVA"),
            PointAnnotation(id=2, label="2", x_px=95.0, y_px=180.0, code="ULVA"),
            PointAnnotation(id=3, label="3", x_px=110.0, y_px=230.0, code="ULVA"),
            PointAnnotation(id=4, label="4", x_px=195.0, y_px=90.0, code="HARD"),
            PointAnnotation(id=5, label="5", x_px=225.0, y_px=165.0, code="HARD"),
            PointAnnotation(id=6, label="6", x_px=250.0, y_px=230.0, code="HARD"),
            PointAnnotation(id=7, label="7", x_px=345.0, y_px=85.0, code="SAND"),
            PointAnnotation(id=8, label="8", x_px=380.0, y_px=175.0, code="SAND"),
            PointAnnotation(id=9, label="9", x_px=410.0, y_px=240.0, code="SAND"),
            # Unassigned test points in each region
            PointAnnotation(id=10, label="10", x_px=75.0, y_px=140.0, code=""),
            PointAnnotation(id=11, label="11", x_px=215.0, y_px=130.0, code=""),
            PointAnnotation(id=12, label="12", x_px=375.0, y_px=130.0, code=""),
        ]
        ann = QuadratAnnotation(image_path="synth.jpg", image_width_px=w, image_height_px=h, points=train_pts)

        extras = detect_ai_extras()
        self.assertIn("scikit_learn", extras)
        self.assertIn("onnxruntime", extras)

        for prefer_sk in (False, True):
            ann_copy = QuadratAnnotation(
                image_path="synth.jpg",
                image_width_px=w,
                image_height_px=h,
                points=[
                    PointAnnotation(id=p.id, label=p.label, x_px=p.x_px, y_px=p.y_px, code=p.code)
                    for p in train_pts
                ],
            )
            assistant = LocalBenthicAIAssistant(prefer_sklearn=prefer_sk)
            summary = assistant.train_from_quadrats([(ann_copy, rgb)])
            self.assertEqual(summary.sample_count, 9)
            self.assertEqual(summary.class_count, 3)
            self.assertGreaterEqual(summary.leave_one_out_accuracy, 0.95)

            filled = assistant.auto_fill_unassigned_points(ann_copy, rgb, min_confidence=0.60)
            self.assertEqual(filled, 3)
            self.assertEqual(ann_copy.points[9].code, "ULVA")
            self.assertEqual(ann_copy.points[10].code, "HARD")
            self.assertEqual(ann_copy.points[11].code, "SAND")
            self.assertEqual(ann_copy.points[9].source, PointSource.AI)
            self.assertIsNotNone(ann_copy.points[9].confidence)

            with tempfile.TemporaryDirectory() as tmp:
                model_path = assistant.save_model(Path(tmp) / "benthic.lqai.json")
                reloaded = LocalBenthicAIAssistant(prefer_sklearn=prefer_sk)
                reloaded.load_model(model_path)
                self.assertTrue(reloaded.is_trained)
                preds = reloaded.suggest_point_codes(rgb, ann_copy.points[9:])
                self.assertEqual([p.suggested_code for p in preds], ["ULVA", "HARD", "SAND"])

    def test_ai_extras_sklearn_extratrees_backend_when_available_or_injected(self) -> None:
        """Verify `[ai]` scikit-learn ExtraTreesClassifier code path activates cleanly when `[ai]` is present."""
        h, w = 120, 240
        rgb = np.zeros((h, w, 3), dtype=np.uint8)
        rgb[:, :120] = [25, 205, 80]
        rgb[:, 120:] = [210, 190, 145]
        pts = [
            PointAnnotation(id=1, label="1", x_px=45.0, y_px=60.0, code="ULVA"),
            PointAnnotation(id=2, label="2", x_px=75.0, y_px=60.0, code="ULVA"),
            PointAnnotation(id=3, label="3", x_px=165.0, y_px=60.0, code="SAND"),
            PointAnnotation(id=4, label="4", x_px=195.0, y_px=60.0, code="SAND"),
        ]
        ann = QuadratAnnotation(image_path="sk.jpg", image_width_px=w, image_height_px=h, points=pts)

        extras = detect_ai_extras()
        if extras["scikit_learn"]:
            ai = LocalBenthicAIAssistant(prefer_sklearn=True)
            summary = ai.train_from_quadrats([(ann, rgb)])
            self.assertIn("scikit-learn ExtraTrees [ai]", summary.backend_name)
            sugs = ai.suggest_point_codes(rgb, [PointAnnotation(id=9, label="9", x_px=60.0, y_px=60.0)])
            self.assertEqual(sugs[0].suggested_code, "ULVA")
            return

        # Simulate installed `[ai]` scikit-learn extra in offline environment
        class _StubExtraTreesClassifier:
            def __init__(self, n_estimators: int = 64, random_state: int = 42) -> None:
                self.n_estimators = n_estimators
                self.random_state = random_state
                self.classes_: list[str] = []
                self._centroids: dict[str, np.ndarray] = {}

            def fit(self, x_mat: np.ndarray, y_lbls: list[str]) -> _StubExtraTreesClassifier:
                self.classes_ = sorted(set(y_lbls))
                for c in self.classes_:
                    rows = [x_mat[i] for i, lbl in enumerate(y_lbls) if lbl == c]
                    self._centroids[c] = np.mean(np.vstack(rows), axis=0)
                return self

            def predict_proba(self, x_query: np.ndarray) -> np.ndarray:
                out = np.zeros((x_query.shape[0], len(self.classes_)), dtype=np.float32)
                for r_idx, vec in enumerate(x_query):
                    scores = [float(np.exp(-0.25 * np.sum((vec - self._centroids[c]) ** 2))) for c in self.classes_]
                    tot = sum(scores) or 1.0
                    out[r_idx] = [s / tot for s in scores]
                return out

        fake_sk = types.ModuleType("sklearn")
        fake_ens = types.ModuleType("sklearn.ensemble")
        fake_ens.ExtraTreesClassifier = _StubExtraTreesClassifier  # type: ignore[attr-defined]
        fake_sk.ensemble = fake_ens  # type: ignore[attr-defined]

        with patch.dict(sys.modules, {"sklearn": fake_sk, "sklearn.ensemble": fake_ens}):
            self.assertTrue(detect_ai_extras()["scikit_learn"])
            ai = LocalBenthicAIAssistant(prefer_sklearn=True)
            self.assertEqual(ai.backend_name, "scikit-learn ExtraTrees [ai]")
            summary = ai.train_from_quadrats([(ann, rgb)])
            self.assertEqual(summary.backend_name, "scikit-learn ExtraTrees [ai]")
            sugs = ai.suggest_point_codes(rgb, [PointAnnotation(id=9, label="9", x_px=60.0, y_px=60.0)])
            self.assertEqual(sugs[0].suggested_code, "ULVA")
            self.assertGreater(sugs[0].confidence, 0.80)

    def test_1click_colony_segmentation_and_mainwindow_dialog_flow(self) -> None:
        """Verify 1-click colony contour tracing, planar cm² calculation, and AIAssistantDialog integration."""
        win = LibreQuadMainWindow(enable_ai_plugin=True)
        try:
            self.assertIsNotNone(win.ai_assistant)
            assert win.current_annotation is not None

            # Calibrate metric scale (20 px/cm) and train AI on demo quadrat's 10 pre-annotated points
            win.apply_scale_calibration((0.0, 0.0), (200.0, 0.0), known_length_cm=10.0)
            summary = win.train_ai_from_current_batch()
            self.assertEqual(summary.sample_count, 10)

            # Auto-fill unassigned points via MainWindow
            filled = win.auto_classify_points_with_ai(min_confidence=0.35, overwrite_existing=False)
            self.assertGreater(filled, 0)

            # Open AIAssistantDialog headlessly and check preview table population
            dlg = AIAssistantDialog(
                win.ai_assistant,
                win.current_annotation,
                win._raw_rgb,
                win.collect_batch_training_pairs,
                win.taxonomy,
            )
            try:
                self.assertEqual(dlg._tbl_preview.rowCount(), len(win.current_annotation.points))
            finally:
                dlg.close()

            # Activate 1-click segmentation tool and click inside the synthetic green Ulva colony at (340, 290)
            # In build_synthetic_underwater_demo(), (340, 290) is an ellipse rx=145, ry=95 -> area = pi*145*95 / 400 ≈ 108.19 cm²
            win.start_ai_click_segmentation_tool(tolerance=36.0, max_radius_px=220)
            self.assertEqual(win.canvas.tool_mode, CanvasToolMode.AI_CLICK_SEGMENT)

            shp = win.segment_colony_at_click(340.0, 290.0)
            self.assertEqual(shp.shape_type, ShapeType.POLYGON)
            self.assertEqual(len(shp.vertices_px), 48)
            self.assertIsNotNone(shp.area_cm2)
            assert shp.area_cm2 is not None
            expected_cm2 = (math.pi * 145.0 * 95.0) / (20.0**2)
            self.assertAlmostEqual(shp.area_cm2, expected_cm2, delta=expected_cm2 * 0.15)
        finally:
            win.close()

    def test_multiplatform_packaging_assets_and_ubuntu_deb_appimage(self) -> None:
        """Verify multi-OS installer specs, bilingual manual, and build/execute Linux .deb and .AppImage."""
        required_files = [
            REPO_ROOT / "packaging" / "icons" / "librequad.svg",
            REPO_ROOT / "packaging" / "linux" / "org.librequad.LibreQuad.desktop",
            REPO_ROOT / "packaging" / "linux" / "org.librequad.LibreQuad.xml",
            REPO_ROOT / "packaging" / "linux" / "build_deb.sh",
            REPO_ROOT / "packaging" / "linux" / "build_appimage.sh",
            REPO_ROOT / "packaging" / "pyinstaller" / "librequad.spec",
            REPO_ROOT / "packaging" / "windows" / "LibreQuad.iss",
            REPO_ROOT / "packaging" / "windows" / "build_windows.ps1",
            REPO_ROOT / "packaging" / "macos" / "build_dmg.sh",
            REPO_ROOT / ".github" / "workflows" / "build-installers.yml",
            REPO_ROOT / "docs" / "USER_MANUAL.md",
        ]
        for path in required_files:
            self.assertTrue(path.is_file(), f"Missing Phase 10 packaging/documentation asset: {path}")

        if not sys.platform.startswith("linux") or shutil.which("dpkg-deb") is None:
            return

        deb_path = REPO_ROOT / "dist" / f"librequad_{__version__}_all.deb"
        if not deb_path.is_file():
            subprocess.run(["bash", str(REPO_ROOT / "packaging" / "linux" / "build_deb.sh")], check=True)
        self.assertTrue(deb_path.is_file())

        # Inspect .deb metadata and file tree
        deb_contents = subprocess.check_output(["dpkg-deb", "-c", str(deb_path)], text=True)
        self.assertIn("./usr/bin/librequad", deb_contents)
        self.assertIn("./usr/share/applications/org.librequad.LibreQuad.desktop", deb_contents)
        self.assertIn("./usr/share/mime/packages/org.librequad.LibreQuad.xml", deb_contents)

        appimages = list((REPO_ROOT / "dist").glob(f"LibreQuad-{__version__}-*.AppImage"))
        if not appimages:
            subprocess.run(["bash", str(REPO_ROOT / "packaging" / "linux" / "build_appimage.sh")], check=True)
            appimages = list((REPO_ROOT / "dist").glob(f"LibreQuad-{__version__}-*.AppImage"))
        self.assertEqual(len(appimages), 1)

        # Execute the generated portable .AppImage directly (--info and --no-ai)
        info_out = subprocess.check_output([str(appimages[0]), "--info", "--lang", "es"], text=True)
        self.assertIn(f"LibreQuad v{__version__}", info_out)


if __name__ == "__main__":
    unittest.main()
