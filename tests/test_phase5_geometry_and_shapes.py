"""Automated tests for Phase 5: Metric scale calibration, planar areas/lengths, 4-corner homography, and Qt shape workflow."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image

from librequad.core.geometry import (
    calibrate_pixels_per_cm,
    compute_homography_3x3,
    compute_shape_metrics,
    decimate_freehand_vertices,
    order_quad_corners,
    point_in_shape,
    rectify_quadrat_perspective,
    warp_perspective_rgb,
)
from librequad.core.models import ShapeAnnotation, ShapeType
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets


class TestMetricGeometryAndHomography(unittest.TestCase):
    def test_exact_metric_areas_perimeters_and_lengths(self) -> None:
        # 500 px ruler over 25 cm -> 20.0 px/cm
        ppcm = calibrate_pixels_per_cm((100.0, 200.0), (600.0, 200.0), 25.0)
        self.assertAlmostEqual(ppcm, 20.0)

        # 10 cm x 5 cm rectangle (200 px x 100 px) -> area = 50.0 cm², perimeter = 30.0 cm
        rect_poly = ShapeAnnotation(
            id=1,
            shape_type=ShapeType.POLYGON,
            vertices_px=[(100.0, 100.0), (300.0, 100.0), (300.0, 200.0), (100.0, 200.0)],
            code="MYT",
        )
        compute_shape_metrics(rect_poly, ppcm)
        self.assertAlmostEqual(rect_poly.area_cm2 or 0.0, 50.0, places=5)
        self.assertAlmostEqual(rect_poly.perimeter_cm or 0.0, 30.0, places=5)
        self.assertIsNone(rect_poly.length_cm)
        self.assertTrue(point_in_shape(200.0, 150.0, rect_poly))
        self.assertFalse(point_in_shape(50.0, 50.0, rect_poly))

        # Circle of radius 5 cm (diameter 200 px at 20 px/cm) -> area = 25*pi cm², perim = 10*pi cm
        circle_el = ShapeAnnotation(
            id=2,
            shape_type=ShapeType.ELLIPSE,
            vertices_px=[(200.0, 200.0), (400.0, 400.0)],
            code="HARD",
        )
        compute_shape_metrics(circle_el, ppcm)
        self.assertAlmostEqual(circle_el.area_cm2 or 0.0, 25.0 * math.pi, places=4)
        self.assertAlmostEqual(circle_el.perimeter_cm or 0.0, 10.0 * math.pi, places=3)
        self.assertTrue(point_in_shape(300.0, 300.0, circle_el))

        # Open 2-segment polyline: 100 px + 120 px = 220 px -> 11.0 cm
        line_shp = ShapeAnnotation(
            id=3,
            shape_type=ShapeType.POLYLINE,
            vertices_px=[(0.0, 0.0), (60.0, 80.0), (180.0, 80.0)],
            code="LESS",
        )
        compute_shape_metrics(line_shp, ppcm)
        self.assertIsNone(line_shp.area_cm2)
        self.assertAlmostEqual(line_shp.length_cm or 0.0, 11.0, places=5)

    def test_freehand_decimation_reduces_dense_drag_points(self) -> None:
        dense = [(float(i), 0.0) for i in range(100)]
        decimated = decimate_freehand_vertices(dense, min_step_px=10.0)
        self.assertLess(len(decimated), 15)
        self.assertEqual(decimated[0], (0.0, 0.0))
        self.assertEqual(decimated[-1], (99.0, 0.0))

    def test_4_corner_ordering_and_perspective_rectification_recovery(self) -> None:
        # Shuffled trapezoid corners -> must order into [TL, TR, BR, BL]
        shuffled = [(420.0, 380.0), (110.0, 60.0), (390.0, 65.0), (70.0, 375.0)]
        ordered = order_quad_corners(shuffled)
        self.assertEqual(ordered, [(110.0, 60.0), (390.0, 65.0), (420.0, 380.0), (70.0, 375.0)])

        # Synthesize frontal 400x400 quadrat with bright coral patch at center (200, 200)
        frontal = np.full((400, 400, 3), 30, dtype=np.uint8)
        frontal[160:240, 160:240] = [230, 90, 70]

        # Warp frontal square into tilted trapezoid inside a 500x500 camera frame
        src_sq = [(0.0, 0.0), (399.0, 0.0), (399.0, 399.0), (0.0, 399.0)]
        tilted_quad = [(95.0, 55.0), (405.0, 70.0), (455.0, 430.0), (45.0, 420.0)]
        h_to_tilt = compute_homography_3x3(src_sq, tilted_quad)
        camera_img = warp_perspective_rgb(frontal, h_to_tilt, 500, 500)

        # Rectify back passing corners in scrambled order for a 50 cm x 50 cm PVC frame
        scrambled_pick = [tilted_quad[2], tilted_quad[0], tilted_quad[3], tilted_quad[1]]
        rectified, ppcm, h_list, _ = rectify_quadrat_perspective(
            camera_img,
            scrambled_pick,
            frame_width_cm=50.0,
            frame_height_cm=50.0,
            output_long_edge_px=400,
        )
        self.assertEqual(rectified.shape, (400, 400, 3))
        self.assertAlmostEqual(ppcm, 8.0, places=4)  # 400 px / 50 cm = 8.0 px/cm
        self.assertEqual(len(h_list), 3)
        # Center of rectified quadrat must recover the bright red-orange patch!
        center_rgb = rectified[200, 200]
        self.assertGreater(int(center_rgb[0]), 200)
        self.assertLess(int(center_rgb[2]), 100)


class TestHeadlessQtPhase5Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_mainwindow_calibration_shapes_coding_perspective_and_cpc_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img_path = root / "colonia_01.jpg"
            Image.new("RGB", (1000, 800), color=(25, 95, 130)).save(img_path)

            win = LibreQuadMainWindow(initial_path=img_path)
            try:
                # 1. Calibrate scale: 400 px = 20 cm -> 20.0 px/cm
                ppcm = win.apply_scale_calibration((100.0, 100.0), (500.0, 100.0), 20.0)
                self.assertAlmostEqual(ppcm, 20.0)

                # 2. Add a 200x100 px polygon (50.0 cm²) and assign "MYT" via CodeAssignerPanel
                poly = win.add_shape_annotation(
                    ShapeType.POLYGON,
                    [(100.0, 200.0), (300.0, 200.0), (300.0, 300.0), (100.0, 300.0)],
                )
                self.assertEqual(win.canvas.active_shape_index, 0)
                win.assigner.assign_by_query("MYT")
                self.assertEqual(poly.code, "MYT")
                self.assertAlmostEqual(poly.area_cm2 or 0.0, 50.0, places=4)

                # 3. Add a 200 px polyline (10.0 cm) and assign "ULVA"
                line = win.add_shape_annotation(
                    ShapeType.POLYLINE,
                    [(400.0, 400.0), (600.0, 400.0)],
                )
                self.assertEqual(win.canvas.active_shape_index, 1)
                win.assigner.assign_by_query("ULVA")
                self.assertEqual(line.code, "ULVA")
                self.assertAlmostEqual(line.length_cm or 0.0, 10.0, places=4)

                # 4. Export to CPCe .cpc and native .lquad.json
                cpc_path = win.export_cpc_to(root / "colonia_01.cpc")
                lquad_path = win.save_native_to(root / "colonia_01.lquad.json")
                self.assertTrue(cpc_path.is_file())
                self.assertTrue(lquad_path.is_file())

                # 5. Test 4-corner perspective rectification & non-destructive restore
                auto_ppcm = win.apply_perspective_rectification(
                    [(80.0, 60.0), (920.0, 65.0), (940.0, 740.0), (60.0, 735.0)],
                    frame_width_cm=50.0,
                    frame_height_cm=50.0,
                )
                self.assertGreater(auto_ppcm, 10.0)
                assert win.current_annotation is not None
                self.assertTrue(win.current_annotation.perspective.enabled)
                self.assertTrue(win.restore_unrectified_geometry())
                self.assertEqual(win.current_annotation.image_width_px, 1000)
                self.assertFalse(win.current_annotation.perspective.enabled)

                # 6. Delete selected shape
                win.canvas.set_active_shape_index(1)
                self.assertTrue(win.delete_selected_shape())
                self.assertEqual(len(win.current_annotation.shapes), 1)
            finally:
                win.close()

            # 7. Reload the exported .cpc and verify metric area_cm2 & length_cm recompute cleanly
            win2 = LibreQuadMainWindow(initial_path=cpc_path)
            try:
                re_ann = win2.current_annotation
                assert re_ann is not None
                self.assertEqual(len(re_ann.shapes), 2)
                self.assertEqual(re_ann.shapes[0].code, "MYT")
                self.assertAlmostEqual(re_ann.shapes[0].area_cm2 or 0.0, 50.0, places=3)
                self.assertEqual(re_ann.shapes[1].code, "ULVA")
                self.assertAlmostEqual(re_ann.shapes[1].length_cm or 0.0, 10.0, places=3)
            finally:
                win2.close()


if __name__ == "__main__":
    unittest.main()
