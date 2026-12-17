"""Multivariate sample ingestion, 3-domain classification, taxonomy discovery, and species whitelist helpers."""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    QuadratAnnotation,
    Subcategory,
    TaxonomyCatalog,
)
from librequad.core.native_io import load_quadrat, read_project_manifest
from librequad.core.raw_and_lens import RAW_EXTENSIONS
from librequad.core.stats import analyze_quadrat
from librequad.core.taxonomy_io import (
    infer_subcategory_domain,
    load_taxonomy,
    parse_flexible_taxonomy_text,
)

_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".tif",
        ".tiff",
        ".bmp",
        ".webp",
        *(ext.lower() for ext in RAW_EXTENSIONS),
    }
)

_METADATA_CSV_COLUMNS: frozenset[str] = frozenset(
    {
        "quadrat_id",
        "sample_id",
        "id",
        "quadrat",
        "sample",
        "group",
        "grupo",
        "site_id",
        "site",
        "transect_id",
        "transect",
        "replicate",
        "permanent_plot_id",
        "campaign_timepoint",
        "timepoint",
        "datetime",
    }
)

_MV_TOKEN_RE = re.compile(r"[a-z0-9áéíóúñü]+")

_MV_EXCLUDED_CODES: frozenset[str] = frozenset(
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

_MV_EXCLUDED_PREFIXES: frozenset[str] = frozenset(
    {"TWS", "TAPE", "WAND", "SHAD", "SHADOW", "EXCL", "BLUR", "BUBL", "FRAME", "MARCO", "CINTA", "SOMBRA"}
)

_MV_EXCLUDED_TOKENS: frozenset[str] = frozenset(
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

_MV_EXCLUDED_PHRASES: tuple[str, ...] = (
    "out of focus",
    "fuera de foco",
    "no identificad",
    "sin identificar",
    "unknow species",
    "unknown species",
)

_MV_SUBSTRATE_CODES: frozenset[str] = frozenset(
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

_MV_SUBSTRATE_TOKENS: frozenset[str] = frozenset(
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

_MV_SUBSTRATE_PHRASES: tuple[str, ...] = (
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

_MV_BIOTIC_GUARD_TOKENS: frozenset[str] = frozenset(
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
        "sponge",
        "sponges",
        "esponja",
        "esponjas",
        "kelp",
        "seagrass",
        "tunicate",
        "tunicates",
        "tunicados",
        "ascidia",
        "ascidian",
        "ascidians",
        "ascidias",
        "bryozoan",
        "bryozoans",
        "briozoo",
        "briozoos",
        "hydrozoan",
        "hydrozoans",
        "hidrozoo",
        "hidrozoos",
        "anemone",
        "anemones",
        "anémona",
        "anémonas",
        "anemona",
        "urchin",
        "urchins",
        "erizo",
        "erizos",
        "mussel",
        "mussels",
        "mitílido",
        "mitílidos",
        "mitilido",
        "bivalve",
        "bivalves",
        "bivalvo",
        "bivalvos",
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
        "costra",
        "calcarea",
        "calcárea",
        "rhodophyta",
        "phaeophyceae",
        "phaeophycea",
        "chlorophyta",
        "coralline",
        "coralina",
        "coralinas",
        "fauna",
        "invertebrate",
        "invertebrates",
        "invertebrado",
        "invertebrados",
    }
)

_CATCHALL_MAJOR_CODES: frozenset[str] = frozenset(
    {"UNLISTED", "OTR", "OTH", "OTHER", "OTHERS", "OTRO", "OTROS", "MISC", "GEN"}
)


def classify_multivariate_domain(
    code: str,
    name: str = "",
    *,
    catalog: TaxonomyCatalog | None = None,
    fallback_domain: EcologicalDomain | None = None,
    major_code: str = "",
    domain_overrides: Mapping[str, EcologicalDomain] | None = None,
) -> EcologicalDomain:
    """Resolve strict 3-Domain membership for multivariate matrices, catching legacy CPCe TWS & abiotic codes."""
    code_u = code.strip().upper()
    if domain_overrides:
        if code_u in domain_overrides:
            return domain_overrides[code_u]
        for k, dom_val in domain_overrides.items():
            if k.strip().upper() == code_u:
                return dom_val

    clean_name = name.replace("(Unlisted)", "").strip()
    if clean_name.upper() == code_u:
        clean_name = ""
    name_l = clean_name.lower()
    tokens = set(_MV_TOKEN_RE.findall(name_l))

    is_dead_or_rubble = bool(
        tokens & {"dead", "muerto", "muerta", "rubble", "escombro", "cascajo", "detritus", "biodetrito"}
    ) or code_u in {"DC", "DCA", "RKC", "RUB", "RUBB"}

    # Explicit biotic guard words in descriptive names override single-letter TWS collisions ("T", "W")
    has_biotic_guard = bool(clean_name and not is_dead_or_rubble and (tokens & _MV_BIOTIC_GUARD_TOKENS))

    # 1. Explicit TWS / artifact codes & keywords map to EXCLUDED (never enter PCA/PCoA)
    prefix = re.split(r"[_\-\s]+", code_u)[0] if code_u else ""
    if not has_biotic_guard and (
        (not clean_name and code_u in _MV_EXCLUDED_CODES)
        or code_u in (_MV_EXCLUDED_CODES - {"T", "W"})
        or prefix in _MV_EXCLUDED_PREFIXES
        or bool(tokens & _MV_EXCLUDED_TOKENS)
        or any(phrase in name_l for phrase in _MV_EXCLUDED_PHRASES)
    ):
        return EcologicalDomain.EXCLUDED

    # 1b. Explicit abiotic substrate words on the subcategory itself (e.g. "Fondo Mixto", "Arena", "Roca")
    # must NEVER enter BIOTIC even if a legacy .txt mistakenly placed them in a biotic/other group!
    if not has_biotic_guard and (
        is_dead_or_rubble
        or (not clean_name and code_u in _MV_SUBSTRATE_CODES)
        or bool(tokens & _MV_SUBSTRATE_TOKENS)
        or any(phrase in name_l for phrase in _MV_SUBSTRATE_PHRASES)
    ):
        return EcologicalDomain.SUBSTRATE

    # 2. Check if code matches a known catalog subcategory or major group directly (e.g. "TWS" or "SUB")
    if catalog is not None:
        grp_direct = catalog.get_major(code_u)
        if grp_direct is not None and catalog.get_subcategory(code_u) is None:
            if grp_direct.domain != EcologicalDomain.BIOTIC:
                return grp_direct.domain

        sub_obj = catalog.get_subcategory(code_u)
        if sub_obj is not None:
            sub_tokens = set(_MV_TOKEN_RE.findall(sub_obj.name.lower()))
            sub_guard = bool(sub_tokens & _MV_BIOTIC_GUARD_TOKENS)
            if not sub_guard and (
                bool(sub_tokens & _MV_EXCLUDED_TOKENS)
                or any(p in sub_obj.name.lower() for p in _MV_EXCLUDED_PHRASES)
            ):
                return EcologicalDomain.EXCLUDED
            if not sub_guard and (
                sub_obj.code.upper() in _MV_SUBSTRATE_CODES
                or bool(sub_tokens & _MV_SUBSTRATE_TOKENS)
                or any(p in sub_obj.name.lower() for p in _MV_SUBSTRATE_PHRASES)
            ):
                return EcologicalDomain.SUBSTRATE

            grp_parent = catalog.get_major(sub_obj.major_code)
            if grp_parent is not None:
                if grp_parent.domain != EcologicalDomain.BIOTIC:
                    return grp_parent.domain
                # Check if major group name itself had legacy TWS / abiotic words missed during .txt import
                g_tokens = set(_MV_TOKEN_RE.findall(grp_parent.name.lower()))
                if g_tokens & _MV_EXCLUDED_TOKENS or any(p in grp_parent.name.lower() for p in _MV_EXCLUDED_PHRASES):
                    return EcologicalDomain.EXCLUDED
                g_dead = bool(g_tokens & {"dead", "muerto", "muerta", "rubble", "escombro", "cascajo"})
                if (g_dead or not (g_tokens & _MV_BIOTIC_GUARD_TOKENS)) and (
                    grp_parent.code.upper() in _MV_SUBSTRATE_CODES
                    or bool(g_tokens & _MV_SUBSTRATE_TOKENS)
                    or any(p in grp_parent.name.lower() for p in _MV_SUBSTRATE_PHRASES)
                ):
                    return EcologicalDomain.SUBSTRATE
                if grp_parent.code.upper() not in _CATCHALL_MAJOR_CODES:
                    return EcologicalDomain.BIOTIC

    # 3. For unlisted legacy codes or generic "Other/Otros" groups, infer abiotic substrate vs biotic
    if has_biotic_guard:
        return EcologicalDomain.BIOTIC

    if (
        is_dead_or_rubble
        or code_u in _MV_SUBSTRATE_CODES
        or bool(tokens & _MV_SUBSTRATE_TOKENS)
        or any(phrase in name_l for phrase in _MV_SUBSTRATE_PHRASES)
    ):
        return EcologicalDomain.SUBSTRATE

    if fallback_domain is not None:
        return fallback_domain
    return EcologicalDomain.BIOTIC


def discover_and_merge_taxonomy(
    base_catalog: TaxonomyCatalog,
    samples: Sequence[MultivariateSample],
    *,
    extra_paths: Sequence[str | Path] = (),
) -> TaxonomyCatalog:
    """Auto-discover CPCe `.txt` or `.lqcodes.json` codefiles from annotations/folders and merge into catalog."""
    candidate_files: list[Path] = []
    seen_files: set[Path] = set()
    scan_dirs: list[Path] = []
    seen_dirs: set[Path] = set()

    def _add_file(fp: Path) -> None:
        rp = fp.resolve()
        if rp not in seen_files and rp.is_file():
            seen_files.add(rp)
            candidate_files.append(rp)

    def _add_dir(dp: Path) -> None:
        rp = dp.resolve()
        if rp not in seen_dirs and rp.is_dir():
            seen_dirs.add(rp)
            scan_dirs.append(rp)

    for s in samples:
        if s.annotation is not None and s.annotation.code_file_path:
            cf = Path(s.annotation.code_file_path)
            if cf.is_file():
                _add_file(cf)
        if s.source_path:
            sp = Path(s.source_path)
            if sp.parent.is_dir():
                _add_dir(sp.parent)
                if sp.parent.parent != sp.parent and sp.parent.parent.is_dir():
                    _add_dir(sp.parent.parent)

    for ep in extra_paths:
        p = Path(ep)
        if p.is_file() and (p.suffix.lower() == ".txt" or p.name.lower().endswith(".lqcodes.json")):
            _add_file(p)
        elif p.is_dir():
            _add_dir(p)

    for d in scan_dirs:
        try:
            for child in sorted(d.iterdir(), key=lambda c: c.name.lower()):
                if not child.is_file():
                    continue
                lname = child.name.lower()
                if lname.endswith(".lqcodes.json") or child.suffix.lower() == ".txt":
                    _add_file(child)
        except OSError:
            continue

    discovered: list[TaxonomyCatalog] = []
    for cf in candidate_files:
        try:
            cat = load_taxonomy(cf)
            if cat.major_groups and cat.subcategories:
                discovered.append(cat)
        except Exception:
            continue

    if not discovered:
        return base_catalog

    # Primary discovered CPCe/LibreQuad codefile takes precedence, supplemented by remaining + base_catalog
    merged_groups: list[MajorGroup] = []
    merged_subs: list[Subcategory] = []
    known_majors: set[str] = set()
    known_subs: set[str] = set()

    for src_cat in (*discovered, base_catalog):
        for g in src_cat.major_groups:
            gkey = g.code.upper()
            if gkey not in known_majors:
                known_majors.add(gkey)
                eff_dom = classify_multivariate_domain(g.code, g.name, fallback_domain=g.domain)
                merged_groups.append(
                    MajorGroup(
                        code=g.code,
                        name=g.name,
                        domain=eff_dom,
                        color_hex=g.color_hex,
                        is_live_coral=g.is_live_coral and eff_dom == EcologicalDomain.BIOTIC,
                    )
                )
        for s in src_cat.subcategories:
            skey = s.code.upper()
            if skey not in known_subs and s.major_code.upper() in known_majors:
                known_subs.add(skey)
                merged_subs.append(
                    Subcategory(
                        code=s.code,
                        name=s.name,
                        major_code=s.major_code,
                        scientific_name=s.scientific_name,
                        hotkey="",
                        color_hex=s.color_hex,
                    )
                )

    return TaxonomyCatalog(
        name=discovered[0].name,
        description=discovered[0].description,
        major_groups=merged_groups,
        subcategories=merged_subs,
        notes=list(discovered[0].notes),
    )


@dataclass
class MultivariateSample:
    """Single sample (photoquadrat or imported matrix row) participating in multivariate analysis."""

    sample_id: str
    group: str = ""
    source_path: str = ""
    folder_label: str = ""
    enabled: bool = True
    annotation: QuadratAnnotation | None = None
    csv_values: dict[str, float] | None = None

    def valid_point_count(self, catalog: TaxonomyCatalog | None = None) -> int:
        """Return count of valid assigned points (or positive CSV entries) for UI display."""
        if self.annotation is not None:
            if catalog is not None:
                return analyze_quadrat(self.annotation, catalog).valid_bottom_points
            return sum(1 for pt in self.annotation.points if pt.code.strip())
        if self.csv_values is not None:
            return sum(1 for v in self.csv_values.values() if v > 0)
        return 0



def _stem_without_lquad(path: Path | str) -> str:
    norm_name = str(path).replace("\\", "/").rstrip("/").split("/")[-1]
    lower_name = norm_name.lower()
    if lower_name.endswith(".lquad.json"):
        return norm_name[: -len(".lquad.json")]
    return Path(norm_name).stem


def derive_group_label(sample: MultivariateSample, group_by: str) -> str:
    """Compute group label for a sample from folder name or `QuadratTracking` metadata."""
    mode = group_by.strip().lower()
    ann = sample.annotation
    if mode == "site" and ann is not None and ann.tracking.site_id.strip():
        return ann.tracking.site_id.strip()
    if mode == "transect" and ann is not None and ann.tracking.transect_id.strip():
        return ann.tracking.transect_id.strip()
    if mode == "timepoint" and ann is not None and ann.tracking.campaign_timepoint.strip():
        return ann.tracking.campaign_timepoint.strip()
    if mode == "none":
        return ""
    if sample.folder_label.strip():
        return sample.folder_label.strip()
    if sample.source_path:
        parent_name = Path(sample.source_path).parent.name
        if parent_name:
            return parent_name
    return sample.group.strip() or "Lote"


def apply_sample_grouping(samples: Sequence[MultivariateSample], group_by: str) -> None:
    """Re-assign `sample.group` across `samples` in place according to `group_by`."""
    for s in samples:
        s.group = derive_group_label(s, group_by)


def ensure_unique_sample_ids(samples: Sequence[MultivariateSample]) -> None:
    """Deduplicate `sample_id` in place across samples loaded from different folders or files."""
    counts: dict[str, int] = {}
    for s in samples:
        key = s.sample_id.strip() or "quadrat"
        counts[key] = counts.get(key, 0) + 1

    seen: dict[str, int] = {}
    for s in samples:
        base = s.sample_id.strip() or "quadrat"
        if counts[base] <= 1:
            s.sample_id = base
            continue
        if s.folder_label:
            candidate = f"{s.folder_label}_{base}"
            if candidate not in seen:
                seen[candidate] = 1
                s.sample_id = candidate
                continue
        idx = seen.get(base, 0) + 1
        seen[base] = idx
        s.sample_id = base if idx == 1 else f"{base}_{idx}"


def samples_from_annotations(
    annotations: Sequence[QuadratAnnotation],
    *,
    source_paths: Sequence[str | Path] | None = None,
    group_by: str = "folder",
    default_group: str = "Lote actual",
) -> list[MultivariateSample]:
    """Wrap in-memory `QuadratAnnotation` objects into `MultivariateSample` records."""
    out: list[MultivariateSample] = []
    for idx, ann in enumerate(annotations):
        src = ""
        if source_paths is not None and idx < len(source_paths):
            src = str(source_paths[idx])
        elif ann.image_path:
            src = ann.image_path

        norm_src = src.replace("\\", "/") if src else ""
        src_path = Path(norm_src) if norm_src else None
        sid = _stem_without_lquad(norm_src) if norm_src and src_path is not None and src_path.name else f"Q{idx + 1:02d}"
        folder_lbl = (
            src_path.parent.name
            if (
                src_path is not None
                and src_path.parent.name
                and not re.match(r"^[A-Za-z]:$", src_path.parent.name)
                and str(src_path.parent) not in (".", "/")
            )
            else default_group
        )
        sample = MultivariateSample(
            sample_id=sid or f"Q{idx + 1:02d}",
            group=folder_lbl,
            source_path=src,
            folder_label=folder_lbl,
            enabled=True,
            annotation=ann,
        )
        sample.group = derive_group_label(sample, group_by)
        out.append(sample)
    ensure_unique_sample_ids(out)
    return out


def _collect_annotation_files_in_dir(folder: Path) -> list[Path]:
    """Collect deduplicated `.lquad.json` / `.cpc` files inside a single directory."""
    by_stem: dict[str, Path] = {}
    ordered_stems: list[str] = []
    for child in sorted(folder.iterdir(), key=lambda c: c.name.lower()):
        if not child.is_file():
            continue
        lname = child.name.lower()
        if lname.endswith(".lqcodes.json") or lname.endswith(".lqmatrix.json"):
            continue

        candidate: Path | None = None
        is_native = False
        if lname.endswith(".lquad.json"):
            candidate = child
            is_native = True
        elif child.suffix.lower() in (".cpc", ".json"):
            candidate = child
            is_native = child.suffix.lower() == ".json"
        elif child.suffix.lower() in _IMAGE_EXTENSIONS:
            if child.with_suffix(".lquad.json").is_file():
                candidate = child.with_suffix(".lquad.json")
                is_native = True
            elif child.with_suffix(".cpc").is_file():
                candidate = child.with_suffix(".cpc")

        if candidate is None:
            continue

        stem_key = _stem_without_lquad(candidate).lower()
        if stem_key not in by_stem:
            by_stem[stem_key] = candidate
            ordered_stems.append(stem_key)
        elif is_native and by_stem[stem_key].suffix.lower() == ".cpc":
            # Prefer lossless .lquad.json over .cpc when both sidecars exist
            by_stem[stem_key] = candidate

    return [by_stem[k] for k in ordered_stems]


def load_samples_from_csv_matrix(
    csv_path: str | Path,
    *,
    default_group: str | None = None,
) -> list[MultivariateSample]:
    """Load a wide community/cover CSV matrix (e.g. `*_community_matrix.csv`) into `MultivariateSample` items."""
    p = Path(csv_path).resolve()
    grp_fallback = default_group if default_group is not None else (p.parent.name or p.stem)

    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        rows = [r for r in reader if any(cell.strip() for cell in r)]

    if len(rows) < 2:
        return []

    headers = [h.strip() for h in rows[0]]
    id_col = 0
    group_col: int | None = None
    var_cols: list[tuple[int, str]] = []

    for c_idx, h in enumerate(headers):
        hl = h.lower()
        if c_idx == 0 and (not hl or hl in ("quadrat_id", "sample_id", "id", "quadrat", "sample")):
            id_col = 0
            continue
        if hl in ("group", "grupo", "site_id", "site") and group_col is None:
            group_col = c_idx
            continue
        if hl in _METADATA_CSV_COLUMNS:
            continue
        if h:
            var_cols.append((c_idx, h))

    samples: list[MultivariateSample] = []
    for r_idx, row in enumerate(rows[1:], start=1):
        sid = row[id_col].strip() if id_col < len(row) and row[id_col].strip() else f"Row_{r_idx:02d}"
        grp = (
            row[group_col].strip()
            if (group_col is not None and group_col < len(row) and row[group_col].strip())
            else grp_fallback
        )
        vals: dict[str, float] = {}
        for c_idx, code in var_cols:
            if c_idx >= len(row):
                continue
            cell_txt = row[c_idx].strip()
            if not cell_txt:
                vals[code] = 0.0
                continue
            try:
                val = float(cell_txt)
                if math.isfinite(val):
                    vals[code] = val
            except ValueError:
                continue

        samples.append(
            MultivariateSample(
                sample_id=sid,
                group=grp,
                source_path=str(p),
                folder_label=grp,
                enabled=True,
                annotation=None,
                csv_values=vals,
            )
        )
    ensure_unique_sample_ids(samples)
    return samples


def load_multivariate_samples(
    targets: Sequence[str | Path],
    *,
    group_by: str = "folder",
) -> list[MultivariateSample]:
    """Load `MultivariateSample` objects from mixed files (`.cpc`, `.lquad.json`, `.lqproj`, `.csv`) and folders."""
    out: list[MultivariateSample] = []

    def _append_ann_file(ann_file: Path, folder_lbl: str) -> None:
        try:
            ann = load_quadrat(ann_file)
        except Exception:
            return
        sid = _stem_without_lquad(ann_file) or Path(ann.image_path).stem or "quadrat"
        sample = MultivariateSample(
            sample_id=sid,
            group=folder_lbl,
            source_path=str(ann_file),
            folder_label=folder_lbl,
            enabled=True,
            annotation=ann,
        )
        sample.group = derive_group_label(sample, group_by)
        out.append(sample)

    for raw_target in targets:
        p = Path(raw_target).resolve()
        if p.is_dir():
            direct_files = _collect_annotation_files_in_dir(p)
            if direct_files:
                for af in direct_files:
                    _append_ann_file(af, p.name)
            else:
                # If parent folder groups site subfolders (e.g. Campaign/Site_A, Campaign/Site_B), scan 1 level deep
                for sub_dir in sorted(p.iterdir(), key=lambda c: c.name.lower()):
                    if sub_dir.is_dir() and not sub_dir.name.startswith("."):
                        for af in _collect_annotation_files_in_dir(sub_dir):
                            _append_ann_file(af, sub_dir.name)
            continue

        if not p.is_file():
            continue

        lname = p.name.lower()
        suffix = p.suffix.lower()
        if lname.endswith(".lqcodes.json") or lname.endswith(".lqmatrix.json"):
            continue
        if suffix == ".csv":
            out.extend(load_samples_from_csv_matrix(p))
            continue
        if suffix == ".lqproj":
            try:
                manifest = read_project_manifest(p)
            except Exception:
                continue
            for qf in manifest.quadrat_files:
                qp = Path(qf)
                if qp.is_file():
                    _append_ann_file(qp.resolve(), manifest.name or p.stem)
            continue
        if suffix in _IMAGE_EXTENSIONS:
            if p.with_suffix(".lquad.json").is_file():
                _append_ann_file(p.with_suffix(".lquad.json"), p.parent.name)
            elif p.with_suffix(".cpc").is_file():
                _append_ann_file(p.with_suffix(".cpc"), p.parent.name)
            continue
        if suffix in (".cpc", ".json"):
            _append_ann_file(p, p.parent.name)

    ensure_unique_sample_ids(out)
    return out


@dataclass(slots=True)
class SampleVariableInfo:
    """Summary of a code/variable detected across loaded multivariate samples."""

    code: str
    name: str
    domain: EcologicalDomain
    occurrence_sum: float
    sample_count: int
    is_unlisted: bool


def inspect_sample_variables(
    samples: Sequence[MultivariateSample],
    catalog: TaxonomyCatalog,
    *,
    tax_level: str = "subcategory",
    domain_overrides: Mapping[str, EcologicalDomain] | None = None,
    only_enabled_samples: bool = True,
) -> list[SampleVariableInfo]:
    """Inspect all codes actually occurring in `samples` with resolved names, domains, and unlisted flags."""
    acc_sum: dict[str, float] = {}
    acc_samples: dict[str, int] = {}
    raw_code_display: dict[str, str] = {}

    target_samples = [s for s in samples if (s.enabled or not only_enabled_samples)]
    for s in target_samples:
        per_sample_codes: dict[str, float] = {}
        if s.annotation is not None:
            for pt in s.annotation.points:
                c = pt.code.strip()
                if not c:
                    continue
                if tax_level == "major":
                    sub_o = catalog.get_subcategory(c)
                    mc = sub_o.major_code if sub_o is not None else c
                    grp_o = catalog.get_major(mc)
                    eff_c = grp_o.code if grp_o is not None else mc
                else:
                    sub_o = catalog.get_subcategory(c)
                    eff_c = sub_o.code if sub_o is not None else c
                ckey = eff_c.upper()
                raw_code_display.setdefault(ckey, eff_c)
                per_sample_codes[ckey] = per_sample_codes.get(ckey, 0.0) + 1.0
        elif s.csv_values is not None:
            for rc, rv in s.csv_values.items():
                if rv == 0.0:
                    continue
                clean_c = rc.strip()
                if clean_c.upper().startswith("SUB_") and clean_c.upper().endswith("_PCT"):
                    clean_c = clean_c[4:-4]
                if not clean_c:
                    continue
                if tax_level == "major":
                    grp_o = catalog.get_major(clean_c)
                    sub_o = catalog.get_subcategory(clean_c)
                    if grp_o is not None:
                        eff_c = grp_o.code
                    elif sub_o is not None:
                        mg = catalog.get_major(sub_o.major_code)
                        eff_c = mg.code if mg is not None else sub_o.major_code
                    else:
                        eff_c = clean_c
                else:
                    sub_o = catalog.get_subcategory(clean_c)
                    eff_c = sub_o.code if sub_o is not None else clean_c
                ckey = eff_c.upper()
                raw_code_display.setdefault(ckey, eff_c)
                per_sample_codes[ckey] = per_sample_codes.get(ckey, 0.0) + abs(float(rv))

        for ckey, val in per_sample_codes.items():
            acc_sum[ckey] = acc_sum.get(ckey, 0.0) + val
            acc_samples[ckey] = acc_samples.get(ckey, 0) + 1

    infos: list[SampleVariableInfo] = []
    for ckey, tot_v in acc_sum.items():
        disp_code = raw_code_display[ckey]
        if tax_level == "major":
            grp = catalog.get_major(ckey)
            is_unlisted = grp is None
            vname = grp.name if grp is not None else disp_code
            fb_dom = grp.domain if grp is not None else EcologicalDomain.BIOTIC
        else:
            sub = catalog.get_subcategory(ckey)
            grp = catalog.get_major(sub.major_code) if sub is not None else catalog.get_major(ckey)
            is_unlisted = sub is None and grp is None
            vname = sub.name if sub is not None else (grp.name if grp is not None else disp_code)
            fb_dom = grp.domain if grp is not None else EcologicalDomain.BIOTIC

        dom = classify_multivariate_domain(
            disp_code,
            vname if not is_unlisted else "",
            catalog=catalog,
            fallback_domain=fb_dom,
            domain_overrides=domain_overrides,
        )
        infos.append(
            SampleVariableInfo(
                code=disp_code,
                name=vname,
                domain=dom,
                occurrence_sum=tot_v,
                sample_count=acc_samples.get(ckey, 0),
                is_unlisted=is_unlisted,
            )
        )

    dom_rank = {
        EcologicalDomain.BIOTIC: 0,
        EcologicalDomain.SUBSTRATE: 1,
        EcologicalDomain.EXCLUDED: 2,
    }
    infos.sort(key=lambda item: (dom_rank[item.domain], -item.occurrence_sum, item.code.upper()))
    return infos


def extract_species_whitelist(
    source: str | Path,
    base_catalog: TaxonomyCatalog | None = None,
) -> tuple[TaxonomyCatalog, set[str]]:
    """Parse a species list file (`.txt`/`.csv`/`.lqcodes.json`) or pasted text into `(merged_catalog, biotic_codes_upper)`.

    Handles full CPCe `.txt` files, 1/2/3-column species tables, AND comma/space-separated code lists
    like `'Gel, Des, CRC, Kall'`.
    """
    parsed_cat: TaxonomyCatalog | None = None
    biotic_codes: set[str] = set()

    if isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and Path(source).is_file()):
        p = Path(source)
        parsed_cat = load_taxonomy(p)
    else:
        raw_text = str(source).strip()
        if not raw_text:
            raise ValueError("Species list is empty.")
        non_empty = [ln.strip() for ln in raw_text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        # Detect single-line comma/semicolon list of short codes e.g. "Gel, Des, CRC, Kall"
        if len(non_empty) == 1 and ("," in non_empty[0] or ";" in non_empty[0]):
            parts = [tok.strip().strip('"') for tok in re.split(r"[,;]+", non_empty[0]) if tok.strip()]
            if len(parts) >= 2 and all(" " not in tok and len(tok) <= 14 for tok in parts):
                raw_text = "\n".join(f"{tok},{tok}" for tok in parts)
        parsed_cat = parse_flexible_taxonomy_text(raw_text, catalog_name="Species Whitelist")

    assert parsed_cat is not None
    for sub in parsed_cat.subcategories:
        dom = parsed_cat.domain_of(sub.code) or infer_subcategory_domain(sub.code, sub.name)
        if dom == EcologicalDomain.BIOTIC:
            biotic_codes.add(sub.code.upper())

    if base_catalog is None:
        return parsed_cat, biotic_codes

    # Merge newly parsed catalog definitions first so user-loaded species list takes precedence
    merged_groups: list[MajorGroup] = []
    merged_subs: list[Subcategory] = []
    seen_majors: set[str] = set()
    seen_subs: set[str] = set()
    for src_cat in (parsed_cat, base_catalog):
        for g in src_cat.major_groups:
            if g.code.upper() not in seen_majors:
                seen_majors.add(g.code.upper())
                merged_groups.append(g)
        for s in src_cat.subcategories:
            if s.code.upper() not in seen_subs and s.major_code.upper() in seen_majors:
                seen_subs.add(s.code.upper())
                merged_subs.append(s)

    merged = TaxonomyCatalog(
        name=parsed_cat.name or base_catalog.name,
        description=parsed_cat.description or base_catalog.description,
        major_groups=merged_groups,
        subcategories=merged_subs,
        notes=list(parsed_cat.notes or base_catalog.notes),
    )
    return merged, biotic_codes


