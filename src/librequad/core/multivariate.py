"""Multivariate ecological analysis engine (PCA, PCoA, Dissimilarity, UPGMA) for multi-quadrat matrices.

100% pure NumPy + Python stdlib implementation aligned with LibreQuad's 3-Domain Ecological Model
(BIOTIC / SUBSTRATE / EXCLUDED-TWS) and standard numerical ecology conventions (Legendre & Legendre,
2012; Legendre & Gallagher, 2001; R `vegan`).
"""

from __future__ import annotations

import csv
import math
import re
import zipfile
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from librequad.core.exporters.ods_exporter import (
    OdsCell,
    _build_content_xml,
    _build_manifest_xml,
    _build_styles_xml,
    int_cell,
    num_cell,
    str_cell,
)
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
from librequad.core.taxonomy_io import load_taxonomy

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
        "TAPE",
        "WAND",
        "SHAD",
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
        "GRAV",
        "SHLL",
        "MIXD",
        "ARTF",
        "ROCK",
        "ROCA",
        "BARE",
        "BR",
        "BS",
        "PAV",
        "PAVE",
        "RUB",
        "RUBB",
        "RKC",
        "MUD",
        "SILT",
        "CLAY",
        "SED",
        "ARENA",
        "GRAVA",
        "FANGO",
        "LIMO",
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
        "rock",
        "roca",
        "rocks",
        "rocas",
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
        "cobble",
        "boulder",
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
        "concrete",
        "hormigón",
        "cemento",
    }
)

_MV_SUBSTRATE_PHRASES: tuple[str, ...] = (
    "free space",
    "espacio libre",
    "non-living",
    "non living",
    "no vivo",
    "dead coral",
    "coral muerto",
    "recently dead",
    "shell hash",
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
) -> EcologicalDomain:
    """Resolve strict 3-Domain membership for multivariate matrices, catching legacy CPCe TWS & abiotic codes."""
    code_u = code.strip().upper()
    clean_name = name.replace("(Unlisted)", "").strip()
    name_l = clean_name.lower()
    tokens = set(_MV_TOKEN_RE.findall(name_l))

    # 1. Explicit TWS / artifact codes & keywords ALWAYS map to EXCLUDED (never enter PCA/PCoA)
    prefix = re.split(r"[_\-\s]+", code_u)[0] if code_u else ""
    if (
        code_u in _MV_EXCLUDED_CODES
        or prefix in _MV_EXCLUDED_PREFIXES
        or bool(tokens & _MV_EXCLUDED_TOKENS)
        or any(phrase in name_l for phrase in _MV_EXCLUDED_PHRASES)
    ):
        return EcologicalDomain.EXCLUDED

    # 2. Check if code matches a known catalog subcategory or major group directly (e.g. "TWS" or "SUB")
    if catalog is not None:
        grp_direct = catalog.get_major(code_u)
        if grp_direct is not None and catalog.get_subcategory(code_u) is None:
            if grp_direct.domain != EcologicalDomain.BIOTIC:
                return grp_direct.domain

        sub_obj = catalog.get_subcategory(code_u)
        if sub_obj is not None:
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
    is_dead_or_rubble = bool(
        tokens & {"dead", "muerto", "muerta", "rubble", "escombro", "cascajo", "detritus", "biodetrito"}
    ) or code_u in {"DC", "DCA", "RKC", "RUB", "RUBB"}

    if not is_dead_or_rubble and (tokens & _MV_BIOTIC_GUARD_TOKENS):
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


@dataclass
class MultivariateMatrix:
    """Clean N x P ecological matrix prepared according to the 3-Domain Model."""

    sample_ids: list[str]
    groups: list[str]
    variable_codes: list[str]
    variable_names: list[str]
    variable_domains: list[EcologicalDomain]
    values: np.ndarray  # float64, shape (N, P)
    domain_scope: str = "biotic"
    tax_level: str = "subcategory"
    metric: str = "pct_valid"
    skipped_samples: list[str] = field(default_factory=list)

    @property
    def n_samples(self) -> int:
        return int(self.values.shape[0])

    @property
    def n_variables(self) -> int:
        return int(self.values.shape[1])


@dataclass
class PcaResult:
    """Principal Component Analysis result via Singular Value Decomposition."""

    transform: str
    scaling: int
    sample_ids: list[str]
    groups: list[str]
    variable_codes: list[str]
    variable_names: list[str]
    eigenvalues: np.ndarray  # shape (K,)
    explained_variance_pct: np.ndarray  # shape (K,)
    cumulative_variance_pct: np.ndarray  # shape (K,)
    scores: np.ndarray  # shape (N, K)
    loadings: np.ndarray  # shape (P, K) orthonormal eigenvectors V
    contributions_pct: np.ndarray  # shape (P, K) 100 * V^2

    @property
    def n_axes(self) -> int:
        return int(self.eigenvalues.shape[0])

    def top_variable_indices(self, axis_x: int = 0, axis_y: int = 1, limit: int = 8) -> list[int]:
        """Return indices of the top contributing variables in the `(axis_x, axis_y)` plane."""
        p = len(self.variable_codes)
        if p == 0 or limit <= 0 or self.n_axes == 0:
            return []
        ax = min(max(0, axis_x), self.n_axes - 1)
        ay = min(max(0, axis_y), self.n_axes - 1)
        wx = float(self.eigenvalues[ax]) if self.eigenvalues[ax] > 0 else 1.0
        wy = float(self.eigenvalues[ay]) if (ay != ax and self.eigenvalues[ay] > 0) else 0.0
        plane_weight = wx * (self.loadings[:, ax] ** 2) + wy * (self.loadings[:, ay] ** 2)
        order = np.argsort(-plane_weight, kind="mergesort")
        return [int(idx) for idx in order[: min(limit, p)] if plane_weight[idx] > 1e-15]


@dataclass
class PcoaResult:
    """Principal Coordinates Analysis (Metric MDS) result via Gower double-centering."""

    distance_method: str
    sample_ids: list[str]
    groups: list[str]
    variable_codes: list[str]
    variable_names: list[str]
    eigenvalues: np.ndarray  # positive eigenvalues, shape (K,)
    all_eigenvalues: np.ndarray  # all N eigenvalues including zero/negative
    explained_variance_pct: np.ndarray  # shape (K,), % of sum of positive eigenvalues
    cumulative_variance_pct: np.ndarray  # shape (K,)
    negative_variance_ratio: float
    scores: np.ndarray  # shape (N, K)
    wa_scores: np.ndarray | None = None  # shape (P, K) weighted-average species scores
    species_weights: np.ndarray | None = None  # shape (P,) relative total abundance

    @property
    def n_axes(self) -> int:
        return int(self.scores.shape[1])

    def top_variable_indices(self, axis_x: int = 0, axis_y: int = 1, limit: int = 8) -> list[int]:
        """Return indices of the top weighted-average species vectors on the `(axis_x, axis_y)` plane."""
        if self.wa_scores is None or len(self.variable_codes) == 0 or limit <= 0 or self.n_axes == 0:
            return []
        ax = min(max(0, axis_x), self.n_axes - 1)
        ay = min(max(0, axis_y), self.n_axes - 1)
        spread = (self.wa_scores[:, ax] ** 2) + (self.wa_scores[:, ay] ** 2 if ay != ax else 0.0)
        if self.species_weights is not None:
            spread = spread * np.sqrt(np.maximum(self.species_weights, 0.0))
        order = np.argsort(-spread, kind="mergesort")
        return [int(idx) for idx in order[: min(limit, len(self.variable_codes))] if spread[idx] > 1e-15]


@dataclass(slots=True)
class UpgmaMerge:
    """Single agglomerative fusion step in a UPGMA dendrogram."""

    cluster_id: int
    left_id: int
    right_id: int
    distance: float
    size: int


@dataclass(slots=True)
class DendrogramSegment:
    """U-shaped branch geometry `(y_left, y_right, x_left, x_right, x_merge)` in leaf/distance coordinates."""

    y_left: float
    y_right: float
    x_left: float
    x_right: float
    x_merge: float


@dataclass
class UpgmaResult:
    """Hierarchical average-linkage (UPGMA) clustering and cophenetic fit report."""

    distance_method: str
    sample_ids: list[str]
    groups: list[str]
    dissimilarity_matrix: np.ndarray  # original (N, N)
    leaf_order: list[int]  # permutation of 0..N-1 minimizing branch crossings
    merges: list[UpgmaMerge]
    segments: list[DendrogramSegment]
    cophenetic_correlation: float
    max_distance: float

    @property
    def ordered_sample_ids(self) -> list[str]:
        return [self.sample_ids[i] for i in self.leaf_order]

    @property
    def ordered_groups(self) -> list[str]:
        return [self.groups[i] for i in self.leaf_order]

    @property
    def ordered_dissimilarity(self) -> np.ndarray:
        idx = np.asarray(self.leaf_order, dtype=int)
        return self.dissimilarity_matrix[np.ix_(idx, idx)]


@dataclass
class MultivariateSuiteReport:
    """Combined multivariate ecological report (Matrix + PCA + Dissimilarity + PCoA + UPGMA)."""

    matrix: MultivariateMatrix
    pca: PcaResult
    dissimilarity_method: str
    dissimilarity_matrix: np.ndarray
    pcoa: PcoaResult
    upgma: UpgmaResult


def _stem_without_lquad(path: Path) -> str:
    lower_name = path.name.lower()
    if lower_name.endswith(".lquad.json"):
        return path.name[: -len(".lquad.json")]
    return path.stem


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

        src_path = Path(src) if src else None
        sid = _stem_without_lquad(src_path) if src_path is not None and src_path.name else f"Q{idx + 1:02d}"
        folder_lbl = (
            src_path.parent.name
            if (src_path is not None and src_path.parent.name and str(src_path.parent) not in (".", "/"))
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


def build_multivariate_matrix(
    samples: Sequence[MultivariateSample],
    catalog: TaxonomyCatalog,
    *,
    domain_scope: str = "biotic",
    tax_level: str = "subcategory",
    metric: str = "pct_valid",
    excluded_codes: Collection[str] = (),
    drop_empty_columns: bool = True,
    drop_empty_samples: bool = True,
) -> MultivariateMatrix:
    """Construct an N x P data matrix respecting the 3-Domain Ecological Model.

    - `domain_scope`: `'biotic'` (living organisms only) or `'valid_bottom'` (biotic + abiotic substrate; TWS excluded).
    - `tax_level`: `'subcategory'` (species / morphotypes) or `'major'` (major functional groups).
    - `metric`: `'pct_valid'` (% valid bottom), `'pct_biotic'` (% biotic cover), `'count'` (points), or `'area_cm2'`.
    - `excluded_codes`: optional user-unchecked variable codes to omit from the matrix.
    """
    if domain_scope not in ("biotic", "valid_bottom"):
        raise ValueError("domain_scope must be 'biotic' or 'valid_bottom'.")
    if tax_level not in ("subcategory", "major"):
        raise ValueError("tax_level must be 'subcategory' or 'major'.")
    if metric not in ("pct_valid", "pct_biotic", "count", "area_cm2"):
        raise ValueError("metric must be 'pct_valid', 'pct_biotic', 'count', or 'area_cm2'.")

    blocked_keys = {c.strip().upper() for c in excluded_codes if c.strip()}
    allowed_domains = (
        {EcologicalDomain.BIOTIC}
        if domain_scope == "biotic"
        else {EcologicalDomain.BIOTIC, EcologicalDomain.SUBSTRATE}
    )

    var_meta_ordered: list[tuple[str, str, EcologicalDomain]] = []
    known_var_keys: dict[str, int] = {}

    def _register_var(code: str, name: str, dom: EcologicalDomain, major_code: str = "") -> int | None:
        vkey = code.strip().upper()
        if not vkey or vkey in blocked_keys:
            return None
        resolved_dom = classify_multivariate_domain(
            code,
            name,
            catalog=catalog,
            fallback_domain=dom,
            major_code=major_code,
        )
        if resolved_dom not in allowed_domains:
            return None
        if vkey in known_var_keys:
            return known_var_keys[vkey]
        idx = len(var_meta_ordered)
        known_var_keys[vkey] = idx
        var_meta_ordered.append((code.strip(), name.strip() or code.strip(), resolved_dom))
        return idx

    # Seed canonical variable order from catalog
    if tax_level == "major":
        for grp in catalog.major_groups:
            _register_var(grp.code, grp.name, grp.domain, grp.code)
    else:
        for sub in catalog.subcategories:
            grp = catalog.get_major(sub.major_code)
            dom = grp.domain if grp is not None else EcologicalDomain.BIOTIC
            _register_var(sub.code, sub.name, dom, sub.major_code)

    active_samples = [s for s in samples if s.enabled]
    per_sample_dicts: list[tuple[MultivariateSample, dict[int, float]]] = []

    for s in active_samples:
        row_map: dict[int, float] = {}
        if s.annotation is not None:
            qstats = analyze_quadrat(s.annotation, catalog)
            if metric == "area_cm2":
                for sr in qstats.shape_rows:
                    if tax_level == "major":
                        sub_obj = catalog.get_subcategory(sr.code)
                        m_code = sub_obj.major_code if sub_obj is not None else sr.code
                        grp_obj = catalog.get_major(m_code)
                        v_code = grp_obj.code if grp_obj is not None else m_code
                        v_name = grp_obj.name if grp_obj is not None else m_code
                        v_dom = grp_obj.domain if grp_obj is not None else sr.domain
                    else:
                        v_code, v_name, v_dom = sr.code, sr.name, sr.domain
                    v_idx = _register_var(v_code, v_name, v_dom)
                    if v_idx is not None and sr.total_area_cm2 > 0:
                        row_map[v_idx] = row_map.get(v_idx, 0.0) + float(sr.total_area_cm2)
            else:
                source_rows = qstats.major_rows if tax_level == "major" else qstats.subcategory_rows
                # Recompute clean denominators excluding any unlisted TWS/abiotic codes caught by classify_multivariate_domain
                eff_biotic_cnt = 0
                eff_valid_cnt = 0
                classified_rows: list[tuple[str, str, str, EcologicalDomain, int]] = []
                for cr in source_rows:
                    eff_dom = classify_multivariate_domain(
                        cr.code,
                        cr.name,
                        catalog=catalog,
                        fallback_domain=cr.domain,
                        major_code=cr.major_code,
                    )
                    classified_rows.append((cr.code, cr.name, cr.major_code, eff_dom, cr.count))
                    if eff_dom == EcologicalDomain.BIOTIC:
                        eff_biotic_cnt += cr.count
                        eff_valid_cnt += cr.count
                    elif eff_dom == EcologicalDomain.SUBSTRATE:
                        eff_valid_cnt += cr.count

                for c_code, c_name, c_major, eff_dom, c_cnt in classified_rows:
                    v_idx = _register_var(c_code, c_name, eff_dom, c_major)
                    if v_idx is None or c_cnt == 0:
                        continue
                    if metric == "count":
                        val = float(c_cnt)
                    elif metric == "pct_biotic":
                        val = (c_cnt * 100.0 / eff_biotic_cnt) if (eff_dom == EcologicalDomain.BIOTIC and eff_biotic_cnt > 0) else 0.0
                    else:
                        val = (c_cnt * 100.0 / eff_valid_cnt) if (eff_dom != EcologicalDomain.EXCLUDED and eff_valid_cnt > 0) else 0.0
                    if val != 0.0:
                        row_map[v_idx] = row_map.get(v_idx, 0.0) + val

        elif s.csv_values is not None:
            for raw_code, raw_val in s.csv_values.items():
                clean_code = raw_code.strip()
                if clean_code.upper().startswith("SUB_") and clean_code.upper().endswith("_PCT"):
                    clean_code = clean_code[4:-4]
                sub_obj = catalog.get_subcategory(clean_code)
                grp_obj = catalog.get_major(clean_code)

                if tax_level == "major":
                    if grp_obj is not None:
                        v_code, v_name, v_dom = grp_obj.code, grp_obj.name, grp_obj.domain
                    elif sub_obj is not None:
                        mg = catalog.get_major(sub_obj.major_code)
                        v_code = mg.code if mg is not None else sub_obj.major_code
                        v_name = mg.name if mg is not None else sub_obj.major_code
                        v_dom = mg.domain if mg is not None else EcologicalDomain.BIOTIC
                    else:
                        v_code, v_name, v_dom = clean_code, clean_code, EcologicalDomain.BIOTIC
                else:
                    if sub_obj is not None:
                        mg = catalog.get_major(sub_obj.major_code)
                        v_dom = mg.domain if mg is not None else EcologicalDomain.BIOTIC
                        v_code, v_name = sub_obj.code, sub_obj.name
                    elif grp_obj is not None:
                        v_code, v_name, v_dom = grp_obj.code, grp_obj.name, grp_obj.domain
                    else:
                        v_code, v_name, v_dom = clean_code, clean_code, EcologicalDomain.BIOTIC

                v_idx = _register_var(v_code, v_name, v_dom)
                if v_idx is not None and raw_val != 0.0:
                    row_map[v_idx] = row_map.get(v_idx, 0.0) + float(raw_val)

        per_sample_dicts.append((s, row_map))

    p_total = len(var_meta_ordered)
    n_total = len(per_sample_dicts)
    mat = np.zeros((n_total, p_total), dtype=np.float64)
    for r_idx, (_, r_map) in enumerate(per_sample_dicts):
        for c_idx, val in r_map.items():
            mat[r_idx, c_idx] = val

    sample_ids = [s.sample_id for s, _ in per_sample_dicts]
    groups = [s.group for s, _ in per_sample_dicts]
    skipped: list[str] = []

    if drop_empty_samples and mat.size > 0:
        row_totals = np.sum(np.abs(mat), axis=1)
        keep_rows = row_totals > 1e-12
        skipped = [sample_ids[i] for i in range(n_total) if not keep_rows[i]]
        mat = mat[keep_rows, :]
        sample_ids = [sample_ids[i] for i in range(n_total) if keep_rows[i]]
        groups = [groups[i] for i in range(n_total) if keep_rows[i]]

    var_codes = [v[0] for v in var_meta_ordered]
    var_names = [v[1] for v in var_meta_ordered]
    var_domains = [v[2] for v in var_meta_ordered]

    if drop_empty_columns and mat.shape[1] > 0:
        col_totals = np.sum(np.abs(mat), axis=0) if mat.shape[0] > 0 else np.zeros(mat.shape[1])
        keep_cols = col_totals > 1e-12
        mat = mat[:, keep_cols]
        var_codes = [var_codes[j] for j in range(p_total) if keep_cols[j]]
        var_names = [var_names[j] for j in range(p_total) if keep_cols[j]]
        var_domains = [var_domains[j] for j in range(p_total) if keep_cols[j]]

    return MultivariateMatrix(
        sample_ids=sample_ids,
        groups=groups,
        variable_codes=var_codes,
        variable_names=var_names,
        variable_domains=var_domains,
        values=mat,
        domain_scope=domain_scope,
        tax_level=tax_level,
        metric=metric,
        skipped_samples=skipped,
    )


def apply_matrix_transform(values: np.ndarray, transform: str = "hellinger") -> np.ndarray:
    """Apply ecological pre-transformation to an N x P matrix (`hellinger`, `raw`, `log1p`, `zscore`)."""
    X = np.asarray(values, dtype=np.float64)
    mode = transform.strip().lower()
    if mode == "raw":
        return X.copy()
    if mode == "hellinger":
        non_neg = np.maximum(X, 0.0)
        row_sums = non_neg.sum(axis=1, keepdims=True)
        safe_sums = np.where(row_sums > 1e-15, row_sums, 1.0)
        props = np.where(row_sums > 1e-15, non_neg / safe_sums, 0.0)
        return np.sqrt(props)
    if mode == "log1p":
        return np.log1p(np.maximum(X, 0.0))
    if mode == "zscore":
        if X.shape[0] <= 1:
            return np.zeros_like(X)
        means = X.mean(axis=0, keepdims=True)
        stds = X.std(axis=0, ddof=1, keepdims=True)
        return np.where(stds > 1e-12, (X - means) / np.where(stds > 1e-12, stds, 1.0), 0.0)
    raise ValueError(f"Unsupported matrix transform: '{transform}'.")


def compute_pca(
    matrix: MultivariateMatrix,
    *,
    transform: str = "hellinger",
    scaling: int = 1,
) -> PcaResult:
    """Compute Principal Component Analysis via SVD with deterministic axis sign convention."""
    if matrix.n_samples < 2:
        raise ValueError("PCA requires at least 2 active samples with valid data.")
    if matrix.n_variables < 1:
        raise ValueError("PCA requires at least 1 non-empty taxon/variable.")
    if scaling not in (1, 2):
        raise ValueError("PCA scaling must be 1 (distance biplot) or 2 (correlation biplot).")

    Y = apply_matrix_transform(matrix.values, transform=transform)
    Yc = Y - Y.mean(axis=0, keepdims=True)

    U, S, Vt = np.linalg.svd(Yc, full_matrices=False)
    n = matrix.n_samples

    # Deterministic axis orientation: largest absolute loading on each axis is positive
    for k in range(Vt.shape[0]):
        j_max = int(np.argmax(np.abs(Vt[k])))
        if Vt[k, j_max] < 0.0:
            Vt[k, :] *= -1.0
            U[:, k] *= -1.0

    dof = float(max(1, n - 1))
    eigenvalues = (S**2) / dof
    total_var = float(np.sum(eigenvalues))
    if total_var > 1e-15:
        explained_pct = (eigenvalues / total_var) * 100.0
    else:
        explained_pct = np.zeros_like(eigenvalues)
    cumulative_pct = np.cumsum(explained_pct)

    loadings = Vt.T  # shape (P, K), orthonormal columns
    if scaling == 1:
        # Distance biplot: Euclidean distances between sample scores equal distances in transformed Yc space
        scores = U * S[None, :]
    else:
        # Correlation biplot: sample scores standardized to unit variance * sqrt(dof)
        scores = U * math.sqrt(dof)

    contributions_pct = (loadings**2) * 100.0

    return PcaResult(
        transform=transform,
        scaling=scaling,
        sample_ids=list(matrix.sample_ids),
        groups=list(matrix.groups),
        variable_codes=list(matrix.variable_codes),
        variable_names=list(matrix.variable_names),
        eigenvalues=eigenvalues,
        explained_variance_pct=explained_pct,
        cumulative_variance_pct=cumulative_pct,
        scores=scores,
        loadings=loadings,
        contributions_pct=contributions_pct,
    )


def compute_dissimilarity_matrix(values: np.ndarray, method: str = "bray_curtis") -> np.ndarray:
    """Compute symmetric N x N ecological dissimilarity matrix (`bray_curtis`, `jaccard`, `jaccard_binary`, `hellinger`, `euclidean`)."""
    X = np.asarray(values, dtype=np.float64)
    n = X.shape[0]
    if n == 0:
        return np.zeros((0, 0), dtype=np.float64)

    mode = method.strip().lower()
    if mode in ("bray_curtis", "jaccard"):
        non_neg = np.maximum(X, 0.0)
        num = np.abs(non_neg[:, None, :] - non_neg[None, :, :]).sum(axis=2)
        row_sums = non_neg.sum(axis=1)
        den = row_sums[:, None] + row_sums[None, :]
        bc = np.where(den > 1e-15, num / np.where(den > 1e-15, den, 1.0), 0.0)
        np.fill_diagonal(bc, 0.0)
        if mode == "jaccard":
            # Quantitative Jaccard / Ružička index (exact identity used by R vegan::vegdist(method="jaccard"))
            jac = (2.0 * bc) / np.where((1.0 + bc) > 1e-15, 1.0 + bc, 1.0)
            np.fill_diagonal(jac, 0.0)
            return jac
        return bc

    if mode == "jaccard_binary":
        pres = (X > 0.0).astype(np.float64)
        shared = pres @ pres.T
        row_pres = pres.sum(axis=1)
        union = row_pres[:, None] + row_pres[None, :] - shared
        dist = np.where(union > 0.0, 1.0 - (shared / np.where(union > 0.0, union, 1.0)), 0.0)
        np.fill_diagonal(dist, 0.0)
        return dist

    if mode == "hellinger":
        Yh = apply_matrix_transform(X, "hellinger")
        diff = Yh[:, None, :] - Yh[None, :, :]
        dist = np.sqrt(np.maximum(0.0, np.sum(diff * diff, axis=2)))
        np.fill_diagonal(dist, 0.0)
        return dist

    if mode == "euclidean":
        diff = X[:, None, :] - X[None, :, :]
        dist = np.sqrt(np.maximum(0.0, np.sum(diff * diff, axis=2)))
        np.fill_diagonal(dist, 0.0)
        return dist

    raise ValueError(f"Unsupported dissimilarity method: '{method}'.")


def compute_pcoa(
    dissimilarity_matrix: np.ndarray,
    *,
    sample_ids: Sequence[str],
    groups: Sequence[str],
    distance_method: str = "bray_curtis",
    raw_matrix: MultivariateMatrix | None = None,
) -> PcoaResult:
    """Compute Gower's Principal Coordinates Analysis (Metric MDS) and optional weighted-average species scores."""
    D = np.asarray(dissimilarity_matrix, dtype=np.float64)
    n = D.shape[0]
    if n < 2 or D.shape[1] != n:
        raise ValueError("PCoA requires at least a 2x2 symmetric dissimilarity matrix.")

    A = -0.5 * (D**2)
    row_mean = A.mean(axis=1, keepdims=True)
    col_mean = A.mean(axis=0, keepdims=True)
    grand_mean = float(A.mean())
    B = A - row_mean - col_mean + grand_mean
    B = 0.5 * (B + B.T)

    eigvals_asc, eigvecs_asc = np.linalg.eigh(B)
    all_eigs = eigvals_asc[::-1]
    all_vecs = eigvecs_asc[:, ::-1]

    tol = max(1e-10, float(np.max(np.abs(all_eigs))) * 1e-11)
    pos_mask = all_eigs > tol
    neg_sum = float(np.sum(np.abs(all_eigs[all_eigs < -tol])))
    pos_sum = float(np.sum(all_eigs[pos_mask]))
    neg_ratio = (neg_sum / (pos_sum + neg_sum)) if (pos_sum + neg_sum) > 1e-15 else 0.0

    if np.any(pos_mask):
        pos_eigs = all_eigs[pos_mask]
        pos_vecs = all_vecs[:, pos_mask].copy()
        for k in range(pos_vecs.shape[1]):
            i_max = int(np.argmax(np.abs(pos_vecs[:, k])))
            if pos_vecs[i_max, k] < 0.0:
                pos_vecs[:, k] *= -1.0
        scores = pos_vecs * np.sqrt(pos_eigs)[None, :]
        explained_pct = (pos_eigs / pos_sum) * 100.0 if pos_sum > 1e-15 else np.zeros_like(pos_eigs)
        cumulative_pct = np.cumsum(explained_pct)
    else:
        pos_eigs = np.zeros(1, dtype=np.float64)
        scores = np.zeros((n, 1), dtype=np.float64)
        explained_pct = np.zeros(1, dtype=np.float64)
        cumulative_pct = np.zeros(1, dtype=np.float64)

    var_codes: list[str] = []
    var_names: list[str] = []
    wa_scores: np.ndarray | None = None
    sp_weights: np.ndarray | None = None

    if raw_matrix is not None and raw_matrix.n_samples == n and raw_matrix.n_variables > 0:
        var_codes = list(raw_matrix.variable_codes)
        var_names = list(raw_matrix.variable_names)
        W = np.maximum(raw_matrix.values, 0.0)
        col_sums = W.sum(axis=0)
        tot_w = float(col_sums.sum())
        sp_weights = (col_sums / tot_w) if tot_w > 1e-15 else np.zeros_like(col_sums)
        safe_col_sums = np.where(col_sums > 1e-15, col_sums, 1.0)
        # Weighted average coordinates of each taxon across sample PCoA scores (vegan::wascores)
        wa = (W.T @ scores) / safe_col_sums[:, None]
        wa[col_sums <= 1e-15, :] = 0.0
        wa_scores = wa

    return PcoaResult(
        distance_method=distance_method,
        sample_ids=list(sample_ids),
        groups=list(groups),
        variable_codes=var_codes,
        variable_names=var_names,
        eigenvalues=pos_eigs,
        all_eigenvalues=all_eigs,
        explained_variance_pct=explained_pct,
        cumulative_variance_pct=cumulative_pct,
        negative_variance_ratio=neg_ratio,
        scores=scores,
        wa_scores=wa_scores,
        species_weights=sp_weights,
    )


def compute_upgma(
    dissimilarity_matrix: np.ndarray,
    *,
    sample_ids: Sequence[str],
    groups: Sequence[str],
    distance_method: str = "bray_curtis",
) -> UpgmaResult:
    """Compute exact UPGMA (average-linkage) hierarchical clustering, leaf ordering, and cophenetic correlation."""
    D = np.asarray(dissimilarity_matrix, dtype=np.float64)
    n = D.shape[0]
    if n < 2 or D.shape[1] != n:
        raise ValueError("UPGMA clustering requires at least 2 samples.")

    active: list[int] = list(range(n))
    members: dict[int, list[int]] = {i: [i] for i in range(n)}
    sizes: dict[int, int] = {i: 1 for i in range(n)}
    heights: dict[int, float] = {i: 0.0 for i in range(n)}
    children: dict[int, tuple[int, int]] = {}

    # Pairwise inter-cluster distance table keyed by (min_id, max_id)
    cdist: dict[tuple[int, int], float] = {}
    for i in range(n):
        for j in range(i + 1, n):
            cdist[(i, j)] = float(max(0.0, 0.5 * (D[i, j] + D[j, i])))

    coph = np.zeros((n, n), dtype=np.float64)
    merges: list[UpgmaMerge] = []

    for step in range(n - 1):
        best_pair: tuple[int, int] | None = None
        best_d = math.inf
        for idx_a in range(len(active)):
            ca = active[idx_a]
            for idx_b in range(idx_a + 1, len(active)):
                cb = active[idx_b]
                key = (ca, cb) if ca < cb else (cb, ca)
                d_val = cdist[key]
                if d_val < best_d - 1e-15:
                    best_d = d_val
                    best_pair = key

        assert best_pair is not None
        left_id, right_id = best_pair
        # Order children deterministically so tighter/smaller subtrees appear first
        if heights[left_id] > heights[right_id] + 1e-12:
            left_id, right_id = right_id, left_id

        new_id = n + step
        h_merge = float(max(best_d, heights[left_id], heights[right_id]))
        size_l = sizes[left_id]
        size_r = sizes[right_id]
        new_size = size_l + size_r

        for leaf_a in members[left_id]:
            for leaf_b in members[right_id]:
                coph[leaf_a, leaf_b] = h_merge
                coph[leaf_b, leaf_a] = h_merge

        merges.append(
            UpgmaMerge(
                cluster_id=new_id,
                left_id=left_id,
                right_id=right_id,
                distance=h_merge,
                size=new_size,
            )
        )
        children[new_id] = (left_id, right_id)
        heights[new_id] = h_merge
        sizes[new_id] = new_size
        members[new_id] = members[left_id] + members[right_id]

        active.remove(left_id)
        active.remove(right_id)

        for other_id in active:
            kl = (left_id, other_id) if left_id < other_id else (other_id, left_id)
            kr = (right_id, other_id) if right_id < other_id else (other_id, right_id)
            d_new = (size_l * cdist[kl] + size_r * cdist[kr]) / float(new_size)
            knew = (new_id, other_id) if new_id < other_id else (other_id, new_id)
            cdist[knew] = d_new

        active.append(new_id)

    root_id = active[0]

    # Depth-first traversal yields crossing-free leaf order
    leaf_order: list[int] = []

    def _collect_leaves(node_id: int) -> None:
        if node_id < n:
            leaf_order.append(node_id)
            return
        ch_l, ch_r = children[node_id]
        _collect_leaves(ch_l)
        _collect_leaves(ch_r)

    _collect_leaves(root_id)

    # Compute U-shaped dendrogram segments in leaf-row (0.5 .. N-0.5) x distance coordinates
    node_y: dict[int, float] = {leaf_id: float(pos) + 0.5 for pos, leaf_id in enumerate(leaf_order)}
    segments: list[DendrogramSegment] = []
    for m in merges:
        yl = node_y[m.left_id]
        yr = node_y[m.right_id]
        node_y[m.cluster_id] = 0.5 * (yl + yr)
        segments.append(
            DendrogramSegment(
                y_left=yl,
                y_right=yr,
                x_left=heights[m.left_id],
                x_right=heights[m.right_id],
                x_merge=m.distance,
            )
        )

    # Cophenetic correlation r across all N*(N-1)/2 pairs
    tri_i, tri_j = np.triu_indices(n, k=1)
    orig_v = D[tri_i, tri_j]
    coph_v = coph[tri_i, tri_j]
    std_o = float(np.std(orig_v))
    std_c = float(np.std(coph_v))
    if std_o > 1e-15 and std_c > 1e-15:
        r_coph = float(np.corrcoef(orig_v, coph_v)[0, 1])
    else:
        r_coph = 1.0

    max_dist = max((m.distance for m in merges), default=float(np.max(D)))

    return UpgmaResult(
        distance_method=distance_method,
        sample_ids=list(sample_ids),
        groups=list(groups),
        dissimilarity_matrix=D.copy(),
        leaf_order=leaf_order,
        merges=merges,
        segments=segments,
        cophenetic_correlation=r_coph,
        max_distance=max(max_dist, 1e-6),
    )


def compute_convex_hull(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Compute counter-clockwise 2D convex hull via Andrew's monotone chain."""
    unique_pts = sorted({(float(x), float(y)) for x, y in points})
    if len(unique_pts) <= 2:
        return unique_pts

    def _cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in unique_pts:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)

    upper: list[tuple[float, float]] = []
    for p in reversed(unique_pts):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)

    return lower[:-1] + upper[:-1]


def run_multivariate_suite(
    samples: Sequence[MultivariateSample],
    catalog: TaxonomyCatalog,
    *,
    domain_scope: str = "biotic",
    tax_level: str = "subcategory",
    metric: str = "pct_valid",
    pca_transform: str = "hellinger",
    pca_scaling: int = 1,
    dissimilarity_method: str = "bray_curtis",
    excluded_codes: Collection[str] = (),
) -> MultivariateSuiteReport:
    """Build matrix and run PCA, Dissimilarity, PCoA, and UPGMA clustering in one cohesive pipeline."""
    mat = build_multivariate_matrix(
        samples,
        catalog,
        domain_scope=domain_scope,
        tax_level=tax_level,
        metric=metric,
        excluded_codes=excluded_codes,
    )
    if mat.n_samples < 2:
        raise ValueError("At least 2 samples with non-zero ecological data are required.")
    if mat.n_variables < 1:
        raise ValueError("At least 1 active taxon/category with non-zero cover is required.")

    pca = compute_pca(mat, transform=pca_transform, scaling=pca_scaling)
    dist = compute_dissimilarity_matrix(mat.values, method=dissimilarity_method)
    pcoa = compute_pcoa(
        dist,
        sample_ids=mat.sample_ids,
        groups=mat.groups,
        distance_method=dissimilarity_method,
        raw_matrix=mat,
    )
    upgma = compute_upgma(
        dist,
        sample_ids=mat.sample_ids,
        groups=mat.groups,
        distance_method=dissimilarity_method,
    )
    return MultivariateSuiteReport(
        matrix=mat,
        pca=pca,
        dissimilarity_method=dissimilarity_method,
        dissimilarity_matrix=dist,
        pcoa=pcoa,
        upgma=upgma,
    )


def _write_ods_sheets(output_path: Path, sheets: list[tuple[str, list[list[OdsCell]]]]) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w") as zf:
        zinfo = zipfile.ZipInfo("mimetype")
        zinfo.compress_type = zipfile.ZIP_STORED
        zf.writestr(zinfo, b"application/vnd.oasis.opendocument.spreadsheet")
        zf.writestr("META-INF/manifest.xml", _build_manifest_xml().encode("utf-8"), zipfile.ZIP_DEFLATED)
        zf.writestr("styles.xml", _build_styles_xml().encode("utf-8"), zipfile.ZIP_DEFLATED)
        zf.writestr("content.xml", _build_content_xml(sheets).encode("utf-8"), zipfile.ZIP_DEFLATED)
    return output_path


def export_multivariate_to_ods(
    report: MultivariateSuiteReport,
    output_path: str | Path,
    *,
    lang: str = "es",
) -> Path:
    """Export complete multivariate results (PCA, PCoA, Input Matrix, Dissimilarity & UPGMA) to `.ods`."""
    es = lang.strip().lower() == "es"
    out = Path(output_path).resolve()
    mat = report.matrix
    pca = report.pca
    pcoa = report.pcoa
    upgma = report.upgma

    # Sheet 1: Summary & Eigenvalues (PCA & PCoA)
    s1: list[list[OdsCell]] = [
        [
            str_cell(
                "Análisis Multivariado Ecológico — LibreQuad"
                if es
                else "Multivariate Ecological Analysis — LibreQuad",
                "ce-hdr-main",
            )
        ],
        [],
        [str_cell("Parámetro" if es else "Parameter", "ce-hdr-main"), str_cell("Valor" if es else "Value", "ce-hdr-main")],
        [str_cell("Muestras activas (N)" if es else "Active samples (N)"), int_cell(mat.n_samples)],
        [str_cell("Variables / Taxones (P)" if es else "Variables / Taxa (P)"), int_cell(mat.n_variables)],
        [str_cell("Dominio ecológico" if es else "Ecological domain"), str_cell(mat.domain_scope)],
        [str_cell("Nivel taxonómico" if es else "Taxonomic level"), str_cell(mat.tax_level)],
        [str_cell("Métrica de entrada" if es else "Input metric"), str_cell(mat.metric)],
        [str_cell("Transformación PCA" if es else "PCA transformation"), str_cell(pca.transform)],
        [str_cell("Índice de disimilitud (PCoA / UPGMA)" if es else "Dissimilarity index (PCoA / UPGMA)"), str_cell(report.dissimilarity_method)],
        [str_cell("Correlación cofenética UPGMA (r)" if es else "UPGMA cophenetic correlation (r)"), num_cell(upgma.cophenetic_correlation, "ce-idx", decimals=4)],
        [],
        [
            str_cell("Eje PCA" if es else "PCA Axis", "ce-hdr-biotic"),
            str_cell("Autovalor (λ)" if es else "Eigenvalue (λ)", "ce-hdr-biotic"),
            str_cell("% Varianza" if es else "% Variance", "ce-hdr-biotic"),
            str_cell("% Acumulado" if es else "Cumulative %", "ce-hdr-biotic"),
        ],
    ]
    for k in range(pca.n_axes):
        s1.append(
            [
                str_cell(f"PC{k + 1}"),
                num_cell(float(pca.eigenvalues[k]), "ce-idx", decimals=4),
                num_cell(float(pca.explained_variance_pct[k]), decimals=2),
                num_cell(float(pca.cumulative_variance_pct[k]), decimals=2),
            ]
        )

    s1.append([])
    s1.append(
        [
            str_cell("Eje PCoA" if es else "PCoA Axis", "ce-hdr-sub"),
            str_cell("Autovalor (λ)" if es else "Eigenvalue (λ)", "ce-hdr-sub"),
            str_cell("% Varianza (+)" if es else "% Variance (+)", "ce-hdr-sub"),
            str_cell("% Acumulado" if es else "Cumulative %", "ce-hdr-sub"),
        ]
    )
    for k in range(pcoa.n_axes):
        s1.append(
            [
                str_cell(f"PCoA{k + 1}"),
                num_cell(float(pcoa.eigenvalues[k]), "ce-idx", decimals=4),
                num_cell(float(pcoa.explained_variance_pct[k]), decimals=2),
                num_cell(float(pcoa.cumulative_variance_pct[k]), decimals=2),
            ]
        )

    # Sheet 2: Quadrat / Sample Scores (PCA + PCoA)
    k_pca = min(pca.n_axes, 6)
    k_pcoa = min(pcoa.n_axes, 6)
    s2: list[list[OdsCell]] = [
        [
            str_cell("Muestra" if es else "Sample", "ce-hdr-main"),
            str_cell("Grupo" if es else "Group", "ce-hdr-main"),
            *[str_cell(f"PC{k + 1} ({pca.explained_variance_pct[k]:.1f}%)", "ce-hdr-biotic") for k in range(k_pca)],
            *[str_cell(f"PCoA{k + 1} ({pcoa.explained_variance_pct[k]:.1f}%)", "ce-hdr-sub") for k in range(k_pcoa)],
        ]
    ]
    for i in range(mat.n_samples):
        s2.append(
            [
                str_cell(mat.sample_ids[i]),
                str_cell(mat.groups[i]),
                *[num_cell(float(pca.scores[i, k]), "ce-idx", decimals=4) for k in range(k_pca)],
                *[num_cell(float(pcoa.scores[i, k]), "ce-idx", decimals=4) for k in range(k_pcoa)],
            ]
        )

    # Sheet 3: Taxon Loadings & Contributions
    s3: list[list[OdsCell]] = [
        [
            str_cell("Código" if es else "Code", "ce-hdr-biotic"),
            str_cell("Categoría / Especie" if es else "Category / Species", "ce-hdr-biotic"),
            str_cell("Dominio" if es else "Domain", "ce-hdr-biotic"),
            *[str_cell(f"Loading PC{k + 1}", "ce-hdr-biotic") for k in range(k_pca)],
            *[str_cell(f"Contrib% PC{k + 1}", "ce-hdr-sub") for k in range(min(k_pca, 3))],
        ]
    ]
    for j in range(mat.n_variables):
        s3.append(
            [
                str_cell(mat.variable_codes[j]),
                str_cell(mat.variable_names[j]),
                str_cell(mat.variable_domains[j].value.upper()),
                *[num_cell(float(pca.loadings[j, k]), "ce-idx", decimals=4) for k in range(k_pca)],
                *[num_cell(float(pca.contributions_pct[j, k]), decimals=2) for k in range(min(k_pca, 3))],
            ]
        )

    # Sheet 4: Input Matrix (N x P)
    s4: list[list[OdsCell]] = [
        [
            str_cell("Muestra" if es else "Sample", "ce-hdr-main"),
            str_cell("Grupo" if es else "Group", "ce-hdr-main"),
            *[str_cell(code, "ce-hdr-main") for code in mat.variable_codes],
        ]
    ]
    for i in range(mat.n_samples):
        s4.append(
            [
                str_cell(mat.sample_ids[i]),
                str_cell(mat.groups[i]),
                *[num_cell(float(mat.values[i, j]), decimals=4) for j in range(mat.n_variables)],
            ]
        )

    # Sheet 5: Reordered Dissimilarity Matrix + UPGMA Merges
    ord_ids = upgma.ordered_sample_ids
    ord_d = upgma.ordered_dissimilarity
    s5: list[list[OdsCell]] = [
        [
            str_cell(f"Disimilitud ({report.dissimilarity_method})" if es else f"Dissimilarity ({report.dissimilarity_method})", "ce-hdr-sub"),
            *[str_cell(sid, "ce-hdr-sub") for sid in ord_ids],
        ]
    ]
    for r_idx, sid in enumerate(ord_ids):
        s5.append(
            [
                str_cell(sid, "ce-total-lbl"),
                *[num_cell(float(ord_d[r_idx, c_idx]), "ce-idx", decimals=4) for c_idx in range(len(ord_ids))],
            ]
        )

    s5.append([])
    s5.append(
        [
            str_cell("Paso UPGMA" if es else "UPGMA Step", "ce-hdr-main"),
            str_cell("Nodo A" if es else "Node A", "ce-hdr-main"),
            str_cell("Nodo B" if es else "Node B", "ce-hdr-main"),
            str_cell("Distancia" if es else "Distance", "ce-hdr-main"),
            str_cell("Tamaño" if es else "Cluster Size", "ce-hdr-main"),
        ]
    )
    for step_idx, m in enumerate(upgma.merges, start=1):
        lbl_l = mat.sample_ids[m.left_id] if m.left_id < mat.n_samples else f"Cluster_{m.left_id}"
        lbl_r = mat.sample_ids[m.right_id] if m.right_id < mat.n_samples else f"Cluster_{m.right_id}"
        s5.append(
            [
                int_cell(step_idx),
                str_cell(lbl_l),
                str_cell(lbl_r),
                num_cell(m.distance, "ce-idx", decimals=4),
                int_cell(m.size),
            ]
        )

    sheets = [
        ("Resumen_Varianza" if es else "Variance_Summary", s1),
        ("Scores_Cuadrantes" if es else "Quadrat_Scores", s2),
        ("Loadings_Especies" if es else "Species_Loadings", s3),
        ("Matriz_Entrada" if es else "Input_Matrix", s4),
        ("Disimilitud_UPGMA" if es else "Dissimilarity_UPGMA", s5),
    ]
    return _write_ods_sheets(out, sheets)


def export_multivariate_to_csv(
    report: MultivariateSuiteReport,
    output_dir: str | Path,
    *,
    prefix: str = "librequad_mv",
) -> dict[str, Path]:
    """Export R-ready CSV tables (input matrix, PCA/PCoA scores, loadings, variance, dissimilarity)."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mat = report.matrix
    pca = report.pca
    pcoa = report.pcoa

    matrix_path = out_dir / f"{prefix}_input_matrix.csv"
    with matrix_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sample_id", "group", *mat.variable_codes])
        for i in range(mat.n_samples):
            w.writerow([mat.sample_ids[i], mat.groups[i], *[round(float(v), 6) for v in mat.values[i]]])

    scores_path = out_dir / f"{prefix}_sample_scores.csv"
    with scores_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        pca_cols = [f"PC{k + 1}" for k in range(pca.n_axes)]
        pcoa_cols = [f"PCoA{k + 1}" for k in range(pcoa.n_axes)]
        w.writerow(["sample_id", "group", *pca_cols, *pcoa_cols])
        for i in range(mat.n_samples):
            w.writerow(
                [
                    mat.sample_ids[i],
                    mat.groups[i],
                    *[round(float(pca.scores[i, k]), 6) for k in range(pca.n_axes)],
                    *[round(float(pcoa.scores[i, k]), 6) for k in range(pcoa.n_axes)],
                ]
            )

    loadings_path = out_dir / f"{prefix}_species_loadings.csv"
    with loadings_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        l_cols = [f"PC{k + 1}_loading" for k in range(pca.n_axes)]
        c_cols = [f"PC{k + 1}_contrib_pct" for k in range(pca.n_axes)]
        w.writerow(["code", "name", "domain", *l_cols, *c_cols])
        for j in range(mat.n_variables):
            w.writerow(
                [
                    mat.variable_codes[j],
                    mat.variable_names[j],
                    mat.variable_domains[j].value,
                    *[round(float(pca.loadings[j, k]), 6) for k in range(pca.n_axes)],
                    *[round(float(pca.contributions_pct[j, k]), 4) for k in range(pca.n_axes)],
                ]
            )

    var_path = out_dir / f"{prefix}_explained_variance.csv"
    with var_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "axis", "eigenvalue", "explained_pct", "cumulative_pct"])
        for k in range(pca.n_axes):
            w.writerow(
                [
                    f"PCA_{pca.transform}",
                    f"PC{k + 1}",
                    round(float(pca.eigenvalues[k]), 6),
                    round(float(pca.explained_variance_pct[k]), 4),
                    round(float(pca.cumulative_variance_pct[k]), 4),
                ]
            )
        for k in range(pcoa.n_axes):
            w.writerow(
                [
                    f"PCoA_{pcoa.distance_method}",
                    f"PCoA{k + 1}",
                    round(float(pcoa.eigenvalues[k]), 6),
                    round(float(pcoa.explained_variance_pct[k]), 4),
                    round(float(pcoa.cumulative_variance_pct[k]), 4),
                ]
            )

    diss_path = out_dir / f"{prefix}_dissimilarity_matrix.csv"
    with diss_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sample_id", *mat.sample_ids])
        for i in range(mat.n_samples):
            w.writerow([mat.sample_ids[i], *[round(float(v), 6) for v in report.dissimilarity_matrix[i]]])

    return {
        "input_matrix": matrix_path,
        "sample_scores": scores_path,
        "species_loadings": loadings_path,
        "explained_variance": var_path,
        "dissimilarity_matrix": diss_path,
    }
