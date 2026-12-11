"""Automated tests for Phase 3: EXIF/GPS, underwater visual filters, and Qt MainWindow + Loupe."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image

from librequad.core.cpc_io import write_cpc_file
from librequad.core.image_pipeline import (
    apply_visual_filters,
    extract_exif_metadata,
    extract_loupe_patch,
)
from librequad.core.models import (
    ActiveBounds,
    PointAnnotation,
    QuadratAnnotation,
    VisualFilterSettings,
)
from librequad.i18n import set_language
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets


class TestImagePipelineAndExif(unittest.TestCase):
    def test_underwater_deblue_and_filters_are_non_destructive(self) -> None:
        # Simulated underwater cyan-dominated image (low Red=35, high Green=140, Blue=180)
        src = np.zeros((64, 80, 3), dtype=np.uint8)
        src[:, :, 0] = 35
        src[:, :, 1] = 140
        src[:, :, 2] = 180
        backup = src.copy()

        identity = apply_visual_filters(src, VisualFilterSettings())
        np.testing.assert_array_equal(identity, backup)

        enhanced = apply_visual_filters(
            src,
            VisualFilterSettings(
                brightness=0.05,
                contrast=1.15,
                gamma=1.1,
                deblue_degreen=0.65,
                clahe_clip=0.2,
                sharpen=0.4,
            ),
        )
        # Source array must never be mutated
        np.testing.assert_array_equal(src, backup)
        self.assertEqual(enhanced.shape, src.shape)
        self.assertEqual(enhanced.dtype, np.uint8)
        # Red channel must be significantly restored relative to raw attenuated 35
        self.assertGreater(float(enhanced[:, :, 0].mean()), 80.0)

    def test_extract_loupe_patch_handles_corners_and_edges_safely(self) -> None:
        img = np.ones((100, 120, 3), dtype=np.uint8) * 200
        corner_patch = extract_loupe_patch(img, 0.0, 0.0, radius_px=32, pad_value=10)
        self.assertEqual(corner_patch.shape, (64, 64, 3))
        # Top-left quadrant is padded with 10, bottom-right quadrant comes from image (200)
        self.assertEqual(int(corner_patch[5, 5, 0]), 10)
        self.assertEqual(int(corner_patch[40, 40, 0]), 200)

    def test_exif_extractor_reads_camera_datetime_and_southern_gps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jpg_path = Path(tmp) / "tg7_dive.jpg"
            img = Image.new("RGB", (320, 240), color=(20, 90, 130))
            exif = img.getexif()
            exif[271] = "OM Digital Solutions"  # Make
            exif[272] = "TG-7"  # Model
            exif[36867] = "2026:12:11 10:15:30"  # DateTimeOriginal
            # GPS IFD (tag 34853)
            exif[34853] = {
                1: "S",
                2: (33.0, 30.0, 36.0),  # -33.51
                3: "W",
                4: (71.0, 36.0, 0.0),  # -71.60
                5: b"\x01",  # Below sea level
                6: 8.5,  # 8.5 m depth
            }
            img.save(jpg_path, exif=exif)

            meta = extract_exif_metadata(jpg_path)
            self.assertEqual(meta.datetime, "2026:12:11 10:15:30")
            self.assertIn("TG-7", meta.camera_model)
            self.assertIsNotNone(meta.gps_lat)
            self.assertIsNotNone(meta.gps_lon)
            self.assertAlmostEqual(meta.gps_lat or 0.0, -33.51, places=4)
            self.assertAlmostEqual(meta.gps_lon or 0.0, -71.60, places=4)
            self.assertAlmostEqual(meta.depth_m or 0.0, 8.5, places=2)


class TestHeadlessQtMainWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def tearDown(self) -> None:
        set_language("es")

    def test_mainwindow_demo_loupe_filters_grid_and_live_bilingual_switch(self) -> None:
        set_language("es")
        win = LibreQuadMainWindow()
        try:
            ann = win.current_annotation
            self.assertIsNotNone(ann)
            assert ann is not None
            self.assertEqual(ann.image_width_px, 1200)
            self.assertEqual(ann.image_height_px, 900)
            self.assertEqual(len(ann.points), 25)
            # Starts automatically on the first unassigned point (index 10 in demo)
            self.assertEqual(win.canvas.active_point_index, 10)

            # Navigate points -> updates canvas and loupe target
            win.select_next_point()
            self.assertEqual(win.canvas.active_point_index, 11)
            win.select_previous_point()
            self.assertEqual(win.canvas.active_point_index, 10)

            # Apply underwater filter via controls signal
            new_vf = VisualFilterSettings(deblue_degreen=0.5, contrast=1.2)
            win.controls.set_filter_settings(new_vf)
            win.controls.filtersChanged.emit(new_vf)
            self.assertAlmostEqual(ann.visual_filters.deblue_degreen, 0.5)

            # Adjust virtual grid and inset margin
            win.controls.gridConfigChanged.emit(8, 6)
            assert ann.active_bounds is not None
            self.assertEqual(ann.active_bounds.grid_rows, 8)
            self.assertEqual(ann.active_bounds.grid_cols, 6)

            win.controls.insetMarginRequested.emit(10.0)
            assert ann.active_bounds is not None
            self.assertAlmostEqual(ann.active_bounds.x_min, 120.0)
            self.assertAlmostEqual(ann.active_bounds.y_min, 90.0)

            # Live bilingual ES -> EN -> ES switch
            self.assertIn("Análisis Libre", win.windowTitle())
            set_language("en")
            self.assertIn("Free/Libre", win.windowTitle())
            set_language("es")
            self.assertIn("Análisis Libre", win.windowTitle())
        finally:
            win.close()

    def test_mainwindow_opens_folder_with_image_and_sibling_cpc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            img_path = folder / "quad_01.jpg"
            Image.new("RGB", (800, 600), color=(40, 100, 120)).save(img_path)

            cpc_ann = QuadratAnnotation(
                image_path=str(img_path),
                image_width_px=800,
                image_height_px=600,
                active_bounds=ActiveBounds(40.0, 30.0, 760.0, 570.0),
                points=[
                    PointAnnotation(id=1, label="1", x_px=200.0, y_px=150.0, code="ULVA"),
                    PointAnnotation(id=2, label="2", x_px=500.0, y_px=400.0, code="SAND"),
                ],
            )
            write_cpc_file(cpc_ann, folder / "quad_01.cpc")

            win = LibreQuadMainWindow(initial_path=folder)
            try:
                loaded = win.current_annotation
                self.assertIsNotNone(loaded)
                assert loaded is not None
                self.assertEqual(loaded.image_width_px, 800)
                self.assertEqual(len(loaded.points), 2)
                self.assertEqual(loaded.points[0].code, "ULVA")
                self.assertEqual(loaded.points[1].code, "SAND")
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
