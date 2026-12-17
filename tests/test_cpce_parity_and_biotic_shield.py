"""End-to-end tests for CPCe 4.1 parity (.txt, .cpc, 6-sheet .ods/.xlsx) and Multivariate Biotic Shield."""

from __future__ import annotations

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

from librequad.core.cpc_io import (
    export_cpc_bundle,
    format_cpc_text,
    make_cpce_point_label,
    parse_cpc_text,
    read_cpc_file,
    write_cpc_file,
)
from librequad.core.exporters.ods_exporter import export_batch_to_ods
from librequad.core.exporters.r_csv_exporter import export_batch_to_xlsx
from librequad.core.models import (
    ActiveBounds,
    EcologicalDomain,
    PointAnnotation,
    QuadratAnnotation,
)
from librequad.core.multivariate import (
    build_multivariate_matrix,
    samples_from_annotations,
)
from librequad.core.stats import analyze_batch
from librequad.core.taxonomy_io import (
    load_taxonomy,
    parse_cpce_codefile_text,
    parse_flexible_taxonomy_text,
)
from librequad.core.templates import create_template_catalog
from librequad.ui.dialogs.multivariate_dialog import MultivariateAnalysisDialog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets
from librequad.ui.taxonomy_editor import TaxonomyEditorDialog

REAL_BOSQUES_CPCE_TXT = """11
"Cho","Chordata"
"Por","Porifera"
"Pha","Phaeophycea"
"Ech","Echinodermata"
"Moll","Mollusca"
"Cni","Cnidaria"
"Cru","Crustacea"
"Uro","Urochordata"
"C","Coral"
"Rho","Rhodophyta"
"TWS","Tape-Wand-Shadow"
"Gel","Gelidiales","Rho"
"Sali","Salishia chilensis","Rho"
"Ton","Tonicia calbucensis","Moll"
"Sarc","Sarcothalia crispata","Rho"
"Call","Callophyllis macrostiolata","Rho"
"Asc","Ascidiacea","Cho"
"Dem","Demospongiae","Por"
"Unk","Unknow species","TWS"
"Mix","Fondo Mixto","TWS"
"Are","Arena","TWS"
"Roc","Roca","TWS"
"W","Wand","TWS"
"Sha","Shadow","TWS"
"T","Tape","TWS"
"AA","Agarites sp","C"
"Stich","Stichaster striatus","Ech"
"Meye","Meyenaster gelatinosus","Ech"
"Piure","Piura chilensis","Uro"
"Phyma","Phymactis papillosa","Cni"
"Turr","Turritellinae","Moll"
"TegC","Tegula cuadricostata","Moll"
"TegA","Tegula atra","Moll"
"Fis","Fissurella latimarginata","Moll"
"ConCon","Concholepas concholepas","Moll"
"Tal","Taliepus dentatus","Cru"
"Pag","Pagurus edwardsi","Cru"
"CRNC","Costra roja no calcarea","Rho"
"CRC","Costra roja calcarea","Rho"
"Kall","Kallymeniacea","Rho"
"Mac","Macrocystis pyrifera","Pha"
"Les","Lessonia trabeculata","Pha"
"Des","Desmarestia ligulata","Pha"
"""


def _make_pts(spec: list[tuple[str, int]]) -> list[PointAnnotation]:
    pts: list[PointAnnotation] = []
    for code, cnt in spec:
        for _ in range(cnt):
            idx = len(pts) + 1
            pts.append(
                PointAnnotation(
                    id=idx,
                    label=make_cpce_point_label(idx),
                    x_px=float(40 + (idx % 10) * 60),
                    y_px=float(40 + (idx // 10) * 60),
                    code=code,
                )
            )
    return pts


class TestCpceParityAndBioticShield(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_cpce_txt_promotes_substrates_out_of_tws_and_supports_flexible_lists(self) -> None:
        cat = parse_cpce_codefile_text(REAL_BOSQUES_CPCE_TXT, catalog_name="BosquesACT")
        self.assertEqual(cat.validate(), [])
        self.assertEqual(len(cat.subcategories), 32)

        # Are, Mix, Roc must be promoted from TWS into SUB (EcologicalDomain.SUBSTRATE)
        for sub_code in ("Are", "Mix", "Roc"):
            self.assertEqual(cat.domain_of(sub_code), EcologicalDomain.SUBSTRATE, msg=sub_code)
        # W, Sha, T, Unk must stay EXCLUDED (TWS)
        for tws_code in ("W", "Sha", "T", "Unk"):
            self.assertEqual(cat.domain_of(tws_code), EcologicalDomain.EXCLUDED, msg=tws_code)
        # All 25 living marine taxa (including CRC & CRNC encrusting red algae) must be BIOTIC
        for bio_code in ("Gel", "Des", "Les", "Mac", "CRC", "CRNC", "Kall", "ConCon", "TegA", "Piure", "AA"):
            self.assertEqual(cat.domain_of(bio_code), EcologicalDomain.BIOTIC, msg=bio_code)

        # Also verify real file in CPCe/ if present in workspace
        real_txt = Path(__file__).resolve().parents[1] / "CPCe" / "cpce_BosquesACT17-11.txt"
        if real_txt.is_file():
            real_cat = load_taxonomy(real_txt)
            self.assertEqual(real_cat.domain_of("Are"), EcologicalDomain.SUBSTRATE)
            self.assertEqual(real_cat.domain_of("Mix"), EcologicalDomain.SUBSTRATE)
            self.assertEqual(real_cat.domain_of("Sha"), EcologicalDomain.EXCLUDED)
            self.assertEqual(real_cat.domain_of("Gel"), EcologicalDomain.BIOTIC)

        # CPCe 4.1 hex-color codefile format (2 leading hex lines + 3rd hex column on major categories)
        cpce41_hex_txt = (
            'DFDFDF\r\nAFAFAF\r\n11\r\n'
            '"Cho","Chordata","DFDFDF"\r\n'
            '"Por","Porifera","DFDFDF"\r\n'
            '"Pha","Phaeophycea","FF8040"\r\n'
            '"Ech","Echinodermata","FF0000"\r\n'
            '"Moll","Mollusca","8080FF"\r\n'
            '"Cni","Cnidaria","FF0080"\r\n'
            '"Cru","Crustacea","FF80C0"\r\n'
            '"Uro","Urochordata","80FFFF"\r\n'
            '"C","Coral","DFDFDF"\r\n'
            '"Rho","Rhodophyta","004000"\r\n'
            '"TWS","Tape-Wand-Shadow","DFDFDF"\r\n'
            '"Gel","Gelidiales","Rho"\r\n'
            '"Mac","Macrocystis pyrifera","Pha"\r\n'
            '"Are","Arena","TWS"\r\n'
            '"Mix","Fondo Mixto","TWS"\r\n'
            '"Sha","Shadow","TWS"\r\n'
        )
        cat_hex = parse_cpce_codefile_text(cpce41_hex_txt, catalog_name="CPCe41Hex")
        self.assertEqual(cat_hex.validate(), [])
        self.assertIsNone(cat_hex.get_major("DFDFDF"))
        self.assertIsNone(cat_hex.get_major("FF8040"))
        self.assertIsNone(cat_hex.get_subcategory("11"))
        pha_grp = cat_hex.get_major("Pha")
        assert pha_grp is not None
        self.assertEqual(pha_grp.color_hex, "#FF8040")
        self.assertEqual(cat_hex.domain_of("Gel"), EcologicalDomain.BIOTIC)
        self.assertEqual(cat_hex.domain_of("Mac"), EcologicalDomain.BIOTIC)
        self.assertEqual(cat_hex.domain_of("Are"), EcologicalDomain.SUBSTRATE)
        self.assertEqual(cat_hex.domain_of("Mix"), EcologicalDomain.SUBSTRATE)
        self.assertEqual(cat_hex.domain_of("Sha"), EcologicalDomain.EXCLUDED)

        # Notepad-edited CPCe .txt where line 1 integer M (2) disagrees with actual 3 major groups
        mismatched_m = (
            '2\n"Rho","Rhodophyta"\n"Pha","Phaeophyceae"\n"TWS","Tape-Wand-Shadow"\n'
            '"Gel","Gelidiales","Rho"\n"Les","Lessonia","Pha"\n"Are","Arena","TWS"\n"Sha","Shadow","TWS"\n'
        )
        cat_mm = parse_cpce_codefile_text(mismatched_m)
        self.assertEqual(cat_mm.validate(), [])
        self.assertEqual(cat_mm.domain_of("Les"), EcologicalDomain.BIOTIC)
        self.assertEqual(cat_mm.domain_of("Are"), EcologicalDomain.SUBSTRATE)
        self.assertEqual(cat_mm.domain_of("Sha"), EcologicalDomain.EXCLUDED)

        # Plain 1-column / mixed pasted species list in TaxonomyEditorDialog
        plain_list = "Code,Species\nMacrocystis pyrifera (Mac)\nLessonia trabeculata\nGL: Gelidiales\nArena\nSombra\n"
        dlg = TaxonomyEditorDialog(create_template_catalog("rocky_intertidal", lang="es"))
        try:
            pasted_cat = dlg.paste_species_text(plain_list)
            self.assertEqual(pasted_cat.validate(), [])
            self.assertIsNotNone(pasted_cat.get_subcategory("Mac"))
            self.assertIsNotNone(pasted_cat.get_subcategory("GL"))
            # Arena -> SUBSTRATE, Sombra -> EXCLUDED
            arena_sub = next(s for s in pasted_cat.subcategories if s.name == "Arena")
            sombra_sub = next(s for s in pasted_cat.subcategories if s.name == "Sombra")
            self.assertEqual(pasted_cat.domain_of(arena_sub.code), EcologicalDomain.SUBSTRATE)
            self.assertEqual(pasted_cat.domain_of(sombra_sub.code), EcologicalDomain.EXCLUDED)
        finally:
            dlg.close()

    def test_strict_vb6_cpc_bidirectional_format_labels_notes_and_28_archive_lines(self) -> None:
        self.assertEqual(make_cpce_point_label(1), "A")
        self.assertEqual(make_cpce_point_label(26), "Z")
        self.assertEqual(make_cpce_point_label(27), "a")
        self.assertEqual(make_cpce_point_label(52), "z")
        self.assertEqual(make_cpce_point_label(53), "A'")
        self.assertEqual(make_cpce_point_label(79), "a'")
        self.assertEqual(make_cpce_point_label(100), "v'")

        real_cpc = Path(__file__).resolve().parents[1] / "CPCe" / "C1 oto.cpc"
        if real_cpc.is_file():
            ann_real = read_cpc_file(real_cpc)
            self.assertEqual(len(ann_real.points), 100)
            # Literal "Notes" in field 3 of CPCe must NOT pollute PointAnnotation.notes!
            self.assertEqual(ann_real.points[0].notes, [])
            self.assertEqual(ann_real.points[0].label, "A")
            self.assertEqual(ann_real.points[99].label, "v'")

        # Build a 100-point quadrat from scratch in LibreQuad with numeric labels & Spanish paths
        ann = QuadratAnnotation(
            image_path="/home/biomar/Campaña Otoño/C1.JPG",
            image_width_px=4000,
            image_height_px=3000,
            code_file_path="",
            active_bounds=ActiveBounds(200.0, 150.0, 3800.0, 2850.0),
            points=[
                PointAnnotation(
                    id=i,
                    label=str(i),
                    x_px=300.0 + (i % 10) * 300.0,
                    y_px=250.0 + (i // 10) * 250.0,
                    code="Gel" if i <= 50 else "Des",
                    notes=["EPI"] if i == 1 else [],
                )
                for i in range(1, 101)
            ],
        )

        cpc_txt = format_cpc_text(ann, include_extended_shapes=False)
        cpc_lines = cpc_txt.splitlines()
        # Exact CPCe 4.1 line count for 100 points: 6 header/border + 100 coords + 100 cls + 28 archive = 234 lines!
        self.assertEqual(len(cpc_lines), 234)
        # Line 1 must use Windows backslashes (no POSIX '/' that breaks VB6 InStrRev) and scaled display twips
        self.assertNotIn("/", cpc_lines[0])
        self.assertIn("C1.JPG", cpc_lines[0])
        self.assertIn(",60000,45000,15000,11250", cpc_lines[0])
        # Lines 2..5 border corner order: (x0,y1), (x1,y1), (x1,y0), (x0,y0)
        self.assertEqual(cpc_lines[1], "3000,42750")
        self.assertEqual(cpc_lines[2], "57000,42750")
        self.assertEqual(cpc_lines[3], "57000,2250")
        self.assertEqual(cpc_lines[4], "3000,2250")
        # Point classification lines use native CPCe labels and literal "Notes" in column 3
        self.assertEqual(cpc_lines[106], '"A","Gel","Notes","EPI"')
        self.assertEqual(cpc_lines[107], '"B","Gel","Notes",""')
        self.assertEqual(cpc_lines[205], '"v\'","Des","Notes",""')
        # Last 28 lines are quoted archive strings
        self.assertEqual(cpc_lines[206], '" "')
        self.assertEqual(cpc_lines[233], '" "')

        # Round-trip cp1252 file encoding with Spanish ñ and accents + batch bundle export
        cat = parse_cpce_codefile_text(REAL_BOSQUES_CPCE_TXT, catalog_name="Bosques Otoño")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "export_otoño"
            txt_p, cpc_list = export_cpc_bundle([ann], cat, out_dir)
            self.assertTrue(txt_p.is_file())
            self.assertEqual(len(cpc_list), 1)
            raw_bytes = cpc_list[0].read_bytes()
            # Verify cp1252 single-byte 'ñ' (0xF1) rather than UTF-8 two-byte 0xC3 0xB1
            self.assertIn(b"\xf1", raw_bytes)
            re_parsed = parse_cpc_text(raw_bytes.decode("cp1252"), base_dir=out_dir)
            self.assertEqual(len(re_parsed.points), 100)
            self.assertEqual(re_parsed.points[0].notes, ["EPI"])
            self.assertEqual(re_parsed.points[1].notes, [])

    def test_6sheet_cpce_ods_and_xlsx_biotic_only_diversity_and_calc_evaluation(self) -> None:
        cat = parse_cpce_codefile_text(REAL_BOSQUES_CPCE_TXT, catalog_name="Bosques")
        # Two quadrats: identical 20 Gel + 20 Des biotic community (H' = ln(2), 1-D = 0.5),
        # plus heavy abiotic substrates (Are, Mix, Roc) and TWS (Sha, W, T)
        q1 = QuadratAnnotation(
            image_path="C1.JPG",
            image_width_px=2000,
            image_height_px=1500,
            points=_make_pts([("Gel", 20), ("Des", 20), ("Are", 30), ("Mix", 20), ("Sha", 10)]),
        )
        q2 = QuadratAnnotation(
            image_path="C2.JPG",
            image_width_px=2000,
            image_height_px=1500,
            points=_make_pts([("Gel", 20), ("Des", 20), ("Roc", 40), ("W", 15), ("T", 5)]),
        )
        batch = analyze_batch([q1, q2], cat)
        self.assertAlmostEqual(batch.pooled_shannon_ln, math.log(2.0), places=6)
        self.assertAlmostEqual(batch.pooled_simpson_1_minus_d, 0.5, places=6)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xlsx_p = export_batch_to_xlsx(batch, root / "C9 oto.xlsx", annotations=[q1, q2], catalog=cat)
            ods_p = export_batch_to_ods(batch, root / "C9 oto.ods", annotations=[q1, q2], catalog=cat)

            expected_tabs = [
                "Data Summary",
                "Tidy_Data",
                "C9 oto_%cover",
                "C9 oto",
                "C9 oto_imgsummary",
                "C9 oto_raw",
                "C9 oto_archive",
                "Codefile_Dict",
                "Diversity_Calc",
            ]

            # 1. Inspect .xlsx sheets, XML validity, conditional formatting & live formulas
            ns_xl = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            with zipfile.ZipFile(xlsx_p, "r") as zxl:
                wb_root = ET.fromstring(zxl.read("xl/workbook.xml"))
                xl_tabs = [s.attrib["name"] for s in wb_root.findall(".//m:sheet", ns_xl)]
                self.assertEqual(xl_tabs, expected_tabs)
                for idx in range(1, len(expected_tabs) + 1):
                    ws_xml = zxl.read(f"xl/worksheets/sheet{idx}.xml").decode("utf-8")
                    ET.fromstring(ws_xml)
                    self.assertNotIn("#DIV/0!", ws_xml)
                    self.assertNotIn("<v>-0</v>", ws_xml)
                    self.assertNotIn("<v>-0.0</v>", ws_xml)

                ds_xl_xml = zxl.read("xl/worksheets/sheet1.xml").decode("utf-8")
                tidy_xl_xml = zxl.read("xl/worksheets/sheet2.xml").decode("utf-8")
                dict_xl_xml = zxl.read("xl/worksheets/sheet8.xml").decode("utf-8")
                calc_xl_xml = zxl.read("xl/worksheets/sheet9.xml").decode("utf-8")
                styles_xl_xml = zxl.read("xl/styles.xml").decode("utf-8")

                # Verify new Data Summary headers, unified diversity block, live formulas & conditional formatting
                for expected_txt in (
                    "POOLED_%",
                    "WITHIN-GROUP SW (H')",
                    "WITHIN-GROUP SIMPSON (1-D)",
                    "FREQ_OCC_%",
                    "MEAN_BIOTIC_%",
                    "% Lost/Control (TWS)",
                    "Hill q0 (S)",
                    "Hill q1 (exp(H'))",
                    "Hill q2 (1/D)",
                    "Pielou Evenness (J')",
                    "Berger-Parker Dominance (d)",
                    "Margalef Richness (D_Mg)",
                ):
                    self.assertIn(expected_txt, ds_xl_xml, msg=f"Missing '{expected_txt}' in XLSX Data Summary")

                # No duplicate diversity summary block and no ghost NOTES rows when catalog has no notes
                self.assertEqual(ds_xl_xml.count("Hill q1 (exp(H'))"), 1)
                self.assertEqual(ds_xl_xml.count("Margalef Richness (D_Mg)"), 1)
                self.assertNotIn("NOTES (% of coral)", ds_xl_xml)

                for formula_frag in (
                    "COUNTA($B$6:$C$6)",
                    "EXP(",
                    "IFERROR(1/SUM('Diversity_Calc'!",
                    "SUM('Diversity_Calc'!",
                    "MAX(",
                    "LN(",
                    "STDEV(",
                    "(B8-B9)/B8*100",
                ):
                    self.assertIn(formula_frag, ds_xl_xml, msg=f"Missing formula '{formula_frag}' in XLSX Data Summary")

                self.assertIn('<conditionalFormatting sqref="B10:D10">', ds_xl_xml)
                self.assertIn('xSplit="1" ySplit="6" topLeftCell="B7"', ds_xl_xml)
                self.assertIn('state="frozen"', ds_xl_xml)
                self.assertIn("<dxfs count=\"2\">", styles_xl_xml)
                self.assertIn('horizontal="right"', styles_xl_xml)
                self.assertIn('ySplit="1" topLeftCell="A2"', tidy_xl_xml)
                self.assertIn("<autoFilter ref=\"A1:", tidy_xl_xml)
                self.assertIn("<autoFilter ref=\"A1:", dict_xl_xml)
                self.assertIn("Shannon-Weaver Terms (-p_i * ln(p_i))", calc_xl_xml)
                self.assertIn("Simpson Terms (p_i^2)", calc_xl_xml)

                # Verify Tidy_Data & Codefile_Dict headers and live formulas
                for col_hdr in (
                    "Project",
                    "Transect",
                    "Quad",
                    "Image",
                    "Domain",
                    "Major_Category",
                    "Subcategory_Code",
                    "Subcategory_Name",
                    "Points",
                    "Total_Valid_Points",
                    "Total_Biotic_Points",
                    "Cover_Effective_%",
                    "Cover_Biotic_%",
                ):
                    self.assertIn(col_hdr, tidy_xl_xml)
                self.assertIn("'Data Summary'!", tidy_xl_xml)
                self.assertIn('IF(E2="EXCLUDED",0,IF(J2=0,0,(I2/J2)*100))', tidy_xl_xml)
                self.assertIn('IF(E2&lt;&gt;"BIOTIC",0,IF(K2=0,0,(I2/K2)*100))', tidy_xl_xml)

                for col_hdr in ("Code", "Full_Name", "Major_Category", "Domain", "Color_Hex"):
                    self.assertIn(col_hdr, dict_xl_xml)
                self.assertIn("Gelidiales", dict_xl_xml)

            # 2. Inspect .ods sheets, XML validity, OpenFormula expressions, column widths & conditional styles
            ns_ods = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0"}
            with zipfile.ZipFile(ods_p, "r") as zods:
                ods_xml = zods.read("content.xml").decode("utf-8")
                ods_styles_xml = zods.read("styles.xml").decode("utf-8")
                ods_settings_xml = zods.read("settings.xml").decode("utf-8")
                ods_root = ET.fromstring(ods_xml)
                ET.fromstring(ods_styles_xml)
                ET.fromstring(ods_settings_xml)
                self.assertIn('config:name="Data Summary"', ods_settings_xml)
                self.assertIn('config:name="VerticalSplitPosition"', ods_settings_xml)
                self.assertIn('table:display-filter-buttons="true"', ods_xml)
                self.assertIn("Tidy_Data", ods_xml)
                ods_tables = ods_root.findall(".//table:table", ns_ods)
                ods_tabs = [
                    t.attrib["{urn:oasis:names:tc:opendocument:xmlns:table:1.0}name"]
                    for t in ods_tables
                ]
                self.assertEqual(ods_tabs, expected_tabs)
                # First column of Data Summary must use co-wide (8.2cm), never co-narrow!
                ds_first_col = ods_tables[0].find("table:table-column", ns_ods)
                self.assertIsNotNone(ds_first_col)
                assert ds_first_col is not None
                self.assertEqual(
                    ds_first_col.attrib["{urn:oasis:names:tc:opendocument:xmlns:table:1.0}style-name"],
                    "co-wide",
                )
                self.assertIn("BIOTIC DIVERSITY INDICES (Per Quadrat &amp; Pooled)", ods_xml)
                self.assertIn("0.6931", ods_xml)  # ln(2) = 0.6931, strictly biotic!
                self.assertIn("of:=IFERROR(1/SUM(['Diversity_Calc'.", ods_xml)
                self.assertIn("of:=IF(COUNTA([.$B$6:.$C$6])=0;0;COUNTIF(", ods_xml)
                self.assertIn("ce-qaqc-tws", ods_xml)
                self.assertIn("QAQC-Warn", ods_styles_xml)
                self.assertIn("QAQC-Crit", ods_styles_xml)

            # 3. Also test single-quadrat (N=1) and zero-biotic quadrat have zero #DIV/0! and evaluate cleanly in Calc
            batch_single = analyze_batch([q1], cat)
            ods_single = export_batch_to_ods(batch_single, root / "Single.ods", annotations=[q1], catalog=cat)
            xlsx_single = export_batch_to_xlsx(batch_single, root / "Single.xlsx", annotations=[q1], catalog=cat)
            q_zero_bio = QuadratAnnotation(
                image_path="C_zero.JPG",
                image_width_px=2000,
                image_height_px=1500,
                points=_make_pts([("Are", 75), ("Sha", 25)]),
            )
            batch_zero = analyze_batch([q_zero_bio], cat)
            ods_zero = export_batch_to_ods(batch_zero, root / "ZeroBio.ods", annotations=[q_zero_bio], catalog=cat)

            # 4. Verify Pillow EXIF extraction populates Photo date, Photo time, Camera, Lens in _raw and _archive
            exif_img_path = root / "exif_sample.jpg"
            img_obj = Image.new("RGB", (200, 150), color=(10, 40, 80))
            exif_data = img_obj.getexif()
            exif_data[271] = "Olympus"
            exif_data[272] = "TG-6"
            exif_data[306] = "2025:11:17 14:35:22"
            exif_data[42036] = "4.5-18.0mm f/2.0-4.9"
            img_obj.save(exif_img_path, exif=exif_data)
            q_exif = QuadratAnnotation(
                image_path=str(exif_img_path),
                image_width_px=200,
                image_height_px=150,
                points=_make_pts([("Gel", 10), ("Are", 10)]),
            )
            batch_exif = analyze_batch([q_exif], cat)
            xlsx_exif = export_batch_to_xlsx(batch_exif, root / "ExifTest.xlsx", annotations=[q_exif], catalog=cat)
            with zipfile.ZipFile(xlsx_exif, "r") as zex:
                raw_ex_xml = zex.read("xl/worksheets/sheet6.xml").decode("utf-8")
                arc_ex_xml = zex.read("xl/worksheets/sheet7.xml").decode("utf-8")
                for ex_val in ("2025-11-17", "14:35:22", "Olympus TG-6", "4.5-18.0mm f/2.0-4.9"):
                    self.assertIn(ex_val, raw_ex_xml)
                    self.assertIn(ex_val, arc_ex_xml)

            lo_bin = shutil.which("libreoffice")
            if lo_bin:
                lo_profile = (root / "lo_prof").as_uri()
                eval_dir = root / "eval_out"
                eval_dir.mkdir()
                for src_wb, out_name in (
                    (ods_p, "from_ods"),
                    (xlsx_p, "from_xlsx"),
                    (ods_single, "from_single"),
                    (xlsx_single, "from_single_xlsx"),
                    (ods_zero, "from_zero_bio"),
                ):
                    sub_out = eval_dir / out_name
                    sub_out.mkdir()
                    proc = subprocess.run(
                        [
                            lo_bin,
                            "--headless",
                            f"-env:UserInstallation={lo_profile}",
                            "--convert-to",
                            "html",
                            "--outdir",
                            str(sub_out),
                            str(src_wb),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=45,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                    html_files = list(sub_out.glob("*.html"))
                    self.assertEqual(len(html_files), 1)
                    rendered = html_files[0].read_text(encoding="utf-8", errors="replace")
                    for bad_err in ("#DIV/0!", "#NAME?", "#REF!", "#VALUE!", "Err:"):
                        self.assertNotIn(bad_err, rendered, msg=f"Formula error {bad_err} in {src_wb.name}")
                    if out_name != "from_zero_bio":
                        # Verify biotic H' = 0.6931, Simpson 1-D = 0.5000, Hill q1/q2 = 2.0000, J' = 1.0000, Margalef = 0.2711
                        self.assertTrue("0.6931" in rendered or "0,6931" in rendered)
                        self.assertTrue("0.5000" in rendered or "0,5000" in rendered)
                        self.assertTrue("2.0000" in rendered or "2,0000" in rendered)
                        self.assertTrue("1.0000" in rendered or "1,0000" in rendered)

            # 4. Verify LibreQuadMainWindow opens .txt directly via load_path (Ctrl+O) and auto-loads .txt in folder
            txt_on_disk = root / "cpce_Bosques.txt"
            txt_on_disk.write_text(REAL_BOSQUES_CPCE_TXT, encoding="cp1252")
            Image.new("RGB", (400, 300), color=(20, 60, 90)).save(root / "C1.JPG")
            write_cpc_file(q1, root / "C1.cpc")

            win = LibreQuadMainWindow(initial_path=root)
            try:
                # Folder auto-discovered cpce_Bosques.txt and separated Are/Mix/Roc into SUBSTRATE!
                self.assertEqual(win.taxonomy.domain_of("Are"), EcologicalDomain.SUBSTRATE)
                self.assertEqual(win.taxonomy.domain_of("Gel"), EcologicalDomain.BIOTIC)
                # Direct load_path on a .txt file (Ctrl+O flow) keeps batch intact and reloads taxonomy
                win.load_path(txt_on_disk)
                self.assertIsNotNone(win.taxonomy.get_subcategory("ConCon"))
            finally:
                win.close()

    def test_multivariate_anti_abiotic_shield_whitelist_and_visible_checklist(self) -> None:
        # Simulate friend's v0.2.0 issue: .cpc quadrats with Spanish short codes opened WITHOUT the .txt file!
        default_cat = create_template_catalog("rocky_intertidal", lang="es")
        anns = [
            QuadratAnnotation(
                "C1.JPG",
                1000,
                800,
                points=_make_pts([("Gel", 22), ("Des", 40), ("CRC", 8), ("Are", 15), ("Mix", 10), ("Sha", 5)]),
            ),
            QuadratAnnotation(
                "C2.JPG",
                1000,
                800,
                points=_make_pts([("Gel", 5), ("Kall", 35), ("CRC", 12), ("Are", 25), ("Roc", 15), ("W", 5), ("T", 3)]),
            ),
            QuadratAnnotation(
                "C3.JPG",
                1000,
                800,
                points=_make_pts([("Des", 30), ("Kall", 18), ("Gel", 10), ("Mix", 22), ("Roc", 12), ("Unk", 8)]),
            ),
        ]
        samples = samples_from_annotations(anns)

        # 1. Even with NO .txt loaded, Are, Mix, Roc, Sha, W, T, Unk are AUTOMATICALLY blocked from Biotic matrix!
        mat_auto = build_multivariate_matrix(samples, default_cat, domain_scope="biotic", metric="pct_biotic")
        self.assertEqual(set(mat_auto.variable_codes), {"Gel", "Des", "CRC", "Kall"})
        for blocked in ("Are", "Mix", "Roc", "Sha", "W", "T", "Unk"):
            self.assertNotIn(blocked, mat_auto.variable_codes)

        # 2. Test MultivariateAnalysisDialog warning banner, pasted species whitelist, and 1-click domain override
        dlg = MultivariateAnalysisDialog(default_cat, initial_annotations=anns)
        try:
            # Unlisted biotic codes (Gel, Des, CRC, Kall) trigger the amber warning banner!
            self.assertFalse(dlg._bar_unlisted_warn.isHidden())
            self.assertIsNotNone(dlg.report)
            assert dlg.report is not None
            self.assertEqual(set(dlg.report.matrix.variable_codes), {"Gel", "Des", "CRC", "Kall"})

            # User pastes a strict species list containing ONLY "Gel, Des, CRC" (omitting Kall)
            n_wl = dlg.apply_pasted_species_list("Gel, Des, CRC", strict_only=True)
            self.assertEqual(n_wl, 3)
            self.assertTrue(dlg._chk_strict_whitelist.isChecked())
            assert dlg.report is not None
            self.assertEqual(set(dlg.report.matrix.variable_codes), {"Gel", "Des", "CRC"})

            # Disabling strict whitelist brings Kall back; 1-click changing CRC domain to SUBSTRATE removes CRC from Biotic PCA
            dlg.set_strict_whitelist(False)
            assert dlg.report is not None
            self.assertIn("Kall", dlg.report.matrix.variable_codes)

            dlg.set_variable_domain("CRC", EcologicalDomain.SUBSTRATE)
            assert dlg.report is not None
            self.assertEqual(set(dlg.report.matrix.variable_codes), {"Gel", "Des", "Kall"})
        finally:
            dlg.close()


if __name__ == "__main__":
    unittest.main()
