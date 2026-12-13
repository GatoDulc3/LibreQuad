"""Bidirectional CPCe 4.1 (.txt) and native LibreQuad (.lqcodes.json) taxonomy I/O."""

from __future__ import annotations

import csv
import io
import json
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

_EXCLUDED_CODES = {"TWS", "EXCL", "EX"}
_EXCLUDED_KEYWORDS = (
    "tape, wand",
    "tape/wand",
    "shadow",
    "excluded",
    "excluido",
    "artefacto",
    "marco/sombra",
)

_SUBSTRATE_CODES = {"SUB", "ABI", "ABIO", "SUST"}
_SUBSTRATE_KEYWORDS = (
    "substrate",
    "sustrato",
    "abiotic",
    "abiótico",
    "abiotico",
    "free space",
    "espacio libre",
)

_CORAL_CODES = {"C", "COR", "HC"}
_CORAL_EXACT_NAMES = {
    "coral",
    "corals",
    "corales",
    "hard coral",
    "stony coral",
    "scleractinia",
    "coral duro",
    "corales duros",
}


def infer_major_domain(code: str, name: str) -> tuple[EcologicalDomain, bool]:
    """Infer (EcologicalDomain, is_live_coral) for a legacy CPCe major category."""
    code_u = code.strip().upper()
    name_l = name.strip().lower()

    if code_u in _EXCLUDED_CODES or any(kw in name_l for kw in _EXCLUDED_KEYWORDS):
        return EcologicalDomain.EXCLUDED, False

    if code_u in _SUBSTRATE_CODES or any(kw in name_l for kw in _SUBSTRATE_KEYWORDS):
        return EcologicalDomain.SUBSTRATE, False

    is_coral = code_u in _CORAL_CODES or name_l in _CORAL_EXACT_NAMES
    return EcologicalDomain.BIOTIC, is_coral


def _read_text_with_fallback(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _parse_csv_line(line: str) -> list[str]:
    reader = csv.reader(io.StringIO(line), delimiter=",", quotechar='"', skipinitialspace=True)
    for row in reader:
        return [cell.strip() for cell in row]
    return []


def _is_notes_sentinel(fields: list[str]) -> bool:
    cleaned = [f.strip().upper() for f in fields if f.strip()]
    return len(cleaned) >= 2 and all(f == "NOTES" for f in cleaned[:3])


def _quote_cpce_field(value: str) -> str:
    escaped = value.replace('"', "'").replace("\r", " ").replace("\n", " ").strip()
    return f'"{escaped}"'


def parse_cpce_codefile_text(
    text: str,
    catalog_name: str = "Imported CPCe Codefile",
    domain_overrides: dict[str, EcologicalDomain] | None = None,
) -> TaxonomyCatalog:
    """Parse CPCe 4.1 hierarchical code file content into a 3-domain TaxonomyCatalog."""
    non_empty_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not non_empty_lines:
        raise ValueError("CPCe code file is empty.")

    first_fields = _parse_csv_line(non_empty_lines[0])
    try:
        major_count = int(first_fields[0])
    except (IndexError, ValueError) as exc:
        raise ValueError(
            f"Invalid CPCe code file header: expected integer count of major categories on line 1, got '{non_empty_lines[0]}'."
        ) from exc

    if major_count < 0:
        raise ValueError(f"Major category count cannot be negative ({major_count}).")
    if len(non_empty_lines) < 1 + major_count:
        raise ValueError(
            f"CPCe code file declares {major_count} major categories, but only {len(non_empty_lines) - 1} lines follow."
        )

    overrides = {k.strip().upper(): v for k, v in (domain_overrides or {}).items()}
    major_groups: list[MajorGroup] = []
    palette_idx = 0

    for idx in range(1, 1 + major_count):
        fields = _parse_csv_line(non_empty_lines[idx])
        if len(fields) < 2:
            raise ValueError(f"Malformed major category on non-empty line {idx + 1}: '{non_empty_lines[idx]}'")
        code, name = fields[0], fields[1]
        domain, is_coral = infer_major_domain(code, name)
        if code.strip().upper() in overrides:
            domain = overrides[code.strip().upper()]
            if domain != EcologicalDomain.BIOTIC:
                is_coral = False

        if domain == EcologicalDomain.EXCLUDED:
            color = _EXCLUDED_COLOR
        elif domain == EcologicalDomain.SUBSTRATE:
            color = _SUBSTRATE_COLOR
        else:
            color = _DEFAULT_PALETTE[palette_idx % len(_DEFAULT_PALETTE)]
            palette_idx += 1

        major_groups.append(
            MajorGroup(
                code=code,
                name=name,
                domain=domain,
                color_hex=color,
                is_live_coral=is_coral,
            )
        )

    subcategories: list[Subcategory] = []
    notes: list[NoteDefinition] = []
    in_notes_section = False

    for idx in range(1 + major_count, len(non_empty_lines)):
        raw_line = non_empty_lines[idx]
        fields = _parse_csv_line(raw_line)
        if not fields:
            continue
        if _is_notes_sentinel(fields):
            in_notes_section = True
            continue

        if not in_notes_section:
            if len(fields) < 3:
                raise ValueError(
                    f"Malformed subcategory entry '{raw_line}': expected '\"CODE\",\"Name\",\"MAJOR_CODE\"'."
                )
            subcategories.append(
                Subcategory(
                    code=fields[0],
                    name=fields[1],
                    major_code=fields[2],
                )
            )
        else:
            if len(fields) >= 2 and fields[0]:
                notes.append(NoteDefinition(code=fields[0], description=fields[1]))

    cat = TaxonomyCatalog(
        name=catalog_name,
        major_groups=major_groups,
        subcategories=subcategories,
        notes=notes,
    )
    cat.auto_assign_hotkeys(overwrite=False)
    return cat


def read_cpce_codefile(
    path: str | Path,
    domain_overrides: dict[str, EcologicalDomain] | None = None,
) -> TaxonomyCatalog:
    """Read a CPCe 4.1 .txt hierarchical code file from disk."""
    file_path = Path(path)
    text = _read_text_with_fallback(file_path)
    return parse_cpce_codefile_text(
        text,
        catalog_name=file_path.stem,
        domain_overrides=domain_overrides,
    )


def format_cpce_codefile_text(catalog: TaxonomyCatalog, line_ending: str = "\r\n") -> str:
    """Serialize a TaxonomyCatalog into strict CPCe 4.1 VB6-compatible .txt format."""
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
    encoding: str = "utf-8",
    line_ending: str = "\r\n",
) -> None:
    """Write a CPCe 4.1 compatible .txt code file to disk."""
    file_path = Path(path)
    content = format_cpce_codefile_text(catalog, line_ending=line_ending)
    file_path.write_bytes(content.encode(encoding))


def taxonomy_to_dict(catalog: TaxonomyCatalog) -> dict[str, object]:
    """Convert TaxonomyCatalog to lossless JSON-serializable dictionary (.lqcodes.json)."""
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
    """Reconstruct a TaxonomyCatalog from a .lqcodes.json dictionary."""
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
    """Save lossless .lqcodes.json taxonomy catalog."""
    errors = catalog.validate()
    if errors:
        raise ValueError("Cannot save invalid TaxonomyCatalog: " + "; ".join(errors))
    file_path = Path(path)
    payload = taxonomy_to_dict(catalog)
    file_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_native_taxonomy(path: str | Path) -> TaxonomyCatalog:
    """Load lossless .lqcodes.json taxonomy catalog."""
    file_path = Path(path)
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Native taxonomy file root must be a JSON object.")
    return taxonomy_from_dict(data)


def load_taxonomy(path: str | Path) -> TaxonomyCatalog:
    """Auto-detect format (.json/.lqcodes.json vs .txt) and load TaxonomyCatalog."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".json":
        return read_native_taxonomy(file_path)
    return read_cpce_codefile(file_path)


def save_taxonomy(catalog: TaxonomyCatalog, path: str | Path) -> None:
    """Auto-detect format (.json/.lqcodes.json vs .txt) and save TaxonomyCatalog."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".json":
        write_native_taxonomy(catalog, file_path)
    else:
        write_cpce_codefile(catalog, file_path)
