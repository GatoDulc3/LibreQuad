"""Automated tests for 3-domain taxonomy models, CPCe 4.1 .txt I/O, and ecological templates."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    NoteDefinition,
    Subcategory,
    TaxonomyCatalog,
)
from librequad.core.taxonomy_io import (
    format_cpce_codefile_text,
    load_taxonomy,
    parse_cpce_codefile_text,
    read_cpce_codefile,
    save_taxonomy,
    write_cpce_codefile,
)
from librequad.core.templates import create_template_catalog, list_template_ids

SAMPLE_CPCE_TXT = """4
"C","Coral"
"MA","Macroalgae"
"SUB","Abiotic Substrate"
"TWS","Tape, Wand, Shadow"
"ACR","Acropora palmata","C"
"POR","Porites astreoides","C"
"DIC","Dictyota sp.","MA"
"HARD","Hard Rock","SUB"
"SAND","Sand","SUB"
"MIXD","Mixed Sand, Gravel, and Shell","SUB"
"SHAD","Shadow","TWS"
"TAPE","Quadrat Tape","TWS"
NOTES, NOTES, NOTES
"BL","Bleached"
"DIS","Diseased"
"""


class TestCpceTaxonomyIO(unittest.TestCase):
    def test_parse_cpce_codefile_infers_three_domains_and_commas(self) -> None:
        cat = parse_cpce_codefile_text(SAMPLE_CPCE_TXT)
        self.assertEqual(cat.validate(), [])
        self.assertEqual(len(cat.major_groups), 4)
        self.assertEqual(len(cat.subcategories), 8)
        self.assertEqual(len(cat.notes), 2)

        coral_grp = cat.get_major("C")
        self.assertIsNotNone(coral_grp)
        assert coral_grp is not None
        self.assertEqual(coral_grp.domain, EcologicalDomain.BIOTIC)
        self.assertTrue(coral_grp.is_live_coral)

        ma_grp = cat.get_major("MA")
        assert ma_grp is not None
        self.assertEqual(ma_grp.domain, EcologicalDomain.BIOTIC)
        self.assertFalse(ma_grp.is_live_coral)

        sub_grp = cat.get_major("SUB")
        assert sub_grp is not None
        self.assertEqual(sub_grp.domain, EcologicalDomain.SUBSTRATE)

        tws_grp = cat.get_major("TWS")
        assert tws_grp is not None
        self.assertEqual(tws_grp.domain, EcologicalDomain.EXCLUDED)
        self.assertEqual(tws_grp.name, "Tape, Wand, Shadow")

        mixed = cat.get_subcategory("MIXD")
        assert mixed is not None
        self.assertEqual(mixed.name, "Mixed Sand, Gravel, and Shell")
        self.assertEqual(cat.domain_of("MIXD"), EcologicalDomain.SUBSTRATE)
        self.assertEqual(cat.domain_of("ACR"), EcologicalDomain.BIOTIC)
        self.assertEqual(cat.domain_of("SHAD"), EcologicalDomain.EXCLUDED)

    def test_cpce_roundtrip_crlf_and_cp1252_spanish_accents(self) -> None:
        cat = parse_cpce_codefile_text(SAMPLE_CPCE_TXT)
        cat.subcategories.append(Subcategory("CALC", "Alga calcárea pétrea", "MA"))

        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "codigos_win1252.txt"
            write_cpce_codefile(cat, txt_path, encoding="cp1252", line_ending="\r\n")

            raw_bytes = txt_path.read_bytes()
            self.assertIn(b"\r\n", raw_bytes)

            reloaded = read_cpce_codefile(txt_path)
            self.assertEqual(reloaded.validate(), [])
            self.assertEqual(len(reloaded.major_groups), len(cat.major_groups))
            self.assertEqual(len(reloaded.subcategories), len(cat.subcategories))
            self.assertEqual(len(reloaded.notes), len(cat.notes))

            calc = reloaded.get_subcategory("CALC")
            assert calc is not None
            self.assertEqual(calc.name, "Alga calcárea pétrea")

    def test_domain_overrides_on_import(self) -> None:
        custom_txt = '2\n"ALG","Algae"\n"S","Sand & Rock"\n"ULV","Ulva","ALG"\n"SND","Sand","S"\nNOTES, NOTES, NOTES\n'
        cat = parse_cpce_codefile_text(
            custom_txt,
            domain_overrides={"S": EcologicalDomain.SUBSTRATE},
        )
        self.assertEqual(cat.domain_of("SND"), EcologicalDomain.SUBSTRATE)
        self.assertEqual(cat.domain_of("ULV"), EcologicalDomain.BIOTIC)

    def test_native_lqcodes_json_lossless_roundtrip(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        ulva = cat.get_subcategory("ULVA")
        assert ulva is not None
        ulva.hotkey = "U"
        ulva.color_hex = "#00CC44"

        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "intermareal.lqcodes.json"
            save_taxonomy(cat, json_path)
            reloaded = load_taxonomy(json_path)

            self.assertEqual(reloaded.name, cat.name)
            re_ulva = reloaded.get_subcategory("ULVA")
            assert re_ulva is not None
            self.assertEqual(re_ulva.hotkey, "U")
            self.assertEqual(re_ulva.color_hex, "#00CC44")
            self.assertEqual(re_ulva.scientific_name, "Ulva")
            self.assertEqual(reloaded.effective_color("ULVA"), "#00CC44")
            self.assertEqual(reloaded.domain_of("HARD"), EcologicalDomain.SUBSTRATE)
            self.assertEqual(reloaded.domain_of("SHAD"), EcologicalDomain.EXCLUDED)

    def test_all_four_templates_valid_in_es_and_en_with_discriminated_substrates(self) -> None:
        expected_substrates = {"HARD", "SOFT", "SAND", "GRAV", "SHLL", "MIXD", "ARTF"}
        expected_tws = {"TAPE", "WAND", "SHAD", "BLUR", "BUBL"}

        self.assertEqual(len(list_template_ids()), 4)
        for tpl_id in list_template_ids():
            for lang in ("es", "en"):
                cat = create_template_catalog(tpl_id, lang=lang)
                self.assertEqual(cat.validate(), [], f"Validation failed for {tpl_id} ({lang})")

                biotic_subs = {s.code for s in cat.subcategories_by_domain(EcologicalDomain.BIOTIC)}
                substrate_subs = {s.code for s in cat.subcategories_by_domain(EcologicalDomain.SUBSTRATE)}
                excluded_subs = {s.code for s in cat.subcategories_by_domain(EcologicalDomain.EXCLUDED)}

                self.assertGreaterEqual(len(biotic_subs), 8)
                self.assertEqual(substrate_subs, expected_substrates)
                self.assertEqual(excluded_subs, expected_tws)

                # Must also round-trip cleanly through strict CPCe 4.1 .txt format
                cpce_text = format_cpce_codefile_text(cat)
                reparsed = parse_cpce_codefile_text(cpce_text)
                self.assertEqual(len(reparsed.subcategories), len(cat.subcategories))
                self.assertEqual(reparsed.domain_of("HARD"), EcologicalDomain.SUBSTRATE)
                self.assertEqual(reparsed.domain_of("TAPE"), EcologicalDomain.EXCLUDED)


if __name__ == "__main__":
    unittest.main()
