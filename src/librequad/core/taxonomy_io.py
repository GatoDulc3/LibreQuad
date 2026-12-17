"""Bidirectional CPCe 4.1 (.txt), flexible CSV/plain species lists, and native (.lqcodes.json) taxonomy I/O."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    NoteDefinition,
    Subcategory,
    TaxonomyCatalog,
)

# Default distinct palette for imported legacy CPCe major groups
_DEFAULT_PALETTE: tuple[str, ...] = (
    "#E05A47",
    "#2E86AB",
    "#3B9E66",
    "#D99B26",
    "#8E55A5",
    "#1B998B",
    "#C85A82",
    "#5C7AEA",
)
_SUBSTRATE_COLOR = "#A68A64"
_EXCLUDED_COLOR = "#6C757D"

_TOKEN_RE = re.compile(r"[a-z0-9áéíóúñü]+")
_HEX6_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")
_NEUTRAL_CPCE_HEX: frozenset[str] = frozenset({"DFDFDF", "AFAFAF", "FFFFFF", "000000", "C0C0C0", "808080"})
_PAREN_CODE_RE = re.compile(r"^(.+?)\s*\(([A-Za-z0-9_\-]{1,12})\)\s*$")
_PREFIX_CODE_RE = re.compile(r"^([A-Za-z0-9_]{1,10})\s*[:\-–—]\s*(.+)$")

_EXCLUDED_MAJOR_CODES: frozenset[str] = frozenset({"TWS", "TW", "EXCL", "EX"})
_EXCLUDED_SUB_CODES: frozenset[str] = frozenset(
    {
        "TWS",
        "TW",
        "T",
        "W",
        "TAPE",
        "WAND",
        "SHAD",
        "SHA",
        "SHD",
        "SHADOW",
        "EXCL",
        "EX",
        "BLUR",
        "BUBL",
        "BUBBLE",
        "FRAME",
        "MARCO",
        "CINTA",
        "VARILLA",
        "REGLA",
        "SOMBRA",
        "SOM",
        "GLARE",
        "REFLEJO",
        "TURB",
        "UNK",
        "UNKN",
        "UNKNOWN",
        "UNID",
        "IND",
        "INDET",
        "NA",
        "N/A",
        "NONE",
    }
)
_EXCLUDED_PREFIXES: frozenset[str] = frozenset(
    {"TWS", "TAPE", "WAND", "SHAD", "SHADOW", "EXCL", "BLUR", "BUBL", "FRAME", "MARCO", "CINTA", "SOMBRA"}
)
_EXCLUDED_KEYWORDS: tuple[str, ...] = (
    "tape, wand",
    "tape-wand",
    "tape/wand",
    "tape wand",
    "shadow",
    "excluded",
    "excluido",
    "artefacto",
    "marco/sombra",
    "out of focus",
    "fuera de foco",
    "no identificad",
    "sin identificar",
    "unknow species",
    "unknown species",
)
_EXCLUDED_TOKENS: frozenset[str] = frozenset(
    {
        "tape",
        "wand",
        "shadow",
        "shadows",
        "tws",
        "excluded",
        "excluido",
        "excluidos",
        "excluida",
        "artefacto",
        "artefactos",
        "artifact",
        "artifacts",
        "marco",
        "frame",
        "cinta",
        "varilla",
        "sombra",
        "sombras",
        "blur",
        "blurred",
        "turbid",
        "turbidity",
        "turbidez",
        "bubble",
        "bubbles",
        "burbuja",
        "burbujas",
        "glare",
        "reflejo",
        "unknown",
        "unknow",
        "unknowns",
        "unidentified",
        "indeterminado",
        "indeterminada",
        "indeterminados",
        "desconocido",
    }
)

_SUBSTRATE_MAJOR_CODES: frozenset[str] = frozenset({"SUB", "SUBS", "ABI", "ABIO", "SUST"})
_SUBSTRATE_SUB_CODES: frozenset[str] = frozenset(
    {
        "SUB",
        "SUBS",
        "SUST",
        "ABI",
        "ABIO",
        "HARD",
        "SOFT",
        "SAND",
        "SND",
        "ARE",
        "AREN",
        "ARENA",
        "GRAV",
        "GRAVA",
        "SHLL",
        "CONCH",
        "MIX",
        "MIXD",
        "MIXTO",
        "ARTF",
        "ROCK",
        "ROC",
        "ROCA",
        "RK",
        "RKC",
        "BARE",
        "BR",
        "BS",
        "SN",
        "PAV",
        "PAVE",
        "RUB",
        "RUBB",
        "MUD",
        "SILT",
        "CLAY",
        "SED",
        "FANGO",
        "LIMO",
        "BOL",
        "BOLON",
        "BLOQ",
        "LAJA",
        "LAJ",
        "CASC",
        "RIPIO",
        "DC",
        "DCA",
        "DEAD",
        "SPR",
        "CEMENT",
        "CONCR",
    }
)
_SUBSTRATE_KEYWORDS: tuple[str, ...] = (
    "substrate",
    "sustrato",
    "abiotic",
    "abiótico",
    "abiotico",
    "free space",
    "espacio libre",
    "fondo mixto",
    "mixed bottom",
    "non-living",
    "non living",
    "no vivo",
    "dead coral",
    "coral muerto",
    "recently dead",
    "shell hash",
    "bare rock",
    "roca desnuda",
)
_SUBSTRATE_TOKENS: frozenset[str] = frozenset(
    {
        "substrate",
        "substrates",
        "sustrato",
        "sustratos",
        "abiotic",
        "abiótico",
        "abiotico",
        "abióticos",
        "abioticos",
        "sand",
        "arena",
        "arenas",
        "rock",
        "roca",
        "rocks",
        "rocas",
        "rocoso",
        "bare",
        "desnudo",
        "desnuda",
        "rubble",
        "escombro",
        "cascajo",
        "pavement",
        "pavimento",
        "gravel",
        "grava",
        "rodados",
        "rodado",
        "cobble",
        "cobbles",
        "boulder",
        "boulders",
        "bolon",
        "bolón",
        "bolones",
        "bloque",
        "bloques",
        "laja",
        "lajas",
        "guijarro",
        "guijarros",
        "ripio",
        "mud",
        "silt",
        "clay",
        "fango",
        "limo",
        "arcilla",
        "sediment",
        "sediments",
        "sedimento",
        "sedimentos",
        "inorganic",
        "inorgánico",
        "inorganico",
        "detritus",
        "biodetrito",
        "conchilla",
        "conchuela",
        "concrete",
        "hormigón",
        "hormigon",
        "cemento",
        "fondo",
    }
)

_BIOTIC_GUARD_TOKENS: frozenset[str] = frozenset(
    {
        "coral",
        "corals",
        "corales",
        "scleractinia",
        "alga",
        "algae",
        "algas",
        "macroalga",
        "macroalgae",
        "macroalgas",
        "rhodophyta",
        "phaeophyceae",
        "phaeophycea",
        "chlorophyta",
        "costra",
        "calcarea",
        "calcárea",
        "coralline",
        "coralina",
        "coralinas",
        "sponge",
        "sponges",
        "esponja",
        "esponjas",
        "porifera",
        "kelp",
        "seagrass",
        "tunicate",
        "tunicates",
        "tunicados",
        "urochordata",
        "chordata",
        "ascidia",
        "ascidian",
        "ascidians",
        "ascidias",
        "ascidiacea",
        "bryozoan",
        "bryozoans",
        "briozoo",
        "briozoos",
        "hydrozoan",
        "hydrozoans",
        "hidrozoo",
        "hidrozoos",
        "cnidaria",
        "anemone",
        "anemones",
        "anémona",
        "anémonas",
        "anemona",
        "echinodermata",
        "urchin",
        "urchins",
        "erizo",
        "erizos",
        "mollusca",
        "mussel",
        "mussels",
        "mitílido",
        "mitílidos",
        "mitilido",
        "bivalve",
        "bivalves",
        "bivalvo",
        "bivalvos",
        "crustacea",
        "barnacle",
        "barnacles",
        "cirripedio",
        "cirripedios",
        "balano",
        "picoroco",
        "oyster",
        "ostra",
        "limpet",
        "lapa",
        "chiton",
        "quitón",
        "quiton",
        "gastropod",
        "gasterópodo",
        "fish",
        "pez",
        "crab",
        "worm",
        "polychaete",
        "polychaetes",
        "poliqueto",
        "poliquetos",
        "gorgonian",
        "gorgonians",
        "gorgonia",
        "gorgonias",
        "octocoral",
        "octocorals",
        "octocorales",
        "zoanthid",
        "zoanthids",
        "zoántidos",
        "turf",
        "césped",
        "fauna",
        "invertebrate",
        "invertebrates",
        "invertebrado",
        "invertebrados",
    }
)

_CORAL_CODES: frozenset[str] = frozenset({"C", "COR", "HC"})
_CORAL_EXACT_NAMES: frozenset[str] = frozenset(
    {
        "coral",
        "corals",
        "corales",
        "hard coral",
        "stony coral",
        "scleractinia",
        "coral duro",
        "corales duros",
    }
)

_HEADER_ROW_KEYWORDS: frozenset[str] = frozenset(
    {
        "code",
        "codes",
        "codigo",
        "código",
        "codigos",
        "códigos",
        "species",
        "especie",
        "especies",
        "taxon",
        "taxón",
        "name",
        "nombre",
        "subcategory",
        "subcategoria",
        "subcategoría",
    }
)


def infer_major_domain(code: str, name: str) -> tuple[EcologicalDomain, bool]:
    """Infer `(EcologicalDomain, is_live_coral)` for a legacy CPCe major category."""
    code_u = code.strip().upper()
    name_l = name.strip().lower()
    tokens = set(_TOKEN_RE.findall(name_l))

    if (
        code_u in _EXCLUDED_MAJOR_CODES
        or any(kw in name_l for kw in _EXCLUDED_KEYWORDS)
        or bool(tokens & {"tws", "shadow", "sombra", "excluded", "excluido", "artefacto", "artifact"})
    ):
        return EcologicalDomain.EXCLUDED, False

    is_dead = bool(tokens & {"dead", "muerto", "muerta", "rubble", "escombro", "cascajo"})
    if (is_dead or not (tokens & _BIOTIC_GUARD_TOKENS)) and (
        code_u in _SUBSTRATE_MAJOR_CODES
        or any(kw in name_l for kw in _SUBSTRATE_KEYWORDS)
        or bool(tokens & _SUBSTRATE_TOKENS)
    ):
        return EcologicalDomain.SUBSTRATE, False

    is_coral = code_u in _CORAL_CODES or name_l in _CORAL_EXACT_NAMES
    return EcologicalDomain.BIOTIC, is_coral


def infer_subcategory_domain(
    code: str,
    name: str = "",
    *,
    fallback_domain: EcologicalDomain = EcologicalDomain.BIOTIC,
) -> EcologicalDomain:
    """Infer 3-Domain membership for an individual subcategory or unlisted code (Spanish & English aware)."""
    code_u = code.strip().upper()
    clean_name = name.replace("(Unlisted)", "").strip()
    if clean_name.upper() == code_u:
        clean_name = ""
    name_l = clean_name.lower()
    tokens = set(_TOKEN_RE.findall(name_l))

    is_dead_or_rubble = bool(
        tokens & {"dead", "muerto", "muerta", "rubble", "escombro", "cascajo", "detritus", "biodetrito"}
    ) or code_u in {"DC", "DCA", "RKC", "RUB", "RUBB"}

    # Explicit descriptive biotic names take priority over short single-letter code collisions
    if clean_name and not is_dead_or_rubble and (tokens & _BIOTIC_GUARD_TOKENS):
        return EcologicalDomain.BIOTIC

    prefix = re.split(r"[_\-\s]+", code_u)[0] if code_u else ""
    if (
        (not clean_name and code_u in _EXCLUDED_SUB_CODES)
        or code_u in (_EXCLUDED_SUB_CODES - {"T", "W"})
        or prefix in _EXCLUDED_PREFIXES
        or bool(tokens & _EXCLUDED_TOKENS)
        or any(kw in name_l for kw in _EXCLUDED_KEYWORDS)
    ):
        return EcologicalDomain.EXCLUDED

    if (
        is_dead_or_rubble
        or (not clean_name and code_u in _SUBSTRATE_SUB_CODES)
        or (code_u in _SUBSTRATE_SUB_CODES and not (tokens & _BIOTIC_GUARD_TOKENS))
        or bool(tokens & _SUBSTRATE_TOKENS)
        or any(kw in name_l for kw in _SUBSTRATE_KEYWORDS)
    ):
        return EcologicalDomain.SUBSTRATE

    return fallback_domain


def _read_text_with_fallback(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _parse_delimited_line(line: str) -> list[str]:
    """Parse a comma-, semicolon-, or tab-delimited line, trimming trailing empty cells."""
    stripped = line.lstrip("\ufeff").strip()
    if not stripped:
        return []
    if "\t" in stripped and "," not in stripped:
        delim = "\t"
    elif ";" in stripped and "," not in stripped:
        delim = ";"
    else:
        delim = ","
    reader = csv.reader(io.StringIO(stripped), delimiter=delim, quotechar='"', skipinitialspace=True)
    for row in reader:
        cells = [cell.strip() for cell in row]
        while cells and not cells[-1]:
            cells.pop()
        return cells
    return []


def _is_notes_sentinel(fields: list[str]) -> bool:
    cleaned = [f.strip().strip('"').upper() for f in fields if f.strip()]
    if not cleaned:
        return False
    if len(cleaned) == 1 and cleaned[0] == "NOTES":
        return True
    return len(cleaned) >= 2 and all(f == "NOTES" for f in cleaned[:3])


def _is_header_row(fields: list[str]) -> bool:
    if not fields:
        return False
    first = fields[0].strip().lower()
    if first in _HEADER_ROW_KEYWORDS:
        if len(fields) == 1:
            return True
        second = fields[1].strip().lower()
        return second in (_HEADER_ROW_KEYWORDS | {"description", "descripcion", "descripción", "major", "group", "grupo"})
    return False


def _generate_short_code(name: str, existing_upper: set[str]) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9]+", name) if w]
    if not words:
        base = "SP"
    elif len(words) == 1:
        base = words[0][:4].upper()
    else:
        base = (words[0][:3] + words[1][:2]).upper()
    base = base or "SP"
    cand = base
    seq = 2
    while cand.upper() in existing_upper:
        cand = f"{base[:6]}{seq}"
        seq += 1
    return cand


def _parse_single_column_entry(cell: str, existing_upper: set[str]) -> tuple[str, str]:
    m_paren = _PAREN_CODE_RE.match(cell)
    if m_paren:
        raw_name, raw_code = m_paren.group(1).strip(), m_paren.group(2).strip()
        if raw_code.upper() not in existing_upper:
            return raw_code, raw_name
    m_pref = _PREFIX_CODE_RE.match(cell)
    if m_pref:
        raw_code, raw_name = m_pref.group(1).strip(), m_pref.group(2).strip()
        if " " not in raw_code and raw_code.upper() not in existing_upper:
            return raw_code, raw_name
    code = _generate_short_code(cell, existing_upper)
    return code, cell.strip()


def _quote_cpce_field(value: str) -> str:
    escaped = value.replace('"', "'").replace("\r", " ").replace("\n", " ").strip()
    return f'"{escaped}"'


def _promote_substrates_out_of_tws(
    major_groups: list[MajorGroup],
    subcategories: list[Subcategory],
    explicit_overrides: dict[str, EcologicalDomain],
) -> None:
    """Move abiotic substrates (e.g. Are, Mix, Roc) placed inside a CPCe TWS group into a SUBSTRATE major group."""
    excluded_majors = {
        g.code.upper()
        for g in major_groups
        if g.domain == EcologicalDomain.EXCLUDED and g.code.upper() not in explicit_overrides
    }
    if not excluded_majors:
        return

    candidates = [
        sub
        for sub in subcategories
        if sub.major_code.upper() in excluded_majors
        and infer_subcategory_domain(
            sub.code,
            sub.name,
            fallback_domain=EcologicalDomain.EXCLUDED,
        )
        == EcologicalDomain.SUBSTRATE
    ]
    if not candidates:
        return

    sub_group = next((g for g in major_groups if g.domain == EcologicalDomain.SUBSTRATE), None)
    if sub_group is None:
        used_codes = {g.code.upper() for g in major_groups}
        new_code = "SUB"
        idx = 2
        while new_code.upper() in used_codes:
            new_code = f"SUB{idx}"
            idx += 1
        sub_group = MajorGroup(
            code=new_code,
            name="Sustrato Abiótico",
            domain=EcologicalDomain.SUBSTRATE,
            color_hex=_SUBSTRATE_COLOR,
            is_live_coral=False,
        )
        # Insert right before TWS so biotic groups stay first and TWS stays last
        tws_pos = next(
            (i for i, g in enumerate(major_groups) if g.domain == EcologicalDomain.EXCLUDED),
            len(major_groups),
        )
        major_groups.insert(tws_pos, sub_group)

    for sub in candidates:
        sub.major_code = sub_group.code


def parse_cpce_codefile_text(
    text: str,
    catalog_name: str = "Imported CPCe Codefile",
    domain_overrides: dict[str, EcologicalDomain] | None = None,
    *,
    promote_tws_substrates: bool = True,
) -> TaxonomyCatalog:
    """Parse CPCe 4.1 `.txt` or flexible CSV/TSV/plain species lists into a 3-domain `TaxonomyCatalog`."""
    non_empty_lines = [
        ln.strip()
        for ln in text.lstrip("\ufeff").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    if not non_empty_lines:
        raise ValueError("CPCe code file is empty.")

    overrides = {k.strip().upper(): v for k, v in (domain_overrides or {}).items()}
    major_groups: list[MajorGroup] = []
    major_by_upper: dict[str, MajorGroup] = {}
    palette_idx = 0

    def _register_major(
        code: str,
        name: str,
        forced_domain: EcologicalDomain | None = None,
        explicit_hex: str = "",
    ) -> MajorGroup:
        nonlocal palette_idx
        clean_code = code.strip() or "BIO"
        key = clean_code.upper()
        if key in major_by_upper:
            return major_by_upper[key]
        clean_name = name.strip() or clean_code
        domain, is_coral = infer_major_domain(clean_code, clean_name)
        if forced_domain is not None:
            domain = forced_domain
            if domain != EcologicalDomain.BIOTIC:
                is_coral = False
        if key in overrides:
            domain = overrides[key]
            if domain != EcologicalDomain.BIOTIC:
                is_coral = False

        hex_norm = explicit_hex.strip().lstrip("#").upper()
        if hex_norm and _HEX6_RE.match(hex_norm) and hex_norm not in _NEUTRAL_CPCE_HEX and domain == EcologicalDomain.BIOTIC:
            color = f"#{hex_norm}"
        elif domain == EcologicalDomain.EXCLUDED:
            color = _EXCLUDED_COLOR
        elif domain == EcologicalDomain.SUBSTRATE:
            color = _SUBSTRATE_COLOR
        else:
            color = _DEFAULT_PALETTE[palette_idx % len(_DEFAULT_PALETTE)]
            palette_idx += 1

        grp = MajorGroup(
            code=clean_code,
            name=clean_name,
            domain=domain,
            color_hex=color,
            is_live_coral=is_coral,
        )
        major_groups.append(grp)
        major_by_upper[key] = grp
        return grp

    def _default_major_for_domain(dom: EcologicalDomain) -> MajorGroup:
        existing = next((g for g in major_groups if g.domain == dom), None)
        if existing is not None:
            return existing
        if dom == EcologicalDomain.SUBSTRATE:
            return _register_major("SUB", "Sustrato Abiótico", EcologicalDomain.SUBSTRATE)
        if dom == EcologicalDomain.EXCLUDED:
            return _register_major("TWS", "Tape, Wand, Shadow", EcologicalDomain.EXCLUDED)
        return _register_major("BIO", "Biota", EcologicalDomain.BIOTIC)

    # Detect CPCe 4.1 color header (leading 6-digit hex color lines like DFDFDF, AFAFAF before integer M)
    header_offset = 0
    while header_offset < min(4, len(non_empty_lines)):
        f_probe = _parse_delimited_line(non_empty_lines[header_offset])
        if len(f_probe) == 1 and _HEX6_RE.match(f_probe[0]):
            header_offset += 1
        else:
            break

    has_cpce_count = False
    major_count = 0
    count_line_idx = 0
    if header_offset < len(non_empty_lines):
        probe_fields = _parse_delimited_line(non_empty_lines[header_offset])
        if len(probe_fields) == 1:
            try:
                major_count = int(probe_fields[0])
                has_cpce_count = True
                count_line_idx = header_offset
            except ValueError:
                has_cpce_count = False

    if not has_cpce_count:
        # Not a CPCe 4.1 hex-prefixed header; inspect from line 0
        header_offset = 0
        first_fields = _parse_delimited_line(non_empty_lines[0])
        if len(first_fields) == 1:
            try:
                major_count = int(first_fields[0])
                has_cpce_count = True
                count_line_idx = 0
            except ValueError:
                has_cpce_count = False
    else:
        first_fields = _parse_delimited_line(non_empty_lines[count_line_idx])

    if has_cpce_count and major_count < 0:
        raise ValueError(f"Major category count cannot be negative ({major_count}).")

    subcategories: list[Subcategory] = []
    seen_sub_codes: set[str] = set()
    notes: list[NoteDefinition] = []
    seen_note_codes: set[str] = set()
    in_notes_section = False

    start_idx = (count_line_idx + 1) if has_cpce_count else (1 if _is_header_row(first_fields) else 0)
    started_subcategories = False

    for idx in range(start_idx, len(non_empty_lines)):
        raw_line = non_empty_lines[idx]
        fields = _parse_delimited_line(raw_line)
        if not fields:
            continue
        if _is_notes_sentinel(fields):
            in_notes_section = True
            continue

        if in_notes_section:
            if len(fields) >= 2 and fields[0]:
                nkey = fields[0].upper()
                if nkey not in seen_note_codes:
                    seen_note_codes.add(nkey)
                    notes.append(NoteDefinition(code=fields[0], description=fields[1]))
            elif len(fields) == 1 and fields[0]:
                nkey = fields[0].upper()
                if nkey not in seen_note_codes:
                    seen_note_codes.add(nkey)
                    notes.append(NoteDefinition(code=fields[0], description=fields[0]))
            continue

        # In CPCe header mode: read Major Groups (2-column CPCe 3.6 OR 3-column CPCe 4.1 with trailing RRGGBB hex color)
        if has_cpce_count and not started_subcategories:
            if len(fields) == 2:
                _register_major(fields[0], fields[1])
                continue
            if (
                len(fields) == 3
                and _HEX6_RE.match(fields[2])
                and fields[2].upper() not in major_by_upper
            ):
                _register_major(fields[0], fields[1], explicit_hex=fields[2])
                continue
            if (idx - start_idx) < major_count and len(fields) >= 3 and fields[2].upper() not in major_by_upper:
                # 2-column major group whose name contained an unquoted comma split into 3 fields
                _register_major(fields[0], ", ".join(fields[1:]))
                continue

        started_subcategories = True
        if len(fields) >= 3:
            scode, sname, mcode = fields[0], fields[1], fields[2]
            if not scode:
                continue
            skey = scode.upper()
            if skey in seen_sub_codes:
                continue
            parent_grp = major_by_upper.get(mcode.upper())
            if parent_grp is None:
                parent_grp = _register_major(mcode, mcode)
            seen_sub_codes.add(skey)
            subcategories.append(Subcategory(code=scode, name=sname or scode, major_code=parent_grp.code))
        elif len(fields) == 2:
            scode, sname = fields[0], fields[1]
            if not scode:
                continue
            skey = scode.upper()
            if skey in seen_sub_codes:
                continue
            dom = infer_subcategory_domain(scode, sname)
            grp = _default_major_for_domain(dom)
            seen_sub_codes.add(skey)
            subcategories.append(Subcategory(code=scode, name=sname or scode, major_code=grp.code))
        elif len(fields) == 1 and fields[0]:
            scode, sname = _parse_single_column_entry(fields[0], seen_sub_codes)
            dom = infer_subcategory_domain(scode, sname)
            grp = _default_major_for_domain(dom)
            seen_sub_codes.add(scode.upper())
            subcategories.append(Subcategory(code=scode, name=sname, major_code=grp.code))

    if not major_groups and not subcategories:
        raise ValueError(f"Could not parse any categories or species from '{catalog_name}'.")

    if promote_tws_substrates:
        _promote_substrates_out_of_tws(major_groups, subcategories, overrides)

    cat = TaxonomyCatalog(
        name=catalog_name,
        major_groups=major_groups,
        subcategories=subcategories,
        notes=notes,
    )
    cat.auto_assign_hotkeys(overwrite=False)
    return cat


def parse_flexible_taxonomy_text(
    text: str,
    catalog_name: str = "Imported Species List",
    domain_overrides: dict[str, EcologicalDomain] | None = None,
    *,
    promote_tws_substrates: bool = True,
) -> TaxonomyCatalog:
    """Alias for `parse_cpce_codefile_text` accepting CPCe `.txt`, CSV/TSV tables, or pasted 1-column species lists."""
    return parse_cpce_codefile_text(
        text,
        catalog_name=catalog_name,
        domain_overrides=domain_overrides,
        promote_tws_substrates=promote_tws_substrates,
    )


def read_cpce_codefile(
    path: str | Path,
    domain_overrides: dict[str, EcologicalDomain] | None = None,
    *,
    promote_tws_substrates: bool = True,
) -> TaxonomyCatalog:
    """Read a CPCe 4.1 `.txt` or CSV/plain species list file from disk."""
    file_path = Path(path)
    text = _read_text_with_fallback(file_path)
    return parse_cpce_codefile_text(
        text,
        catalog_name=file_path.stem,
        domain_overrides=domain_overrides,
        promote_tws_substrates=promote_tws_substrates,
    )


def format_cpce_codefile_text(catalog: TaxonomyCatalog, line_ending: str = "\r\n") -> str:
    """Serialize a `TaxonomyCatalog` into strict CPCe 4.1 VB6-compatible `.txt` format."""
    errors = catalog.validate()
    if errors:
        raise ValueError("Cannot export invalid TaxonomyCatalog: " + "; ".join(errors))

    lines: list[str] = [str(len(catalog.major_groups))]
    for grp in catalog.major_groups:
        lines.append(f"{_quote_cpce_field(grp.code)},{_quote_cpce_field(grp.name)}")

    for sub in catalog.subcategories:
        lines.append(
            f"{_quote_cpce_field(sub.code)},{_quote_cpce_field(sub.name)},{_quote_cpce_field(sub.major_code)}"
        )

    lines.append("NOTES, NOTES, NOTES")
    for note in catalog.notes:
        lines.append(f"{_quote_cpce_field(note.code)},{_quote_cpce_field(note.description)}")

    return line_ending.join(lines) + line_ending


def write_cpce_codefile(
    catalog: TaxonomyCatalog,
    path: str | Path,
    encoding: str = "cp1252",
    line_ending: str = "\r\n",
) -> None:
    """Write a CPCe 4.1 VB6-compatible `.txt` code file to disk (defaults to Windows-1252 + CRLF)."""
    file_path = Path(path)
    content = format_cpce_codefile_text(catalog, line_ending=line_ending)
    try:
        raw = content.encode(encoding)
    except UnicodeEncodeError:
        raw = content.encode(encoding, errors="replace")
    file_path.write_bytes(raw)


def taxonomy_to_dict(catalog: TaxonomyCatalog) -> dict[str, object]:
    """Convert `TaxonomyCatalog` to lossless JSON-serializable dictionary (`.lqcodes.json`)."""
    return {
        "schema_version": "1.0",
        "name": catalog.name,
        "description": catalog.description,
        "major_groups": [
            {
                "code": g.code,
                "name": g.name,
                "domain": g.domain.value,
                "color_hex": g.color_hex,
                "is_live_coral": g.is_live_coral,
            }
            for g in catalog.major_groups
        ],
        "subcategories": [
            {
                "code": s.code,
                "name": s.name,
                "major_code": s.major_code,
                "scientific_name": s.scientific_name,
                "hotkey": s.hotkey,
                "color_hex": s.color_hex,
            }
            for s in catalog.subcategories
        ],
        "notes": [{"code": n.code, "description": n.description} for n in catalog.notes],
    }


def taxonomy_from_dict(data: dict[str, object]) -> TaxonomyCatalog:
    """Reconstruct a `TaxonomyCatalog` from a `.lqcodes.json` dictionary."""
    raw_groups = data.get("major_groups", [])
    raw_subs = data.get("subcategories", [])
    raw_notes = data.get("notes", [])
    if not isinstance(raw_groups, list) or not isinstance(raw_subs, list) or not isinstance(raw_notes, list):
        raise ValueError("Invalid native taxonomy JSON structure.")

    major_groups = [
        MajorGroup(
            code=str(g["code"]),
            name=str(g["name"]),
            domain=EcologicalDomain(str(g.get("domain", "biotic"))),
            color_hex=str(g.get("color_hex", "#2E86AB")),
            is_live_coral=bool(g.get("is_live_coral", False)),
        )
        for g in raw_groups
        if isinstance(g, dict)
    ]
    subcategories = [
        Subcategory(
            code=str(s["code"]),
            name=str(s["name"]),
            major_code=str(s["major_code"]),
            scientific_name=str(s.get("scientific_name", "")),
            hotkey=str(s.get("hotkey", "")),
            color_hex=str(s.get("color_hex", "")),
        )
        for s in raw_subs
        if isinstance(s, dict)
    ]
    notes = [
        NoteDefinition(code=str(n["code"]), description=str(n["description"]))
        for n in raw_notes
        if isinstance(n, dict)
    ]
    return TaxonomyCatalog(
        name=str(data.get("name", "LibreQuad Catalog")),
        description=str(data.get("description", "")),
        major_groups=major_groups,
        subcategories=subcategories,
        notes=notes,
    )


def write_native_taxonomy(catalog: TaxonomyCatalog, path: str | Path) -> None:
    """Save lossless `.lqcodes.json` taxonomy catalog."""
    errors = catalog.validate()
    if errors:
        raise ValueError("Cannot save invalid TaxonomyCatalog: " + "; ".join(errors))
    file_path = Path(path)
    payload = taxonomy_to_dict(catalog)
    file_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_native_taxonomy(path: str | Path) -> TaxonomyCatalog:
    """Load lossless `.lqcodes.json` taxonomy catalog."""
    file_path = Path(path)
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Native taxonomy file root must be a JSON object.")
    return taxonomy_from_dict(data)


def load_taxonomy(path: str | Path) -> TaxonomyCatalog:
    """Auto-detect format (`.json`/`.lqcodes.json` vs `.txt`/`.csv`/`.tsv`) and load `TaxonomyCatalog`."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".json":
        return read_native_taxonomy(file_path)
    return read_cpce_codefile(file_path)


def save_taxonomy(catalog: TaxonomyCatalog, path: str | Path) -> None:
    """Auto-detect format (`.json`/`.lqcodes.json` vs `.txt`) and save `TaxonomyCatalog`."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".json":
        write_native_taxonomy(catalog, file_path)
    else:
        write_cpce_codefile(catalog, file_path)
