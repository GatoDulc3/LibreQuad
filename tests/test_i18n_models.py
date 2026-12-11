"""Automated tests for bilingual i18n, catalog validation, ranked search, and CLI entry point."""

from __future__ import annotations

import unittest

from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    NoteDefinition,
    Subcategory,
    TaxonomyCatalog,
)
from librequad.core.templates import create_template_catalog
from librequad.i18n import I18nManager
from librequad.main import main


class TestI18nAndModels(unittest.TestCase):
    def test_i18n_bilingual_switching_and_listener_notifications(self) -> None:
        mgr = I18nManager(default_lang="es")
        events: list[str] = []
        unsub = mgr.subscribe(lambda new_lang: events.append(new_lang))

        self.assertIn("Sustrato", mgr.tr("domain.substrate"))
        mgr.set_language("en")
        self.assertEqual(events, ["en"])
        self.assertIn("Abiotic Substrate", mgr.tr("domain.substrate"))

        unsub()
        mgr.set_language("es")
        self.assertEqual(events, ["en"])
        self.assertEqual(mgr.tr("missing.key.fallback"), "missing.key.fallback")

    def test_catalog_validation_detects_duplicates_and_orphans(self) -> None:
        bad_catalog = TaxonomyCatalog(
            major_groups=[
                MajorGroup("MA", "Macroalgae", EcologicalDomain.BIOTIC),
                MajorGroup("ma", "Duplicate Macroalgae", EcologicalDomain.BIOTIC),
            ],
            subcategories=[
                Subcategory("ULV", "Ulva", "MA"),
                Subcategory("ulv", "Ulva dup", "MA"),
                Subcategory("ORPH", "Orphan sp.", "UNKNOWN_GRP"),
            ],
            notes=[
                NoteDefinition("BL", "Bleached"),
                NoteDefinition("BL", "Duplicate note"),
            ],
        )
        errors = bad_catalog.validate()
        self.assertEqual(len(errors), 4)

    def test_ranked_search_prioritizes_exact_and_prefix_matches(self) -> None:
        cat = create_template_catalog("rocky_intertidal", lang="es")
        results = cat.search_subcategories("SAND")
        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].code, "SAND")

        sci_results = cat.search_subcategories("Perumytilus")
        self.assertGreaterEqual(len(sci_results), 1)
        self.assertEqual(sci_results[0].code, "PERU")

    def test_cli_entrypoint_runs_cleanly_in_both_languages(self) -> None:
        self.assertEqual(main(["--lang", "es", "--info"]), 0)
        self.assertEqual(main(["--lang", "en", "--info"]), 0)


if __name__ == "__main__":
    unittest.main()
