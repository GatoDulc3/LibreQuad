"""Automated tests for bidirectional CPCe 4.1 (.cpc) I/O, DPI immunity, and Windows path resolution."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from librequad.core.cpc_io import (
    read_cpc_file,
    rebind_cpc_image_dimensions,
    write_cpc_file,
)
from librequad.core.models import (
    ActiveBounds,
    PointAnnotation,
    QuadratAnnotation,
    ShapeAnnotation,
    ShapeType,
)


class TestCpcBidirectionalIO(unittest.TestCase):
    def test_windows_path_resolution_and_120dpi_twips_immunity(self) -> None:
        """A .cpc saved on Windows at 120 DPI (12 twips/px) with uppercase paths resolves cleanly on Linux."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site_dir = root / "sitio_a"
            site_dir.mkdir()

            img_path = site_dir / "img_0042.jpg"
            Image.new("RGB", (2000, 1500), color=(20, 80, 120)).save(img_path)

            code_path = root / "codigos_bentos.txt"
            code_path.write_text('1\n"SUB","Substrate"\n"SAND","Sand","SUB"\nNOTES, NOTES, NOTES\n', encoding="utf-8")

            # Simulated Windows 120 DPI (12 twips per pixel -> 2000*12=24000, 1500*12=18000)
            cpc_120dpi = "\r\n".join(
                [
                    r'"D:\Campaña_2024\CODIGOS_BENTOS.TXT","D:\Campaña_2024\Sitio_A\IMG_0042.JPG",24000,18000,12000,9000',
                    "1200,1200",
                    "22800,1200",
                    "22800,16800",
                    "1200,16800",
                    "3",
                    "6000,3600",
                    "12000,9000",
                    "18000,14400",
                    '"A","ACR","BL",""',
                    '"B","SAND","",""',
                    '"C","SHAD","",""',
                ]
            )
            cpc_file = site_dir / "IMG_0042.cpc"
            cpc_file.write_bytes(cpc_120dpi.encode("cp1252"))

            ann = read_cpc_file(cpc_file)
            self.assertEqual(Path(ann.image_path), img_path.resolve())
            self.assertEqual(Path(ann.code_file_path), code_path.resolve())
            self.assertEqual(ann.image_width_px, 2000)
            self.assertEqual(ann.image_height_px, 1500)

            assert ann.active_bounds is not None
            self.assertAlmostEqual(ann.active_bounds.x_min, 100.0)
            self.assertAlmostEqual(ann.active_bounds.y_min, 100.0)
            self.assertAlmostEqual(ann.active_bounds.x_max, 1900.0)
            self.assertAlmostEqual(ann.active_bounds.y_max, 1400.0)

            self.assertEqual(len(ann.points), 3)
            self.assertAlmostEqual(ann.points[0].x_px, 500.0)
            self.assertAlmostEqual(ann.points[0].y_px, 300.0)
            self.assertEqual(ann.points[0].label, "A")
            self.assertEqual(ann.points[0].code, "ACR")
            self.assertEqual(ann.points[0].notes, ["BL"])

            self.assertAlmostEqual(ann.points[1].x_px, 1000.0)
            self.assertAlmostEqual(ann.points[1].y_px, 750.0)
            self.assertEqual(ann.points[1].code, "SAND")

    def test_cpc_roundtrip_preserves_bounds_points_notes_calibration_and_shapes(self) -> None:
        original = QuadratAnnotation(
            image_path="frame_01.jpg",
            image_width_px=4000,
            image_height_px=3000,
            code_file_path="intermareal.txt",
            active_bounds=ActiveBounds(200.0, 150.0, 3800.0, 2850.0),
            pixels_per_cm=80.0,
            points=[
                PointAnnotation(id=1, label="1", x_px=450.0, y_px=600.0, code="ULVA", notes=["EPI", "JUV"]),
                PointAnnotation(id=2, label="2", x_px=2100.0, y_px=1550.0, code="HARD"),
                PointAnnotation(id=3, label="3", x_px=3500.0, y_px=2700.0, code="TAPE"),
            ],
            shapes=[
                ShapeAnnotation(
                    id=1,
                    shape_type=ShapeType.POLYGON,
                    vertices_px=[(500.0, 500.0), (700.0, 500.0), (700.0, 650.0), (500.0, 650.0)],
                    code="MYT",
                    notes=["JUV"],
                )
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            cpc_out = Path(tmp) / "frame_01.cpc"
            write_cpc_file(original, cpc_out)
            reloaded = read_cpc_file(cpc_out)

            self.assertEqual(reloaded.image_width_px, 4000)
            self.assertEqual(reloaded.image_height_px, 3000)
            assert reloaded.active_bounds is not None
            self.assertAlmostEqual(reloaded.active_bounds.x_min, 200.0)
            self.assertAlmostEqual(reloaded.active_bounds.y_max, 2850.0)
            self.assertAlmostEqual(reloaded.pixels_per_cm or 0.0, 80.0)

            self.assertEqual(len(reloaded.points), 3)
            self.assertEqual(reloaded.points[0].code, "ULVA")
            self.assertEqual(reloaded.points[0].notes, ["EPI", "JUV"])
            self.assertAlmostEqual(reloaded.points[0].x_px, 450.0)
            self.assertAlmostEqual(reloaded.points[1].code, "HARD")

            self.assertEqual(len(reloaded.shapes), 1)
            self.assertEqual(reloaded.shapes[0].shape_type, ShapeType.POLYGON)
            self.assertEqual(reloaded.shapes[0].code, "MYT")
            self.assertEqual(len(reloaded.shapes[0].vertices_px), 4)
            self.assertAlmostEqual(reloaded.shapes[0].vertices_px[2][0], 700.0)

    def test_offline_rebind_scales_coordinates_proportionally(self) -> None:
        ann = QuadratAnnotation(
            image_path="missing.jpg",
            image_width_px=1600,
            image_height_px=1200,
            active_bounds=ActiveBounds(160.0, 120.0, 1440.0, 1080.0),
            points=[PointAnnotation(id=1, label="1", x_px=800.0, y_px=600.0, code="SAND")],
        )
        rebind_cpc_image_dimensions(ann, 3200, 2400)
        self.assertEqual(ann.image_width_px, 3200)
        self.assertAlmostEqual(ann.points[0].x_px, 1600.0)
        self.assertAlmostEqual(ann.points[0].y_px, 1200.0)
        assert ann.active_bounds is not None
        self.assertAlmostEqual(ann.active_bounds.x_max, 2880.0)


if __name__ == "__main__":
    unittest.main()
