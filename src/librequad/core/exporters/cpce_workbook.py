"""Unified 6-sheet CPCe-layout workbook builder for both Excel (.xlsx) and LibreOffice Calc (.ods).

Replicates CPCe 4.1's 6-sheet analytical structure (`<base>_raw`, `<base>_imgsummary`, `<base>_%cover`,
`<base>`, `<base>_archive`, and `Data Summary`) with live formulas in both OpenXML SpreadsheetML and
OASIS OpenFormula (`of:=`), while strictly computing Shannon-Wiener (`H'`) and Simpson (`1-D`) over
`BIOTIC` taxa only so abiotic substrates and `TWS` never contaminate biodiversity indices.
"""

from __future__ import annotations

import math
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from librequad.core.models import (
    EcologicalDomain,
    MajorGroup,
    NoteDefinition,
    PointAnnotation,
    QuadratAnnotation,
    Subcategory,
    TaxonomyCatalog,
)
from librequad.core.sampling import make_point_label
from librequad.core.stats import BatchStats, QuadratStats

_INVALID_SHEET_CHARS_RE = re.compile(r"[:\\/?*\[\]']+")


def col_letter(col_idx_1based: int) -> str:
    """Convert 1-based column index to spreadsheet column letters (`A`, `B`, ..., `AA`)."""
    return make_point_label(col_idx_1based, style="alpha")


def sanitize_sheet_base(raw_name: str, max_len: int = 19) -> str:
    """Sanitize a dataset name so `<base>_imgsummary` always obeys Excel's 31-character tab limit."""
    cleaned = _INVALID_SHEET_CHARS_RE.sub("_", raw_name.strip()).strip(" _")
    if not cleaned:
        cleaned = "LibreQuad"
    return cleaned[:max_len].rstrip(" _") or "LibreQuad"


@dataclass(slots=True)
class DualFormula:
    """Simultaneous Excel SpreadsheetML and OASIS OpenFormula (`of:=`) expression."""

    excel: str
    ods: str


@dataclass(slots=True)
class WorkbookCell:
    """Typed cell supporting strings, floats, integers, styles, and dual Excel/ODS live formulas."""

    value: str | float | int | None = None
    style: str = "default"
    formula: DualFormula | None = None
    decimals: int = 2


def blank_cell(style: str = "default") -> WorkbookCell:
    return WorkbookCell(value=None, style=style)


def s_cell(text: str, style: str = "default") -> WorkbookCell:
    return WorkbookCell(value=str(text), style=style)


def i_cell(val: int, style: str = "int", formula: DualFormula | None = None) -> WorkbookCell:
    return WorkbookCell(value=int(val), style=style, formula=formula, decimals=0)


def f_cell(
    val: float | None,
    style: str = "num",
    formula: DualFormula | None = None,
    decimals: int = 2,
) -> WorkbookCell:
    if val is None or not math.isfinite(val):
        return WorkbookCell(value="", style="default")
    f_val = 0.0 if abs(float(val)) < 1e-12 else float(val)
    return WorkbookCell(value=f_val, style=style, formula=formula, decimals=decimals)


# ---------------------------------------------------------------------------
# Dual Excel / OpenFormula builders
# ---------------------------------------------------------------------------


def _q_sheet_excel(sheet: str) -> str:
    escaped = sheet.replace("'", "''")
    return f"'{escaped}'"


def _q_sheet_ods(sheet: str) -> str:
    escaped = sheet.replace("'", "''")
    return f"'{escaped}'"


def xl_ods_cell_ref(col_1based: int, row_1based: int, sheet: str | None = None) -> tuple[str, str]:
    c = col_letter(col_1based)
    if sheet is None:
        return f"{c}{row_1based}", f"[.{c}{row_1based}]"
    return f"{_q_sheet_excel(sheet)}!{c}{row_1based}", f"[{_q_sheet_ods(sheet)}.{c}{row_1based}]"


def xl_ods_range_ref(
    c1: int,
    r1: int,
    c2: int,
    r2: int,
    sheet: str | None = None,
) -> tuple[str, str]:
    a, b = col_letter(c1), col_letter(c2)
    if sheet is None:
        return f"{a}{r1}:{b}{r2}", f"[.{a}{r1}:.{b}{r2}]"
    return f"{_q_sheet_excel(sheet)}!{a}{r1}:{b}{r2}", f"[{_q_sheet_ods(sheet)}.{a}{r1}:.{b}{r2}]"


def df_link(col_1based: int, row_1based: int, sheet: str | None = None) -> DualFormula:
    xl, ods = xl_ods_cell_ref(col_1based, row_1based, sheet)
    return DualFormula(excel=xl, ods=f"of:={ods}")


def df_sum(c1: int, r1: int, c2: int, r2: int, sheet: str | None = None) -> DualFormula:
    xl, ods = xl_ods_range_ref(c1, r1, c2, r2, sheet)
    return DualFormula(excel=f"SUM({xl})", ods=f"of:=SUM({ods})")


def df_sum_list(refs: Sequence[tuple[int, int]]) -> DualFormula:
    if not refs:
        return DualFormula(excel="0", ods="of:=0")
    xls = [f"{col_letter(c)}{r}" for c, r in refs]
    odss = [f"[.{col_letter(c)}{r}]" for c, r in refs]
    return DualFormula(excel="+".join(xls), ods="of:=" + "+".join(odss))


def df_avg(c1: int, r1: int, c2: int, r2: int) -> DualFormula:
    xl, ods = xl_ods_range_ref(c1, r1, c2, r2)
    return DualFormula(excel=f"AVERAGE({xl})", ods=f"of:=AVERAGE({ods})")


def df_stdev_safe(c1: int, r1: int, c2: int, r2: int) -> DualFormula:
    xl, ods = xl_ods_range_ref(c1, r1, c2, r2)
    return DualFormula(
        excel=f"IF(COUNT({xl})>1,STDEV({xl}),0)",
        ods=f"of:=IF(COUNT({ods})>1;STDEV({ods});0)",
    )


def df_se_from_sd(sd_col: int, row: int, c1: int, c2: int) -> DualFormula:
    sd_xl, sd_ods = xl_ods_cell_ref(sd_col, row)
    rng_xl, rng_ods = xl_ods_range_ref(c1, row, c2, row)
    return DualFormula(
        excel=f"IF(COUNT({rng_xl})>0,{sd_xl}/SQRT(COUNT({rng_xl})),0)",
        ods=f"of:=IF(COUNT({rng_ods})>0;{sd_ods}/SQRT(COUNT({rng_ods}));0)",
    )


def df_counta(c1: int, r1: int, c2: int, r2: int, sheet: str | None = None) -> DualFormula:
    xl, ods = xl_ods_range_ref(c1, r1, c2, r2, sheet)
    return DualFormula(excel=f"COUNTA({xl})", ods=f"of:=COUNTA({ods})")


def df_countif(c1: int, r1: int, c2: int, r2: int, criterion: str, sheet: str | None = None) -> DualFormula:
    xl, ods = xl_ods_range_ref(c1, r1, c2, r2, sheet)
    crit_q = '"' + criterion.replace('"', '""') + '"'
    return DualFormula(
        excel=f"COUNTIF({xl},{crit_q})",
        ods=f"of:=COUNTIF({ods};{crit_q})",
    )


def df_pct_of_denom(num_col: int, num_row: int, den_col: int, den_row: int) -> DualFormula:
    n_xl, n_ods = xl_ods_cell_ref(num_col, num_row)
    d_xl, d_ods = xl_ods_cell_ref(den_col, den_row)
    return DualFormula(
        excel=f"IF({d_xl}=0,0,({n_xl}/{d_xl})*100)",
        ods=f"of:=IF({d_ods}=0;0;({n_ods}/{d_ods})*100)",
    )


def df_countif_pct_of_cell(
    c1: int,
    r1: int,
    c2: int,
    r2: int,
    criterion: str,
    den_col: int,
    den_row: int,
    sheet: str,
) -> DualFormula:
    rng_xl, rng_ods = xl_ods_range_ref(c1, r1, c2, r2, sheet)
    d_xl, d_ods = xl_ods_cell_ref(den_col, den_row)
    crit_q = '"' + criterion.replace('"', '""') + '"'
    return DualFormula(
        excel=f"IF({d_xl}=0,0,COUNTIF({rng_xl},{crit_q})*100/{d_xl})",
        ods=f"of:=IF({d_ods}=0;0;COUNTIF({rng_ods};{crit_q})*100/{d_ods})",
    )


def df_countif_pct_of_const(
    c1: int,
    r1: int,
    c2: int,
    r2: int,
    criterion: str,
    total_pts: int,
    sheet: str,
) -> DualFormula:
    if total_pts <= 0:
        return DualFormula(excel="0", ods="of:=0")
    rng_xl, rng_ods = xl_ods_range_ref(c1, r1, c2, r2, sheet)
    crit_q = '"' + criterion.replace('"', '""') + '"'
    return DualFormula(
        excel=f"COUNTIF({rng_xl},{crit_q})*100/{total_pts}",
        ods=f"of:=COUNTIF({rng_ods};{crit_q})*100/{total_pts}",
    )


def df_shannon_term(
    num_col: int,
    num_row: int,
    den_col: int,
    den_row: int,
    sheet: str | None = None,
) -> DualFormula:
    n_xl, n_ods = xl_ods_cell_ref(num_col, num_row, sheet)
    d_xl, d_ods = xl_ods_cell_ref(den_col, den_row, sheet)
    return DualFormula(
        excel=f"IF(OR({n_xl}<=0,{d_xl}<=0),0,-1*(({n_xl}/{d_xl})*LN({n_xl}/{d_xl})))",
        ods=f"of:=IF(OR({n_ods}<=0;{d_ods}<=0);0;-1*(({n_ods}/{d_ods})*LN({n_ods}/{d_ods})))",
    )


def df_simpson_sq(
    num_col: int,
    num_row: int,
    den_col: int,
    den_row: int,
    sheet: str | None = None,
) -> DualFormula:
    n_xl, n_ods = xl_ods_cell_ref(num_col, num_row, sheet)
    d_xl, d_ods = xl_ods_cell_ref(den_col, den_row, sheet)
    return DualFormula(
        excel=f"IF(OR({n_xl}<=0,{d_xl}<=0),0,({n_xl}/{d_xl})^2)",
        ods=f"of:=IF(OR({n_ods}<=0;{d_ods}<=0);0;({n_ods}/{d_ods})^2)",
    )


def df_simpson_1_minus_d(
    den_col: int,
    den_row: int,
    sq_col: int,
    r1: int,
    r2: int,
    sq_sheet: str | None = None,
) -> DualFormula:
    d_xl, d_ods = xl_ods_cell_ref(den_col, den_row)
    rng_xl, rng_ods = xl_ods_range_ref(sq_col, r1, sq_col, r2, sq_sheet)
    return DualFormula(
        excel=f"IF({d_xl}<=0,0,1-SUM({rng_xl}))",
        ods=f"of:=IF({d_ods}<=0;0;1-SUM({rng_ods}))",
    )


def df_freq_occ_pct(row: int, c1: int, c2: int, hdr_row: int = 6) -> DualFormula:
    """Frequency of occurrence (% of quadrats with value > 0) referencing header row `hdr_row`."""
    a, b = col_letter(c1), col_letter(c2)
    return DualFormula(
        excel=f'IF(COUNTA(${a}${hdr_row}:${b}${hdr_row})=0,0,COUNTIF({a}{row}:{b}{row},">0")/COUNTA(${a}${hdr_row}:${b}${hdr_row})*100)',
        ods=f'of:=IF(COUNTA([.${a}${hdr_row}:.${b}${hdr_row}])=0;0;COUNTIF([.{a}{row}:.{b}{row}];">0")/COUNTA([.${a}${hdr_row}:.${b}${hdr_row}])*100)',
    )


def df_tws_lost_pct(col: int, total_row: int, valid_row: int) -> DualFormula:
    """QA/QC percentage of excluded/lost (TWS) points relative to total points."""
    t_xl, t_ods = xl_ods_cell_ref(col, total_row)
    v_xl, v_ods = xl_ods_cell_ref(col, valid_row)
    return DualFormula(
        excel=f"IF({t_xl}=0,0,({t_xl}-{v_xl})/{t_xl}*100)",
        ods=f"of:=IF({t_ods}=0;0;({t_ods}-{v_ods})/{t_ods}*100)",
    )


def df_hill_q1(s_col: int, s_row: int, h_col: int, h_row: int) -> DualFormula:
    s_xl, s_ods = xl_ods_cell_ref(s_col, s_row)
    h_xl, h_ods = xl_ods_cell_ref(h_col, h_row)
    return DualFormula(
        excel=f"IF({s_xl}=0,0,EXP({h_xl}))",
        ods=f"of:=IF({s_ods}=0;0;EXP({h_ods}))",
    )


def df_hill_q2(sq_col: int, r1: int, r2: int, sheet: str | None = None) -> DualFormula:
    rng_xl, rng_ods = xl_ods_range_ref(sq_col, r1, sq_col, r2, sheet)
    return DualFormula(
        excel=f"IFERROR(1/SUM({rng_xl}),0)",
        ods=f"of:=IFERROR(1/SUM({rng_ods});0)",
    )


def df_pielou_j(s_col: int, s_row: int, h_col: int, h_row: int) -> DualFormula:
    s_xl, s_ods = xl_ods_cell_ref(s_col, s_row)
    h_xl, h_ods = xl_ods_cell_ref(h_col, h_row)
    return DualFormula(
        excel=f"IF({s_xl}>1,{h_xl}/LN({s_xl}),0)",
        ods=f"of:=IF({s_ods}>1;{h_ods}/LN({s_ods});0)",
    )


def df_berger_parker(col: int, r1: int, r2: int, tot_row: int) -> DualFormula:
    rng_xl, rng_ods = xl_ods_range_ref(col, r1, col, r2)
    t_xl, t_ods = xl_ods_cell_ref(col, tot_row)
    return DualFormula(
        excel=f"IF({t_xl}=0,0,MAX({rng_xl})/{t_xl})",
        ods=f"of:=IF({t_ods}=0;0;MAX({rng_ods})/{t_ods})",
    )


def df_margalef(s_col: int, s_row: int, tot_col: int, tot_row: int) -> DualFormula:
    s_xl, s_ods = xl_ods_cell_ref(s_col, s_row)
    t_xl, t_ods = xl_ods_cell_ref(tot_col, tot_row)
    return DualFormula(
        excel=f"IF(OR({s_xl}<=1,{t_xl}<=1),0,({s_xl}-1)/LN({t_xl}))",
        ods=f"of:=IF(OR({s_ods}<=1;{t_ods}<=1);0;({s_ods}-1)/LN({t_ods}))",
    )


def df_tidy_cover_effective(row: int) -> DualFormula:
    """Tidy_Data live formula: Cover_Effective_% over Total_Valid_Points (0 for EXCLUDED)."""
    return DualFormula(
        excel=f'IF(E{row}="EXCLUDED",0,IF(J{row}=0,0,(I{row}/J{row})*100))',
        ods=f'of:=IF([.E{row}]="EXCLUDED";0;IF([.J{row}]=0;0;([.I{row}]/[.J{row}])*100))',
    )


def df_tidy_cover_biotic(row: int) -> DualFormula:
    """Tidy_Data live formula: Cover_Biotic_% over Total_Biotic_Points (BIOTIC only)."""
    return DualFormula(
        excel=f'IF(E{row}<>"BIOTIC",0,IF(K{row}=0,0,(I{row}/K{row})*100))',
        ods=f'of:=IF([.E{row}]<>"BIOTIC";0;IF([.K{row}]=0;0;([.I{row}]/[.K{row}])*100))',
    )


def _compute_biotic_indices(
    counts: Sequence[int],
) -> tuple[int, float, float, int, float, float, float, float, float]:
    """Return `(S, H', 1-D, q0, q1, q2, J', d_BP, D_Mg)` strictly from biotic point counts."""
    pos = [int(c) for c in counts if c > 0]
    n_tot = sum(pos)
    s = len(pos)
    if n_tot <= 0 or s == 0:
        return 0, 0.0, 0.0, 0, 0.0, 0.0, 0.0, 0.0, 0.0
    probs = [c / n_tot for c in pos]
    h_ln = -sum(p * math.log(p) for p in probs)
    sum_sq = sum(p * p for p in probs)
    simpson_div = 1.0 - sum_sq
    q0 = s
    q1 = math.exp(h_ln)
    q2 = (1.0 / sum_sq) if sum_sq > 0 else 0.0
    pielou_j = (h_ln / math.log(s)) if s > 1 else 0.0
    bp_d = max(pos) / n_tot
    margalef = ((s - 1) / math.log(n_tot)) if (s > 1 and n_tot > 1) else 0.0
    return s, h_ln, simpson_div, q0, q1, q2, pielou_j, bp_d, margalef


def _extract_image_exif_fields(image_path: str) -> tuple[str, str, str, str]:
    """Extract `(photo_date, photo_time, camera, lens)` from image EXIF via Pillow if available."""
    if not image_path:
        return "", "", "", ""
    p = Path(image_path)
    if not p.is_file():
        return "", "", "", ""
    try:
        from PIL import Image
    except ImportError:
        return "", "", "", ""

    try:
        with Image.open(p) as img:
            exif = img.getexif()
            if not exif:
                return "", "", "", ""
            exif_ifd = {}
            try:
                exif_ifd = exif.get_ifd(0x8769) or {}
            except Exception:
                exif_ifd = {}

            def _clean_str(val: object) -> str:
                if val is None:
                    return ""
                if isinstance(val, bytes):
                    return val.decode("utf-8", errors="ignore").replace("\x00", "").strip()
                return str(val).replace("\x00", "").strip()

            raw_dt = (
                _clean_str(exif_ifd.get(36867))
                or _clean_str(exif.get(36867))
                or _clean_str(exif_ifd.get(36868))
                or _clean_str(exif.get(306))
            )
            p_date, p_time = "", ""
            if raw_dt:
                parts = raw_dt.split()
                if parts:
                    p_date = parts[0].replace(":", "-")
                if len(parts) > 1:
                    p_time = parts[1]

            make = _clean_str(exif.get(271))
            model = _clean_str(exif.get(272))
            if make and model:
                camera = model if model.lower().startswith(make.lower()) else f"{make} {model}"
            else:
                camera = model or make

            lens = (
                _clean_str(exif_ifd.get(42036))
                or _clean_str(exif.get(42036))
                or _clean_str(exif_ifd.get(42035))
                or _clean_str(exif.get(42035))
            )
            return p_date, p_time, camera, lens
    except Exception:
        return "", "", "", ""


# ---------------------------------------------------------------------------
# Catalog & Point normalization helpers
# ---------------------------------------------------------------------------


def _synthesize_catalog_from_batch(batch: BatchStats) -> TaxonomyCatalog:
    majors = [
        MajorGroup(code=m.code, name=m.name, domain=m.domain)
        for m in batch.major_summaries
    ]
    known_majors = {m.code.upper() for m in majors}
    subs: list[Subcategory] = []
    for s in batch.subcategory_summaries:
        mcode = s.major_code
        if mcode.upper() not in known_majors:
            known_majors.add(mcode.upper())
            majors.append(MajorGroup(code=mcode, name=mcode, domain=s.domain))
        subs.append(Subcategory(code=s.code, name=s.name, major_code=mcode))
    return TaxonomyCatalog(name="LibreQuad Batch Catalog", major_groups=majors, subcategories=subs)


def _ensure_all_observed_codes_in_catalog(
    base_cat: TaxonomyCatalog,
    batch: BatchStats,
) -> tuple[list[MajorGroup], dict[str, list[Subcategory]], dict[str, MajorGroup], list[NoteDefinition]]:
    """Order MajorGroups as `BIOTIC` -> `SUBSTRATE` -> `EXCLUDED` and map all observed subcategories."""
    biotic_grps = [g for g in base_cat.major_groups if g.domain == EcologicalDomain.BIOTIC]
    sub_grps = [g for g in base_cat.major_groups if g.domain == EcologicalDomain.SUBSTRATE]
    excl_grps = [g for g in base_cat.major_groups if g.domain == EcologicalDomain.EXCLUDED]

    ordered_majors: list[MajorGroup] = [*biotic_grps, *sub_grps, *excl_grps]
    major_by_upper: dict[str, MajorGroup] = {g.code.upper(): g for g in ordered_majors}
    subs_by_major: dict[str, list[Subcategory]] = {g.code.upper(): [] for g in ordered_majors}
    seen_subs: set[str] = set()

    for sub in base_cat.subcategories:
        mkey = sub.major_code.upper()
        if mkey in subs_by_major and sub.code.upper() not in seen_subs:
            seen_subs.add(sub.code.upper())
            subs_by_major[mkey].append(sub)

    # Append any unlisted codes present in the batch so counts always sum to 100%
    for ss in batch.subcategory_summaries:
        skey = ss.code.upper()
        if skey in seen_subs:
            continue
        mkey = ss.major_code.upper()
        if mkey not in major_by_upper:
            unlisted_grp = MajorGroup(code=ss.major_code or "UNLISTED", name="Unlisted", domain=ss.domain)
            if ss.domain == EcologicalDomain.BIOTIC:
                insert_at = len(biotic_grps)
                biotic_grps.append(unlisted_grp)
            elif ss.domain == EcologicalDomain.SUBSTRATE:
                insert_at = len(biotic_grps) + len(sub_grps)
                sub_grps.append(unlisted_grp)
            else:
                insert_at = len(ordered_majors)
                excl_grps.append(unlisted_grp)
            ordered_majors = [*biotic_grps, *sub_grps, *excl_grps]
            major_by_upper[unlisted_grp.code.upper()] = unlisted_grp
            subs_by_major[unlisted_grp.code.upper()] = []
            mkey = unlisted_grp.code.upper()
        seen_subs.add(skey)
        subs_by_major[mkey].append(Subcategory(code=ss.code, name=ss.name, major_code=major_by_upper[mkey].code))

    # Ensure there is at least one EXCLUDED (TWS) group at the end for CPCe structural parity
    if not any(g.domain == EcologicalDomain.EXCLUDED for g in ordered_majors):
        tws_grp = MajorGroup(code="TWS", name="Tape-Wand-Shadow", domain=EcologicalDomain.EXCLUDED)
        ordered_majors.append(tws_grp)
        major_by_upper["TWS"] = tws_grp
        subs_by_major["TWS"] = []

    return ordered_majors, subs_by_major, major_by_upper, list(base_cat.notes)


def _extract_quadrat_points(
    batch: BatchStats,
    annotations: Sequence[QuadratAnnotation] | None,
    sub_to_major: dict[str, str],
) -> list[list[tuple[str, str, str]]]:
    """Return per-quadrat list of `(sub_code, major_code, notes_str)` for assigned points."""
    out: list[list[tuple[str, str, str]]] = []
    if annotations is not None and len(annotations) == len(batch.quadrat_stats):
        for ann in annotations:
            pts: list[tuple[str, str, str]] = []
            for pt in ann.points:
                scode = pt.code.strip()
                if not scode:
                    continue
                mcode = sub_to_major.get(scode.upper(), "UNLISTED")
                clean_notes = ";".join(
                    n.strip() for n in pt.notes if n.strip() and n.strip().upper() != "NOTES"
                )
                pts.append((scode, mcode, clean_notes))
            out.append(pts)
        return out

    # Fallback when called with BatchStats alone: synthesize points from QuadratStats counts
    for qs in batch.quadrat_stats:
        pts = []
        for r in qs.subcategory_rows:
            if r.count > 0:
                mcode = sub_to_major.get(r.code.upper(), r.major_code or "UNLISTED")
                for _ in range(r.count):
                    pts.append((r.code, mcode, ""))
        out.append(pts)
    return out


def _pad_row(row: list[WorkbookCell], length: int) -> list[WorkbookCell]:
    if len(row) < length:
        row.extend(blank_cell() for _ in range(length - len(row)))
    return row


def _set_cell(grid: list[list[WorkbookCell]], row_1b: int, col_1b: int, cell: WorkbookCell) -> None:
    while len(grid) < row_1b:
        grid.append([])
    r = grid[row_1b - 1]
    if len(r) < col_1b:
        r.extend(blank_cell() for _ in range(col_1b - len(r)))
    r[col_1b - 1] = cell


# ---------------------------------------------------------------------------
# Core 6-Sheet CPCe + Biotic-Diversity Workbook Builder
# ---------------------------------------------------------------------------


def build_cpce_workbook_sheets(
    batch: BatchStats,
    *,
    annotations: Sequence[QuadratAnnotation] | None = None,
    catalog: TaxonomyCatalog | None = None,
    dataset_name: str = "LibreQuad",
    output_filename: str = "",
) -> list[tuple[str, list[list[WorkbookCell]]]]:
    """Build the 6 CPCe-compatible sheets (plus optional `Areas_y_Longitudes` if shapes exist)."""
    eff_cat = catalog if catalog is not None else _synthesize_catalog_from_batch(batch)
    majors, subs_by_major, major_by_upper, notes = _ensure_all_observed_codes_in_catalog(eff_cat, batch)

    # Canonical code maps so COUNTIF matches case-insensitively across sheets
    sub_canonical: dict[str, Subcategory] = {}
    sub_to_major_code: dict[str, str] = {}
    for g in majors:
        for s in subs_by_major[g.code.upper()]:
            sub_canonical[s.code.upper()] = s
            sub_to_major_code[s.code.upper()] = g.code

    per_q_points = _extract_quadrat_points(batch, annotations, sub_to_major_code)
    k = len(batch.quadrat_stats)
    base = sanitize_sheet_base(dataset_name)

    sh_raw_name = f"{base}_raw"
    sh_img_name = f"{base}_imgsummary"
    sh_cov_name = f"{base}_%cover"
    sh_sum_name = base
    sh_arc_name = f"{base}_archive"
    sh_dat_name = "Data Summary"

    analysis_date = datetime.now().strftime("%Y-%m-%d")
    codefile_label = ""
    if annotations:
        for ann in annotations:
            if ann.code_file_path:
                codefile_label = ann.code_file_path
                break
    if not codefile_label:
        codefile_label = eff_cat.name

    # =========================================================================
    # SHEET 1: <base>_raw
    # =========================================================================
    raw_headers = [
        "Raw Data",
        "Notes",
        "Major Category",
        "Frame limits",
        "Frame image name",
        "CPC filename",
        "Institution",
        "Project",
        "Station",
        "Location",
        "Country",
        "Sitename",
        "Site ID",
        "Site Code",
        "Latitude",
        "Longtitude",
        "Easting",
        "Northing",
        "Projection",
        "Datum",
        "Transect",
        "Transect Direction",
        "Transect Length",
        "Depth",
        "Quad",
        "Habitat",
        "Water Quality",
        "Photo date",
        "Photo time",
        "Photographer",
        "Camera",
        "Lens",
        "Analysis date",
        "Analysis tech",
    ]
    sh_raw: list[list[WorkbookCell]] = [[s_cell(h, "hdr-main") for h in raw_headers]]

    # Pre-extract EXIF (Photo date, Photo time, Camera, Lens) once per quadrat via Pillow if available
    exif_per_quadrat: list[tuple[str, str, str, str]] = []
    for qi, qs in enumerate(batch.quadrat_stats):
        ann_i = annotations[qi] if (annotations is not None and qi < len(annotations)) else None
        ex_date, ex_time, ex_cam, ex_lens = _extract_image_exif_fields(qs.image_path)
        dt_parts = qs.datetime.split() if qs.datetime else []
        p_date = (dt_parts[0].replace(":", "-") if dt_parts else "") or ex_date
        p_time = (dt_parts[1] if len(dt_parts) > 1 else "") or ex_time
        cam_str = (ann_i.exif.camera_model if (ann_i is not None and ann_i.exif.camera_model) else "") or ex_cam
        exif_per_quadrat.append((p_date, p_time, cam_str, ex_lens))

    for qi, qs in enumerate(batch.quadrat_stats):
        pts = per_q_points[qi]
        img_str = qs.image_path or qs.quadrat_id
        cpc_str = str(Path(img_str).with_suffix(".cpc")) if img_str else f"{qs.quadrat_id}.cpc"
        p_date, p_time, cam_str, lens_str = exif_per_quadrat[qi]

        n_pts_q = len(pts)
        for p_idx, (scode, mcode, n_str) in enumerate(pts):
            can_sub = sub_canonical.get(scode.upper())
            disp_sub = can_sub.code if can_sub is not None else scode
            disp_maj = major_by_upper[mcode.upper()].code if mcode.upper() in major_by_upper else mcode
            if n_pts_q == 1:
                flim = "* **"
            elif p_idx == 0:
                flim = "*"
            elif p_idx == n_pts_q - 1:
                flim = "**"
            else:
                flim = ""

            row_cells: list[WorkbookCell] = [
                s_cell(disp_sub),
                s_cell(n_str) if n_str else blank_cell(),
                s_cell(disp_maj),
                s_cell(flim) if flim else blank_cell(),
                s_cell(img_str),
                s_cell(cpc_str),
                blank_cell(),  # Institution
                s_cell(dataset_name),  # Project
                blank_cell(),  # Station
                s_cell(qs.site_id) if qs.site_id else blank_cell(),  # Location
                blank_cell(),  # Country
                s_cell(qs.site_id) if qs.site_id else blank_cell(),  # Sitename
                s_cell(qs.site_id) if qs.site_id else blank_cell(),  # Site ID
                blank_cell(),  # Site Code
                f_cell(qs.gps_lat, decimals=6) if qs.gps_lat is not None else blank_cell(),
                f_cell(qs.gps_lon, decimals=6) if qs.gps_lon is not None else blank_cell(),
                blank_cell(),  # Easting
                blank_cell(),  # Northing
                blank_cell(),  # Projection
                blank_cell(),  # Datum
                s_cell(qs.transect_id) if qs.transect_id else blank_cell(),
                blank_cell(),  # Transect Direction
                blank_cell(),  # Transect Length
                f_cell(qs.depth_m, decimals=2) if qs.depth_m is not None else blank_cell(),
                s_cell(qs.replicate or qs.quadrat_id),
                blank_cell(),  # Habitat
                blank_cell(),  # Water Quality
                s_cell(p_date) if p_date else blank_cell(),
                s_cell(p_time) if p_time else blank_cell(),
                blank_cell(),  # Photographer
                s_cell(cam_str) if cam_str else blank_cell(),
                s_cell(lens_str) if lens_str else blank_cell(),  # Lens
                s_cell(analysis_date),
                s_cell("LibreQuad"),
            ]
            sh_raw.append(row_cells)

    total_raw_points = len(sh_raw) - 1
    raw_end_row = max(2, len(sh_raw))

    # =========================================================================
    # SHEET 2: <base>_imgsummary
    # =========================================================================
    m_max = max((len(pts) for pts in per_q_points), default=1)
    m_max = max(1, m_max)
    sub_start_col = 5  # Column E
    sub_end_col = sub_start_col + m_max - 1
    maj_start_col = sub_end_col + 1
    maj_end_col = maj_start_col + m_max - 1
    not_start_col = maj_end_col + 1
    not_end_col = not_start_col + m_max - 1

    sh_img: list[list[WorkbookCell]] = []
    _set_cell(sh_img, 1, sub_start_col, s_cell("Sub-categories", "hdr-main"))
    _set_cell(sh_img, 1, maj_start_col, s_cell("Major categories", "hdr-main"))
    _set_cell(sh_img, 1, not_start_col, s_cell("Notes", "hdr-main"))

    row2_img: list[WorkbookCell] = [
        blank_cell("hdr-sub"),
        s_cell("Photo Name", "hdr-sub"),
        s_cell("X", "hdr-sub"),
        s_cell("Y", "hdr-sub"),
        *[s_cell(f"s_pt{i}", "hdr-sub") for i in range(1, m_max + 1)],
        *[s_cell(f"m_pt{i}", "hdr-sub") for i in range(1, m_max + 1)],
        *[s_cell(f"n_pt{i}", "hdr-sub") for i in range(1, m_max + 1)],
    ]
    sh_img.append(row2_img)

    for qi, qs in enumerate(batch.quadrat_stats):
        pts = per_q_points[qi]
        photo_name = (
            qs.image_path.replace("\\", "/").rstrip("/").split("/")[-1]
            if qs.image_path
            else f"{qs.quadrat_id}.jpg"
        )
        r_cells: list[WorkbookCell] = [
            i_cell(qi + 1),
            s_cell(photo_name),
            f_cell(qs.gps_lon, decimals=5) if qs.gps_lon is not None else blank_cell(),
            f_cell(qs.gps_lat, decimals=5) if qs.gps_lat is not None else blank_cell(),
        ]
        for idx in range(m_max):
            if idx < len(pts):
                scode = pts[idx][0]
                can_s = sub_canonical.get(scode.upper())
                r_cells.append(s_cell(can_s.code if can_s else scode))
            else:
                r_cells.append(blank_cell())
        for idx in range(m_max):
            if idx < len(pts):
                mcode = pts[idx][1]
                r_cells.append(
                    s_cell(major_by_upper[mcode.upper()].code if mcode.upper() in major_by_upper else mcode)
                )
            else:
                r_cells.append(blank_cell())
        for idx in range(m_max):
            if idx < len(pts) and pts[idx][2]:
                r_cells.append(s_cell(pts[idx][2]))
            else:
                r_cells.append(blank_cell())
        sh_img.append(r_cells)

    # =========================================================================
    # SHEET 3: <base>_%cover
    # =========================================================================
    sh_cov: list[list[WorkbookCell]] = [[], []]
    cov_r1: list[WorkbookCell] = [blank_cell() for _ in range(5)]
    cov_r2: list[WorkbookCell] = [
        blank_cell("hdr-main"),
        s_cell("Photo Name", "hdr-main"),
        s_cell("X", "hdr-main"),
        s_cell("Y", "hdr-main"),
        s_cell("Major Categories (% of photo excluding TWS)", "hdr-main"),
    ]

    cov_major_col: dict[str, int] = {}
    for g in majors:
        col_idx = len(cov_r2) + 1
        cov_major_col[g.code.upper()] = col_idx
        cov_r1.append(s_cell(g.code, "bold"))
        hdr_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        cov_r2.append(s_cell(g.name, hdr_st))

    n_classified_col = len(cov_r2) + 1
    cov_r1.append(blank_cell())
    cov_r2.append(s_cell("Number of points classified in image", "hdr-main"))

    cov_r1.append(blank_cell())
    cov_r2.append(s_cell("Sub-Categories (% of photo excluding TWS)", "hdr-main"))

    cov_sub_col: dict[str, int] = {}
    for g in majors:
        # Group header divider column (exact CPCe _%cover pattern: S2='Chordata', T2='Ascidiacea (Asc)')
        cov_r1.append(blank_cell())
        cov_r2.append(s_cell(g.name, "bold"))
        hdr_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        for sub in subs_by_major[g.code.upper()]:
            scol = len(cov_r2) + 1
            cov_sub_col[sub.code.upper()] = scol
            cov_r1.append(s_cell(sub.code, "bold"))
            cov_r2.append(s_cell(f"{sub.name} ({sub.code})", hdr_st))

    cov_r1.append(blank_cell())
    cov_r2.append(s_cell("NOTES (% of image)", "hdr-main"))
    cov_note_col: dict[str, int] = {}
    for note in notes:
        ncol = len(cov_r2) + 1
        cov_note_col[note.code.upper()] = ncol
        cov_r1.append(s_cell(note.code, "bold"))
        cov_r2.append(s_cell(f"{note.description} ({note.code})", "hdr-sub"))

    sh_cov[0] = cov_r1
    sh_cov[1] = cov_r2

    excl_groups = [g for g in majors if g.domain == EcologicalDomain.EXCLUDED]

    for qi, qs in enumerate(batch.quadrat_stats):
        img_row = 3 + qi
        cov_row = 3 + qi
        pts = per_q_points[qi]
        n_tot_q = len(pts)
        n_valid_q = qs.valid_bottom_points
        photo_name = (
            qs.image_path.replace("\\", "/").rstrip("/").split("/")[-1]
            if qs.image_path
            else f"{qs.quadrat_id}.jpg"
        )

        row_c: list[WorkbookCell] = [blank_cell() for _ in range(len(cov_r2))]
        row_c[0] = i_cell(qi + 1)
        row_c[1] = s_cell(photo_name)
        if qs.gps_lon is not None:
            row_c[2] = f_cell(qs.gps_lon, decimals=5)
        if qs.gps_lat is not None:
            row_c[3] = f_cell(qs.gps_lat, decimals=5)

        # Q column: Number of valid classified points (COUNTA of s_pt minus TWS COUNTIFs)
        cnt_all_xl, cnt_all_ods = xl_ods_range_ref(sub_start_col, img_row, sub_end_col, img_row, sh_img_name)
        maj_rng_xl, maj_rng_ods = xl_ods_range_ref(maj_start_col, img_row, maj_end_col, img_row, sh_img_name)
        if excl_groups:
            tws_sub_xl = "-".join(
                f'COUNTIF({maj_rng_xl},"{g.code}")' for g in excl_groups
            )
            tws_sub_ods = "-".join(
                f'COUNTIF({maj_rng_ods};"{g.code}")' for g in excl_groups
            )
            q_form = DualFormula(
                excel=f"COUNTA({cnt_all_xl})-{tws_sub_xl}",
                ods=f"of:=COUNTA({cnt_all_ods})-{tws_sub_ods}",
            )
        else:
            q_form = DualFormula(
                excel=f"COUNTA({cnt_all_xl})",
                ods=f"of:=COUNTA({cnt_all_ods})",
            )
        row_c[n_classified_col - 1] = i_cell(n_valid_q, formula=q_form)

        major_lookup = {r.code.upper(): r for r in qs.major_rows}
        sub_lookup = {r.code.upper(): r for r in qs.subcategory_rows}

        for g in majors:
            c_idx = cov_major_col[g.code.upper()]
            mrow = major_lookup.get(g.code.upper())
            if g.domain == EcologicalDomain.EXCLUDED:
                val = mrow.pct_total_points if mrow is not None else 0.0
                form = df_countif_pct_of_const(
                    maj_start_col, img_row, maj_end_col, img_row, g.code, n_tot_q, sh_img_name
                )
            else:
                val = mrow.pct_valid_bottom if mrow is not None else 0.0
                form = df_countif_pct_of_cell(
                    maj_start_col, img_row, maj_end_col, img_row, g.code, n_classified_col, cov_row, sh_img_name
                )
            row_c[c_idx - 1] = f_cell(val, formula=form)

        for g in majors:
            for sub in subs_by_major[g.code.upper()]:
                c_idx = cov_sub_col[sub.code.upper()]
                srow = sub_lookup.get(sub.code.upper())
                if g.domain == EcologicalDomain.EXCLUDED:
                    val = srow.pct_total_points if srow is not None else 0.0
                    form = df_countif_pct_of_const(
                        sub_start_col, img_row, sub_end_col, img_row, sub.code, n_tot_q, sh_img_name
                    )
                else:
                    val = srow.pct_valid_bottom if srow is not None else 0.0
                    form = df_countif_pct_of_cell(
                        sub_start_col, img_row, sub_end_col, img_row, sub.code, n_classified_col, cov_row, sh_img_name
                    )
                row_c[c_idx - 1] = f_cell(val, formula=form)

        for note in notes:
            c_idx = cov_note_col[note.code.upper()]
            n_hits = sum(
                1 for _, _, ntxt in pts if note.code.upper() in {p.upper() for p in ntxt.split(";") if p}
            )
            n_pct = (n_hits * 100.0 / n_tot_q) if n_tot_q > 0 else 0.0
            form = df_countif_pct_of_const(
                not_start_col, img_row, not_end_col, img_row, note.code, n_tot_q, sh_img_name
            )
            row_c[c_idx - 1] = f_cell(n_pct, formula=form)

        sh_cov.append(row_c)

    # =========================================================================
    # SHEET 4: <base> (Transect / Dataset Summary Chart — Biotic-Only SW & Simpson)
    # =========================================================================
    sh_sum: list[list[WorkbookCell]] = []
    first_qs = batch.quadrat_stats[0] if batch.quadrat_stats else None
    pts_per_frame = int(round(total_raw_points / k)) if k > 0 else 0

    _set_cell(sh_sum, 1, 1, s_cell("Project:", "bold"))
    _set_cell(sh_sum, 1, 2, s_cell(dataset_name))
    _set_cell(sh_sum, 2, 1, s_cell("Location:", "bold"))
    _set_cell(sh_sum, 2, 2, s_cell(first_qs.site_id if first_qs else ""))
    _set_cell(sh_sum, 2, 3, s_cell("Lat:", "bold"))
    if first_qs and first_qs.gps_lat is not None:
        _set_cell(sh_sum, 2, 4, f_cell(first_qs.gps_lat, decimals=5))
    _set_cell(sh_sum, 2, 5, s_cell("Long:", "bold"))
    if first_qs and first_qs.gps_lon is not None:
        _set_cell(sh_sum, 2, 6, f_cell(first_qs.gps_lon, decimals=5))
    _set_cell(sh_sum, 3, 1, s_cell("Transect name/number:", "bold"))
    _set_cell(sh_sum, 3, 2, s_cell(first_qs.transect_id if (first_qs and first_qs.transect_id) else base))
    _set_cell(sh_sum, 4, 1, s_cell("Tape Number:", "bold"))
    _set_cell(sh_sum, 5, 1, s_cell("Date of Filming:", "bold"))
    _set_cell(sh_sum, 5, 2, s_cell(first_qs.datetime if first_qs else ""))
    _set_cell(sh_sum, 6, 1, s_cell("Transect length:", "bold"))
    _set_cell(sh_sum, 7, 1, s_cell("Random points/frame:", "bold"))
    _set_cell(sh_sum, 7, 2, i_cell(pts_per_frame))
    _set_cell(sh_sum, 7, 4, s_cell("Codefile:", "bold"))
    _set_cell(sh_sum, 7, 5, s_cell(codefile_label))
    _set_cell(sh_sum, 8, 1, s_cell("Number of frames:", "bold"))
    _set_cell(sh_sum, 8, 2, i_cell(k))
    _set_cell(sh_sum, 9, 1, s_cell("Frames start row:", "bold"))
    _set_cell(sh_sum, 9, 2, i_cell(2))
    _set_cell(sh_sum, 9, 3, s_cell("Frames end row:", "bold"))
    _set_cell(sh_sum, 9, 4, i_cell(raw_end_row))
    _set_cell(sh_sum, 10, 1, s_cell("Number of data points:", "bold"))
    _set_cell(
        sh_sum,
        10,
        2,
        i_cell(
            total_raw_points,
            formula=df_counta(1, 2, 1, raw_end_row, sh_raw_name) if total_raw_points > 0 else None,
        ),
    )
    _set_cell(sh_sum, 11, 1, s_cell("Analysis by:", "bold"))
    _set_cell(sh_sum, 11, 2, s_cell("LibreQuad"))
    _set_cell(sh_sum, 12, 1, s_cell("Date of Analysis:", "bold"))
    _set_cell(sh_sum, 12, 2, s_cell(analysis_date))
    _set_cell(sh_sum, 13, 1, s_cell("File/sheetname:", "bold"))
    _set_cell(sh_sum, 13, 2, s_cell(f"{output_filename or base}:{sh_sum_name}"))

    # Row 15 headers (Left = Major Categories A..E; Right = Subcategories G..K)
    for col_i, txt in (
        (1, "RESULTS SUMMARY CHART"),
        (2, "# Points"),
        (3, "%"),
        (4, "SW Index"),
        (5, "Simpson (1-D)"),
        (7, "CATEGORIES"),
        (8, "# Points"),
        (9, "%"),
        (10, "SW Index"),
        (11, "Simpson (1-D)"),
    ):
        _set_cell(sh_sum, 15, col_i, s_cell(txt, "hdr-main"))

    # Pre-calculate exact row positions on Sheet 4 so cross-references between Left and Right tables are exact
    major_sum_row: dict[str, int] = {}
    for idx_g, g in enumerate(majors):
        major_sum_row[g.code.upper()] = 16 + idx_g
    totals_left_row = 16 + len(majors)

    sub_sum_row: dict[str, int] = {}
    major_sub_span: dict[str, tuple[int, int]] = {}
    valid_sub_rows_right: list[int] = []
    cur_right_row = 16
    for g in majors:
        cur_right_row += 1  # Group header row in column G
        g_subs = subs_by_major[g.code.upper()]
        r_first = cur_right_row
        for sub in g_subs:
            sub_sum_row[sub.code.upper()] = cur_right_row
            if g.domain != EcologicalDomain.EXCLUDED:
                valid_sub_rows_right.append(cur_right_row)
            cur_right_row += 1
        r_last = cur_right_row - 1
        if r_last >= r_first:
            major_sub_span[g.code.upper()] = (r_first, r_last)

    valid_total_right_row = cur_right_row
    biotic_total_right_row = cur_right_row + 1

    # Pooled counts lookup
    pooled_major_cnt = {m.code.upper(): m.total_count for m in batch.major_summaries}
    pooled_sub_cnt = {s.code.upper(): s.total_count for s in batch.subcategory_summaries}
    pooled_valid_pts = sum(q.valid_bottom_points for q in batch.quadrat_stats)
    pooled_biotic_pts = sum(q.biotic_points for q in batch.quadrat_stats)
    pooled_all_pts = sum(len(pts) for pts in per_q_points)

    # Populate Left Table (A..E, rows 16 .. totals_left_row)
    non_excl_major_rows_left: list[int] = []
    biotic_major_rows_left: list[int] = []
    for g in majors:
        r_left = major_sum_row[g.code.upper()]
        g_cnt = pooled_major_cnt.get(g.code.upper(), 0)
        lbl_style = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        _set_cell(sh_sum, r_left, 1, s_cell(f"{g.name.upper()} ({g.code.upper()})", lbl_style))
        cnt_f = df_countif(3, 2, 3, raw_end_row, g.code, sh_raw_name) if total_raw_points > 0 else None
        _set_cell(sh_sum, r_left, 2, i_cell(g_cnt, formula=cnt_f))

        if g.domain == EcologicalDomain.EXCLUDED:
            g_pct = (g_cnt * 100.0 / pooled_all_pts) if pooled_all_pts > 0 else 0.0
            pct_f = df_pct_of_denom(2, r_left, 2, totals_left_row)
        else:
            non_excl_major_rows_left.append(r_left)
            g_pct = (g_cnt * 100.0 / pooled_valid_pts) if pooled_valid_pts > 0 else 0.0
            pct_f = df_pct_of_denom(2, r_left, 8, valid_total_right_row)
        _set_cell(sh_sum, r_left, 3, f_cell(g_pct, formula=pct_f))

        # STRICT ECOLOGICAL RULE: SW Index & Simpson (1-D) ONLY for BIOTIC groups!
        if g.domain == EcologicalDomain.BIOTIC:
            biotic_major_rows_left.append(r_left)
            span = major_sub_span.get(g.code.upper())
            if span is not None:
                r1_s, r2_s = span
                sub_cnts = [pooled_sub_cnt.get(s.code.upper(), 0) for s in subs_by_major[g.code.upper()]]
                g_tot = sum(sub_cnts)
                if g_tot > 0:
                    sw_val = -sum((c / g_tot) * math.log(c / g_tot) for c in sub_cnts if c > 0)
                    simp_val = 1.0 - sum((c / g_tot) ** 2 for c in sub_cnts if c > 0)
                else:
                    sw_val = 0.0
                    simp_val = 0.0
                _set_cell(sh_sum, r_left, 4, f_cell(sw_val, "idx", formula=df_sum(10, r1_s, 10, r2_s), decimals=4))
                _set_cell(
                    sh_sum,
                    r_left,
                    5,
                    f_cell(simp_val, "idx", formula=df_simpson_1_minus_d(2, r_left, 11, r1_s, r2_s), decimals=4),
                )
            else:
                _set_cell(sh_sum, r_left, 4, f_cell(0.0, "idx", decimals=4))
                _set_cell(sh_sum, r_left, 5, f_cell(0.0, "idx", decimals=4))

    # Left TOTALS row
    _set_cell(sh_sum, totals_left_row, 1, s_cell("TOTALS", "total-lbl"))
    _set_cell(
        sh_sum,
        totals_left_row,
        2,
        i_cell(pooled_all_pts, "total-int", formula=df_sum(2, 16, 2, totals_left_row - 1)),
    )
    valid_pct_sum = 100.0 if pooled_valid_pts > 0 else 0.0
    _set_cell(
        sh_sum,
        totals_left_row,
        3,
        f_cell(
            valid_pct_sum,
            "total-num",
            formula=df_sum_list([(3, r) for r in non_excl_major_rows_left]),
        ),
    )

    if notes:
        _set_cell(sh_sum, totals_left_row + 2, 1, s_cell("NOTES (% of transect)", "bold"))

    # Populate Right Table (G..K, rows 16 .. biotic_total_right_row)
    cur_r = 16
    for g in majors:
        hdr_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        _set_cell(sh_sum, cur_r, 7, s_cell(g.name, hdr_st))
        cur_r += 1
        r_major_left = major_sum_row[g.code.upper()]
        g_cnt_val = pooled_major_cnt.get(g.code.upper(), 0)

        for sub in subs_by_major[g.code.upper()]:
            s_cnt = pooled_sub_cnt.get(sub.code.upper(), 0)
            _set_cell(sh_sum, cur_r, 7, s_cell(f"{sub.name} ({sub.code})"))
            scnt_f = df_countif(1, 2, 1, raw_end_row, sub.code, sh_raw_name) if total_raw_points > 0 else None
            _set_cell(sh_sum, cur_r, 8, i_cell(s_cnt, formula=scnt_f))

            if g.domain == EcologicalDomain.EXCLUDED:
                s_pct = (s_cnt * 100.0 / pooled_all_pts) if pooled_all_pts > 0 else 0.0
                spct_f = df_pct_of_denom(8, cur_r, 2, totals_left_row)
            else:
                s_pct = (s_cnt * 100.0 / pooled_valid_pts) if pooled_valid_pts > 0 else 0.0
                spct_f = df_pct_of_denom(8, cur_r, 8, valid_total_right_row)
            _set_cell(sh_sum, cur_r, 9, f_cell(s_pct, formula=spct_f))

            # Within-group SW & Simpson terms ONLY for BIOTIC subcategories
            if g.domain == EcologicalDomain.BIOTIC:
                p_in_g = (s_cnt / g_cnt_val) if (s_cnt > 0 and g_cnt_val > 0) else 0.0
                sw_t = (-p_in_g * math.log(p_in_g)) if p_in_g > 0 else 0.0
                sq_t = (p_in_g * p_in_g) if p_in_g > 0 else 0.0
                _set_cell(
                    sh_sum,
                    cur_r,
                    10,
                    f_cell(sw_t, "idx", formula=df_shannon_term(8, cur_r, 2, r_major_left), decimals=4),
                )
                _set_cell(
                    sh_sum,
                    cur_r,
                    11,
                    f_cell(sq_t, "idx", formula=df_simpson_sq(8, cur_r, 2, r_major_left), decimals=4),
                )
            cur_r += 1

    # Valid bottom total row (G..I) + Biotic points total row
    _set_cell(sh_sum, valid_total_right_row, 7, s_cell("Total pts. minus (tape+wand+shadow):", "total-lbl"))
    _set_cell(
        sh_sum,
        valid_total_right_row,
        8,
        i_cell(
            pooled_valid_pts,
            "total-int",
            formula=df_sum_list([(2, r) for r in non_excl_major_rows_left]),
        ),
    )
    _set_cell(
        sh_sum,
        valid_total_right_row,
        9,
        f_cell(
            valid_pct_sum,
            "total-num",
            formula=df_sum_list([(9, r) for r in valid_sub_rows_right]),
        ),
    )

    _set_cell(sh_sum, biotic_total_right_row, 7, s_cell("Total biotic points (living organisms only):", "hdr-biotic"))
    _set_cell(
        sh_sum,
        biotic_total_right_row,
        8,
        i_cell(
            pooled_biotic_pts,
            "total-int",
            formula=df_sum_list([(2, r) for r in biotic_major_rows_left]),
        ),
    )

    # =========================================================================
    # SHEET 5: <base>_archive
    # =========================================================================
    arc_headers = [
        "Institution",
        "Project Name",
        "Station",
        "Location",
        "Country",
        "Site Name",
        "Site ID",
        "Site Code",
        "Latitude",
        "Longitude",
        "Easting",
        "Northing",
        "Projection",
        "Datum",
        "Transect",
        "Transect Dir.",
        "Transect Length",
        "Depth",
        "Quad",
        "Habitat",
        "Water Quality",
        "Photo Date",
        "Photo Time",
        "Photographer",
        "Camera",
        "Lens",
        "Analysis Date",
        "Analysis Tech",
        "Frame Image Name",
    ]
    sh_arc: list[list[WorkbookCell]] = [[s_cell(h, "hdr-main") for h in arc_headers]]
    for qi, qs in enumerate(batch.quadrat_stats):
        p_date, p_time, cam_str, lens_str = exif_per_quadrat[qi]
        sh_arc.append(
            [
                s_cell(" "),
                s_cell(dataset_name),
                s_cell(" "),
                s_cell(qs.site_id or " "),
                s_cell(" "),
                s_cell(qs.site_id or " "),
                s_cell(qs.site_id or " "),
                s_cell(" "),
                f_cell(qs.gps_lat, decimals=6) if qs.gps_lat is not None else s_cell(" "),
                f_cell(qs.gps_lon, decimals=6) if qs.gps_lon is not None else s_cell(" "),
                s_cell(" "),
                s_cell(" "),
                s_cell(" "),
                s_cell(" "),
                s_cell(qs.transect_id or " "),
                s_cell(" "),
                s_cell(" "),
                f_cell(qs.depth_m, decimals=2) if qs.depth_m is not None else s_cell(" "),
                s_cell(qs.replicate or qs.quadrat_id),
                s_cell(" "),
                s_cell(" "),
                s_cell(p_date if p_date else " "),
                s_cell(p_time if p_time else " "),
                s_cell(" "),
                s_cell(cam_str if cam_str else " "),
                s_cell(lens_str if lens_str else " "),
                s_cell(analysis_date),
                s_cell("LibreQuad"),
                s_cell(qs.image_path or qs.quadrat_id),
            ]
        )

    # =========================================================================
    # SHEET 1 (Exported First): Data Summary (Executive Summary + QA/QC + Biodiversity)
    # =========================================================================
    sh_dat: list[list[WorkbookCell]] = []
    sh_calc_name = "Diversity_Calc"
    q_col_first = 2  # Column B
    q_col_last = 1 + max(1, k)

    # Unified vertical grid across ALL tables in Data Summary (zero blank spacer columns!)
    cnt_sum_col = q_col_last + 1  # POOLED_% / SUMS / POOLED
    pct_mean_col = cnt_mean_col = cnt_sum_col + 1  # MEAN
    pct_sd_col = cnt_sd_col = cnt_sum_col + 2  # STD. DEV.
    pct_se_col = cnt_se_col = cnt_sum_col + 3  # STD. ERROR
    pct_freq_col = cnt_sw_col = cnt_sum_col + 4  # FREQ_OCC_% / WITHIN-GROUP SW (H')
    pct_biotic_mean_col = cnt_simp_col = cnt_sum_col + 5  # MEAN_BIOTIC_% / WITHIN-GROUP SIMPSON (1-D)

    def _stamp_quadrat_headers(row_idx: int, style: str = "hdr-main") -> None:
        for qi, qs in enumerate(batch.quadrat_stats):
            _set_cell(sh_dat, row_idx, q_col_first + qi, s_cell(qs.quadrat_id, style))

    _set_cell(sh_dat, 1, 1, s_cell("Project:", "bold"))
    _set_cell(sh_dat, 1, 2, s_cell(dataset_name))
    _set_cell(sh_dat, 1, pct_se_col, s_cell("Analysis date:", "bold"))
    _set_cell(sh_dat, 1, pct_se_col + 1, s_cell(analysis_date))
    _set_cell(sh_dat, 2, 1, s_cell("Dataset name:", "bold"))
    _set_cell(sh_dat, 2, 2, s_cell(base))
    _set_cell(sh_dat, 2, pct_se_col, s_cell("Analysis by:", "bold"))
    _set_cell(sh_dat, 2, pct_se_col + 1, s_cell("LibreQuad"))
    _set_cell(sh_dat, 3, 1, s_cell("Location:", "bold"))
    _set_cell(sh_dat, 3, 2, s_cell(first_qs.site_id if first_qs else ""))
    _set_cell(sh_dat, 3, 3, s_cell("Lat:", "bold"))
    _set_cell(sh_dat, 3, 4, s_cell("Long:", "bold"))
    _set_cell(sh_dat, 3, pct_se_col, s_cell("Codefile:", "bold"))
    _set_cell(sh_dat, 3, pct_se_col + 1, s_cell(codefile_label))
    _set_cell(sh_dat, 4, 1, s_cell("File/sheetname:", "bold"))
    _set_cell(sh_dat, 4, 2, s_cell(f"{output_filename or base}:Data Summary"))

    # Rows 6..10: Per-quadrat effort & QA/QC (% Lost/Control TWS)
    _set_cell(sh_dat, 6, 1, s_cell("TRANSECT / QUADRAT NAME", "hdr-main"))
    _stamp_quadrat_headers(6, "hdr-main")
    _set_cell(sh_dat, 6, cnt_sum_col, s_cell("POOLED / SUM", "hdr-main"))
    _set_cell(sh_dat, 6, pct_mean_col, s_cell("MEAN", "hdr-main"))
    _set_cell(sh_dat, 6, pct_sd_col, s_cell("STD. DEV.", "hdr-main"))
    _set_cell(sh_dat, 6, pct_se_col, s_cell("STD. ERROR", "hdr-main"))

    _set_cell(sh_dat, 7, 1, s_cell("Number of frames", "bold"))
    _set_cell(sh_dat, 8, 1, s_cell("Total points", "bold"))
    _set_cell(sh_dat, 9, 1, s_cell("Total points (minus tape+wand+shadow)", "bold"))
    _set_cell(sh_dat, 10, 1, s_cell("% Lost/Control (TWS)", "hdr-tws"))

    q_tws_pcts: list[float] = []
    for qi, qs in enumerate(batch.quadrat_stats):
        qc = q_col_first + qi
        cov_r = 3 + qi
        tot_pts_q = len(per_q_points[qi])
        tws_lost_pct = ((tot_pts_q - qs.valid_bottom_points) * 100.0 / tot_pts_q) if tot_pts_q > 0 else 0.0
        q_tws_pcts.append(tws_lost_pct)
        _set_cell(sh_dat, 7, qc, i_cell(1))
        _set_cell(sh_dat, 8, qc, i_cell(tot_pts_q))
        _set_cell(
            sh_dat,
            9,
            qc,
            i_cell(qs.valid_bottom_points, formula=df_link(n_classified_col, cov_r, sh_cov_name)),
        )
        _set_cell(
            sh_dat,
            10,
            qc,
            f_cell(tws_lost_pct, "qaqc-tws", formula=df_tws_lost_pct(qc, 8, 9)),
        )

    pooled_tws_pct = ((pooled_all_pts - pooled_valid_pts) * 100.0 / pooled_all_pts) if pooled_all_pts > 0 else 0.0
    tws_mean = (sum(q_tws_pcts) / len(q_tws_pcts)) if q_tws_pcts else 0.0
    tws_sd = (
        math.sqrt(sum((v - tws_mean) ** 2 for v in q_tws_pcts) / (len(q_tws_pcts) - 1))
        if len(q_tws_pcts) > 1
        else 0.0
    )
    tws_se = (tws_sd / math.sqrt(len(q_tws_pcts))) if q_tws_pcts else 0.0
    if k > 0:
        _set_cell(sh_dat, 7, cnt_sum_col, i_cell(k, "total-int", formula=df_sum(q_col_first, 7, q_col_last, 7)))
        _set_cell(sh_dat, 8, cnt_sum_col, i_cell(pooled_all_pts, "total-int", formula=df_sum(q_col_first, 8, q_col_last, 8)))
        _set_cell(sh_dat, 9, cnt_sum_col, i_cell(pooled_valid_pts, "total-int", formula=df_sum(q_col_first, 9, q_col_last, 9)))
        _set_cell(sh_dat, 10, cnt_sum_col, f_cell(pooled_tws_pct, "qaqc-tws", formula=df_tws_lost_pct(cnt_sum_col, 8, 9)))
        _set_cell(sh_dat, 10, pct_mean_col, f_cell(tws_mean, formula=df_avg(q_col_first, 10, q_col_last, 10)))
        _set_cell(sh_dat, 10, pct_sd_col, f_cell(tws_sd, formula=df_stdev_safe(q_col_first, 10, q_col_last, 10)))
        _set_cell(sh_dat, 10, pct_se_col, f_cell(tws_se, formula=df_se_from_sd(pct_sd_col, 10, q_col_first, q_col_last)))

    # Section A: MAJOR CATEGORY (% Cover)
    cur_ds_row = 12
    _set_cell(sh_dat, cur_ds_row, 1, s_cell("MAJOR CATEGORY (% Cover)", "hdr-main"))
    _stamp_quadrat_headers(cur_ds_row, "hdr-main")
    _set_cell(sh_dat, cur_ds_row, cnt_sum_col, s_cell("POOLED_%", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_mean_col, s_cell("MEAN", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_sd_col, s_cell("STD. DEV.", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_se_col, s_cell("STD. ERROR", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_freq_col, s_cell("FREQ_OCC_%", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_biotic_mean_col, s_cell("MEAN_BIOTIC_%", "hdr-biotic"))
    cur_ds_row += 1

    major_summary_map = {m.code.upper(): m for m in batch.major_summaries}
    ds_non_excl_pct_rows: list[int] = []
    ds_major_pct_row: dict[str, int] = {}

    for g in majors:
        ds_major_pct_row[g.code.upper()] = cur_ds_row
        ms = major_summary_map.get(g.code.upper())
        lbl_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        _set_cell(sh_dat, cur_ds_row, 1, s_cell(f"{g.name.upper()} ({g.code.upper()})", lbl_st))
        cov_mc = cov_major_col[g.code.upper()]
        q_vals: list[float] = []
        for qi, qs in enumerate(batch.quadrat_stats):
            qc = q_col_first + qi
            mrow = next((r for r in qs.major_rows if r.code.upper() == g.code.upper()), None)
            val = (
                (mrow.pct_total_points if g.domain == EcologicalDomain.EXCLUDED else mrow.pct_valid_bottom)
                if mrow is not None
                else 0.0
            )
            q_vals.append(val)
            _set_cell(sh_dat, cur_ds_row, qc, f_cell(val, formula=df_link(cov_mc, 3 + qi, sh_cov_name)))

        mean_v = (sum(q_vals) / len(q_vals)) if q_vals else 0.0
        sd_v = (
            math.sqrt(sum((v - mean_v) ** 2 for v in q_vals) / (len(q_vals) - 1))
            if len(q_vals) > 1
            else 0.0
        )
        se_v = (sd_v / math.sqrt(len(q_vals))) if q_vals else 0.0
        if ms is not None and g.domain != EcologicalDomain.EXCLUDED:
            mean_v, sd_v, se_v = ms.mean_valid_pct, ms.sd_valid_pct, ms.se_valid_pct
        freq_v = (sum(1 for v in q_vals if v > 0) * 100.0 / len(q_vals)) if q_vals else 0.0

        _set_cell(
            sh_dat,
            cur_ds_row,
            pct_mean_col,
            f_cell(mean_v, formula=df_avg(q_col_first, cur_ds_row, q_col_last, cur_ds_row) if k > 0 else None),
        )
        _set_cell(
            sh_dat,
            cur_ds_row,
            pct_sd_col,
            f_cell(sd_v, formula=df_stdev_safe(q_col_first, cur_ds_row, q_col_last, cur_ds_row) if k > 0 else None),
        )
        _set_cell(
            sh_dat,
            cur_ds_row,
            pct_se_col,
            f_cell(se_v, formula=df_se_from_sd(pct_sd_col, cur_ds_row, q_col_first, q_col_last) if k > 0 else None),
        )
        _set_cell(
            sh_dat,
            cur_ds_row,
            pct_freq_col,
            f_cell(freq_v, formula=df_freq_occ_pct(cur_ds_row, q_col_first, q_col_last, hdr_row=6) if k > 0 else None),
        )
        if g.domain != EcologicalDomain.EXCLUDED:
            ds_non_excl_pct_rows.append(cur_ds_row)
        cur_ds_row += 1

    # Sum (excluding tape+shadow+wand)
    ds_major_sum_pct_row = cur_ds_row
    _set_cell(sh_dat, cur_ds_row, 1, s_cell("Sum (excluding tape+shadow+wand)", "total-lbl"))
    for qi, qs in enumerate(batch.quadrat_stats):
        qc = q_col_first + qi
        q_sum_val = qs.biotic_cover_valid_pct + qs.substrate_cover_valid_pct
        _set_cell(
            sh_dat,
            cur_ds_row,
            qc,
            f_cell(q_sum_val, "total-num", formula=df_sum_list([(qc, r) for r in ds_non_excl_pct_rows])),
        )
    _set_cell(
        sh_dat,
        cur_ds_row,
        cnt_sum_col,
        f_cell(
            100.0 if pooled_valid_pts > 0 else 0.0,
            "total-num",
            formula=df_sum_list([(cnt_sum_col, r) for r in ds_non_excl_pct_rows]),
        ),
    )
    _set_cell(
        sh_dat,
        cur_ds_row,
        pct_mean_col,
        f_cell(
            batch.mean_biotic_valid_pct + batch.mean_substrate_valid_pct,
            "total-num",
            formula=df_avg(q_col_first, cur_ds_row, q_col_last, cur_ds_row) if k > 0 else None,
        ),
    )
    cur_ds_row += 2

    # Section B: SUBCATEGORIES (% Cover)
    _set_cell(sh_dat, cur_ds_row, 1, s_cell("SUBCATEGORIES (% Cover)", "hdr-main"))
    _stamp_quadrat_headers(cur_ds_row, "hdr-main")
    _set_cell(sh_dat, cur_ds_row, cnt_sum_col, s_cell("POOLED_%", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_mean_col, s_cell("MEAN", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_sd_col, s_cell("STD. DEV.", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_se_col, s_cell("STD. ERROR", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_freq_col, s_cell("FREQ_OCC_%", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, pct_biotic_mean_col, s_cell("MEAN_BIOTIC_%", "hdr-biotic"))
    cur_ds_row += 1

    sub_summary_map = {s.code.upper(): s for s in batch.subcategory_summaries}
    ds_sub_pct_row: dict[str, int] = {}
    for g in majors:
        lbl_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        _set_cell(sh_dat, cur_ds_row, 1, s_cell(f"{g.name.upper()} ({g.code.upper()})", lbl_st))
        cur_ds_row += 1
        for sub in subs_by_major[g.code.upper()]:
            ds_sub_pct_row[sub.code.upper()] = cur_ds_row
            _set_cell(sh_dat, cur_ds_row, 1, s_cell(f"  {sub.name} ({sub.code.upper()})"))
            cov_sc = cov_sub_col[sub.code.upper()]
            q_vals = []
            for qi, qs in enumerate(batch.quadrat_stats):
                qc = q_col_first + qi
                srow = next((r for r in qs.subcategory_rows if r.code.upper() == sub.code.upper()), None)
                val = (
                    (srow.pct_total_points if g.domain == EcologicalDomain.EXCLUDED else srow.pct_valid_bottom)
                    if srow is not None
                    else 0.0
                )
                q_vals.append(val)
                _set_cell(sh_dat, cur_ds_row, qc, f_cell(val, formula=df_link(cov_sc, 3 + qi, sh_cov_name)))

            ss = sub_summary_map.get(sub.code.upper())
            mean_v = (sum(q_vals) / len(q_vals)) if q_vals else 0.0
            sd_v = (
                math.sqrt(sum((v - mean_v) ** 2 for v in q_vals) / (len(q_vals) - 1))
                if len(q_vals) > 1
                else 0.0
            )
            se_v = (sd_v / math.sqrt(len(q_vals))) if q_vals else 0.0
            if ss is not None and g.domain != EcologicalDomain.EXCLUDED:
                mean_v, sd_v, se_v = ss.mean_valid_pct, ss.sd_valid_pct, ss.se_valid_pct
            freq_v = (sum(1 for v in q_vals if v > 0) * 100.0 / len(q_vals)) if q_vals else 0.0

            _set_cell(
                sh_dat,
                cur_ds_row,
                pct_mean_col,
                f_cell(mean_v, formula=df_avg(q_col_first, cur_ds_row, q_col_last, cur_ds_row) if k > 0 else None),
            )
            _set_cell(
                sh_dat,
                cur_ds_row,
                pct_sd_col,
                f_cell(sd_v, formula=df_stdev_safe(q_col_first, cur_ds_row, q_col_last, cur_ds_row) if k > 0 else None),
            )
            _set_cell(
                sh_dat,
                cur_ds_row,
                pct_se_col,
                f_cell(se_v, formula=df_se_from_sd(pct_sd_col, cur_ds_row, q_col_first, q_col_last) if k > 0 else None),
            )
            _set_cell(
                sh_dat,
                cur_ds_row,
                pct_freq_col,
                f_cell(freq_v, formula=df_freq_occ_pct(cur_ds_row, q_col_first, q_col_last, hdr_row=6) if k > 0 else None),
            )
            cur_ds_row += 1

    cur_ds_row += 1

    # Section C: MAJOR CATEGORY (Point Counts) + Within-Group SW/Simpson
    _set_cell(sh_dat, cur_ds_row, 1, s_cell("MAJOR CATEGORY (Point Counts)", "hdr-main"))
    _stamp_quadrat_headers(cur_ds_row, "hdr-main")
    _set_cell(sh_dat, cur_ds_row, cnt_sum_col, s_cell("SUMS", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, cnt_mean_col, s_cell("MEAN", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, cnt_sd_col, s_cell("STD. DEV.", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, cnt_se_col, s_cell("STD. ERROR", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, cnt_sw_col, s_cell("WITHIN-GROUP SW (H')", "hdr-main"))
    _set_cell(sh_dat, cur_ds_row, cnt_simp_col, s_cell("WITHIN-GROUP SIMPSON (1-D)", "hdr-main"))
    cur_ds_row += 1

    ds_major_cnt_first_row = cur_ds_row
    ds_major_cnt_row: dict[str, int] = {}
    for g in majors:
        ds_major_cnt_row[g.code.upper()] = cur_ds_row
        cur_ds_row += 1
    ds_major_cnt_total_row = cur_ds_row
    ds_biotic_cnt_total_row = cur_ds_row + 1

    # Single unified Biotic Diversity Block (Per Quadrat + Pooled + Mean/SD/SE) below TOTAL BIOTIC POINTS
    div_hdr_row = ds_biotic_cnt_total_row + 2
    div_s_row = div_hdr_row + 1
    div_h_row = div_hdr_row + 2
    div_simp_row = div_hdr_row + 3
    div_q0_row = div_hdr_row + 4
    div_q1_row = div_hdr_row + 5
    div_q2_row = div_hdr_row + 6
    div_j_row = div_hdr_row + 7
    div_bp_row = div_hdr_row + 8
    div_mg_row = div_hdr_row + 9

    # Pre-compute Section D row numbers so all cross-references are exact and acyclic
    sec_d_hdr_row = div_mg_row + 2
    tmp_r = sec_d_hdr_row + 1
    ds_sub_grp_hdr_row: dict[str, int] = {}
    ds_sub_cnt_row: dict[str, int] = {}
    ds_sub_span: dict[str, tuple[int, int]] = {}
    biotic_subcategories_ordered: list[Subcategory] = []
    for g in majors:
        ds_sub_grp_hdr_row[g.code.upper()] = tmp_r
        tmp_r += 1
        r_s1 = tmp_r
        for sub in subs_by_major[g.code.upper()]:
            ds_sub_cnt_row[sub.code.upper()] = tmp_r
            if g.domain == EcologicalDomain.BIOTIC:
                biotic_subcategories_ordered.append(sub)
            tmp_r += 1
        r_s2 = tmp_r - 1
        if r_s2 >= r_s1:
            ds_sub_span[g.code.upper()] = (r_s1, r_s2)

    bio_sub_rows = [ds_sub_cnt_row[s.code.upper()] for s in biotic_subcategories_ordered]
    r_bio_first = min(bio_sub_rows) if bio_sub_rows else None
    r_bio_last = max(bio_sub_rows) if bio_sub_rows else None

    # Pre-compute Diversity_Calc sheet row spans for Shannon (-p*ln(p)) and Simpson (p^2) terms
    calc_sw_hdr_row = 3
    calc_sw_first = 4
    calc_sw_last = calc_sw_first + len(biotic_subcategories_ordered) - 1
    calc_simp_hdr_row = (calc_sw_last + 2) if biotic_subcategories_ordered else 5
    calc_simp_first = calc_simp_hdr_row + 1
    calc_simp_last = calc_simp_first + len(biotic_subcategories_ordered) - 1

    # Populate POOLED_% and MEAN_BIOTIC_% in Sections A & B now that count row positions are known
    biotic_major_pct_cells: list[tuple[int, int]] = []
    for g in majors:
        r_mpct = ds_major_pct_row[g.code.upper()]
        r_mcnt = ds_major_cnt_row[g.code.upper()]
        g_cnt_tot = pooled_major_cnt.get(g.code.upper(), 0)
        if g.domain == EcologicalDomain.EXCLUDED:
            p_pct_val = (g_cnt_tot * 100.0 / pooled_all_pts) if pooled_all_pts > 0 else 0.0
            p_pct_f = df_pct_of_denom(cnt_sum_col, r_mcnt, cnt_sum_col, 8)
        else:
            p_pct_val = (g_cnt_tot * 100.0 / pooled_valid_pts) if pooled_valid_pts > 0 else 0.0
            p_pct_f = df_pct_of_denom(cnt_sum_col, r_mcnt, cnt_sum_col, 9)
        _set_cell(sh_dat, r_mpct, cnt_sum_col, f_cell(p_pct_val, formula=p_pct_f))

        if g.domain == EcologicalDomain.BIOTIC:
            bio_pct_val = (g_cnt_tot * 100.0 / pooled_biotic_pts) if pooled_biotic_pts > 0 else 0.0
            _set_cell(
                sh_dat,
                r_mpct,
                pct_biotic_mean_col,
                f_cell(
                    bio_pct_val,
                    formula=df_pct_of_denom(cnt_sum_col, r_mcnt, cnt_sum_col, ds_biotic_cnt_total_row),
                ),
            )
            biotic_major_pct_cells.append((pct_biotic_mean_col, r_mpct))

        for sub in subs_by_major[g.code.upper()]:
            r_spct = ds_sub_pct_row[sub.code.upper()]
            r_scnt = ds_sub_cnt_row[sub.code.upper()]
            s_cnt_tot = pooled_sub_cnt.get(sub.code.upper(), 0)
            if g.domain == EcologicalDomain.EXCLUDED:
                sp_pct_val = (s_cnt_tot * 100.0 / pooled_all_pts) if pooled_all_pts > 0 else 0.0
                sp_pct_f = df_pct_of_denom(cnt_sum_col, r_scnt, cnt_sum_col, 8)
            else:
                sp_pct_val = (s_cnt_tot * 100.0 / pooled_valid_pts) if pooled_valid_pts > 0 else 0.0
                sp_pct_f = df_pct_of_denom(cnt_sum_col, r_scnt, cnt_sum_col, 9)
            _set_cell(sh_dat, r_spct, cnt_sum_col, f_cell(sp_pct_val, formula=sp_pct_f))

            if g.domain == EcologicalDomain.BIOTIC:
                sbio_pct_val = (s_cnt_tot * 100.0 / pooled_biotic_pts) if pooled_biotic_pts > 0 else 0.0
                _set_cell(
                    sh_dat,
                    r_spct,
                    pct_biotic_mean_col,
                    f_cell(
                        sbio_pct_val,
                        formula=df_pct_of_denom(cnt_sum_col, r_scnt, cnt_sum_col, ds_biotic_cnt_total_row),
                    ),
                )
    if biotic_major_pct_cells:
        _set_cell(
            sh_dat,
            ds_major_sum_pct_row,
            pct_biotic_mean_col,
            f_cell(
                100.0 if pooled_biotic_pts > 0 else 0.0,
                "total-num",
                formula=df_sum_list(biotic_major_pct_cells),
            ),
        )

    # Fill Section C rows
    ds_biotic_major_cnt_rows: list[int] = []
    for g in majors:
        r_mc = ds_major_cnt_row[g.code.upper()]
        if g.domain == EcologicalDomain.BIOTIC:
            ds_biotic_major_cnt_rows.append(r_mc)
        lbl_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        _set_cell(sh_dat, r_mc, 1, s_cell(f"{g.name.upper()} ({g.code.upper()})", lbl_st))
        q_cnts: list[float] = []
        for qi, qs in enumerate(batch.quadrat_stats):
            qc = q_col_first + qi
            img_r = 3 + qi
            mrow = next((r for r in qs.major_rows if r.code.upper() == g.code.upper()), None)
            c_val = mrow.count if mrow is not None else 0
            q_cnts.append(float(c_val))
            _set_cell(
                sh_dat,
                r_mc,
                qc,
                i_cell(
                    c_val,
                    formula=df_countif(maj_start_col, img_r, maj_end_col, img_r, g.code, sh_img_name),
                ),
            )

        tot_c = int(round(sum(q_cnts)))
        mean_c = (sum(q_cnts) / len(q_cnts)) if q_cnts else 0.0
        sd_c = (
            math.sqrt(sum((v - mean_c) ** 2 for v in q_cnts) / (len(q_cnts) - 1))
            if len(q_cnts) > 1
            else 0.0
        )
        se_c = (sd_c / math.sqrt(len(q_cnts))) if q_cnts else 0.0

        _set_cell(
            sh_dat,
            r_mc,
            cnt_sum_col,
            i_cell(tot_c, formula=df_sum(q_col_first, r_mc, q_col_last, r_mc) if k > 0 else None),
        )
        _set_cell(
            sh_dat,
            r_mc,
            cnt_mean_col,
            f_cell(mean_c, formula=df_avg(q_col_first, r_mc, q_col_last, r_mc) if k > 0 else None),
        )
        _set_cell(
            sh_dat,
            r_mc,
            cnt_sd_col,
            f_cell(sd_c, formula=df_stdev_safe(q_col_first, r_mc, q_col_last, r_mc) if k > 0 else None),
        )
        _set_cell(
            sh_dat,
            r_mc,
            cnt_se_col,
            f_cell(se_c, formula=df_se_from_sd(cnt_sd_col, r_mc, q_col_first, q_col_last) if k > 0 else None),
        )

        if g.domain == EcologicalDomain.BIOTIC:
            grp_hdr_r = ds_sub_grp_hdr_row[g.code.upper()]
            sub_cnts = [pooled_sub_cnt.get(s.code.upper(), 0) for s in subs_by_major[g.code.upper()]]
            gt = sum(sub_cnts)
            sw_v = (-sum((c / gt) * math.log(c / gt) for c in sub_cnts if c > 0)) if gt > 0 else 0.0
            simp_v = (1.0 - sum((c / gt) ** 2 for c in sub_cnts if c > 0)) if gt > 0 else 0.0
            _set_cell(sh_dat, r_mc, cnt_sw_col, f_cell(sw_v, "idx", formula=df_link(cnt_sw_col, grp_hdr_r), decimals=4))
            _set_cell(
                sh_dat,
                r_mc,
                cnt_simp_col,
                f_cell(simp_v, "idx", formula=df_link(cnt_simp_col, grp_hdr_r), decimals=4),
            )

    # TOTAL TRANSECT POINTS + TOTAL BIOTIC POINTS rows
    _set_cell(sh_dat, ds_major_cnt_total_row, 1, s_cell("TOTAL TRANSECT POINTS", "total-lbl"))
    for qi in range(k):
        qc = q_col_first + qi
        _set_cell(
            sh_dat,
            ds_major_cnt_total_row,
            qc,
            i_cell(
                len(per_q_points[qi]),
                "total-int",
                formula=df_sum(qc, ds_major_cnt_first_row, qc, ds_major_cnt_total_row - 1),
            ),
        )
    _set_cell(
        sh_dat,
        ds_major_cnt_total_row,
        cnt_sum_col,
        i_cell(
            pooled_all_pts,
            "total-int",
            formula=df_sum(cnt_sum_col, ds_major_cnt_first_row, cnt_sum_col, ds_major_cnt_total_row - 1),
        ),
    )

    _set_cell(sh_dat, ds_biotic_cnt_total_row, 1, s_cell("TOTAL BIOTIC POINTS (Living Community)", "hdr-biotic"))
    for qi, qs in enumerate(batch.quadrat_stats):
        qc = q_col_first + qi
        _set_cell(
            sh_dat,
            ds_biotic_cnt_total_row,
            qc,
            i_cell(
                qs.biotic_points,
                "total-int",
                formula=df_sum_list([(qc, r) for r in ds_biotic_major_cnt_rows]),
            ),
        )
    _set_cell(
        sh_dat,
        ds_biotic_cnt_total_row,
        cnt_sum_col,
        i_cell(
            pooled_biotic_pts,
            "total-int",
            formula=df_sum_list([(cnt_sum_col, r) for r in ds_biotic_major_cnt_rows]),
        ),
    )

    # Single Biotic Diversity Block (Per Quadrat + Pooled + Mean/SD/SE)
    _set_cell(sh_dat, div_hdr_row, 1, s_cell("BIOTIC DIVERSITY INDICES (Per Quadrat & Pooled)", "hdr-biotic"))
    _stamp_quadrat_headers(div_hdr_row, "hdr-biotic")
    _set_cell(sh_dat, div_hdr_row, cnt_sum_col, s_cell("POOLED", "hdr-biotic"))
    _set_cell(sh_dat, div_hdr_row, cnt_mean_col, s_cell("MEAN", "hdr-biotic"))
    _set_cell(sh_dat, div_hdr_row, cnt_sd_col, s_cell("STD. DEV.", "hdr-biotic"))
    _set_cell(sh_dat, div_hdr_row, cnt_se_col, s_cell("STD. ERROR", "hdr-biotic"))

    div_row_specs: list[tuple[int, str, bool]] = [
        (div_s_row, "Biotic Species Richness (S)", True),
        (div_h_row, "Shannon-Weaver Index (H')", False),
        (div_simp_row, "Simpson Diversity (1-D)", False),
        (div_q0_row, "Hill q0 (S)", True),
        (div_q1_row, "Hill q1 (exp(H'))", False),
        (div_q2_row, "Hill q2 (1/D)", False),
        (div_j_row, "Pielou Evenness (J')", False),
        (div_bp_row, "Berger-Parker Dominance (d)", False),
        (div_mg_row, "Margalef Richness (D_Mg)", False),
    ]
    for r_idx, lbl, _ in div_row_specs:
        _set_cell(sh_dat, r_idx, 1, s_cell(lbl, "bold"))

    # Pre-compute Python cached values for every quadrat and pooled transect
    per_q_bio_counts: list[list[int]] = []
    for qs in batch.quadrat_stats:
        sub_cnt_q = {r.code.upper(): r.count for r in qs.subcategory_rows}
        per_q_bio_counts.append([sub_cnt_q.get(s.code.upper(), 0) for s in biotic_subcategories_ordered])
    pooled_bio_counts = [pooled_sub_cnt.get(s.code.upper(), 0) for s in biotic_subcategories_ordered]

    per_q_indices = [_compute_biotic_indices(cnts) for cnts in per_q_bio_counts]
    pooled_indices = _compute_biotic_indices(pooled_bio_counts)

    def _fill_diversity_column(col_idx: int, vals: tuple[int, float, float, int, float, float, float, float, float]) -> None:
        s_v, h_v, simp_v, q0_v, q1_v, q2_v, j_v, bp_v, mg_v = vals
        if r_bio_first is not None and r_bio_last is not None and biotic_subcategories_ordered:
            f_s: DualFormula | None = df_countif(col_idx, r_bio_first, col_idx, r_bio_last, ">0")
            f_h: DualFormula | None = df_sum(col_idx, calc_sw_first, col_idx, calc_sw_last, sh_calc_name)
            f_simp: DualFormula | None = df_simpson_1_minus_d(
                col_idx, ds_biotic_cnt_total_row, col_idx, calc_simp_first, calc_simp_last, sq_sheet=sh_calc_name
            )
            f_q0: DualFormula | None = df_link(col_idx, div_s_row)
            f_q1: DualFormula | None = df_hill_q1(col_idx, div_s_row, col_idx, div_h_row)
            f_q2: DualFormula | None = df_hill_q2(col_idx, calc_simp_first, calc_simp_last, sheet=sh_calc_name)
            f_j: DualFormula | None = df_pielou_j(col_idx, div_s_row, col_idx, div_h_row)
            f_bp: DualFormula | None = df_berger_parker(col_idx, r_bio_first, r_bio_last, ds_biotic_cnt_total_row)
            f_mg: DualFormula | None = df_margalef(col_idx, div_s_row, col_idx, ds_biotic_cnt_total_row)
        else:
            f_s = f_h = f_simp = f_q0 = f_q1 = f_q2 = f_j = f_bp = f_mg = None

        _set_cell(sh_dat, div_s_row, col_idx, i_cell(s_v, "int", formula=f_s))
        _set_cell(sh_dat, div_h_row, col_idx, f_cell(h_v, "idx", formula=f_h, decimals=4))
        _set_cell(sh_dat, div_simp_row, col_idx, f_cell(simp_v, "idx", formula=f_simp, decimals=4))
        _set_cell(sh_dat, div_q0_row, col_idx, i_cell(q0_v, "int", formula=f_q0))
        _set_cell(sh_dat, div_q1_row, col_idx, f_cell(q1_v, "idx", formula=f_q1, decimals=4))
        _set_cell(sh_dat, div_q2_row, col_idx, f_cell(q2_v, "idx", formula=f_q2, decimals=4))
        _set_cell(sh_dat, div_j_row, col_idx, f_cell(j_v, "idx", formula=f_j, decimals=4))
        _set_cell(sh_dat, div_bp_row, col_idx, f_cell(bp_v, "idx", formula=f_bp, decimals=4))
        _set_cell(sh_dat, div_mg_row, col_idx, f_cell(mg_v, "idx", formula=f_mg, decimals=4))

    for qi in range(k):
        _fill_diversity_column(q_col_first + qi, per_q_indices[qi])
    _fill_diversity_column(cnt_sum_col, pooled_indices)

    for metric_idx, (r_idx, _, _) in enumerate(div_row_specs):
        q_metric_vals = [float(t[metric_idx]) for t in per_q_indices]
        m_v = (sum(q_metric_vals) / len(q_metric_vals)) if q_metric_vals else 0.0
        sd_v = (
            math.sqrt(sum((v - m_v) ** 2 for v in q_metric_vals) / (len(q_metric_vals) - 1))
            if len(q_metric_vals) > 1
            else 0.0
        )
        se_v = (sd_v / math.sqrt(len(q_metric_vals))) if q_metric_vals else 0.0
        _set_cell(
            sh_dat,
            r_idx,
            cnt_mean_col,
            f_cell(m_v, "idx", formula=df_avg(q_col_first, r_idx, q_col_last, r_idx) if k > 0 else None, decimals=4),
        )
        _set_cell(
            sh_dat,
            r_idx,
            cnt_sd_col,
            f_cell(sd_v, "idx", formula=df_stdev_safe(q_col_first, r_idx, q_col_last, r_idx) if k > 0 else None, decimals=4),
        )
        _set_cell(
            sh_dat,
            r_idx,
            cnt_se_col,
            f_cell(se_v, "idx", formula=df_se_from_sd(cnt_sd_col, r_idx, q_col_first, q_col_last) if k > 0 else None, decimals=4),
        )

    # Section D: SUBCATEGORIES (Point Counts)
    _set_cell(sh_dat, sec_d_hdr_row, 1, s_cell("SUBCATEGORIES (Point Counts)", "hdr-main"))
    _stamp_quadrat_headers(sec_d_hdr_row, "hdr-main")
    _set_cell(sh_dat, sec_d_hdr_row, cnt_sum_col, s_cell("SUMS", "hdr-main"))
    _set_cell(sh_dat, sec_d_hdr_row, cnt_mean_col, s_cell("MEAN", "hdr-main"))
    _set_cell(sh_dat, sec_d_hdr_row, cnt_sd_col, s_cell("STD. DEV.", "hdr-main"))
    _set_cell(sh_dat, sec_d_hdr_row, cnt_se_col, s_cell("STD. ERROR", "hdr-main"))
    _set_cell(sh_dat, sec_d_hdr_row, cnt_sw_col, s_cell("WITHIN-GROUP SW (H')", "hdr-main"))
    _set_cell(sh_dat, sec_d_hdr_row, cnt_simp_col, s_cell("WITHIN-GROUP SIMPSON (1-D)", "hdr-main"))

    for g in majors:
        gh_r = ds_sub_grp_hdr_row[g.code.upper()]
        r_mc = ds_major_cnt_row[g.code.upper()]
        lbl_st = (
            "hdr-biotic"
            if g.domain == EcologicalDomain.BIOTIC
            else ("hdr-sub" if g.domain == EcologicalDomain.SUBSTRATE else "hdr-tws")
        )
        _set_cell(sh_dat, gh_r, 1, s_cell(f"{g.name.upper()} ({g.code.upper()})", lbl_st))
        span = ds_sub_span.get(g.code.upper())
        if g.domain == EcologicalDomain.BIOTIC:
            if span is not None:
                r1_s, r2_s = span
                sub_cnts = [pooled_sub_cnt.get(s.code.upper(), 0) for s in subs_by_major[g.code.upper()]]
                gt = sum(sub_cnts)
                sw_v = (-sum((c / gt) * math.log(c / gt) for c in sub_cnts if c > 0)) if gt > 0 else 0.0
                simp_v = (1.0 - sum((c / gt) ** 2 for c in sub_cnts if c > 0)) if gt > 0 else 0.0
                _set_cell(sh_dat, gh_r, cnt_sw_col, f_cell(sw_v, "idx", formula=df_sum(cnt_sw_col, r1_s, cnt_sw_col, r2_s), decimals=4))
                _set_cell(
                    sh_dat,
                    gh_r,
                    cnt_simp_col,
                    f_cell(
                        simp_v,
                        "idx",
                        formula=df_simpson_1_minus_d(cnt_sum_col, r_mc, cnt_simp_col, r1_s, r2_s),
                        decimals=4,
                    ),
                )
            else:
                _set_cell(sh_dat, gh_r, cnt_sw_col, f_cell(0.0, "idx", decimals=4))
                _set_cell(sh_dat, gh_r, cnt_simp_col, f_cell(0.0, "idx", decimals=4))

        g_tot_c = pooled_major_cnt.get(g.code.upper(), 0)
        for sub in subs_by_major[g.code.upper()]:
            sr = ds_sub_cnt_row[sub.code.upper()]
            _set_cell(sh_dat, sr, 1, s_cell(f"  {sub.name} ({sub.code.upper()})"))
            q_cnts = []
            for qi, qs in enumerate(batch.quadrat_stats):
                qc = q_col_first + qi
                img_r = 3 + qi
                srow = next((r for r in qs.subcategory_rows if r.code.upper() == sub.code.upper()), None)
                c_val = srow.count if srow is not None else 0
                q_cnts.append(float(c_val))
                _set_cell(
                    sh_dat,
                    sr,
                    qc,
                    i_cell(
                        c_val,
                        formula=df_countif(sub_start_col, img_r, sub_end_col, img_r, sub.code, sh_img_name),
                    ),
                )

            tot_sc = int(round(sum(q_cnts)))
            mean_sc = (sum(q_cnts) / len(q_cnts)) if q_cnts else 0.0
            sd_sc = (
                math.sqrt(sum((v - mean_sc) ** 2 for v in q_cnts) / (len(q_cnts) - 1))
                if len(q_cnts) > 1
                else 0.0
            )
            se_sc = (sd_sc / math.sqrt(len(q_cnts))) if q_cnts else 0.0

            _set_cell(
                sh_dat,
                sr,
                cnt_sum_col,
                i_cell(tot_sc, formula=df_sum(q_col_first, sr, q_col_last, sr) if k > 0 else None),
            )
            _set_cell(
                sh_dat,
                sr,
                cnt_mean_col,
                f_cell(mean_sc, formula=df_avg(q_col_first, sr, q_col_last, sr) if k > 0 else None),
            )
            _set_cell(
                sh_dat,
                sr,
                cnt_sd_col,
                f_cell(sd_sc, formula=df_stdev_safe(q_col_first, sr, q_col_last, sr) if k > 0 else None),
            )
            _set_cell(
                sh_dat,
                sr,
                cnt_se_col,
                f_cell(se_sc, formula=df_se_from_sd(cnt_sd_col, sr, q_col_first, q_col_last) if k > 0 else None),
            )

            if g.domain == EcologicalDomain.BIOTIC:
                p_in_g = (tot_sc / g_tot_c) if (tot_sc > 0 and g_tot_c > 0) else 0.0
                sw_t = (-p_in_g * math.log(p_in_g)) if p_in_g > 0 else 0.0
                sq_t = (p_in_g * p_in_g) if p_in_g > 0 else 0.0
                _set_cell(
                    sh_dat,
                    sr,
                    cnt_sw_col,
                    f_cell(sw_t, "idx", formula=df_shannon_term(cnt_sum_col, sr, cnt_sum_col, r_mc), decimals=4),
                )
                _set_cell(
                    sh_dat,
                    sr,
                    cnt_simp_col,
                    f_cell(sq_t, "idx", formula=df_simpson_sq(cnt_sum_col, sr, cnt_sum_col, r_mc), decimals=4),
                )

    if notes:
        note_row = tmp_r + 1
        _set_cell(sh_dat, note_row, 1, s_cell("NOTES (occurring in transect)", "hdr-main"))
        _stamp_quadrat_headers(note_row, "hdr-main")
        _set_cell(sh_dat, note_row, cnt_sum_col, s_cell("SUMS", "hdr-main"))
        _set_cell(sh_dat, note_row, cnt_mean_col, s_cell("MEAN", "hdr-main"))
        _set_cell(sh_dat, note_row, cnt_sd_col, s_cell("STD. DEV.", "hdr-main"))
        _set_cell(sh_dat, note_row, cnt_se_col, s_cell("STD. ERROR", "hdr-main"))

    # =========================================================================
    # AUXILIARY SHEET: Diversity_Calc (Live -p_i*ln(p_i) & p_i^2 Worktable)
    # =========================================================================
    sh_calc: list[list[WorkbookCell]] = []
    _set_cell(
        sh_calc,
        1,
        1,
        s_cell("BIOTIC DIVERSITY AUXILIARY WORKTABLE (Live Terms Referenced by Data Summary)", "hdr-main"),
    )
    _set_cell(sh_calc, calc_sw_hdr_row, 1, s_cell("Shannon-Weaver Terms (-p_i * ln(p_i))", "hdr-biotic"))
    for qi, qs in enumerate(batch.quadrat_stats):
        _set_cell(sh_calc, calc_sw_hdr_row, q_col_first + qi, s_cell(qs.quadrat_id, "hdr-biotic"))
    _set_cell(sh_calc, calc_sw_hdr_row, cnt_sum_col, s_cell("POOLED", "hdr-biotic"))

    for s_idx, sub in enumerate(biotic_subcategories_ordered):
        r_sp = calc_sw_first + s_idx
        sr_cnt = ds_sub_cnt_row[sub.code.upper()]
        _set_cell(sh_calc, r_sp, 1, s_cell(f"{sub.name} ({sub.code.upper()})"))
        for qi, qs in enumerate(batch.quadrat_stats):
            qc = q_col_first + qi
            sc_q = per_q_bio_counts[qi][s_idx]
            p_q = (sc_q / qs.biotic_points) if (sc_q > 0 and qs.biotic_points > 0) else 0.0
            term_q = (-p_q * math.log(p_q)) if p_q > 0 else 0.0
            _set_cell(
                sh_calc,
                r_sp,
                qc,
                f_cell(
                    term_q,
                    "idx",
                    formula=df_shannon_term(qc, sr_cnt, qc, ds_biotic_cnt_total_row, sheet=sh_dat_name),
                    decimals=4,
                ),
            )
        sc_tot = pooled_bio_counts[s_idx]
        p_bio = (sc_tot / pooled_biotic_pts) if (sc_tot > 0 and pooled_biotic_pts > 0) else 0.0
        term_v = (-p_bio * math.log(p_bio)) if p_bio > 0 else 0.0
        _set_cell(
            sh_calc,
            r_sp,
            cnt_sum_col,
            f_cell(
                term_v,
                "idx",
                formula=df_shannon_term(cnt_sum_col, sr_cnt, cnt_sum_col, ds_biotic_cnt_total_row, sheet=sh_dat_name),
                decimals=4,
            ),
        )

    _set_cell(sh_calc, calc_simp_hdr_row, 1, s_cell("Simpson Terms (p_i^2)", "hdr-biotic"))
    for qi, qs in enumerate(batch.quadrat_stats):
        _set_cell(sh_calc, calc_simp_hdr_row, q_col_first + qi, s_cell(qs.quadrat_id, "hdr-biotic"))
    _set_cell(sh_calc, calc_simp_hdr_row, cnt_sum_col, s_cell("POOLED", "hdr-biotic"))

    for s_idx, sub in enumerate(biotic_subcategories_ordered):
        r_sp = calc_simp_first + s_idx
        sr_cnt = ds_sub_cnt_row[sub.code.upper()]
        _set_cell(sh_calc, r_sp, 1, s_cell(f"{sub.name} ({sub.code.upper()})"))
        for qi, qs in enumerate(batch.quadrat_stats):
            qc = q_col_first + qi
            sc_q = per_q_bio_counts[qi][s_idx]
            p_q = (sc_q / qs.biotic_points) if (sc_q > 0 and qs.biotic_points > 0) else 0.0
            sq_q = (p_q * p_q) if p_q > 0 else 0.0
            _set_cell(
                sh_calc,
                r_sp,
                qc,
                f_cell(
                    sq_q,
                    "idx",
                    formula=df_simpson_sq(qc, sr_cnt, qc, ds_biotic_cnt_total_row, sheet=sh_dat_name),
                    decimals=4,
                ),
            )
        sc_tot = pooled_bio_counts[s_idx]
        p_bio = (sc_tot / pooled_biotic_pts) if (sc_tot > 0 and pooled_biotic_pts > 0) else 0.0
        sq_v = (p_bio * p_bio) if p_bio > 0 else 0.0
        _set_cell(
            sh_calc,
            r_sp,
            cnt_sum_col,
            f_cell(
                sq_v,
                "idx",
                formula=df_simpson_sq(cnt_sum_col, sr_cnt, cnt_sum_col, ds_biotic_cnt_total_row, sheet=sh_dat_name),
                decimals=4,
            ),
        )

    # =========================================================================
    # SHEET 2: Tidy_Data (Long-format Image x Code table for R / tidyverse)
    # =========================================================================
    tidy_headers = [
        "Project",
        "Transect",
        "Quad",
        "Image",
        "Domain",
        "Major_Category",
        "Subcategory_Code",
        "Subcategory_Name",
        "Points",
        "Total_Valid_Points",
        "Total_Biotic_Points",
        "Cover_Effective_%",
        "Cover_Biotic_%",
    ]
    sh_tidy: list[list[WorkbookCell]] = [[s_cell(h, "hdr-main") for h in tidy_headers]]
    for qi, qs in enumerate(batch.quadrat_stats):
        qc = q_col_first + qi
        photo_name = (
            qs.image_path.replace("\\", "/").rstrip("/").split("/")[-1]
            if qs.image_path
            else f"{qs.quadrat_id}.jpg"
        )
        sub_cnt_q = {r.code.upper(): r.count for r in qs.subcategory_rows}
        transect_val = qs.transect_id or base
        quad_val = qs.replicate or qs.quadrat_id
        for g in majors:
            dom_str = g.domain.value.upper()
            for sub in subs_by_major[g.code.upper()]:
                t_row = len(sh_tidy) + 1
                sr_cnt = ds_sub_cnt_row[sub.code.upper()]
                pts_val = sub_cnt_q.get(sub.code.upper(), 0)
                eff_pct = (
                    0.0
                    if g.domain == EcologicalDomain.EXCLUDED
                    else ((pts_val * 100.0 / qs.valid_bottom_points) if qs.valid_bottom_points > 0 else 0.0)
                )
                bio_pct = (
                    ((pts_val * 100.0 / qs.biotic_points) if qs.biotic_points > 0 else 0.0)
                    if g.domain == EcologicalDomain.BIOTIC
                    else 0.0
                )
                sh_tidy.append(
                    [
                        s_cell(dataset_name),
                        s_cell(transect_val),
                        s_cell(quad_val),
                        s_cell(photo_name),
                        s_cell(dom_str),
                        s_cell(g.code),
                        s_cell(sub.code),
                        s_cell(sub.name),
                        i_cell(pts_val, formula=df_link(qc, sr_cnt, sh_dat_name)),
                        i_cell(qs.valid_bottom_points, formula=df_link(qc, 9, sh_dat_name)),
                        i_cell(qs.biotic_points, formula=df_link(qc, ds_biotic_cnt_total_row, sh_dat_name)),
                        f_cell(eff_pct, formula=df_tidy_cover_effective(t_row)),
                        f_cell(bio_pct, formula=df_tidy_cover_biotic(t_row)),
                    ]
                )

    # =========================================================================
    # SHEET 8: Codefile_Dict (Self-contained taxonomy dictionary)
    # =========================================================================
    sh_dict: list[list[WorkbookCell]] = [
        [
            s_cell("Code", "hdr-main"),
            s_cell("Full_Name", "hdr-main"),
            s_cell("Major_Category", "hdr-main"),
            s_cell("Domain", "hdr-main"),
            s_cell("Color_Hex", "hdr-main"),
        ]
    ]
    for g in majors:
        dom_str = g.domain.value.upper()
        for sub in subs_by_major[g.code.upper()]:
            color_hex = sub.color_hex or g.color_hex or ""
            sh_dict.append(
                [
                    s_cell(sub.code),
                    s_cell(sub.name),
                    s_cell(g.code),
                    s_cell(dom_str),
                    s_cell(color_hex),
                ]
            )

    # Logical reader-first sheet order: Summary -> Tidy R -> %Cover -> CPCe Chart -> Raw/Archive -> Dict -> Aux Calc
    sheets: list[tuple[str, list[list[WorkbookCell]]]] = [
        (sh_dat_name, sh_dat),
        ("Tidy_Data", sh_tidy),
        (sh_cov_name, sh_cov),
        (sh_sum_name, sh_sum),
        (sh_img_name, sh_img),
        (sh_raw_name, sh_raw),
        (sh_arc_name, sh_arc),
        ("Codefile_Dict", sh_dict),
        (sh_calc_name, sh_calc),
    ]

    # Optional 7th sheet when planar/linear shapes exist so geometric measurements are preserved too
    if batch.shape_summaries:
        sh_shp: list[list[WorkbookCell]] = [
            [
                s_cell("Code", "hdr-main"),
                s_cell("Category / Species", "hdr-main"),
                s_cell("Domain", "hdr-main"),
                s_cell("N Area Shapes", "hdr-main"),
                s_cell("Total Area (cm²)", "hdr-main"),
                s_cell("Mean Area (cm²)", "hdr-main"),
                s_cell("Total Perimeter (cm)", "hdr-main"),
                s_cell("N Lines", "hdr-main"),
                s_cell("Total Length (cm)", "hdr-main"),
                s_cell("Mean Length (cm)", "hdr-main"),
            ]
        ]
        for sr in batch.shape_summaries:
            sh_shp.append(
                [
                    s_cell(sr.code),
                    s_cell(sr.name),
                    s_cell(sr.domain.value.upper()),
                    i_cell(sr.area_shape_count),
                    f_cell(sr.total_area_cm2),
                    f_cell(sr.mean_area_cm2),
                    f_cell(sr.total_perimeter_cm),
                    i_cell(sr.line_shape_count),
                    f_cell(sr.total_length_cm),
                    f_cell(sr.mean_length_cm),
                ]
            )
        sheets.append(("Areas_y_Longitudes", sh_shp))

    return sheets


# ---------------------------------------------------------------------------
# OpenXML (.xlsx) Serializer with Styles, Column Widths, and Live Formulas
# ---------------------------------------------------------------------------

_XLSX_STYLE_INDEX: dict[str, int] = {
    "default": 0,
    "num": 1,
    "idx": 2,
    "int": 3,
    "bold": 4,
    "hdr-main": 5,
    "hdr-biotic": 6,
    "hdr-sub": 7,
    "hdr-tws": 8,
    "total-lbl": 9,
    "total-num": 10,
    "total-int": 11,
    "qaqc-tws": 1,
}


def _build_xlsx_styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="2">'
        '<numFmt numFmtId="164" formatCode="0.00"/>'
        '<numFmt numFmtId="165" formatCode="0.0000"/>'
        "</numFmts>"
        '<fonts count="3">'
        '<font><sz val="10"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="7">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF1D3557"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF2D6A4F"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF8D6E63"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF5C677D"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFE9ECEF"/></patternFill></fill>'
        "</fills>"
        '<borders count="2">'
        "<border><left/><right/><top/><bottom/><diagonal/></border>"
        '<border>'
        '<top style="thin"><color rgb="FFADB5BD"/></top>'
        '<bottom style="thin"><color rgb="FFADB5BD"/></bottom>'
        "<left/><right/><diagonal/>"
        "</border>"
        "</borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="12">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'  # 0: default
        '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="right"/></xf>'  # 1: num (0.00)
        '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="right"/></xf>'  # 2: idx (0.0000)
        '<xf numFmtId="1" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="right"/></xf>'  # 3: int (0)
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'  # 4: bold
        '<xf numFmtId="0" fontId="2" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'  # 5: hdr-main
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'  # 6: hdr-biotic
        '<xf numFmtId="0" fontId="2" fillId="4" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'  # 7: hdr-sub
        '<xf numFmtId="0" fontId="2" fillId="5" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'  # 8: hdr-tws
        '<xf numFmtId="0" fontId="1" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'  # 9: total-lbl
        '<xf numFmtId="164" fontId="1" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right"/></xf>'  # 10: total-num
        '<xf numFmtId="1" fontId="1" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right"/></xf>'  # 11: total-int
        "</cellXfs>"
        '<dxfs count="2">'
        '<dxf><font><b/><color rgb="FF856404"/></font>'
        '<fill><patternFill patternType="solid"><bgColor rgb="FFFFF3CD"/></patternFill></fill></dxf>'
        '<dxf><font><b/><color rgb="FF721C24"/></font>'
        '<fill><patternFill patternType="solid"><bgColor rgb="FFF8D7DA"/></patternFill></fill></dxf>'
        "</dxfs>"
        "</styleSheet>"
    )


def _sheet_view_config(sheet_name: str) -> tuple[tuple[int, int] | None, bool]:
    """Return `(freeze_xy, enable_autofilter)` for a given workbook sheet name."""
    if sheet_name == "Data Summary":
        return (1, 6), False
    if sheet_name in ("Tidy_Data", "Codefile_Dict", "Areas_y_Longitudes") or sheet_name.endswith("_raw"):
        return (0, 1), True
    if sheet_name.endswith("_archive"):
        return (0, 1), False
    return None, False


def _render_xlsx_worksheet(
    rows: list[list[WorkbookCell]],
    *,
    sheet_name: str = "",
    tab_selected: bool = False,
) -> str:
    max_cols = max((len(r) for r in rows), default=1)
    col_max_len = [0] * max_cols
    for row in rows[:200]:
        for c_idx, cell in enumerate(row):
            if cell.value is None or isinstance(cell.value, bool):
                continue
            if isinstance(cell.value, (int, float)):
                s_len = len(f"{int(round(float(cell.value)))}" if cell.decimals == 0 else f"{float(cell.value):.{cell.decimals}f}")
            else:
                s_len = len(str(cell.value))
            if s_len > col_max_len[c_idx]:
                col_max_len[c_idx] = s_len

    freeze_xy, enable_autofilter = _sheet_view_config(sheet_name)
    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    ]

    if freeze_xy is not None or tab_selected:
        sel_attr = ' tabSelected="1"' if tab_selected else ""
        if freeze_xy is not None:
            fx, fy = freeze_xy
            top_left = f"{col_letter(fx + 1)}{fy + 1}"
            pane_attrs = []
            if fx > 0:
                pane_attrs.append(f'xSplit="{fx}"')
            if fy > 0:
                pane_attrs.append(f'ySplit="{fy}"')
            active_pane = "bottomRight" if (fx > 0 and fy > 0) else ("bottomLeft" if fy > 0 else "topRight")
            pane_xml = (
                f'<pane {" ".join(pane_attrs)} topLeftCell="{top_left}" '
                f'activePane="{active_pane}" state="frozen"/>'
            )
            parts.append(f'<sheetViews><sheetView{sel_attr} workbookViewId="0">{pane_xml}</sheetView></sheetViews>')
        else:
            parts.append(f'<sheetViews><sheetView{sel_attr} workbookViewId="0"/></sheetViews>')

    parts.append("<cols>")
    for c_idx, max_l in enumerate(col_max_len, start=1):
        width = max(12, min(42, max_l + 3))
        parts.append(f'<col min="{c_idx}" max="{c_idx}" width="{width}" customWidth="1"/>')
    parts.append("</cols><sheetData>")

    qaqc_rows_cols: dict[int, list[int]] = {}
    for r_idx, row in enumerate(rows, start=1):
        if not row or all(c.value is None and c.formula is None for c in row):
            continue
        parts.append(f'<row r="{r_idx}">')
        for c_idx, cell in enumerate(row, start=1):
            if cell.value is None and cell.formula is None and cell.style == "default":
                continue
            if cell.style == "qaqc-tws":
                qaqc_rows_cols.setdefault(r_idx, []).append(c_idx)
            ref = f"{col_letter(c_idx)}{r_idx}"
            s_idx = _XLSX_STYLE_INDEX.get(cell.style, 0)
            s_attr = f' s="{s_idx}"' if s_idx > 0 else ""

            f_xml = f"<f>{xml_escape(cell.formula.excel)}</f>" if cell.formula is not None else ""
            if cell.value is None:
                parts.append(f'<c r="{ref}"{s_attr}>{f_xml}</c>' if f_xml else f'<c r="{ref}"{s_attr}/>')
            elif isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool) and math.isfinite(float(cell.value)):
                v_str = str(int(cell.value)) if cell.decimals == 0 and isinstance(cell.value, int) else f"{float(cell.value):.10g}"
                parts.append(f'<c r="{ref}"{s_attr}>{f_xml}<v>{v_str}</v></c>')
            else:
                txt = xml_escape(str(cell.value))
                if f_xml:
                    parts.append(f'<c r="{ref}"{s_attr} t="str">{f_xml}<v>{txt}</v></c>')
                else:
                    parts.append(f'<c r="{ref}"{s_attr} t="inlineStr"><is><t xml:space="preserve">{txt}</t></is></c>')
        parts.append("</row>")

    parts.append("</sheetData>")
    if enable_autofilter and rows and max_cols >= 1:
        parts.append(f'<autoFilter ref="A1:{col_letter(max_cols)}{len(rows)}"/>')
    for r_idx, cols in qaqc_rows_cols.items():
        if not cols:
            continue
        sqref = f"{col_letter(min(cols))}{r_idx}:{col_letter(max(cols))}{r_idx}"
        parts.append(
            f'<conditionalFormatting sqref="{sqref}">'
            '<cfRule type="cellIs" dxfId="1" priority="1" operator="greaterThan" stopIfTrue="1">'
            "<formula>20</formula>"
            "</cfRule>"
            '<cfRule type="cellIs" dxfId="0" priority="2" operator="greaterThan">'
            "<formula>10</formula>"
            "</cfRule>"
            "</conditionalFormatting>"
        )
    parts.append("</worksheet>")
    return "".join(parts)


def write_cpce_xlsx(
    batch: BatchStats,
    output_path: str | Path,
    *,
    annotations: Sequence[QuadratAnnotation] | None = None,
    catalog: TaxonomyCatalog | None = None,
    dataset_name: str | None = None,
) -> Path:
    """Write a 6-sheet CPCe-layout OpenXML (`.xlsx`) workbook with live Excel formulas and biotic-only diversity."""
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    ds_name = dataset_name or out.stem or "LibreQuad"

    sheets = build_cpce_workbook_sheets(
        batch,
        annotations=annotations,
        catalog=catalog,
        dataset_name=ds_name,
        output_filename=out.name,
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        + "".join(
            f'<sheet name="{xml_escape(name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _) in enumerate(sheets, start=1)
        )
        + "</sheets>"
        '<calcPr calcId="191029" fullCalcOnLoad="1"/>'
        "</workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        + f'<Relationship Id="rId{len(sheets) + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        + "</Relationships>"
    )

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("xl/workbook.xml", wb_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels.encode("utf-8"))
        zf.writestr("xl/styles.xml", _build_xlsx_styles_xml().encode("utf-8"))
        for i, (s_name, rows) in enumerate(sheets, start=1):
            zf.writestr(
                f"xl/worksheets/sheet{i}.xml",
                _render_xlsx_worksheet(rows, sheet_name=s_name, tab_selected=(i == 1)).encode("utf-8"),
            )

    return out


# ---------------------------------------------------------------------------
# OASIS OpenDocument (.ods) Adapter for the 6-Sheet CPCe Layout
# ---------------------------------------------------------------------------

_ODS_STYLE_MAP: dict[str, str] = {
    "default": "ce-default",
    "num": "ce-num",
    "idx": "ce-idx",
    "int": "ce-int",
    "bold": "ce-total-lbl",
    "hdr-main": "ce-hdr-main",
    "hdr-biotic": "ce-hdr-biotic",
    "hdr-sub": "ce-hdr-sub",
    "hdr-tws": "ce-hdr-tws",
    "total-lbl": "ce-total-lbl",
    "total-num": "ce-total-num",
    "total-int": "ce-total-int",
    "qaqc-tws": "ce-qaqc-tws",
}


def write_cpce_ods(
    batch: BatchStats,
    output_path: str | Path,
    *,
    annotations: Sequence[QuadratAnnotation] | None = None,
    catalog: TaxonomyCatalog | None = None,
    dataset_name: str | None = None,
) -> Path:
    """Write a 6-sheet CPCe-layout OASIS OpenDocument (`.ods`) workbook with live OpenFormula (`of:=`) formulas."""
    from librequad.core.exporters.ods_exporter import (
        OdsCell,
        _build_content_xml,
        _build_manifest_xml,
        _build_settings_xml,
        _build_styles_xml,
    )

    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    ds_name = dataset_name or out.stem or "LibreQuad"

    wb_sheets = build_cpce_workbook_sheets(
        batch,
        annotations=annotations,
        catalog=catalog,
        dataset_name=ds_name,
        output_filename=out.name,
    )

    ods_sheets: list[tuple[str, list[list[OdsCell]]]] = []
    freeze_map: dict[str, tuple[int, int]] = {}
    autofilter_sheets: list[str] = []
    for s_name, rows in wb_sheets:
        freeze_xy, enable_af = _sheet_view_config(s_name)
        if freeze_xy is not None:
            freeze_map[s_name] = freeze_xy
        if enable_af:
            autofilter_sheets.append(s_name)
        converted_rows: list[list[OdsCell]] = []
        for row in rows:
            converted_rows.append(
                [
                    OdsCell(
                        value=c.value,
                        style=_ODS_STYLE_MAP.get(c.style, "ce-default"),
                        formula=c.formula.ods if c.formula is not None else None,
                        decimals=c.decimals,
                    )
                    for c in row
                ]
            )
        ods_sheets.append((s_name, converted_rows))

    with zipfile.ZipFile(out, "w") as zf:
        zinfo = zipfile.ZipInfo("mimetype")
        zinfo.compress_type = zipfile.ZIP_STORED
        zf.writestr(zinfo, b"application/vnd.oasis.opendocument.spreadsheet")
        zf.writestr(
            "META-INF/manifest.xml",
            _build_manifest_xml(include_settings=True).encode("utf-8"),
            zipfile.ZIP_DEFLATED,
        )
        zf.writestr("styles.xml", _build_styles_xml().encode("utf-8"), zipfile.ZIP_DEFLATED)
        zf.writestr(
            "settings.xml",
            _build_settings_xml(freeze_map, active_sheet="Data Summary").encode("utf-8"),
            zipfile.ZIP_DEFLATED,
        )
        zf.writestr(
            "content.xml",
            _build_content_xml(ods_sheets, autofilter_sheets=autofilter_sheets).encode("utf-8"),
            zipfile.ZIP_DEFLATED,
        )

    return out
