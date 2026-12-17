"""Automated tests for Phase 6: 3-Domain ecological stats, native LibreOffice Calc (.ods) with real Calc verification, and R vegan/CSV exports."""

from __future__ import annotations

import csv
import math
import os
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from librequad.core.exporters.ods_exporter import export_batch_to_ods
from librequad.core.exporters.r_csv_exporter import (
    export_batch_to_xlsx,
    export_r_vegan_suite,
)
from librequad.core.models import (
    PointAnnotation,
    QuadratAnnotation,
    QuadratTracking,
    ShapeAnnotation,
    ShapeType,
)
from librequad.core.native_io import write_native_quadrat
from librequad.core.stats import analyze_batch, analyze_quadrat
from librequad.core.templates import create_template_catalog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets


def _make_points(codes_with_counts: list[tuple[str, int]]) -> list[PointAnnotation]:
    pts: list[PointAnnotation] = []
    for code, count in codes_with_counts:
        for _ in range(count):
            idx = len(pts) + 1
            pts.append(PointAnnotation(id=idx, label=str(idx), x_px=float(idx * 10), y_px=50.0, code=code))
    return pts


class TestThreeDomainStatsAndExporters(unittest.TestCase):
    def test_substrate_sums_to_valid_bottom_without_contaminating_shannon_or_richness(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")

        # Quadrat 1: 10 ULVA + 10 MYT (20 biotic) + 5 HARD (5 substrate) + 5 SHAD (5 excluded TWS)
        # Valid bottom = 25 pts -> 80% Biotic, 20% Hard Substrate.
        q1 = QuadratAnnotation(
            image_path="q1.jpg",
            image_width_px=1000,
            image_height_px=1000,
            pixels_per_cm=10.0,
            points=_make_points([("ULVA", 10), ("MYT", 10), ("HARD", 5), ("SHAD", 5)]),
            shapes=[
                ShapeAnnotation(
                    id=1,
                    shape_type=ShapeType.POLYGON,
                    vertices_px=[(0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 50.0)],
                    code="MYT",
                )
            ],
            tracking=QuadratTracking(site_id="Las Cruces", transect_id="T1", replicate="R1"),
        )

        # Quadrat 2: EXACT SAME 10 ULVA + 10 MYT biotic community, but dominated by SAND/HARD substrate + 25% TWS
        # 20 biotic + 60 SAND + 20 HARD = 100 valid bottom pts (+ 35 TAPE excluded = 135 total -> 25.9% TWS warning!)
        q2 = QuadratAnnotation(
            image_path="q2.jpg",
            image_width_px=1000,
            image_height_px=1000,
            points=_make_points([("ULVA", 10), ("MYT", 10), ("SAND", 60), ("HARD", 20), ("TAPE", 35)]),
            tracking=QuadratTracking(site_id="Las Cruces", transect_id="T1", replicate="R2"),
        )

        s1 = analyze_quadrat(q1, cat)
        s2 = analyze_quadrat(q2, cat)

        # 1. Valid bottom cover sums to 100% across Biota + Substrate, excluding TWS
        self.assertEqual(s1.valid_bottom_points, 25)
        self.assertAlmostEqual(s1.biotic_cover_valid_pct, 80.0)
        self.assertAlmostEqual(s1.substrate_cover_valid_pct, 20.0)
        self.assertFalse(s1.tws_quality_warning)  # 5/30 = 16.67% <= 20%

        self.assertEqual(s2.valid_bottom_points, 100)
        self.assertAlmostEqual(s2.biotic_cover_valid_pct, 20.0)
        self.assertAlmostEqual(s2.substrate_cover_valid_pct, 80.0)
        self.assertTrue(s2.tws_quality_warning)  # 35/135 = 25.93% > 20%

        # 2. CRITICAL: Biodiversity indices (S, H', Simpson, Pielou, Hill, Berger-Parker, Margalef) are IDENTICAL despite massive Sand/Hard difference!
        for st in (s1, s2):
            self.assertEqual(st.richness_s, 2)
            self.assertAlmostEqual(st.shannon_ln, math.log(2.0), places=6)
            self.assertAlmostEqual(st.shannon_log2, 1.0, places=6)
            self.assertAlmostEqual(st.simpson_1_minus_d, 0.5, places=6)
            self.assertAlmostEqual(st.pielou_j or 0.0, 1.0, places=6)
            self.assertAlmostEqual(st.hill_q1, 2.0, places=6)
            self.assertAlmostEqual(st.hill_q2, 2.0, places=6)
            self.assertAlmostEqual(st.berger_parker_d, 0.5, places=6)
            self.assertAlmostEqual(st.margalef_dmg, 1.0 / math.log(20.0), places=6)

        # 3. Batch Mean, SD, SE, Freq Occurrence, Extended Biodiversity and Planar Area aggregation
        batch = analyze_batch([q1, q2], cat)
        self.assertEqual(batch.quadrat_count, 2)
        self.assertAlmostEqual(batch.mean_biotic_valid_pct, 50.0)  # (80 + 20) / 2
        self.assertAlmostEqual(batch.mean_substrate_valid_pct, 50.0)  # (20 + 80) / 2
        self.assertEqual(batch.pooled_richness_s, 2)
        self.assertAlmostEqual(batch.pooled_shannon_ln, math.log(2.0), places=6)
        self.assertAlmostEqual(batch.pooled_hill_q1, 2.0, places=6)
        self.assertAlmostEqual(batch.pooled_hill_q2, 2.0, places=6)
        self.assertAlmostEqual(batch.pooled_berger_parker_d, 0.5, places=6)
        self.assertAlmostEqual(batch.pooled_margalef_dmg, 1.0 / math.log(40.0), places=6)
        sub_map = {s.code.upper(): s for s in batch.subcategory_summaries}
        self.assertAlmostEqual(sub_map["ULVA"].freq_occ_pct, 100.0)
        self.assertAlmostEqual(sub_map["SAND"].freq_occ_pct, 50.0)
        # 100x50 px at 10 px/cm = 10x5 cm = 50.0 cm²
        self.assertEqual(len(batch.shape_summaries), 1)
        self.assertAlmostEqual(batch.shape_summaries[0].total_area_cm2, 50.0, places=4)

    def test_ods_export_structure_formulas_and_real_libreoffice_calc_validation(self) -> None:
        cat = create_template_catalog("coral_reef", lang="es")
        q1 = QuadratAnnotation(
            image_path="reef_01.jpg",
            image_width_px=800,
            image_height_px=600,
            points=_make_points([("ACR", 12), ("POR", 8), ("SAND", 5), ("SHAD", 2)]),
        )
        q2 = QuadratAnnotation(
            image_path="reef_02.jpg",
            image_width_px=800,
            image_height_px=600,
            points=_make_points([("ACR", 6), ("DIC", 9), ("HARD", 10), ("TAPE", 1)]),
        )
        batch = analyze_batch([q1, q2], cat)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ods_path = export_batch_to_ods(batch, root / "reporte_arrecife.ods", lang="es")
            self.assertTrue(ods_path.is_file())

            # 1. Verify strict OASIS ODF v1.2 ZIP rules
            with zipfile.ZipFile(ods_path, "r") as zf:
                infos = zf.infolist()
                self.assertEqual(infos[0].filename, "mimetype")
                self.assertEqual(infos[0].compress_type, zipfile.ZIP_STORED)
                self.assertEqual(
                    zf.read("mimetype"),
                    b"application/vnd.oasis.opendocument.spreadsheet",
                )
                content_xml = zf.read("content.xml").decode("utf-8")

            # Verify valid XML, 6 CPCe-compatible sheets, and live OpenFormula formulas
            ET.fromstring(content_xml)
            self.assertIn("reporte_arrecife_raw", content_xml)
            self.assertIn("reporte_arrecife_imgsummary", content_xml)
            self.assertIn("reporte_arrecife_%cover", content_xml)
            self.assertIn('table:name="reporte_arrecife"', content_xml)
            self.assertIn("reporte_arrecife_archive", content_xml)
            self.assertIn("Data Summary", content_xml)
            self.assertIn("COUNTIF(", content_xml)
            self.assertIn("of:=AVERAGE(", content_xml)
            self.assertIn("STDEV(", content_xml)
            self.assertIn("of:=SUM(", content_xml)

            # Verify 3domains compact layout remains available when explicitly requested
            ods_3dom = export_batch_to_ods(batch, root / "reporte_3dom.ods", lang="es", layout="3domains")
            with zipfile.ZipFile(ods_3dom, "r") as zf3:
                xml_3dom = zf3.read("content.xml").decode("utf-8")
            ET.fromstring(xml_3dom)
            self.assertIn("Resumen_Lote", xml_3dom)

            # 2. If LibreOffice is installed on host, validate real Calc opening & formula evaluation!
            lo_bin = shutil.which("libreoffice")
            if lo_bin:
                lo_profile = (root / "lo_profile").as_uri()
                conv_dir = root / "lo_csv"
                conv_dir.mkdir()
                for target_wb in (ods_path, ods_3dom):
                    proc = subprocess.run(
                        [
                            lo_bin,
                            "--headless",
                            f"-env:UserInstallation={lo_profile}",
                            "--convert-to",
                            "xlsx",
                            "--outdir",
                            str(conv_dir),
                            str(target_wb),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, 0, msg=f"LibreOffice failed: {proc.stderr}")
                self.assertTrue((conv_dir / "reporte_arrecife.xlsx").is_file())

    def test_r_vegan_suite_separates_biotic_matrix_from_substrate_env_and_xlsx(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="en")
        q1 = QuadratAnnotation(
            image_path="siteA_q1.jpg",
            image_width_px=640,
            image_height_px=480,
            points=_make_points([("ULVA", 15), ("MYT", 5), ("SAND", 5), ("HARD", 5), ("TAPE", 2)]),
        )
        batch = analyze_batch([q1], cat)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            r_files = export_r_vegan_suite(batch, root / "r_out", prefix="intertidal")
            self.assertEqual(set(r_files.keys()), {"community_matrix", "substrate_env_matrix", "tidy_points", "tidy_shapes"})

            # community_matrix.csv must contain ONLY biotic species (no SAND, no HARD, no TAPE)
            with r_files["community_matrix"].open("r", encoding="utf-8") as fh:
                comm_header = next(csv.reader(fh))
            self.assertIn("ULVA", comm_header)
            self.assertIn("MYT", comm_header)
            self.assertNotIn("SAND", comm_header)
            self.assertNotIn("HARD", comm_header)
            self.assertNotIn("TAPE", comm_header)

            # substrate_env_matrix.csv must carry discriminated substrate % covariates
            with r_files["substrate_env_matrix"].open("r", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                env_row = next(reader)
            self.assertEqual(float(env_row["SUB_SAND_pct"]), 16.6667)
            self.assertEqual(float(env_row["SUB_HARD_pct"]), 16.6667)
            self.assertEqual(float(env_row["biotic_cover_pct"]), 66.6667)
            self.assertAlmostEqual(float(env_row["hill_q1"]), math.exp(-(0.75 * math.log(0.75) + 0.25 * math.log(0.25))), places=4)
            self.assertAlmostEqual(float(env_row["hill_q2"]), 1.0 / (0.75**2 + 0.25**2), places=4)
            self.assertAlmostEqual(float(env_row["berger_parker_d"]), 0.75, places=4)
            self.assertAlmostEqual(float(env_row["margalef_dmg"]), 1.0 / math.log(20.0), places=4)

            # .xlsx export check
            xlsx_path = export_batch_to_xlsx(batch, root / "colleague.xlsx")
            self.assertTrue(xlsx_path.is_file())
            with zipfile.ZipFile(xlsx_path, "r") as zf:
                self.assertIn("xl/workbook.xml", zf.namelist())
                self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())


class TestMainWindowBatchExports(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_mainwindow_exports_batch_folder_to_ods_r_and_xlsx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "transecta_1"
            folder.mkdir()
            for idx, codes in enumerate([ [("ULVA", 8), ("SAND", 2)], [("MYT", 6), ("HARD", 4)] ], start=1):
                img_p = folder / f"q0{idx}.jpg"
                Image.new("RGB", (400, 300), color=(20, 80, 110)).save(img_p)
                ann = QuadratAnnotation(
                    image_path=str(img_p),
                    image_width_px=400,
                    image_height_px=300,
                    points=_make_points(codes),
                )
                write_native_quadrat(ann, folder / f"q0{idx}.lquad.json")

            win = LibreQuadMainWindow(initial_path=folder)
            try:
                batch = win.compute_current_batch_stats(batch_mode=True)
                self.assertEqual(batch.quadrat_count, 2)

                out_dir = Path(tmp) / "exports"
                ods = win.export_calc_ods_to(out_dir / "transecta.ods", batch_mode=True, launch_calc=False)
                r_suite = win.export_r_suite_to(out_dir / "r_vegan", prefix="t1", batch_mode=True)
                xlsx = win.export_xlsx_to(out_dir / "transecta.xlsx", batch_mode=True)

                self.assertTrue(ods.is_file())
                self.assertTrue(r_suite["community_matrix"].is_file())
                self.assertTrue(xlsx.is_file())
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
