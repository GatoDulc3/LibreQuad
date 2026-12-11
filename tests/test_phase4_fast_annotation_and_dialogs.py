"""End-to-end headless GUI tests for Phase 4: Fast keyboard annotation, SamplingDialog, TaxonomyEditor, and .cpc/.lquad saving."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from librequad.core.models import EcologicalDomain, SamplingMethod, Subcategory
from librequad.core.templates import create_template_catalog
from librequad.i18n import set_language
from librequad.ui.dialogs.sampling_dialog import SamplingDialog
from librequad.ui.main_window import LibreQuadMainWindow
from librequad.ui.qt_compat import QtWidgets
from librequad.ui.taxonomy_editor import TaxonomyEditorDialog


class TestPhase4EndToEndWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def tearDown(self) -> None:
        set_language("es")

    def test_full_photo_to_sampling_fast_assign_undo_and_cpc_lquad_roundtrip(self) -> None:
        set_language("es")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            photo_path = root / "cuadrante_01.jpg"
            Image.new("RGB", (1000, 800), color=(30, 110, 140)).save(photo_path)

            win = LibreQuadMainWindow(initial_path=photo_path)
            try:
                ann = win.current_annotation
                assert ann is not None
                self.assertEqual(len(ann.points), 0)

                # 1. Generate 6 stratified points (2x3 x 1) with CPCe alphabetic labels via SamplingDialog
                dlg = SamplingDialog(win, initial_rows=2, initial_cols=3)
                dlg.set_parameters(
                    SamplingMethod.STRATIFIED_RANDOM,
                    rows=2,
                    cols=3,
                    points_per_cell=1,
                    seed=101,
                    label_style="alpha",
                )
                dlg.apply_to_annotation(ann)
                win.canvas.set_annotations(ann.active_bounds, ann.points, 0)
                self.assertEqual(len(ann.points), 6)
                self.assertEqual(ann.points[0].label, "A")
                self.assertEqual(ann.points[5].label, "F")

                # 2. Rapid fuzzy keyboard assignment with auto-advance across all 3 domains
                self.assertEqual(win.canvas.active_point_index, 0)
                self.assertEqual(win.assigner.assign_by_query("ulva"), "ULVA")
                self.assertEqual(ann.points[0].code, "ULVA")
                self.assertEqual(win.canvas.active_point_index, 1)  # Auto-advanced to point B

                # Add note to point B before assigning code
                win.set_notes_for_active_point(["EPI", "JUV"])
                self.assertEqual(win.assigner.assign_by_query("SAND"), "SAND")
                self.assertEqual(ann.points[1].code, "SAND")
                self.assertEqual(ann.points[1].notes, ["EPI", "JUV"])
                self.assertEqual(win.canvas.active_point_index, 2)  # Auto-advanced to point C

                self.assertEqual(win.assigner.assign_by_query("HARD"), "HARD")
                self.assertEqual(ann.points[2].code, "HARD")
                self.assertEqual(win.canvas.active_point_index, 3)

                self.assertEqual(win.assigner.assign_by_query("SHAD"), "SHAD")
                self.assertEqual(ann.points[3].code, "SHAD")
                self.assertEqual(win.canvas.active_point_index, 4)

                # 3. Test Undo (Ctrl+Z) reverts point D ("SHAD" -> "") and focuses back on index 3
                self.assertTrue(win.undo_last_assignment())
                self.assertEqual(ann.points[3].code, "")
                self.assertEqual(win.canvas.active_point_index, 3)

                # Re-assign point D
                self.assertEqual(win.assigner.assign_by_query("TAPE"), "TAPE")
                self.assertEqual(ann.points[3].code, "TAPE")

                # 4. Save both .lquad.json, CPCe .cpc, and fixed matrix .lqmatrix.json
                lquad_out = win.save_native_to(root / "cuadrante_01.lquad.json")
                cpc_out = win.export_cpc_to(root / "cuadrante_01.cpc")
                mat_out = win.save_current_as_fixed_matrix(root / "parcela.lqmatrix.json")

                self.assertTrue(lquad_out.is_file())
                self.assertTrue(cpc_out.is_file())
                self.assertTrue(mat_out.is_file())
            finally:
                win.close()

            # 5. Reopen exported .cpc in a fresh MainWindow and verify exact fidelity
            win2 = LibreQuadMainWindow(initial_path=cpc_out)
            try:
                re_ann = win2.current_annotation
                assert re_ann is not None
                self.assertEqual(len(re_ann.points), 6)
                self.assertEqual(re_ann.points[0].label, "A")
                self.assertEqual(re_ann.points[0].code, "ULVA")
                self.assertEqual(re_ann.points[1].code, "SAND")
                self.assertEqual(re_ann.points[1].notes, ["EPI", "JUV"])
                self.assertEqual(re_ann.points[2].code, "HARD")
                self.assertEqual(re_ann.points[3].code, "TAPE")
                # First unassigned point is index 4 (point E)
                self.assertEqual(win2.canvas.active_point_index, 4)
            finally:
                win2.close()

    def test_taxonomy_editor_dialog_reconstructs_3_domains_and_custom_rows(self) -> None:
        base_cat = create_template_catalog("coral_reef", lang="es")
        editor = TaxonomyEditorDialog(base_cat)
        try:
            rebuilt = editor.build_catalog_from_tables()
            self.assertEqual(rebuilt.validate(), [])
            self.assertEqual(rebuilt.domain_of("ACR"), EcologicalDomain.BIOTIC)
            self.assertEqual(rebuilt.domain_of("SAND"), EcologicalDomain.SUBSTRATE)
            self.assertEqual(rebuilt.domain_of("SHAD"), EcologicalDomain.EXCLUDED)

            # Append a custom substrate subcategory with hotkey and verify round-trip
            rebuilt.subcategories.append(
                Subcategory("PEBB", "Canto rodado grueso", "SUB", hotkey="P")
            )
            editor.load_catalog_into_tables(rebuilt)
            rebuilt2 = editor.build_catalog_from_tables()
            self.assertEqual(rebuilt2.validate(), [])
            pebb = rebuilt2.get_subcategory("PEBB")
            self.assertIsNotNone(pebb)
            assert pebb is not None
            self.assertEqual(pebb.hotkey, "P")
            self.assertEqual(rebuilt2.domain_of("PEBB"), EcologicalDomain.SUBSTRATE)
        finally:
            editor.close()


if __name__ == "__main__":
    unittest.main()
