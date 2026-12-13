"""Core domain models for LibreQuad, centered on the 3-Domain Ecological Model."""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from enum import Enum

from librequad.core.hotkeys import auto_assign_catalog_hotkeys, normalize_hotkey


class EcologicalDomain(str, Enum):
    """Three ecological domains distinguishing living organisms, natural/free substrate, and artifacts."""

    BIOTIC = "biotic"
    """Living benthic organisms. Counts toward valid bottom AND biodiversity indices (S, H', Simpson, J')."""

    SUBSTRATE = "substrate"
    """Abiotic substrate (hard/rock, soft/mud, sand, gravel, shell hash, mixed, artificial).
    Counts toward 100% of valid benthic bottom, excluded from biological diversity indices,
    and exported as habitat/environmental covariates."""

    EXCLUDED = "excluded"
    """Sampling artifacts / unobservable regions (TWS: tape, wand, shadow, frame, blur, bubble).
    Excluded from valid benthic bottom denominator and reported separately for photo QC."""


class SamplingMethod(str, Enum):
    SIMPLE_RANDOM = "simple_random"
    STRATIFIED_RANDOM = "stratified_random"
    UNIFORM_GRID = "uniform_grid"
    FIXED_MATRIX = "fixed_matrix"
    IMPORTED_CPC = "imported_cpc"


class ShapeType(str, Enum):
    POLYGON = "polygon"
    FREEHAND = "freehand"
    ELLIPSE = "ellipse"
    POLYLINE = "polyline"


class PointSource(str, Enum):
    MANUAL = "manual"
    AI = "ai"


@dataclass(slots=True)
class MajorGroup:
    """Major functional or taxonomic group mapped to one of the 3 ecological domains."""

    code: str
    name: str
    domain: EcologicalDomain = EcologicalDomain.BIOTIC
    color_hex: str = "#2E86AB"
    is_live_coral: bool = False

    def __post_init__(self) -> None:
        self.code = self.code.strip()
        self.name = self.name.strip()
        if isinstance(self.domain, str):
            self.domain = EcologicalDomain(self.domain)


@dataclass(slots=True)
class Subcategory:
    """Species, morphotype, substrate class, or TWS artifact belonging to a MajorGroup."""

    code: str
    name: str
    major_code: str
    scientific_name: str = ""
    hotkey: str = ""
    color_hex: str = ""

    def __post_init__(self) -> None:
        self.code = self.code.strip()
        self.name = self.name.strip()
        self.major_code = self.major_code.strip()
        self.scientific_name = self.scientific_name.strip()
        self.hotkey = normalize_hotkey(self.hotkey)
        self.color_hex = self.color_hex.strip()


@dataclass(slots=True)
class NoteDefinition:
    """Optional modifier/condition note attached to points or shapes (e.g., Bleached, Epibionts)."""

    code: str
    description: str

    def __post_init__(self) -> None:
        self.code = self.code.strip()
        self.description = self.description.strip()


@dataclass
class TaxonomyCatalog:
    """Hierarchical catalog of major groups, subcategories, and notes with 3-domain awareness."""

    name: str = "LibreQuad Catalog"
    description: str = ""
    major_groups: list[MajorGroup] = field(default_factory=list)
    subcategories: list[Subcategory] = field(default_factory=list)
    notes: list[NoteDefinition] = field(default_factory=list)

    def get_major(self, code: str) -> MajorGroup | None:
        target = code.strip().upper()
        if not target:
            return None
        for grp in self.major_groups:
            if grp.code.upper() == target:
                return grp
        return None

    def get_subcategory(self, code: str) -> Subcategory | None:
        target = code.strip().upper()
        if not target:
            return None
        for sub in self.subcategories:
            if sub.code.upper() == target:
                return sub
        return None

    def get_note(self, code: str) -> NoteDefinition | None:
        target = code.strip().upper()
        if not target:
            return None
        for note in self.notes:
            if note.code.upper() == target:
                return note
        return None

    def domain_of(self, sub_code: str) -> EcologicalDomain | None:
        sub = self.get_subcategory(sub_code)
        if sub is None:
            return None
        grp = self.get_major(sub.major_code)
        return grp.domain if grp is not None else None

    def effective_color(self, sub_code: str, fallback: str = "#888888") -> str:
        sub = self.get_subcategory(sub_code)
        if sub is None:
            return fallback
        if sub.color_hex:
            return sub.color_hex
        grp = self.get_major(sub.major_code)
        return grp.color_hex if grp is not None and grp.color_hex else fallback

    def subcategories_by_major(self, major_code: str) -> list[Subcategory]:
        target = major_code.strip().upper()
        return [s for s in self.subcategories if s.major_code.upper() == target]

    def groups_by_domain(self, domain: EcologicalDomain) -> list[MajorGroup]:
        return [g for g in self.major_groups if g.domain == domain]

    def subcategories_by_domain(self, domain: EcologicalDomain) -> list[Subcategory]:
        allowed_majors = {g.code.upper() for g in self.groups_by_domain(domain)}
        return [s for s in self.subcategories if s.major_code.upper() in allowed_majors]

    def validate(self) -> list[str]:
        """Validate referential integrity and uniqueness; returns a list of human-readable errors."""
        errors: list[str] = []

        seen_majors: set[str] = set()
        for grp in self.major_groups:
            if not grp.code:
                errors.append("Major group has an empty code.")
                continue
            key = grp.code.upper()
            if key in seen_majors:
                errors.append(f"Duplicate major group code: '{grp.code}'.")
            seen_majors.add(key)

        seen_subs: set[str] = set()
        seen_hotkeys: dict[str, str] = {}
        for sub in self.subcategories:
            if not sub.code:
                errors.append("Subcategory has an empty code.")
                continue
            sub_key = sub.code.upper()
            if sub_key in seen_subs:
                errors.append(f"Duplicate subcategory code: '{sub.code}'.")
            seen_subs.add(sub_key)
            if sub.major_code.upper() not in seen_majors:
                errors.append(
                    f"Subcategory '{sub.code}' references unknown major group '{sub.major_code}'."
                )
            hk = normalize_hotkey(sub.hotkey)
            if hk:
                hk_key = hk.upper()
                if hk_key in seen_hotkeys:
                    errors.append(
                        f"Duplicate hotkey '{hk}' assigned to both '{seen_hotkeys[hk_key]}' and '{sub.code}'."
                    )
                else:
                    seen_hotkeys[hk_key] = sub.code

        seen_notes: set[str] = set()
        for note in self.notes:
            if not note.code:
                errors.append("Note definition has an empty code.")
                continue
            n_key = note.code.upper()
            if n_key in seen_notes:
                errors.append(f"Duplicate note code: '{note.code}'.")
            seen_notes.add(n_key)

        return errors

    def auto_assign_hotkeys(self, *, overwrite: bool = False, biotic_only: bool = False) -> int:
        """Assign sequential hotkeys (1..9, 0, Shift+1..0, Alt+1..0) in subcategory order."""
        return auto_assign_catalog_hotkeys(self, overwrite=overwrite, biotic_only=biotic_only)

    def search_subcategories(self, query: str, limit: int = 15) -> list[Subcategory]:
        """Ranked search across code, name, and scientific_name for fast keyboard assignment."""
        q = query.strip().lower()
        if not q:
            return list(self.subcategories[:limit])

        scored: list[tuple[float, int, Subcategory]] = []
        for idx, sub in enumerate(self.subcategories):
            code_l = sub.code.lower()
            name_l = sub.name.lower()
            sci_l = sub.scientific_name.lower()

            score = 0.0
            if code_l == q:
                score = 100.0
            elif code_l.startswith(q):
                score = 85.0 - (len(code_l) - len(q)) * 0.5
            elif name_l.startswith(q) or sci_l.startswith(q):
                score = 75.0
            elif any(word.startswith(q) for word in name_l.split()) or any(
                word.startswith(q) for word in sci_l.split()
            ):
                score = 65.0
            elif q in code_l:
                score = 55.0
            elif q in name_l or q in sci_l:
                score = 45.0
            else:
                ratio = max(
                    SequenceMatcher(None, q, code_l).ratio(),
                    SequenceMatcher(None, q, name_l).ratio(),
                )
                if ratio >= 0.6:
                    score = ratio * 35.0

            if score > 0.0:
                scored.append((score, -idx, sub))

        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[:limit]]


@dataclass(slots=True)
class ActiveBounds:
    """Sampling bounding polygon/rectangle in pixel coordinates."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float
    grid_rows: int = 1
    grid_cols: int = 1

    @property
    def width(self) -> float:
        return max(0.0, self.x_max - self.x_min)

    @property
    def height(self) -> float:
        return max(0.0, self.y_max - self.y_min)

    def contains(self, x_px: float, y_px: float, tol: float = 1e-6) -> bool:
        return (self.x_min - tol) <= x_px <= (self.x_max + tol) and (
            self.y_min - tol
        ) <= y_px <= (self.y_max + tol)


@dataclass(slots=True)
class PointAnnotation:
    """Single point overlay on a photoquadrat."""

    id: int
    label: str
    x_px: float
    y_px: float
    code: str = ""
    notes: list[str] = field(default_factory=list)
    observer: str = ""
    timestamp: str = ""
    source: PointSource = PointSource.MANUAL
    confidence: float | None = None


@dataclass(slots=True)
class ShapeAnnotation:
    """Planar area or linear measurement shape on a photoquadrat."""

    id: int
    shape_type: ShapeType
    vertices_px: list[tuple[float, float]] = field(default_factory=list)
    code: str = ""
    notes: list[str] = field(default_factory=list)
    area_cm2: float | None = None
    perimeter_cm: float | None = None
    length_cm: float | None = None


@dataclass(slots=True)
class VisualFilterSettings:
    """Non-destructive underwater image enhancement settings."""

    brightness: float = 0.0
    contrast: float = 1.0
    gamma: float = 1.0
    deblue_degreen: float = 0.0
    clahe_clip: float = 0.0
    sharpen: float = 0.0


@dataclass(slots=True)
class ExifMetadata:
    """Extracted camera and geolocation metadata."""

    datetime: str = ""
    gps_lat: float | None = None
    gps_lon: float | None = None
    camera_model: str = ""
    depth_m: float | None = None


@dataclass(slots=True)
class QuadratTracking:
    """Hierarchical site/transect/permanent-plot metadata."""

    site_id: str = ""
    transect_id: str = ""
    replicate: str = ""
    permanent_plot_id: str = ""
    campaign_timepoint: str = ""


@dataclass(slots=True)
class LensCorrectionSettings:
    """Non-destructive radial/tangential lens distortion parameters (e.g. GoPro/underwater domes)."""

    enabled: bool = False
    profile_name: str = ""
    k1: float = 0.0
    k2: float = 0.0
    k3: float = 0.0
    p1: float = 0.0
    p2: float = 0.0


@dataclass(slots=True)
class PerspectiveCalibration:
    """4-corner physical frame perspective rectification (homography) settings."""

    enabled: bool = False
    corners_px: list[tuple[float, float]] = field(default_factory=list)
    frame_width_cm: float | None = None
    frame_height_cm: float | None = None
    homography_3x3: list[list[float]] = field(default_factory=list)


@dataclass
class QuadratAnnotation:
    """Complete annotation record for one photoquadrat."""

    image_path: str
    image_width_px: int
    image_height_px: int
    code_file_path: str = ""
    active_bounds: ActiveBounds | None = None
    sampling_method: SamplingMethod = SamplingMethod.STRATIFIED_RANDOM
    random_seed: int | None = None
    pixels_per_cm: float | None = None
    points: list[PointAnnotation] = field(default_factory=list)
    shapes: list[ShapeAnnotation] = field(default_factory=list)
    visual_filters: VisualFilterSettings = field(default_factory=VisualFilterSettings)
    lens_correction: LensCorrectionSettings = field(default_factory=LensCorrectionSettings)
    perspective: PerspectiveCalibration = field(default_factory=PerspectiveCalibration)
    exif: ExifMetadata = field(default_factory=ExifMetadata)
    tracking: QuadratTracking = field(default_factory=QuadratTracking)
    cpc_header_twips: tuple[float, float] | None = None

    def effective_bounds(self) -> ActiveBounds:
        if self.active_bounds is not None:
            return self.active_bounds
        return ActiveBounds(0.0, 0.0, float(self.image_width_px), float(self.image_height_px))


@dataclass
class ProjectManifest:
    """Campaign/batch project file (.lqproj) grouping multiple annotated quadrats."""

    name: str
    taxonomy_path: str = ""
    quadrat_files: list[str] = field(default_factory=list)
    observers: list[str] = field(default_factory=list)
    default_language: str = "es"
    notes: str = ""
