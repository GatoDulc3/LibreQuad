"""Automated tests for Phase 11 UX Polish & Data Safety:
Autosave & batch badges, QSettings persistence & recents, Drag & Drop,
Domain filters & quick chips, Hold-H peek & vertex editing + Shapes tab,
Full Undo/Redo, and 1-Click Underwater Filter Presets.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from librequad.core.models import (
    ActiveBounds,
    EcologicalDomain,
    MajorGroup,
    PointAnnotation,
    QuadratAnnotation,
    ShapeType,
    TaxonomyCatalog,
)
from librequad.core.native_io import load_quadrat, write_native_quadrat
from librequad.core.taxonomy_io import write_cpce_codefile
from librequad.core.templates import create_template_catalog
from librequad.i18n import get_language, set_language
from librequad.ui.hotkey_edit import HotkeyCaptureEdit
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtCore, QtGui, QtWidgets, qenum
from librequad.ui.taxonomy_editor import TaxonomyEditorDialog


class TestPhase11UxPolishAndDataSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def tearDown(self) -> None:
        set_language("es")

    def test_batch_autosave_deduplication_dirty_indicator_and_status_badges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for idx in (1, 2):
                img_p = root / f"quad_{idx:02d}.jpg"
                Image.new("RGB", (600, 400), color=(30, 100, 130)).save(img_p)
                ann = QuadratAnnotation(
                    image_path=str(img_p),
                    image_width_px=600,
                    image_height_px=400,
                    active_bounds=ActiveBounds(30, 20, 570, 380, 2, 2),
                    points=[
                        PointAnnotation(id=1, label="1", x_px=150.0, y_px=120.0, code=""),
                        PointAnnotation(id=2, label="2", x_px=420.0, y_px=260.0, code=""),
                    ],
                )
                write_native_quadrat(ann, img_p.with_suffix(".lquad.json"))

            win = LibreQuadMainWindow(initial_path=root)
            try:
                # Sidecar .lquad.json files must be deduplicated so only the 2 photos appear in _file_list
                self.assertEqual(win._file_list.count(), 2)
                self.assertIn("[0/2]", win._file_list.item(0).text())
                self.assertFalse(win.is_dirty)

                # Assign 1 of 2 points on quad_01 -> dirty ● indicator appears
                win.assign_code_to_active_point("ULVA")
                self.assertTrue(win.is_dirty)
                self.assertIn("●", win.windowTitle())
                self.assertIn("[1/2] ●", win._file_list.item(0).text())

                # Switch to quad_02 -> auto-saves quad_01.lquad.json cleanly and clears dirty flag
                win._file_list.setCurrentRow(1)
                self.assertFalse(win.is_dirty)
                self.assertNotIn("●", win.windowTitle())
                self.assertIn("[1/2]", win._file_list.item(0).text())

                saved_q1 = load_quadrat(root / "quad_01.lquad.json")
                self.assertEqual(saved_q1.points[0].code, "ULVA")

                # Complete all points on quad_02 -> [2/2]
                win.assign_code_to_active_point("MYT")
                win.assign_code_to_active_point("HARD")
                self.assertIn("[2/2]", win._file_list.item(1).text())
                win.auto_save_if_needed()
                saved_q2 = load_quadrat(root / "quad_02.lquad.json")
                self.assertEqual([p.code for p in saved_q2.points], ["MYT", "HARD"])
            finally:
                win.close()

    def test_qsettings_preferences_and_recent_paths_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_file = root / "prefs.ini"
            img_p = root / "reciente_01.jpg"
            Image.new("RGB", (400, 300), color=(20, 80, 110)).save(img_p)
            ini_fmt = qenum(QtCore.QSettings, "Format", "IniFormat")

            win1 = LibreQuadMainWindow()
            try:
                win1.apply_theme("light")
                set_language("en")
                win1.assigner.set_auto_advance(False)
                win1.assigner.set_center_on_advance(True)
                win1.set_auto_save_batch(False)
                win1._act_toggle_grid.setChecked(False)
                win1.load_path(img_p)

                s_write = QtCore.QSettings(str(ini_file), ini_fmt)
                win1.save_preferences(s_write)
            finally:
                win1.close()

            set_language("es")
            win2 = LibreQuadMainWindow()
            try:
                s_read = QtCore.QSettings(str(ini_file), ini_fmt)
                win2.load_preferences(s_read, apply_language=True)
                win2.apply_theme(win2._theme_name)

                self.assertEqual(win2._theme_name, "light")
                self.assertEqual(get_language(), "en")
                self.assertFalse(win2.assigner.auto_advance)
                self.assertTrue(win2.assigner.center_on_advance)
                self.assertFalse(win2.auto_save_batch)
                self.assertFalse(win2.canvas.show_grid)
                self.assertIn(str(img_p.resolve()), win2._recent_paths)

                win2.clear_recent_paths()
                self.assertEqual(win2._recent_paths, [])
            finally:
                win2.close()

    def test_drag_and_drop_handles_taxonomy_single_photo_multi_photo_and_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img1 = root / "drop_a.jpg"
            img2 = root / "drop_b.jpg"
            Image.new("RGB", (500, 400), color=(40, 90, 120)).save(img1)
            Image.new("RGB", (500, 400), color=(50, 100, 130)).save(img2)

            coral_cat = create_template_catalog("coral_reef", lang="es")
            tax_txt = root / "coral_codes.txt"
            write_cpce_codefile(coral_cat, tax_txt)

            win = LibreQuadMainWindow()
            try:
                # 1. Drop CPCe .txt code file -> switches catalog to Coral Reef
                self.assertTrue(win.handle_dropped_paths([tax_txt]))
                self.assertIsNotNone(win.taxonomy.get_subcategory("ACR"))

                # 2. Drop single photo
                self.assertTrue(win.handle_dropped_paths([img1]))
                assert win.current_annotation is not None
                self.assertEqual(Path(win.current_annotation.image_path).name, "drop_a.jpg")
                self.assertEqual(len(win._folder_paths), 0)

                # 3. Drop multiple photos simultaneously -> builds multi-file batch list
                self.assertTrue(win.handle_dropped_paths([img1, img2]))
                self.assertEqual(len(win._folder_paths), 2)

                # 4. Drop folder
                self.assertTrue(win.handle_dropped_paths([root]))
                self.assertEqual(len(win._folder_paths), 2)
            finally:
                win.close()

    def test_domain_filter_pills_and_recent_quick_chips(self) -> None:
        win = LibreQuadMainWindow()
        try:
            # Demo starts with pre-assigned points -> quick chips visible automatically
            self.assertGreater(len(win.assigner._chip_buttons), 0)

            # Filter to SUBSTRATE only -> searching 'ULVA' (BIOTIC) yields None, 'SAND' succeeds
            win.assigner.set_domain_filter(EcologicalDomain.SUBSTRATE)
            self.assertEqual(win.assigner.domain_filter, EcologicalDomain.SUBSTRATE)
            self.assertIsNone(win.assigner.assign_by_query("ULVA"))
            self.assertEqual(win.assigner.assign_by_query("SAND"), "SAND")
            self.assertEqual(win.assigner.recent_codes[0], "SAND")

            # Reset filter back to All
            win.assigner.set_domain_filter(None)
            self.assertEqual(win.assigner.assign_by_query("ULVA"), "ULVA")
            self.assertEqual(win.assigner.recent_codes[0], "ULVA")
        finally:
            win.close()

    def test_full_undo_redo_vertex_editing_shapes_tab_peek_h_and_filter_presets(self) -> None:
        win = LibreQuadMainWindow()
        try:
            assert win.current_annotation is not None

            # 1. 1-Click underwater filter presets
            vf_green = win.controls.apply_filter_preset("green_water")
            self.assertGreater(vf_green.deblue_degreen, 0.4)
            self.assertAlmostEqual(win.current_annotation.visual_filters.deblue_degreen, vf_green.deblue_degreen)

            vf_shadow = win.controls.apply_filter_preset("shadow")
            self.assertGreater(vf_shadow.gamma, 1.2)

            # 2. Hold-H peek mode hides canvas overlays & loupe crosshair cleanly
            key_h = qenum(QtCore.Qt, "Key", "Key_H")
            no_mod = qenum(QtCore.Qt, "KeyboardModifier", "NoModifier")
            press_type = qenum(QtCore.QEvent, "Type", "KeyPress")
            rel_type = qenum(QtCore.QEvent, "Type", "KeyRelease")

            win.keyPressEvent(QtGui.QKeyEvent(press_type, key_h, no_mod, "h"))
            self.assertTrue(win.peeking_overlays)
            self.assertFalse(win.loupe.show_crosshair)

            win.keyReleaseEvent(QtGui.QKeyEvent(rel_type, key_h, no_mod, "h"))
            self.assertFalse(win.peeking_overlays)
            self.assertTrue(win.loupe.show_crosshair)

            # 3. Calibrate 20 px/cm, create 10x5 cm polygon (50 cm²), edit vertex to 10x10 cm (100 cm²), then Undo & Redo
            win.apply_scale_calibration((0.0, 0.0), (200.0, 0.0), 10.0)
            shp = win.add_shape_annotation(
                ShapeType.POLYGON,
                [(100.0, 100.0), (300.0, 100.0), (300.0, 200.0), (100.0, 200.0)],
                code="MYT",
            )
            self.assertAlmostEqual(shp.area_cm2 or 0.0, 50.0, places=3)
            self.assertEqual(win.controls._shapes_list.count(), 1)

            # Simulate dragging bottom-right & bottom-left vertices from y=200 to y=300 -> 200x200 px = 100 cm²
            win.canvas.shapeVertexDragStarted.emit(0)
            win.canvas.shapeVerticesChanged.emit(
                0,
                [(100.0, 100.0), (300.0, 100.0), (300.0, 300.0), (100.0, 300.0)],
            )
            assert win.current_annotation is not None
            self.assertAlmostEqual(win.current_annotation.shapes[0].area_cm2 or 0.0, 100.0, places=3)

            # Undo vertex edit -> back to 50.0 cm²
            self.assertTrue(win.undo())
            assert win.current_annotation is not None
            self.assertAlmostEqual(win.current_annotation.shapes[0].area_cm2 or 0.0, 50.0, places=3)

            # Redo vertex edit -> back to 100.0 cm²
            self.assertTrue(win.redo())
            assert win.current_annotation is not None
            self.assertAlmostEqual(win.current_annotation.shapes[0].area_cm2 or 0.0, 100.0, places=3)

            # Clear code & delete shape via Shapes tab signals, then Undo deletion!
            win.controls.shapeClearCodeRequested.emit(0)
            assert win.current_annotation is not None
            self.assertEqual(win.current_annotation.shapes[0].code, "")

            win.controls.shapeDeleteRequested.emit(0)
            assert win.current_annotation is not None
            self.assertEqual(len(win.current_annotation.shapes), 0)
            self.assertEqual(win.controls._shapes_list.count(), 0)

            self.assertTrue(win.undo())
            assert win.current_annotation is not None
            self.assertEqual(len(win.current_annotation.shapes), 1)
        finally:
            win.close()

    def test_18_species_sequential_auto_hotkeys_shift_digits_and_custom_override(self) -> None:
        base_cat = TaxonomyCatalog(
            name="18 Species Test",
            major_groups=[
                MajorGroup("ALG", "Macroalgas", EcologicalDomain.BIOTIC, "#3B9E66"),
                MajorGroup("SUB", "Sustrato", EcologicalDomain.SUBSTRATE, "#A68A64"),
            ],
            subcategories=[],
            notes=[],
        )

        editor = TaxonomyEditorDialog(base_cat)
        try:
            # Add 18 biotic species sequentially via '+ Añadir fila' -> auto-assigns 1..9, 0, Shift+1..Shift+8
            for _ in range(18):
                editor._add_sub_row()
            cat = editor.build_catalog_from_tables()
            self.assertEqual(cat.validate(), [])

            expected_hks = [
                "1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
                "Shift+1", "Shift+2", "Shift+3", "Shift+4", "Shift+5", "Shift+6", "Shift+7", "Shift+8",
            ]
            self.assertEqual([s.hotkey for s in cat.subcategories], expected_hks)

            # Interactive key recorder customization: change species #18 from Shift+8 to Shift+9, then back or to 'Z'
            w17 = editor._tbl_subs.cellWidget(17, 4)
            self.assertIsInstance(w17, HotkeyCaptureEdit)
            assert isinstance(w17, HotkeyCaptureEdit)
            press_type = qenum(QtCore.QEvent, "Type", "KeyPress")
            no_mod = qenum(QtCore.Qt, "KeyboardModifier", "NoModifier")
            shift_mod = qenum(QtCore.Qt, "KeyboardModifier", "ShiftModifier")

            w17.keyPressEvent(QtGui.QKeyEvent(press_type, qenum(QtCore.Qt, "Key", "Key_Z"), no_mod, "z"))
            self.assertEqual(w17.hotkey(), "Z")

            # Duplicate hotkey validation check ('1' already belongs to SP01)
            editor.set_row_hotkey(17, "1")
            dup_cat = editor.build_catalog_from_tables()
            self.assertTrue(any("Duplicate hotkey" in err for err in dup_cat.validate()))

            # Re-run Auto-assign -> restores clean 1..0, Shift+1..Shift+8
            editor.auto_assign_table_hotkeys(biotic_only=False)
            clean_cat = editor.build_catalog_from_tables()
            self.assertEqual(clean_cat.validate(), [])
            self.assertEqual([s.hotkey for s in clean_cat.subcategories], expected_hks)
        finally:
            editor.close()

        # Test pressing 1..0 and Shift+1..Shift+8 (including Spanish/LatAm shifted punctuation !, ", ·, $, %, &, /, ()
        win = LibreQuadMainWindow()
        try:
            win.set_taxonomy_catalog(clean_cat)
            ann = win.current_annotation
            assert ann is not None
            ann.points = [
                PointAnnotation(id=i + 1, label=str(i + 1), x_px=100.0 + i * 40, y_px=200.0, code="")
                for i in range(18)
            ]
            win.canvas.set_annotations(ann.active_bounds, ann.points, 0)

            # Press 1..9, 0 for first 10 points
            for digit in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"):
                k_code = qenum(QtCore.Qt, "Key", f"Key_{digit}")
                win.keyPressEvent(QtGui.QKeyEvent(press_type, k_code, no_mod, digit))

            # Press Shift+1..Shift+4 via Spanish/LatAm shifted symbols (!, ", ·, $) and Shift+5..Shift+8 via Key_5..8+Shift
            exclam_key = qenum(QtCore.Qt, "Key", "Key_Exclam")
            for sym in ("!", '"', "·", "$"):
                win.keyPressEvent(QtGui.QKeyEvent(press_type, exclam_key, shift_mod, sym))
            for digit in ("5", "6", "7", "8"):
                k_code = qenum(QtCore.Qt, "Key", f"Key_{digit}")
                win.keyPressEvent(QtGui.QKeyEvent(press_type, k_code, shift_mod, ""))

            self.assertEqual(
                [p.code for p in ann.points],
                [f"SP{i:02d}" for i in range(1, 19)],
            )
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
