"""Inter-observer QA/QC (Cohen's Kappa) and permanent-quadrat time-series (T0 -> T1) transition engine."""

from __future__ import annotations

import csv
import math
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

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
    PointAnnotation,
    QuadratAnnotation,
    TaxonomyCatalog,
)
from librequad.core.stats import analyze_batch


@dataclass(slots=True)
class PointDiscrepancy:
    """Single point where Observer 1 and Observer 2 assigned different codes."""

    quadrat_id: str
    point_label: str
    x_px: float
    y_px: float
    obs1_code: str
    obs2_code: str


@dataclass(slots=True)
class PerTaxonAgreement:
    """Category-specific precision/recall/F1 (Dice agreement) between two observers."""

    code: str
    name: str
    obs1_count: int
    obs2_count: int
    agreed_count: int
    dice_f1: float


@dataclass
class InterObserverReport:
    """Complete inter-observer QA/QC report across 1 or K paired photoquadrats."""

    obs1_name: str
    obs2_name: str
    paired_quadrats: int
    total_paired_points: int
    exact_agreements: int
    overall_agreement_pct: float
    cohen_kappa_species: float
    cohen_kappa_major: float
    cohen_kappa_domain: float
    kappa_interpretation: str
    codes_ordered: list[str] = field(default_factory=list)
    confusion_matrix: list[list[int]] = field(default_factory=list)
    per_taxon: list[PerTaxonAgreement] = field(default_factory=list)
    discrepancies: list[PointDiscrepancy] = field(default_factory=list)


@dataclass(slots=True)
class NetChangeRow:
    """Net cover (%) and planar area (cm²) change between T0 and T1 for a category."""

    code: str
    name: str
    domain: EcologicalDomain
    cover_t0_pct: float
    cover_t1_pct: float
    delta_cover_pct: float
    area_t0_cm2: float
    area_t1_cm2: float
    delta_area_cm2: float


@dataclass
class TimeSeriesReport:
    """Permanent quadrat temporal transition report (T0 -> T1) across 1 or K paired plots."""

    t0_label: str
    t1_label: str
    paired_plots: int
    valid_paired_points: int
    persisting_points: int
    persistence_pct: float

    # Ecological domain dynamics (% of valid paired points)
    biotic_persistence_pct: float  # Biotic -> Biotic
    colonization_recruitment_pct: float  # Substrate -> Biotic
    mortality_loss_pct: float  # Biotic -> Substrate
    substrate_persistence_pct: float  # Substrate -> Substrate

    codes_ordered: list[str] = field(default_factory=list)
    transition_counts: list[list[int]] = field(default_factory=list)
    transition_probs_pct: list[list[float]] = field(default_factory=list)
    net_changes: list[NetChangeRow] = field(default_factory=list)


def interpret_cohen_kappa(kappa: float, lang: str = "es") -> str:
    """Landis & Koch (1977) qualitative benchmark for Cohen's Kappa."""
    es = lang.strip().lower() == "es"
    if kappa >= 0.81:
        return "Casi perfecto (≥0.81)" if es else "Almost perfect (≥0.81)"
    if kappa >= 0.61:
        return "Sustancial (0.61–0.80)" if es else "Substantial (0.61–0.80)"
    if kappa >= 0.41:
        return "Moderado (0.41–0.60)" if es else "Moderate (0.41–0.60)"
    if kappa >= 0.21:
        return "Aceptable/Bajo (0.21–0.40)" if es else "Fair (0.21–0.40)"
    return "Pobre (<0.21)" if es else "Poor/Slight (<0.21)"


def compute_cohen_kappa(pairs: list[tuple[str, str]]) -> tuple[float, float, list[str], list[list[int]]]:
    """Compute `(cohen_kappa, agreement_pct, labels_ordered, confusion_matrix)` from paired labels."""
    n = len(pairs)
    if n == 0:
        return 0.0, 0.0, [], []

    labels_set: list[str] = []
    seen: set[str] = set()
    for a, b in pairs:
        for lbl in (a, b):
            if lbl not in seen:
                seen.add(lbl)
                labels_set.append(lbl)
    labels_set.sort()
    idx_map = {lbl: i for i, lbl in enumerate(labels_set)}
    m = len(labels_set)

    mat = [[0] * m for _ in range(m)]
    row_totals = [0] * m
    col_totals = [0] * m
    diag = 0

    for a, b in pairs:
        ia = idx_map[a]
        ib = idx_map[b]
        mat[ia][ib] += 1
        row_totals[ia] += 1
        col_totals[ib] += 1
        if ia == ib:
            diag += 1

    p_o = diag / n
    p_e = sum((row_totals[i] / n) * (col_totals[i] / n) for i in range(m))
    if abs(1.0 - p_e) < 1e-12:
        kappa = 1.0 if abs(1.0 - p_o) < 1e-12 else 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)

    return kappa, p_o * 100.0, labels_set, mat


def match_paired_points(
    ann_a: QuadratAnnotation,
    ann_b: QuadratAnnotation,
    *,
    max_norm_distance: float = 0.04,
) -> list[tuple[PointAnnotation, PointAnnotation]]:
    """Pair corresponding points between two annotations of the same plot (resolution-independent)."""
    if not ann_a.points or not ann_b.points:
        return []

    ba = ann_a.effective_bounds()
    bb = ann_b.effective_bounds()
    wa, ha = max(ba.width, 1.0), max(ba.height, 1.0)
    wb, hb = max(bb.width, 1.0), max(bb.height, 1.0)

    def _norm_a(pt: PointAnnotation) -> tuple[float, float]:
        return (pt.x_px - ba.x_min) / wa, (pt.y_px - ba.y_min) / ha

    def _norm_b(pt: PointAnnotation) -> tuple[float, float]:
        return (pt.x_px - bb.x_min) / wb, (pt.y_px - bb.y_min) / hb

    b_by_label: dict[str, tuple[int, PointAnnotation]] = {
        pt.label.strip().upper(): (idx, pt) for idx, pt in enumerate(ann_b.points) if pt.label.strip()
    }
    used_b: set[int] = set()
    paired: list[tuple[PointAnnotation, PointAnnotation]] = []

    norm_b_coords = [_norm_b(pt) for pt in ann_b.points]

    for pt_a in ann_a.points:
        ua, va = _norm_a(pt_a)
        lbl_key = pt_a.label.strip().upper()
        if lbl_key and lbl_key in b_by_label:
            b_idx, cand_b = b_by_label[lbl_key]
            if b_idx not in used_b:
                ub, vb = norm_b_coords[b_idx]
                if math.hypot(ua - ub, va - vb) <= max_norm_distance:
                    used_b.add(b_idx)
                    paired.append((pt_a, cand_b))
                    continue

        # Nearest-neighbor fallback in normalized quadrat space
        best_idx = -1
        best_d = max_norm_distance
        for b_idx, (ub, vb) in enumerate(norm_b_coords):
            if b_idx in used_b:
                continue
            d = math.hypot(ua - ub, va - vb)
            if d <= best_d:
                best_d = d
                best_idx = b_idx
        if best_idx >= 0:
            used_b.add(best_idx)
            paired.append((pt_a, ann_b.points[best_idx]))

    return paired


def compare_observers(
    obs1_annotations: list[QuadratAnnotation],
    obs2_annotations: list[QuadratAnnotation],
    catalog: TaxonomyCatalog,
    *,
    obs1_name: str = "Observador 1",
    obs2_name: str = "Observador 2",
    lang: str = "es",
) -> InterObserverReport:
    """Compare point classifications between two observers across 1 or K paired quadrats."""
    paired_quads: list[tuple[QuadratAnnotation, QuadratAnnotation]] = []
    if len(obs1_annotations) == 1 and len(obs2_annotations) == 1:
        paired_quads = [(obs1_annotations[0], obs2_annotations[0])]
    else:
        map2 = {Path(a.image_path).stem.lower(): a for a in obs2_annotations}
        for a1 in obs1_annotations:
            key = Path(a1.image_path).stem.lower()
            if key in map2:
                paired_quads.append((a1, map2[key]))

    species_pairs: list[tuple[str, str]] = []
    major_pairs: list[tuple[str, str]] = []
    domain_pairs: list[tuple[str, str]] = []
    discrepancies: list[PointDiscrepancy] = []

    for a1, a2 in paired_quads:
        qid = Path(a1.image_path).stem or "quadrat"
        for p1, p2 in match_paired_points(a1, a2):
            c1 = p1.code.strip().upper()
            c2 = p2.code.strip().upper()
            if not c1 or not c2:
                continue

            species_pairs.append((c1, c2))
            s1_obj = catalog.get_subcategory(c1)
            s2_obj = catalog.get_subcategory(c2)
            m1 = s1_obj.major_code.upper() if s1_obj is not None else "UNLISTED"
            m2 = s2_obj.major_code.upper() if s2_obj is not None else "UNLISTED"
            major_pairs.append((m1, m2))

            d1 = (catalog.domain_of(c1) or EcologicalDomain.BIOTIC).value
            d2 = (catalog.domain_of(c2) or EcologicalDomain.BIOTIC).value
            domain_pairs.append((d1, d2))

            if c1 != c2:
                discrepancies.append(
                    PointDiscrepancy(
                        quadrat_id=qid,
                        point_label=p1.label,
                        x_px=p1.x_px,
                        y_px=p1.y_px,
                        obs1_code=c1,
                        obs2_code=c2,
                    )
                )

    k_sp, agree_pct, codes, conf_mat = compute_cohen_kappa(species_pairs)
    k_maj, _, _, _ = compute_cohen_kappa(major_pairs)
    k_dom, _, _, _ = compute_cohen_kappa(domain_pairs)
    exact_n = sum(1 for a, b in species_pairs if a == b)

    per_taxon: list[PerTaxonAgreement] = []
    for idx, code in enumerate(codes):
        n1 = sum(conf_mat[idx])
        n2 = sum(conf_mat[r][idx] for r in range(len(codes)))
        ag = conf_mat[idx][idx]
        dice = (2.0 * ag / (n1 + n2)) if (n1 + n2) > 0 else 0.0
        sub_obj = catalog.get_subcategory(code)
        per_taxon.append(
            PerTaxonAgreement(
                code=code,
                name=sub_obj.name if sub_obj is not None else code,
                obs1_count=n1,
                obs2_count=n2,
                agreed_count=ag,
                dice_f1=dice,
            )
        )

    return InterObserverReport(
        obs1_name=obs1_name,
        obs2_name=obs2_name,
        paired_quadrats=len(paired_quads),
        total_paired_points=len(species_pairs),
        exact_agreements=exact_n,
        overall_agreement_pct=agree_pct,
        cohen_kappa_species=k_sp,
        cohen_kappa_major=k_maj,
        cohen_kappa_domain=k_dom,
        kappa_interpretation=interpret_cohen_kappa(k_sp, lang=lang),
        codes_ordered=codes,
        confusion_matrix=conf_mat,
        per_taxon=per_taxon,
        discrepancies=discrepancies,
    )


def compare_time_series(
    t0_annotations: list[QuadratAnnotation],
    t1_annotations: list[QuadratAnnotation],
    catalog: TaxonomyCatalog,
    *,
    t0_label: str = "T0",
    t1_label: str = "T1",
) -> TimeSeriesReport:
    """Compute point-by-point Markov transitions, recruitment/mortality, and net delta cover/area from T0 -> T1."""
    paired_plots: list[tuple[QuadratAnnotation, QuadratAnnotation]] = []
    if len(t0_annotations) == 1 and len(t1_annotations) == 1:
        paired_plots = [(t0_annotations[0], t1_annotations[0])]
    else:
        # Match by permanent_plot_id first, falling back to replicate or filename stem
        def _plot_key(a: QuadratAnnotation, idx: int) -> str:
            if a.tracking.permanent_plot_id.strip():
                return a.tracking.permanent_plot_id.strip().lower()
            if a.tracking.site_id or a.tracking.replicate:
                return f"{a.tracking.site_id}_{a.tracking.transect_id}_{a.tracking.replicate}".lower()
            return Path(a.image_path).stem.lower() or str(idx)

        map_t1 = {_plot_key(a, i): a for i, a in enumerate(t1_annotations)}
        for i, a0 in enumerate(t0_annotations):
            k0 = _plot_key(a0, i)
            if k0 in map_t1:
                paired_plots.append((a0, map_t1[k0]))
        if not paired_plots and len(t0_annotations) == len(t1_annotations):
            paired_plots = list(zip(t0_annotations, t1_annotations))

    valid_transitions: list[tuple[str, str]] = []
    bio_to_bio = 0
    sub_to_bio = 0
    bio_to_sub = 0
    sub_to_sub = 0
    same_code = 0

    for a0, a1 in paired_plots:
        for p0, p1 in match_paired_points(a0, a1):
            c0 = p0.code.strip().upper()
            c1 = p1.code.strip().upper()
            if not c0 or not c1:
                continue
            d0 = catalog.domain_of(c0) or EcologicalDomain.BIOTIC
            d1 = catalog.domain_of(c1) or EcologicalDomain.BIOTIC
            # Exclude TWS sampling artifacts from ecological transition matrix
            if d0 == EcologicalDomain.EXCLUDED or d1 == EcologicalDomain.EXCLUDED:
                continue

            valid_transitions.append((c0, c1))
            if c0 == c1:
                same_code += 1
            if d0 == EcologicalDomain.BIOTIC and d1 == EcologicalDomain.BIOTIC:
                bio_to_bio += 1
            elif d0 == EcologicalDomain.SUBSTRATE and d1 == EcologicalDomain.BIOTIC:
                sub_to_bio += 1
            elif d0 == EcologicalDomain.BIOTIC and d1 == EcologicalDomain.SUBSTRATE:
                bio_to_sub += 1
            elif d0 == EcologicalDomain.SUBSTRATE and d1 == EcologicalDomain.SUBSTRATE:
                sub_to_sub += 1

    n_valid = len(valid_transitions)
    codes_set = sorted({c for pair in valid_transitions for c in pair})
    c_idx = {c: i for i, c in enumerate(codes_set)}
    m = len(codes_set)

    t_counts = [[0] * m for _ in range(m)]
    for c0, c1 in valid_transitions:
        t_counts[c_idx[c0]][c_idx[c1]] += 1

    t_probs: list[list[float]] = []
    for row in t_counts:
        r_sum = sum(row)
        t_probs.append([(cell * 100.0 / r_sum) if r_sum > 0 else 0.0 for cell in row])

    # Net cover (%) and planar area (cm²) change across the paired T0 vs T1 cohorts
    anns_0 = [pair[0] for pair in paired_plots] if paired_plots else t0_annotations
    anns_1 = [pair[1] for pair in paired_plots] if paired_plots else t1_annotations
    bs0 = analyze_batch(anns_0, catalog)
    bs1 = analyze_batch(anns_1, catalog)

    cov0 = {s.code.upper(): s.mean_valid_pct for s in bs0.subcategory_summaries}
    cov1 = {s.code.upper(): s.mean_valid_pct for s in bs1.subcategory_summaries}
    area0 = {s.code.upper(): s.total_area_cm2 for s in bs0.shape_summaries}
    area1 = {s.code.upper(): s.total_area_cm2 for s in bs1.shape_summaries}

    net_changes: list[NetChangeRow] = []
    for sub_s in bs0.subcategory_summaries:
        if sub_s.domain == EcologicalDomain.EXCLUDED:
            continue
        key = sub_s.code.upper()
        c_t0 = cov0.get(key, 0.0)
        c_t1 = cov1.get(key, 0.0)
        a_t0 = area0.get(key, 0.0)
        a_t1 = area1.get(key, 0.0)
        if c_t0 > 0.0 or c_t1 > 0.0 or a_t0 > 0.0 or a_t1 > 0.0:
            net_changes.append(
                NetChangeRow(
                    code=sub_s.code,
                    name=sub_s.name,
                    domain=sub_s.domain,
                    cover_t0_pct=c_t0,
                    cover_t1_pct=c_t1,
                    delta_cover_pct=c_t1 - c_t0,
                    area_t0_cm2=a_t0,
                    area_t1_cm2=a_t1,
                    delta_area_cm2=a_t1 - a_t0,
                )
            )

    def _p(x: int) -> float:
        return (x * 100.0 / n_valid) if n_valid > 0 else 0.0

    return TimeSeriesReport(
        t0_label=t0_label,
        t1_label=t1_label,
        paired_plots=len(paired_plots),
        valid_paired_points=n_valid,
        persisting_points=same_code,
        persistence_pct=_p(same_code),
        biotic_persistence_pct=_p(bio_to_bio),
        colonization_recruitment_pct=_p(sub_to_bio),
        mortality_loss_pct=_p(bio_to_sub),
        substrate_persistence_pct=_p(sub_to_sub),
        codes_ordered=codes_set,
        transition_counts=t_counts,
        transition_probs_pct=t_probs,
        net_changes=net_changes,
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


def export_qaqc_to_ods(report: InterObserverReport, output_path: str | Path) -> Path:
    """Export InterObserverReport to a 3-sheet LibreOffice Calc (.ods) workbook."""
    out = Path(output_path).resolve()
    s1: list[list[OdsCell]] = [
        [str_cell(f"QA/QC: {report.obs1_name} vs {report.obs2_name}", "ce-hdr-main")],
        [],
        [str_cell("Métrica", "ce-hdr-main"), str_cell("Valor", "ce-hdr-main")],
        [str_cell("Cuadrantes pareados"), int_cell(report.paired_quadrats)],
        [str_cell("Puntos pareados evaluados"), int_cell(report.total_paired_points)],
        [str_cell("Acuerdos exactos"), int_cell(report.exact_agreements)],
        [str_cell("% Concordancia Global"), num_cell(report.overall_agreement_pct)],
        [str_cell("Kappa de Cohen (Especie / Categoría)"), num_cell(report.cohen_kappa_species, "ce-idx", decimals=4)],
        [str_cell("Kappa de Cohen (Grupo Funcional Mayor)"), num_cell(report.cohen_kappa_major, "ce-idx", decimals=4)],
        [str_cell("Kappa de Cohen (3 Dominios: Biota/Sustrato/TWS)"), num_cell(report.cohen_kappa_domain, "ce-idx", decimals=4)],
        [str_cell("Interpretación (Landis & Koch)"), str_cell(report.kappa_interpretation)],
        [],
        [
            str_cell("Código", "ce-hdr-biotic"),
            str_cell("Categoría", "ce-hdr-biotic"),
            str_cell(report.obs1_name, "ce-hdr-biotic"),
            str_cell(report.obs2_name, "ce-hdr-biotic"),
            str_cell("Acuerdos", "ce-hdr-biotic"),
            str_cell("F1 / Dice", "ce-hdr-biotic"),
        ],
    ]
    for pt in report.per_taxon:
        s1.append(
            [
                str_cell(pt.code),
                str_cell(pt.name),
                int_cell(pt.obs1_count),
                int_cell(pt.obs2_count),
                int_cell(pt.agreed_count),
                num_cell(pt.dice_f1, "ce-idx", decimals=4),
            ]
        )

    s2: list[list[OdsCell]] = [
        [
            str_cell(f"{report.obs1_name} \\ {report.obs2_name}", "ce-hdr-main"),
            *[str_cell(c, "ce-hdr-main") for c in report.codes_ordered],
        ]
    ]
    for r_idx, code in enumerate(report.codes_ordered):
        s2.append([str_cell(code, "ce-total-lbl"), *[int_cell(v) for v in report.confusion_matrix[r_idx]]])

    s3: list[list[OdsCell]] = [
        [
            str_cell("Cuadrante", "ce-hdr-tws"),
            str_cell("Punto", "ce-hdr-tws"),
            str_cell("X (px)", "ce-hdr-tws"),
            str_cell("Y (px)", "ce-hdr-tws"),
            str_cell(report.obs1_name, "ce-hdr-tws"),
            str_cell(report.obs2_name, "ce-hdr-tws"),
        ]
    ]
    for d in report.discrepancies:
        s3.append(
            [
                str_cell(d.quadrat_id),
                str_cell(d.point_label),
                num_cell(d.x_px),
                num_cell(d.y_px),
                str_cell(d.obs1_code),
                str_cell(d.obs2_code),
            ]
        )

    return _write_ods_sheets(
        out,
        [("Resumen_Kappa", s1), ("Matriz_Confusion", s2), ("Discrepancias", s3)],
    )


def export_qaqc_to_csv(report: InterObserverReport, output_dir: str | Path, prefix: str = "qaqc") -> dict[str, Path]:
    """Export confusion matrix and point discrepancies to CSV files for R."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    conf_path = out_dir / f"{prefix}_confusion_matrix.csv"
    with conf_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["obs1_code", *report.codes_ordered])
        for r_idx, code in enumerate(report.codes_ordered):
            w.writerow([code, *report.confusion_matrix[r_idx]])

    disc_path = out_dir / f"{prefix}_discrepancies.csv"
    with disc_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["quadrat_id", "point_label", "x_px", "y_px", "obs1_code", "obs2_code"])
        for d in report.discrepancies:
            w.writerow([d.quadrat_id, d.point_label, round(d.x_px, 2), round(d.y_px, 2), d.obs1_code, d.obs2_code])

    return {"confusion_matrix": conf_path, "discrepancies": disc_path}


def export_timeseries_to_ods(report: TimeSeriesReport, output_path: str | Path) -> Path:
    """Export TimeSeriesReport (T0 -> T1) to a 3-sheet LibreOffice Calc (.ods) workbook."""
    out = Path(output_path).resolve()
    s1: list[list[OdsCell]] = [
        [str_cell(f"Serie Temporal: {report.t0_label} -> {report.t1_label}", "ce-hdr-main")],
        [],
        [str_cell("Dinámica Ecológica", "ce-hdr-main"), str_cell("Valor", "ce-hdr-main")],
        [str_cell("Parcelas permanentes pareadas"), int_cell(report.paired_plots)],
        [str_cell("Puntos válidos pareados (sin TWS)"), int_cell(report.valid_paired_points)],
        [str_cell("% Persistencia exacta (misma categoría)"), num_cell(report.persistence_pct)],
        [str_cell("% Persistencia/Recambio Biótico (Biota -> Biota)"), num_cell(report.biotic_persistence_pct)],
        [str_cell("% Reclutamiento / Colonización (Sustrato -> Biota)"), num_cell(report.colonization_recruitment_pct)],
        [str_cell("% Mortalidad / Pérdida (Biota -> Sustrato libre)"), num_cell(report.mortality_loss_pct)],
        [str_cell("% Persistencia Sustrato Libre (Sustrato -> Sustrato)"), num_cell(report.substrate_persistence_pct)],
        [],
        [
            str_cell("Código", "ce-hdr-main"),
            str_cell("Categoría", "ce-hdr-main"),
            str_cell("Dominio", "ce-hdr-main"),
            str_cell(f"% {report.t0_label}", "ce-hdr-main"),
            str_cell(f"% {report.t1_label}", "ce-hdr-main"),
            str_cell("Δ Cobertura (%)", "ce-hdr-main"),
            str_cell(f"Área {report.t0_label} (cm²)", "ce-hdr-main"),
            str_cell(f"Área {report.t1_label} (cm²)", "ce-hdr-main"),
            str_cell("Δ Área (cm²)", "ce-hdr-main"),
        ],
    ]
    for nc in report.net_changes:
        s1.append(
            [
                str_cell(nc.code),
                str_cell(nc.name),
                str_cell(nc.domain.value.upper()),
                num_cell(nc.cover_t0_pct),
                num_cell(nc.cover_t1_pct),
                num_cell(nc.delta_cover_pct, "ce-total-num"),
                num_cell(nc.area_t0_cm2),
                num_cell(nc.area_t1_cm2),
                num_cell(nc.delta_area_cm2, "ce-total-num"),
            ]
        )

    s2: list[list[OdsCell]] = [
        [
            str_cell(f"{report.t0_label} \\ {report.t1_label} (Conteos)", "ce-hdr-biotic"),
            *[str_cell(c, "ce-hdr-biotic") for c in report.codes_ordered],
        ]
    ]
    for r_idx, code in enumerate(report.codes_ordered):
        s2.append([str_cell(code, "ce-total-lbl"), *[int_cell(v) for v in report.transition_counts[r_idx]]])

    s3: list[list[OdsCell]] = [
        [
            str_cell(f"{report.t0_label} \\ {report.t1_label} (Probabilidad %)", "ce-hdr-sub"),
            *[str_cell(c, "ce-hdr-sub") for c in report.codes_ordered],
        ]
    ]
    for r_idx, code in enumerate(report.codes_ordered):
        s3.append([str_cell(code, "ce-total-lbl"), *[num_cell(v) for v in report.transition_probs_pct[r_idx]]])

    return _write_ods_sheets(
        out,
        [("Cambio_Neto", s1), ("Transiciones_Conteos", s2), ("Transiciones_Prob_Pct", s3)],
    )


def export_timeseries_to_csv(
    report: TimeSeriesReport,
    output_dir: str | Path,
    prefix: str = "timeseries",
) -> dict[str, Path]:
    """Export Markov transition matrix (counts & probabilities) and net delta cover/area to CSV for R."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    tr_path = out_dir / f"{prefix}_transition_counts.csv"
    with tr_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["from_t0_code", *report.codes_ordered])
        for r_idx, code in enumerate(report.codes_ordered):
            w.writerow([code, *report.transition_counts[r_idx]])

    pr_path = out_dir / f"{prefix}_transition_probs_pct.csv"
    with pr_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["from_t0_code", *report.codes_ordered])
        for r_idx, code in enumerate(report.codes_ordered):
            w.writerow([code, *[round(v, 4) for v in report.transition_probs_pct[r_idx]]])

    net_path = out_dir / f"{prefix}_net_change.csv"
    with net_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "code",
                "name",
                "domain",
                "cover_t0_pct",
                "cover_t1_pct",
                "delta_cover_pct",
                "area_t0_cm2",
                "area_t1_cm2",
                "delta_area_cm2",
            ]
        )
        for nc in report.net_changes:
            w.writerow(
                [
                    nc.code,
                    nc.name,
                    nc.domain.value,
                    round(nc.cover_t0_pct, 4),
                    round(nc.cover_t1_pct, 4),
                    round(nc.delta_cover_pct, 4),
                    round(nc.area_t0_cm2, 4),
                    round(nc.area_t1_cm2, 4),
                    round(nc.delta_area_cm2, 4),
                ]
            )

    return {
        "transition_counts": tr_path,
        "transition_probs": pr_path,
        "net_change": net_path,
    }
