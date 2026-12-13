"""Ready-to-use bilingual benthic & coral taxonomy templates featuring the 3-Domain Model."""

from __future__ import annotations

from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    NoteDefinition,
    Subcategory,
    TaxonomyCatalog,
)

TEMPLATE_IDS: tuple[str, ...] = (
    "coral_reef",
    "rocky_intertidal",
    "macroalgae_kelp",
    "soft_bottom_fouling",
)


def list_template_ids() -> tuple[str, ...]:
    return TEMPLATE_IDS


def _common_substrate_and_tws(lang: str) -> tuple[list[MajorGroup], list[Subcategory]]:
    """Shared discriminated SUBSTRATE (hard/soft/sand/gravel/shell/mixed/artificial) and TWS artifacts."""
    es = lang == "es"
    groups = [
        MajorGroup(
            code="SUB",
            name="Sustrato Abiótico" if es else "Abiotic Substrate",
            domain=EcologicalDomain.SUBSTRATE,
            color_hex="#A68A64",
        ),
        MajorGroup(
            code="TWS",
            name="Marco, Cinta, Sombra (TWS)" if es else "Tape, Wand, Shadow (TWS)",
            domain=EcologicalDomain.EXCLUDED,
            color_hex="#6C757D",
        ),
    ]
    subs = [
        Subcategory("HARD", "Sustrato duro / Roca consolidada" if es else "Hard substrate / Consolidated rock", "SUB"),
        Subcategory("SOFT", "Sustrato blando / Fango-Limo" if es else "Soft substrate / Mud-Silt", "SUB"),
        Subcategory("SAND", "Arena" if es else "Sand", "SUB"),
        Subcategory("GRAV", "Grava / Cascajo / Rodados" if es else "Gravel / Rubble / Cobble", "SUB"),
        Subcategory("SHLL", "Conchilla / Biodetrito" if es else "Shell hash / Biodetritus", "SUB"),
        Subcategory("MIXD", "Sustrato mixto" if es else "Mixed substrate", "SUB"),
        Subcategory("ARTF", "Sustrato artificial" if es else "Artificial substrate", "SUB"),
        Subcategory("TAPE", "Cinta / Marco del cuadrante" if es else "Tape / Quadrat frame", "TWS"),
        Subcategory("WAND", "Varilla / Regla / Cámara" if es else "Wand / Scale bar / Camera", "TWS"),
        Subcategory("SHAD", "Sombra oscura" if es else "Dark shadow", "TWS"),
        Subcategory("BLUR", "Fuera de foco / Turbidez" if es else "Out of focus / Turbidity", "TWS"),
        Subcategory("BUBL", "Burbuja / Reflejo" if es else "Bubble / Glare", "TWS"),
    ]
    return groups, subs


def _common_notes(lang: str, include_coral_health: bool = False) -> list[NoteDefinition]:
    es = lang == "es"
    notes = [
        NoteDefinition("EPI", "Con epibiontes" if es else "With epibionts"),
        NoteDefinition("JUV", "Recluta / Juvenil" if es else "Recruit / Juvenile"),
        NoteDefinition("DAM", "Daño físico / Erosión" if es else "Physical damage / Erosion"),
    ]
    if include_coral_health:
        notes = [
            NoteDefinition("BL", "Blanqueado" if es else "Bleached"),
            NoteDefinition("PBL", "Parcialmente blanqueado" if es else "Partially bleached"),
            NoteDefinition("DIS", "Enfermedad" if es else "Diseased"),
            NoteDefinition("RDC", "Mortalidad reciente" if es else "Recently dead coral"),
            *notes,
        ]
    return notes


def create_template_catalog(template_id: str, lang: str = "es") -> TaxonomyCatalog:
    """Build one of the 4 standard ecological templates in Spanish ('es') or English ('en')."""
    lang_norm = lang.strip().lower()
    if lang_norm not in ("es", "en"):
        raise ValueError(f"Unsupported template language '{lang}'. Use 'es' or 'en'.")
    es = lang_norm == "es"
    extra_groups, extra_subs = _common_substrate_and_tws(lang_norm)

    if template_id == "coral_reef":
        groups = [
            MajorGroup("C", "Coral duro (Scleractinia)" if es else "Hard Coral (Scleractinia)", EcologicalDomain.BIOTIC, "#E05A47", is_live_coral=True),
            MajorGroup("OCT", "Octocorales / Gorgonias" if es else "Octocorals / Gorgonians", EcologicalDomain.BIOTIC, "#8E55A5"),
            MajorGroup("SPG", "Esponjas" if es else "Sponges", EcologicalDomain.BIOTIC, "#D99B26"),
            MajorGroup("MA", "Macroalgas" if es else "Macroalgae", EcologicalDomain.BIOTIC, "#3B9E66"),
            MajorGroup("CCA", "Algas coralinas incrustantes" if es else "Crustose Coralline Algae", EcologicalDomain.BIOTIC, "#C85A82"),
            MajorGroup("INV", "Otros invertebrados sésiles" if es else "Other Sessile Invertebrates", EcologicalDomain.BIOTIC, "#2E86AB"),
            *extra_groups,
        ]
        subs = [
            Subcategory("ACR", "Acropora sp.", "C", scientific_name="Acropora"),
            Subcategory("POR", "Porites sp.", "C", scientific_name="Porites"),
            Subcategory("ORB", "Orbicella / Montastraea", "C", scientific_name="Orbicella"),
            Subcategory("POC", "Pocillopora sp.", "C", scientific_name="Pocillopora"),
            Subcategory("GOR", "Gorgonia / Octocoral ramificado" if es else "Branching Gorgonian", "OCT"),
            Subcategory(" barrel".strip().upper()[:4], "Esponja masiva/tubular" if es else "Massive/Tubular Sponge", "SPG"),
            Subcategory("ENC_S", "Esponja incrustante" if es else "Encrusting Sponge", "SPG"),
            Subcategory("DIC", "Dictyota sp.", "MA", scientific_name="Dictyota"),
            Subcategory("HAL", "Halimeda sp.", "MA", scientific_name="Halimeda"),
            Subcategory("TURF", "Césped algal (Turf)" if es else "Turf Algae", "MA"),
            Subcategory("CCAR", "Coralina incrustante" if es else "Crustose Coralline", "CCA"),
            Subcategory("ZOA", "Zoántidos / Anémonas" if es else "Zoanthids / Anemones", "INV"),
            *extra_subs,
        ]
        cat = TaxonomyCatalog(
            name="Arrecife de Coral" if es else "Coral Reef",
            description="Plantilla compatible con CPCe con sustratos discriminados y TWS separado."
            if es
            else "CPCe-compatible coral reef template with discriminated substrates and separated TWS.",
            major_groups=groups,
            subcategories=subs,
            notes=_common_notes(lang_norm, include_coral_health=True),
        )
        cat.auto_assign_hotkeys(overwrite=False)
        return cat

    if template_id == "rocky_intertidal":
        groups = [
            MajorGroup("BIV", "Mitílidos y Bivalvos" if es else "Mussels & Bivalves", EcologicalDomain.BIOTIC, "#2E86AB"),
            MajorGroup("CIR", "Cirripedios (Picorocos/Balanos)" if es else "Barnacles (Cirripedia)", EcologicalDomain.BIOTIC, "#5C7AEA"),
            MajorGroup("GAS", "Gasterópodos y Quitones" if es else "Gastropods & Chitons", EcologicalDomain.BIOTIC, "#D99B26"),
            MajorGroup("MAF", "Macroalgas foliosas y corticadas" if es else "Foliose & Corticated Macroalgae", EcologicalDomain.BIOTIC, "#3B9E66"),
            MajorGroup("MAC", "Algas calcáreas e incrustantes" if es else "Calcareous & Encrusting Algae", EcologicalDomain.BIOTIC, "#C85A82"),
            MajorGroup("CNI", "Anémonas y otros sésiles" if es else "Anemones & Other Sessile Fauna", EcologicalDomain.BIOTIC, "#E05A47"),
            *extra_groups,
        ]
        subs = [
            Subcategory("MYT", "Mitílido dominante (Mytilidae)" if es else "Dominant Mussel (Mytilidae)", "BIV", scientific_name="Mytilidae"),
            Subcategory("PERU", "Perumytilus / Brachidontes", "BIV", scientific_name="Perumytilus purpuratus"),
            Subcategory("BAL", "Cirripedio balalomorfo" if es else "Balanomorph Barnacle", "CIR"),
            Subcategory("CHTH", "Chthamalus / Jehlius", "CIR", scientific_name="Chthamalidae"),
            Subcategory("LIMP", "Lapa / Fisurela" if es else "Limpet", "GAS"),
            Subcategory("CHIT", "Quitón (Polyplacophora)" if es else "Chiton (Polyplacophora)", "GAS"),
            Subcategory("ULVA", "Ulva sp. (Lechuga de mar)" if es else "Ulva sp. (Sea lettuce)", "MAF", scientific_name="Ulva"),
            Subcategory("PYRO", "Pyropia / Porphyra", "MAF", scientific_name="Pyropia"),
            Subcategory("MAZA", "Mazzaella / Gigartina", "MAF", scientific_name="Mazzaella"),
            Subcategory("CORA", "Corallina / Coralina articulada" if es else "Articulated Coralline", "MAC", scientific_name="Corallina"),
            Subcategory("LITH", "Costra coralina (Lithothamnion)" if es else "Coralline Crust", "MAC"),
            Subcategory("ANEM", "Anémona intermareal" if es else "Intertidal Anemone", "CNI"),
            *extra_subs,
        ]
        cat = TaxonomyCatalog(
            name="Intermareal Rocoso" if es else "Rocky Intertidal",
            description="Comunidades de costa rocosa con sustratos (duro, arena, grava, conchilla, mixto) separados de TWS."
            if es
            else "Rocky shore communities with substrates separated from TWS.",
            major_groups=groups,
            subcategories=subs,
            notes=_common_notes(lang_norm),
        )
        cat.auto_assign_hotkeys(overwrite=False)
        return cat

    if template_id == "macroalgae_kelp":
        groups = [
            MajorGroup("PHAE", "Algas Pardas / Kelp (Phaeophyceae)" if es else "Brown Algae / Kelp (Phaeophyceae)", EcologicalDomain.BIOTIC, "#9C6644"),
            MajorGroup("RHOD", "Algas Rojas (Rhodophyta)" if es else "Red Algae (Rhodophyta)", EcologicalDomain.BIOTIC, "#C85A82"),
            MajorGroup("CHLO", "Algas Verdes (Chlorophyta)" if es else "Green Algae (Chlorophyta)", EcologicalDomain.BIOTIC, "#3B9E66"),
            MajorGroup("CCA", "Coralinas incrustantes" if es else "Crustose Coralline Algae", EcologicalDomain.BIOTIC, "#E07A9A"),
            MajorGroup("FAUN", "Fauna bentónica asociada" if es else "Associated Benthic Fauna", EcologicalDomain.BIOTIC, "#2E86AB"),
            *extra_groups,
        ]
        subs = [
            Subcategory("LESS", "Lessonia sp.", "PHAE", scientific_name="Lessonia"),
            Subcategory("MACR", "Macrocystis pyrifera", "PHAE", scientific_name="Macrocystis pyrifera"),
            Subcategory("DURV", "Durvillaea sp.", "PHAE", scientific_name="Durvillaea"),
            Subcategory("DICT", "Dictyota / Padina", "PHAE"),
            Subcategory("PLOC", "Plocamium / Rhodymenia", "RHOD"),
            Subcategory("GIG", "Gigartinales foliosas" if es else "Foliose Gigartinales", "RHOD"),
            Subcategory("ULV", "Ulva / Codium", "CHLO"),
            Subcategory("CCAR", "Costra coralina" if es else "Coralline crust", "CCA"),
            Subcategory("URCH", "Erizo de mar (Echinoidea)" if es else "Sea Urchin (Echinoidea)", "FAUN"),
            Subcategory("BRYO", "Briozoo epífito/sésil" if es else "Epiphytic/Sessile Bryozoan", "FAUN"),
            *extra_subs,
        ]
        cat = TaxonomyCatalog(
            name="Praderas de Macroalgas y Kelp" if es else "Macroalgae Beds & Kelp Forests",
            description="Monitoreo submareal/intermareal de macroalgas, fauna asociada y tipos de sustrato."
            if es
            else "Subtidal/intertidal monitoring of macroalgae, associated fauna, and substrate types.",
            major_groups=groups,
            subcategories=subs,
            notes=_common_notes(lang_norm),
        )
        cat.auto_assign_hotkeys(overwrite=False)
        return cat

    if template_id == "soft_bottom_fouling":
        groups = [
            MajorGroup("ASC", "Ascidias / Tunicados" if es else "Ascidians / Tunicates", EcologicalDomain.BIOTIC, "#E05A47"),
            MajorGroup("BRY", "Briozoos" if es else "Bryozoans", EcologicalDomain.BIOTIC, "#D99B26"),
            MajorGroup("HYD", "Hidrozoos y Cnidarios" if es else "Hydrozoans & Cnidarians", EcologicalDomain.BIOTIC, "#8E55A5"),
            MajorGroup("POL", "Poliquetos tubícolas" if es else "Tube-dwelling Polychaetes", EcologicalDomain.BIOTIC, "#2E86AB"),
            MajorGroup("SPG", "Esponjas" if es else "Sponges", EcologicalDomain.BIOTIC, "#1B998B"),
            MajorGroup("BIV", "Bivalvos y otros invertebrados" if es else "Bivalves & Other Invertebrates", EcologicalDomain.BIOTIC, "#3B9E66"),
            *extra_groups,
        ]
        subs = [
            Subcategory("ASCS", "Ascidia solitaria" if es else "Solitary Ascidian", "ASC"),
            Subcategory("ASCC", "Ascidia colonial" if es else "Colonial Ascidian", "ASC"),
            Subcategory("BRYE", "Briozoo incrustante" if es else "Encrusting Bryozoan", "BRY"),
            Subcategory("BRYB", "Briozoo arborescente" if es else "Branching Bryozoan", "BRY"),
            Subcategory("HYDR", "Hidrozoo colonial" if es else "Colonial Hydrozoan", "HYD"),
            Subcategory("SERP", "Serpúlido / Espirórbido" if es else "Serpulid / Spirorbid", "POL"),
            Subcategory("SPGE", "Esponja incrustante/masiva" if es else "Encrusting/Massive Sponge", "SPG"),
            Subcategory("OSTR", "Ostra / Mitílido / Bivalvo" if es else "Oyster / Mussel / Bivalve", "BIV"),
            *extra_subs,
        ]
        cat = TaxonomyCatalog(
            name="Fondos Blandos, Invertebrados y Fouling" if es else "Soft Bottoms, Invertebrates & Fouling",
            description="Comunidades de fondos sedimentarios/mixtos y placas de asentamiento (fouling)."
            if es
            else "Sedimentary/mixed bottom communities and settlement/fouling plates.",
            major_groups=groups,
            subcategories=subs,
            notes=_common_notes(lang_norm),
        )
        cat.auto_assign_hotkeys(overwrite=False)
        return cat

    raise ValueError(f"Unknown template_id '{template_id}'. Available: {TEMPLATE_IDS}")
