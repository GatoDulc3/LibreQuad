"""Automated tests for Phase 9: Camera RAW (.ORF / 16-bit .DNG) non-destructive decoding and GoPro/Dome lens undistortion."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image

from librequad.core.image_pipeline import load_rgb_image
from librequad.core.models import LensCorrectionSettings
from librequad.core.raw_and_lens import (
    lens_settings_from_preset,
    undistort_rgb_image,
)
from librequad.ui.dialogs.lens_dialog import LensCorrectionDialog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets


class TestPhase9RawAndLens(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_16bit_dng_and_embedded_orf_raw_loading_in_mainwindow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. 16-bit linear sensor TIFF/DNG file (values 1000..58000)
            arr16 = np.linspace(1000, 58000, 120 * 160, dtype=np.uint16).reshape((120, 160))
            dng_path = root / "sensor16.dng"
            Image.fromarray(arr16).save(dng_path, format="TIFF")

            rgb_dng = load_rgb_image(dng_path)
            self.assertEqual(rgb_dng.shape, (120, 160, 3))
            self.assertEqual(rgb_dng.dtype, np.uint8)
            self.assertGreater(int(rgb_dng.max()), 240)
            self.assertLess(int(rgb_dng.min()), 15)

            # 2. Simulated Olympus TG-7 .ORF container with both a small 80x60 thumbnail and a 1200x900 full preview
            buf_small = io.BytesIO()
            Image.new("RGB", (80, 60), color=(10, 40, 60)).save(buf_small, format="JPEG")
            buf_full = io.BytesIO()
            Image.new("RGB", (1200, 900), color=(35, 130, 165)).save(buf_full, format="JPEG", quality=92)

            orf_bytes = (
                b"IIRO\x08\x00\x00\x00"  # Olympus ORF magic header
                + b"\x00" * 128
                + buf_small.getvalue()
                + b"\x00" * 256
                + buf_full.getvalue()
                + b"\x00" * 64
            )
            orf_path = root / "P1210045.ORF"
            orf_path.write_bytes(orf_bytes)

            win = LibreQuadMainWindow(initial_path=orf_path)
            try:
                ann = win.current_annotation
                self.assertIsNotNone(ann)
                assert ann is not None
                # Must pick the 1200x900 full-res preview rather than the 80x60 thumbnail!
                self.assertEqual(ann.image_width_px, 1200)
                self.assertEqual(ann.image_height_px, 900)
            finally:
                win.close()

    def test_gopro_and_dome_lens_undistortion_and_dialog_persistence(self) -> None:
        # Synthetic checkerboard/grid with a bright center pixel
        src = np.full((240, 320, 3), 40, dtype=np.uint8)
        src[::30, :, :] = 210
        src[:, ::30, :] = 210
        src[118:122, 158:162, :] = [255, 60, 60]

        # Identity check
        ident = undistort_rgb_image(src, LensCorrectionSettings(enabled=False))
        np.testing.assert_array_equal(ident, src)

        # GoPro Wide flat-port preset
        gopro = lens_settings_from_preset("gopro_wide_flatport")
        self.assertTrue(gopro.enabled)
        self.assertLess(gopro.k1, -0.20)
        warped = undistort_rgb_image(src, gopro)
        self.assertEqual(warped.shape, src.shape)
        self.assertEqual(warped.dtype, np.uint8)
        # Optical center remains anchored on the red center target
        self.assertGreater(int(warped[120, 160, 0]), 220)
        # Outer regions are remapped (not identical to raw distorted input)
        self.assertFalse(np.array_equal(warped, src))

        # Test LensCorrectionDialog & MainWindow round-trip
        dlg = LensCorrectionDialog(src, gopro)
        try:
            cur = dlg.current_settings()
            self.assertTrue(cur.enabled)
            self.assertEqual(cur.profile_name, "gopro_wide_flatport")
            self.assertAlmostEqual(cur.k1, -0.24, places=4)
        finally:
            dlg.close()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            win = LibreQuadMainWindow()
            try:
                win.apply_lens_correction(gopro)
                assert win.current_annotation is not None
                self.assertTrue(win.current_annotation.lens_correction.enabled)
                saved = win.save_native_to(root / "gopro_quad.lquad.json")
            finally:
                win.close()

            win2 = LibreQuadMainWindow(initial_path=saved)
            try:
                assert win2.current_annotation is not None
                self.assertTrue(win2.current_annotation.lens_correction.enabled)
                self.assertEqual(win2.current_annotation.lens_correction.profile_name, "gopro_wide_flatport")
            finally:
                win2.close()


if __name__ == "__main__":
    unittest.main()
