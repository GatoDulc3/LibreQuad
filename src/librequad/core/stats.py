"""3-Domain ecological statistics engine for single photoquadrats and multi-quadrat batches."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from pathlib import Path

from librequad.core.geometry import recompute_all_shape_metrics
from librequad.core.models import (
    EcologicalDomain,
    QuadratAnnotation,
    ShapeType,
    TaxonomyCatalog,
)


@dataclass(slots=True)
class CategoryCoverRow:
    """Point-count and percentage breakdown for a single subcategory or major group."""

    code: str
    name: str
    major_code: str
    domain: EcologicalDomain
    count: int
    pct_valid_bottom: float  # n_i / (N_biotic + N_substrate) * 100 (0.0 for EXCLUDED)
    pct_biotic_only: float  # n_i / N_biotic * 100 (0.0 for SUBSTRATE and EXCLUDED)
    pct_total_points: float  # n_i / N_total * 100


@dataclass(slots=True)
class ShapeMetricSummaryRow:
    """Aggregated planar area (cm²) and linear length (cm) metrics per category."""

    code: str
    name: str
    domain: EcologicalDomain
    area_shape_count: int = 0
    total_area_cm2: float = 0.0
    mean_area_cm2: float = 0.0
    total_perimeter_cm: float = 0.0
    line_shape_count: int = 0
    total_length_cm: float = 0.0
    mean_length_cm: float = 0.0


@dataclass
class QuadratStats:
    """Complete 3-domain statistical summary for one photoquadrat."""

    quadrat_id: str
    image_path: str
    site_id: str
    transect_id: str
    replicate: str
    permanent_plot_id: str
    campaign_timepoint: str
    datetime: str
    gps_lat: float | None
    gps_lon: float | None
    depth_m: float | None

    total_points: int
    assigned_points: int
    unassigned_points: int
    biotic_points: int
    substrate_points: int
    excluded_tws_points: int
    valid_bottom_points: int  # biotic_points + substrate_points
    live_coral_points: int

    biotic_cover_valid_pct: float
    substrate_cover_valid_pct: float
    live_coral_cover_valid_pct: float
    excluded_tws_total_pct: float
    unassigned_total_pct: float
    tws_quality_warning: bool

    # Biodiversity indices computed strictly over BIOTIC subcategories (n_i > 0)
    richness_s: int
    shannon_ln: float
    shannon_log2: float
    shannon_log10: float
    simpson_1_minus_d: float
    simpson_dominance_d: float
    pielou_j: float | None
    hill_q1: float = 0.0
    hill_q2: float = 0.0
    berger_parker_d: float = 0.0
    margalef_dmg: float = 0.0

    major_rows: list[CategoryCoverRow] = field(default_factory=list)
    subcategory_rows: list[CategoryCoverRow] = field(default_factory=list)
    shape_rows: list[ShapeMetricSummaryRow] = field(default_factory=list)


@dataclass(slots=True)
class BatchCategorySummary:
    """Across-quadrat Mean, SD, SE, frequency of occurrence, and pooled counts for a category or major group."""

    code: str
    name: str
    major_code: str
    domain: EcologicalDomain
    total_count: int
    mean_valid_pct: float
    sd_valid_pct: float
    se_valid_pct: float
    mean_biotic_pct: float
    pooled_valid_pct: float
    freq_occ_pct: float = 0.0


@dataclass
class BatchStats:
    """Aggregated ecological summary across K photoquadrats (transect / site / campaign)."""

    quadrat_count: int
    quadrat_stats: list[QuadratStats]

    mean_biotic_valid_pct: float
    sd_biotic_valid_pct: float
    se_biotic_valid_pct: float

    mean_substrate_valid_pct: float
    sd_substrate_valid_pct: float
    se_substrate_valid_pct: float

    mean_live_coral_valid_pct: float
    sd_live_coral_valid_pct: float
    se_live_coral_valid_pct: float

    mean_tws_total_pct: float

    mean_richness_s: float
    sd_richness_s: float
    mean_shannon_ln: float
    sd_shannon_ln: float
    mean_simpson_1_minus_d: float
    sd_simpson_1_minus_d: float
    mean_pielou_j: float | None

    # Pooled community biodiversity across all biotic points in the batch
    pooled_richness_s: int
    pooled_shannon_ln: float
    pooled_simpson_1_minus_d: float
    pooled_pielou_j: float | None

    mean_hill_q1: float = 0.0
    sd_hill_q1: float = 0.0
    mean_hill_q2: float = 0.0
    sd_hill_q2: float = 0.0
    mean_berger_parker_d: float = 0.0
    sd_berger_parker_d: float = 0.0
    mean_margalef_dmg: float = 0.0
    sd_margalef_dmg: float = 0.0

    pooled_hill_q1: float = 0.0
    pooled_hill_q2: float = 0.0
    pooled_berger_parker_d: float = 0.0
    pooled_margalef_dmg: float = 0.0

    major_summaries: list[BatchCategorySummary] = field(default_factory=list)
    subcategory_summaries: list[BatchCategorySummary] = field(default_factory=list)
    shape_summaries: list[ShapeMetricSummaryRow] = field(default_factory=list)


def compute_biodiversity_indices(
    biotic_counts: list[int],
) -> tuple[int, float, float, float, float, float, float | None]:
    """Compute `(richness_S, H_ln, H_log2, H_log10, simpson_1_minus_D, simpson_D, pielou_J)` strictly on positive biotic counts."""
    positive = [c for c in biotic_counts if c > 0]
    n_biotic = sum(positive)
    richness = len(positive)
    if n_biotic == 0 or richness == 0:
        return 0, 0.0, 0.0, 0.0, 0.0, 0.0, None

    h_ln = 0.0
    h_log2 = 0.0
    h_log10 = 0.0
    dom_d = 0.0
    for c in positive:
        p = c / n_biotic
        h_ln -= p * math.log(p)
        h_log2 -= p * math.log2(p)
        h_log10 -= p * math.log10(p)
        dom_d += p * p

    simpson_div = 1.0 - dom_d
    pielou_j: float | None = (h_ln / math.log(richness)) if richness > 1 else None
    return richness, h_ln, h_log2, h_log10, simpson_div, dom_d, pielou_j


def compute_extended_biodiversity_indices(
    biotic_counts: list[int],
) -> tuple[float, float, float, float]:
    """Compute `(hill_q1, hill_q2, berger_parker_d, margalef_dmg)` strictly on positive biotic counts."""
    positive = [int(c) for c in biotic_counts if c > 0]
    n_biotic = sum(positive)
    richness = len(positive)
    if n_biotic <= 0 or richness == 0:
        return 0.0, 0.0, 0.0, 0.0
    probs = [c / n_biotic for c in positive]
    h_ln = -sum(p * math.log(p) for p in probs)
    sum_sq = sum(p * p for p in probs)
    hill_q1 = math.exp(h_ln)
    hill_q2 = (1.0 / sum_sq) if sum_sq > 0 else 0.0
    berger_parker_d = max(positive) / n_biotic
    margalef_dmg = ((richness - 1) / math.log(n_biotic)) if (richness > 1 and n_biotic > 1) else 0.0
    return hill_q1, hill_q2, berger_parker_d, margalef_dmg


def _mean_sd_se(values: list[float]) -> tuple[float, float, float]:
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0
    mean = sum(values) / n
    if n == 1:
        return mean, 0.0, 0.0
    variance = sum((v - mean) ** 2 for v in values) / (n - 1)
    sd = math.sqrt(max(0.0, variance))
    se = sd / math.sqrt(n)
    return mean, sd, se


def analyze_quadrat(
    annotation: QuadratAnnotation,
    catalog: TaxonomyCatalog,
    *,
    tws_warning_threshold_pct: float = 20.0,
) -> QuadratStats:
    """Compute 3-domain percentages, biotic-only biodiversity indices, and planar/linear metrics for one quadrat."""
    recompute_all_shape_metrics(annotation)

    sub_counts: dict[str, int] = {s.code.upper(): 0 for s in catalog.subcategories}
    unknown_codes: dict[str, str] = {}
    unassigned = 0

    for pt in annotation.points:
        raw_code = pt.code.strip()
        if not raw_code:
            unassigned += 1
            continue
        key = raw_code.upper()
        if key in sub_counts:
            sub_counts[key] += 1
        else:
            sub_counts[key] = sub_counts.get(key, 0) + 1
            unknown_codes[key] = raw_code

    biotic_pts = 0
    substrate_pts = 0
    excluded_pts = 0
    live_coral_pts = 0

    major_counts: dict[str, int] = {g.code.upper(): 0 for g in catalog.major_groups}

    for sub in catalog.subcategories:
        cnt = sub_counts.get(sub.code.upper(), 0)
        m_key = sub.major_code.upper()
        major_counts[m_key] = major_counts.get(m_key, 0) + cnt
        grp = catalog.get_major(sub.major_code)
        dom = grp.domain if grp is not None else EcologicalDomain.BIOTIC
        if dom == EcologicalDomain.BIOTIC:
            biotic_pts += cnt
            if grp is not None and grp.is_live_coral:
                live_coral_pts += cnt
        elif dom == EcologicalDomain.SUBSTRATE:
            substrate_pts += cnt
        else:
            excluded_pts += cnt

    # Any unrecognized legacy code defaults to BIOTIC so points are never silently dropped
    for unk_key in unknown_codes:
        cnt = sub_counts[unk_key]
        biotic_pts += cnt

    total_pts = len(annotation.points)
    assigned_pts = total_pts - unassigned
    valid_pts = biotic_pts + substrate_pts

    def _pct(num: int, den: int) -> float:
        return (num * 100.0 / den) if den > 0 else 0.0

    biotic_valid_pct = _pct(biotic_pts, valid_pts)
    substrate_valid_pct = _pct(substrate_pts, valid_pts)
    coral_valid_pct = _pct(live_coral_pts, valid_pts)
    tws_total_pct = _pct(excluded_pts, total_pts)
    unassigned_total_pct = _pct(unassigned, total_pts)

    # Major rows
    major_rows: list[CategoryCoverRow] = []
    for grp in catalog.major_groups:
        mc = major_counts.get(grp.code.upper(), 0)
        major_rows.append(
            CategoryCoverRow(
                code=grp.code,
                name=grp.name,
                major_code=grp.code,
                domain=grp.domain,
                count=mc,
                pct_valid_bottom=_pct(mc, valid_pts) if grp.domain != EcologicalDomain.EXCLUDED else 0.0,
                pct_biotic_only=_pct(mc, biotic_pts) if grp.domain == EcologicalDomain.BIOTIC else 0.0,
                pct_total_points=_pct(mc, total_pts),
            )
        )

    # Subcategory rows + biotic counts vector for biodiversity
    sub_rows: list[CategoryCoverRow] = []
    biotic_species_counts: list[int] = []

    for sub in catalog.subcategories:
        sc = sub_counts.get(sub.code.upper(), 0)
        grp = catalog.get_major(sub.major_code)
        dom = grp.domain if grp is not None else EcologicalDomain.BIOTIC
        if dom == EcologicalDomain.BIOTIC:
            biotic_species_counts.append(sc)
        sub_rows.append(
            CategoryCoverRow(
                code=sub.code,
                name=sub.name,
                major_code=sub.major_code,
                domain=dom,
                count=sc,
                pct_valid_bottom=_pct(sc, valid_pts) if dom != EcologicalDomain.EXCLUDED else 0.0,
                pct_biotic_only=_pct(sc, biotic_pts) if dom == EcologicalDomain.BIOTIC else 0.0,
                pct_total_points=_pct(sc, total_pts),
            )
        )

    for unk_key, raw_code in unknown_codes.items():
        sc = sub_counts[unk_key]
        biotic_species_counts.append(sc)
        sub_rows.append(
            CategoryCoverRow(
                code=raw_code,
                name=f"{raw_code} (Unlisted)",
                major_code="UNLISTED",
                domain=EcologicalDomain.BIOTIC,
                count=sc,
                pct_valid_bottom=_pct(sc, valid_pts),
                pct_biotic_only=_pct(sc, biotic_pts),
                pct_total_points=_pct(sc, total_pts),
            )
        )

    s_rich, h_ln, h_log2, h_log10, simp_div, simp_dom, pielou = compute_biodiversity_indices(
        biotic_species_counts
    )
    hill_q1, hill_q2, bp_d, margalef = compute_extended_biodiversity_indices(biotic_species_counts)

    # Planar area & linear length summaries
    shape_acc: dict[str, ShapeMetricSummaryRow] = {}
    for shp in annotation.shapes:
        scode = shp.code.strip() or "UNASSIGNED"
        skey = scode.upper()
        if skey not in shape_acc:
            sub_obj = catalog.get_subcategory(scode)
            sname = sub_obj.name if sub_obj is not None else scode
            sdom = catalog.domain_of(scode) or EcologicalDomain.BIOTIC
            shape_acc[skey] = ShapeMetricSummaryRow(code=scode, name=sname, domain=sdom)
        row = shape_acc[skey]
        if shp.shape_type == ShapeType.POLYLINE:
            if shp.length_cm is not None:
                row.line_shape_count += 1
                row.total_length_cm += shp.length_cm
        else:
            if shp.area_cm2 is not None:
                row.area_shape_count += 1
                row.total_area_cm2 += shp.area_cm2
                row.total_perimeter_cm += shp.perimeter_cm or 0.0

    shape_rows = list(shape_acc.values())
    for sr in shape_rows:
        if sr.area_shape_count > 0:
            sr.mean_area_cm2 = sr.total_area_cm2 / sr.area_shape_count
        if sr.line_shape_count > 0:
            sr.mean_length_cm = sr.total_length_cm / sr.line_shape_count

    norm_img_name = annotation.image_path.replace("\\", "/").rstrip("/").split("/")[-1]
    qid = Path(norm_img_name).stem or "quadrat"
    trk = annotation.tracking
    ex = annotation.exif

    return QuadratStats(
        quadrat_id=qid,
        image_path=annotation.image_path,
        site_id=trk.site_id,
        transect_id=trk.transect_id,
        replicate=trk.replicate,
        permanent_plot_id=trk.permanent_plot_id,
        campaign_timepoint=trk.campaign_timepoint,
        datetime=ex.datetime,
        gps_lat=ex.gps_lat,
        gps_lon=ex.gps_lon,
        depth_m=ex.depth_m,
        total_points=total_pts,
        assigned_points=assigned_pts,
        unassigned_points=unassigned,
        biotic_points=biotic_pts,
        substrate_points=substrate_pts,
        excluded_tws_points=excluded_pts,
        valid_bottom_points=valid_pts,
        live_coral_points=live_coral_pts,
        biotic_cover_valid_pct=biotic_valid_pct,
        substrate_cover_valid_pct=substrate_valid_pct,
        live_coral_cover_valid_pct=coral_valid_pct,
        excluded_tws_total_pct=tws_total_pct,
        unassigned_total_pct=unassigned_total_pct,
        tws_quality_warning=tws_total_pct > tws_warning_threshold_pct,
        richness_s=s_rich,
        shannon_ln=h_ln,
        shannon_log2=h_log2,
        shannon_log10=h_log10,
        simpson_1_minus_d=simp_div,
        simpson_dominance_d=simp_dom,
        pielou_j=pielou,
        hill_q1=hill_q1,
        hill_q2=hill_q2,
        berger_parker_d=bp_d,
        margalef_dmg=margalef,
        major_rows=major_rows,
        subcategory_rows=sub_rows,
        shape_rows=shape_rows,
    )


def analyze_batch(
    annotations: list[QuadratAnnotation],
    catalog: TaxonomyCatalog,
    *,
    tws_warning_threshold_pct: float = 20.0,
) -> BatchStats:
    """Compute across-quadrat Means, SDs, SEs, and pooled biodiversity indices for a batch of quadrats."""
    q_stats = [
        analyze_quadrat(ann, catalog, tws_warning_threshold_pct=tws_warning_threshold_pct)
        for ann in annotations
    ]
    k = len(q_stats)

    # Deduplicate quadrat_ids if two images in different subfolders share the same filename stem
    seen_ids: dict[str, int] = {}
    for qs in q_stats:
        base = qs.quadrat_id
        if base in seen_ids:
            seen_ids[base] += 1
            qs.quadrat_id = f"{base}_{seen_ids[base]}"
        else:
            seen_ids[base] = 1

    m_bio, sd_bio, se_bio = _mean_sd_se([q.biotic_cover_valid_pct for q in q_stats])
    m_sub, sd_sub, se_sub = _mean_sd_se([q.substrate_cover_valid_pct for q in q_stats])
    m_cor, sd_cor, se_cor = _mean_sd_se([q.live_coral_cover_valid_pct for q in q_stats])
    m_tws, _, _ = _mean_sd_se([q.excluded_tws_total_pct for q in q_stats])

    m_s, sd_s, _ = _mean_sd_se([float(q.richness_s) for q in q_stats])
    m_h, sd_h, _ = _mean_sd_se([q.shannon_ln for q in q_stats])
    m_simp, sd_simp, _ = _mean_sd_se([q.simpson_1_minus_d for q in q_stats])
    m_q1, sd_q1, _ = _mean_sd_se([q.hill_q1 for q in q_stats])
    m_q2, sd_q2, _ = _mean_sd_se([q.hill_q2 for q in q_stats])
    m_bp, sd_bp, _ = _mean_sd_se([q.berger_parker_d for q in q_stats])
    m_mg, sd_mg, _ = _mean_sd_se([q.margalef_dmg for q in q_stats])
    valid_js = [q.pielou_j for q in q_stats if q.pielou_j is not None]
    mean_j = (sum(valid_js) / len(valid_js)) if valid_js else None

    total_valid_pooled = sum(q.valid_bottom_points for q in q_stats)

    # Major group summaries
    major_summaries: list[BatchCategorySummary] = []
    for g_idx, grp in enumerate(catalog.major_groups):
        valid_pcts = [q.major_rows[g_idx].pct_valid_bottom for q in q_stats]
        biotic_pcts = [q.major_rows[g_idx].pct_biotic_only for q in q_stats]
        cnts_q = [q.major_rows[g_idx].count for q in q_stats]
        tot_cnt = sum(cnts_q)
        freq_occ = (sum(1 for c in cnts_q if c > 0) * 100.0 / k) if k > 0 else 0.0
        mv, sdv, sev = _mean_sd_se(valid_pcts)
        mb, _, _ = _mean_sd_se(biotic_pcts)
        pooled_v = (
            (tot_cnt * 100.0 / total_valid_pooled)
            if (total_valid_pooled > 0 and grp.domain != EcologicalDomain.EXCLUDED)
            else 0.0
        )
        major_summaries.append(
            BatchCategorySummary(
                code=grp.code,
                name=grp.name,
                major_code=grp.code,
                domain=grp.domain,
                total_count=tot_cnt,
                mean_valid_pct=mv,
                sd_valid_pct=sdv,
                se_valid_pct=sev,
                mean_biotic_pct=mb,
                pooled_valid_pct=pooled_v,
                freq_occ_pct=freq_occ,
            )
        )

    # Subcategory summaries (including any unlisted codes encountered in any quadrat)
    all_sub_codes_ordered: list[tuple[str, str, str, EcologicalDomain]] = [
        (
            s.code,
            s.name,
            s.major_code,
            (catalog.get_major(s.major_code).domain if catalog.get_major(s.major_code) else EcologicalDomain.BIOTIC),  # type: ignore[union-attr]
        )
        for s in catalog.subcategories
    ]
    known_keys = {c[0].upper() for c in all_sub_codes_ordered}
    for q in q_stats:
        for r in q.subcategory_rows:
            if r.code.upper() not in known_keys:
                known_keys.add(r.code.upper())
                all_sub_codes_ordered.append((r.code, r.name, r.major_code, r.domain))

    sub_lookup_per_q: list[dict[str, CategoryCoverRow]] = [
        {r.code.upper(): r for r in q.subcategory_rows} for q in q_stats
    ]

    sub_summaries: list[BatchCategorySummary] = []
    pooled_biotic_counts: list[int] = []

    for scode, sname, smajor, sdom in all_sub_codes_ordered:
        skey = scode.upper()
        valid_pcts = [lkp[skey].pct_valid_bottom if skey in lkp else 0.0 for lkp in sub_lookup_per_q]
        biotic_pcts = [lkp[skey].pct_biotic_only if skey in lkp else 0.0 for lkp in sub_lookup_per_q]
        cnts_q = [lkp[skey].count if skey in lkp else 0 for lkp in sub_lookup_per_q]
        tot_cnt = sum(cnts_q)
        freq_occ = (sum(1 for c in cnts_q if c > 0) * 100.0 / k) if k > 0 else 0.0
        if sdom == EcologicalDomain.BIOTIC:
            pooled_biotic_counts.append(tot_cnt)
        mv, sdv, sev = _mean_sd_se(valid_pcts)
        mb, _, _ = _mean_sd_se(biotic_pcts)
        pooled_v = (
            (tot_cnt * 100.0 / total_valid_pooled)
            if (total_valid_pooled > 0 and sdom != EcologicalDomain.EXCLUDED)
            else 0.0
        )
        sub_summaries.append(
            BatchCategorySummary(
                code=scode,
                name=sname,
                major_code=smajor,
                domain=sdom,
                total_count=tot_cnt,
                mean_valid_pct=mv,
                sd_valid_pct=sdv,
                se_valid_pct=sev,
                mean_biotic_pct=mb,
                pooled_valid_pct=pooled_v,
                freq_occ_pct=freq_occ,
            )
        )

    p_s, p_h_ln, _, _, p_simp, _, p_j = compute_biodiversity_indices(pooled_biotic_counts)
    p_q1, p_q2, p_bp, p_mg = compute_extended_biodiversity_indices(pooled_biotic_counts)

    # Aggregate shape summaries across batch
    batch_shapes: dict[str, ShapeMetricSummaryRow] = {}
    for q in q_stats:
        for sr in q.shape_rows:
            skey = sr.code.upper()
            if skey not in batch_shapes:
                batch_shapes[skey] = ShapeMetricSummaryRow(
                    code=sr.code, name=sr.name, domain=sr.domain
                )
            acc = batch_shapes[skey]
            acc.area_shape_count += sr.area_shape_count
            acc.total_area_cm2 += sr.total_area_cm2
            acc.total_perimeter_cm += sr.total_perimeter_cm
            acc.line_shape_count += sr.line_shape_count
            acc.total_length_cm += sr.total_length_cm

    shape_summaries = list(batch_shapes.values())
    for acc in shape_summaries:
        if acc.area_shape_count > 0:
            acc.mean_area_cm2 = acc.total_area_cm2 / acc.area_shape_count
        if acc.line_shape_count > 0:
            acc.mean_length_cm = acc.total_length_cm / acc.line_shape_count

    return BatchStats(
        quadrat_count=k,
        quadrat_stats=q_stats,
        mean_biotic_valid_pct=m_bio,
        sd_biotic_valid_pct=sd_bio,
        se_biotic_valid_pct=se_bio,
        mean_substrate_valid_pct=m_sub,
        sd_substrate_valid_pct=sd_sub,
        se_substrate_valid_pct=se_sub,
        mean_live_coral_valid_pct=m_cor,
        sd_live_coral_valid_pct=sd_cor,
        se_live_coral_valid_pct=se_cor,
        mean_tws_total_pct=m_tws,
        mean_richness_s=m_s,
        sd_richness_s=sd_s,
        mean_shannon_ln=m_h,
        sd_shannon_ln=sd_h,
        mean_simpson_1_minus_d=m_simp,
        sd_simpson_1_minus_d=sd_simp,
        mean_pielou_j=mean_j,
        pooled_richness_s=p_s,
        pooled_shannon_ln=p_h_ln,
        pooled_simpson_1_minus_d=p_simp,
        pooled_pielou_j=p_j,
        mean_hill_q1=m_q1,
        sd_hill_q1=sd_q1,
        mean_hill_q2=m_q2,
        sd_hill_q2=sd_q2,
        mean_berger_parker_d=m_bp,
        sd_berger_parker_d=sd_bp,
        mean_margalef_dmg=m_mg,
        sd_margalef_dmg=sd_mg,
        pooled_hill_q1=p_q1,
        pooled_hill_q2=p_q2,
        pooled_berger_parker_d=p_bp,
        pooled_margalef_dmg=p_mg,
        major_summaries=major_summaries,
        subcategory_summaries=sub_summaries,
        shape_summaries=shape_summaries,
    )


@dataclass(slots=True)
class AccumulationCurvePoint:
    """Single step on a point-level or quadrat-level species/Shannon accumulation curve."""

    effort: int
    mean_richness: float
    sd_richness: float
    mean_shannon_ln: float
    sd_shannon_ln: float


def compute_point_accumulation_curve(
    annotation: QuadratAnnotation,
    catalog: TaxonomyCatalog,
    *,
    permutations: int = 40,
    seed: int = 42,
) -> list[AccumulationCurvePoint]:
    """Monte Carlo species & Shannon stabilization curve across biotic points (effort 1..N_biotic)."""
    biotic_codes: list[str] = []
    for pt in annotation.points:
        code = pt.code.strip().upper()
        if not code:
            continue
        dom = catalog.domain_of(code)
        if dom is None or dom == EcologicalDomain.BIOTIC:
            biotic_codes.append(code)

    n = len(biotic_codes)
    if n == 0:
        return []

    perms = max(1, permutations)
    rng = random.Random(seed)
    rich_matrix: list[list[float]] = [[] for _ in range(n)]
    shan_matrix: list[list[float]] = [[] for _ in range(n)]

    for _ in range(perms):
        shuffled = list(biotic_codes)
        rng.shuffle(shuffled)
        running_counts: dict[str, int] = {}
        for step_idx, sp in enumerate(shuffled):
            running_counts[sp] = running_counts.get(sp, 0) + 1
            tot = step_idx + 1
            rich_matrix[step_idx].append(float(len(running_counts)))
            h_val = -sum((cnt / tot) * math.log(cnt / tot) for cnt in running_counts.values())
            shan_matrix[step_idx].append(h_val)

    curve: list[AccumulationCurvePoint] = []
    for step_idx in range(n):
        mr, sdr, _ = _mean_sd_se(rich_matrix[step_idx])
        mh, sdh, _ = _mean_sd_se(shan_matrix[step_idx])
        curve.append(
            AccumulationCurvePoint(
                effort=step_idx + 1,
                mean_richness=mr,
                sd_richness=sdr,
                mean_shannon_ln=mh,
                sd_shannon_ln=sdh,
            )
        )
    return curve


def compute_quadrat_accumulation_curve(
    annotations: list[QuadratAnnotation],
    catalog: TaxonomyCatalog,
    *,
    permutations: int = 50,
    seed: int = 42,
) -> list[AccumulationCurvePoint]:
    """Monte Carlo across-quadrat species accumulation curve (`vegan::specaccum` random method, k=1..K)."""
    per_quadrat_biotic: list[dict[str, int]] = []
    for ann in annotations:
        counts: dict[str, int] = {}
        for pt in ann.points:
            code = pt.code.strip().upper()
            if not code:
                continue
            dom = catalog.domain_of(code)
            if dom is None or dom == EcologicalDomain.BIOTIC:
                counts[code] = counts.get(code, 0) + 1
        per_quadrat_biotic.append(counts)

    k = len(per_quadrat_biotic)
    if k == 0:
        return []

    perms = max(1, permutations)
    rng = random.Random(seed)
    rich_matrix: list[list[float]] = [[] for _ in range(k)]
    shan_matrix: list[list[float]] = [[] for _ in range(k)]

    indices = list(range(k))
    for _ in range(perms):
        shuffled_idx = list(indices)
        rng.shuffle(shuffled_idx)
        pooled: dict[str, int] = {}
        pooled_tot = 0
        for step_idx, q_idx in enumerate(shuffled_idx):
            for sp, cnt in per_quadrat_biotic[q_idx].items():
                pooled[sp] = pooled.get(sp, 0) + cnt
                pooled_tot += cnt
            rich_matrix[step_idx].append(float(len(pooled)))
            if pooled_tot > 0:
                h_val = -sum((c / pooled_tot) * math.log(c / pooled_tot) for c in pooled.values())
            else:
                h_val = 0.0
            shan_matrix[step_idx].append(h_val)

    curve: list[AccumulationCurvePoint] = []
    for step_idx in range(k):
        mr, sdr, _ = _mean_sd_se(rich_matrix[step_idx])
        mh, sdh, _ = _mean_sd_se(shan_matrix[step_idx])
        curve.append(
            AccumulationCurvePoint(
                effort=step_idx + 1,
                mean_richness=mr,
                sd_richness=sdr,
                mean_shannon_ln=mh,
                sd_shannon_ln=sdh,
            )
        )
    return curve
