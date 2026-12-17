"""R (vegan & tidyverse) CSV matrix exporters and pure-stdlib .xlsx workbook writer."""

from __future__ import annotations

from collections.abc import Sequence
import csv
from pathlib import Path

from librequad.core.exporters.cpce_workbook import write_cpce_xlsx
from librequad.core.models import EcologicalDomain, QuadratAnnotation, TaxonomyCatalog
from librequad.core.stats import BatchStats, CategoryCoverRow


def export_r_vegan_suite(
    batch: BatchStats,
    output_dir: str | Path,
    *,
    prefix: str = "librequad",
    community_metric: str = "count",
) -> dict[str, Path]:
    """Export 4 R-ready CSV tables separating BIOTIC community matrix from SUBSTRATE/environmental matrix.

    `community_metric`: `'count'` (raw point counts) or `'pct_valid'` (% of valid bottom).
    """
    if community_metric not in ("count", "pct_valid"):
        raise ValueError("community_metric must be 'count' or 'pct_valid'.")

    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    biotic_subs = [s for s in batch.subcategory_summaries if s.domain == EcologicalDomain.BIOTIC]
    substrate_subs = [s for s in batch.subcategory_summaries if s.domain == EcologicalDomain.SUBSTRATE]

    q_lookups: list[dict[str, CategoryCoverRow]] = [
        {r.code.upper(): r for r in qs.subcategory_rows} for qs in batch.quadrat_stats
    ]

    # 1. Wide Biotic Community Matrix (vegan::diversity / metaMDS / vegdist)
    comm_path = out_dir / f"{prefix}_community_matrix.csv"
    with comm_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["quadrat_id", *[s.code for s in biotic_subs]])
        for qi, qs in enumerate(batch.quadrat_stats):
            row_vals: list[object] = [qs.quadrat_id]
            for s in biotic_subs:
                r_obj = q_lookups[qi].get(s.code.upper())
                if r_obj is None:
                    row_vals.append(0 if community_metric == "count" else 0.0)
                elif community_metric == "count":
                    row_vals.append(r_obj.count)
                else:
                    row_vals.append(round(r_obj.pct_valid_bottom, 4))
            writer.writerow(row_vals)

    # 2. Parallel Substrate & Environmental Covariate Matrix (vegan::adonis2 / cca / rda)
    env_path = out_dir / f"{prefix}_substrate_env_matrix.csv"
    with env_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "quadrat_id",
                "site_id",
                "transect_id",
                "replicate",
                "permanent_plot_id",
                "campaign_timepoint",
                "datetime",
                "gps_lat",
                "gps_lon",
                "depth_m",
                "valid_bottom_points",
                "biotic_cover_pct",
                "substrate_cover_pct",
                "live_coral_cover_pct",
                "excluded_tws_pct",
                *[f"SUB_{s.code}_pct" for s in substrate_subs],
                "richness_S",
                "shannon_ln",
                "simpson_1_minus_D",
                "pielou_J",
                "hill_q1",
                "hill_q2",
                "berger_parker_d",
                "margalef_dmg",
            ]
        )
        for qi, qs in enumerate(batch.quadrat_stats):
            sub_pcts = [
                round(q_lookups[qi][s.code.upper()].pct_valid_bottom, 4)
                if s.code.upper() in q_lookups[qi]
                else 0.0
                for s in substrate_subs
            ]
            writer.writerow(
                [
                    qs.quadrat_id,
                    qs.site_id,
                    qs.transect_id,
                    qs.replicate,
                    qs.permanent_plot_id,
                    qs.campaign_timepoint,
                    qs.datetime,
                    qs.gps_lat if qs.gps_lat is not None else "",
                    qs.gps_lon if qs.gps_lon is not None else "",
                    qs.depth_m if qs.depth_m is not None else "",
                    qs.valid_bottom_points,
                    round(qs.biotic_cover_valid_pct, 4),
                    round(qs.substrate_cover_valid_pct, 4),
                    round(qs.live_coral_cover_valid_pct, 4),
                    round(qs.excluded_tws_total_pct, 4),
                    *sub_pcts,
                    qs.richness_s,
                    round(qs.shannon_ln, 6),
                    round(qs.simpson_1_minus_d, 6),
                    round(qs.pielou_j, 6) if qs.pielou_j is not None else "",
                    round(qs.hill_q1, 6),
                    round(qs.hill_q2, 6),
                    round(qs.berger_parker_d, 6),
                    round(qs.margalef_dmg, 6),
                ]
            )

    # 3. Long Tidy Point Cover Table (tidyverse / ggplot2)
    tidy_pts_path = out_dir / f"{prefix}_tidy_points.csv"
    with tidy_pts_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "quadrat_id",
                "site_id",
                "transect_id",
                "replicate",
                "domain",
                "major_code",
                "code",
                "name",
                "count",
                "pct_valid_bottom",
                "pct_biotic_only",
                "pct_total_points",
            ]
        )
        for qs in batch.quadrat_stats:
            for r in qs.subcategory_rows:
                writer.writerow(
                    [
                        qs.quadrat_id,
                        qs.site_id,
                        qs.transect_id,
                        qs.replicate,
                        r.domain.value,
                        r.major_code,
                        r.code,
                        r.name,
                        r.count,
                        round(r.pct_valid_bottom, 4),
                        round(r.pct_biotic_only, 4),
                        round(r.pct_total_points, 4),
                    ]
                )

    # 4. Long Tidy Planar Areas & Lengths Table
    tidy_shp_path = out_dir / f"{prefix}_tidy_shapes.csv"
    with tidy_shp_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "quadrat_id",
                "site_id",
                "transect_id",
                "domain",
                "code",
                "name",
                "area_shape_count",
                "total_area_cm2",
                "mean_area_cm2",
                "total_perimeter_cm",
                "line_shape_count",
                "total_length_cm",
                "mean_length_cm",
            ]
        )
        for qs in batch.quadrat_stats:
            for sr in qs.shape_rows:
                writer.writerow(
                    [
                        qs.quadrat_id,
                        qs.site_id,
                        qs.transect_id,
                        sr.domain.value,
                        sr.code,
                        sr.name,
                        sr.area_shape_count,
                        round(sr.total_area_cm2, 4),
                        round(sr.mean_area_cm2, 4),
                        round(sr.total_perimeter_cm, 4),
                        sr.line_shape_count,
                        round(sr.total_length_cm, 4),
                        round(sr.mean_length_cm, 4),
                    ]
                )

    return {
        "community_matrix": comm_path,
        "substrate_env_matrix": env_path,
        "tidy_points": tidy_pts_path,
        "tidy_shapes": tidy_shp_path,
    }


def export_batch_to_xlsx(
    batch: BatchStats,
    output_path: str | Path,
    *,
    annotations: Sequence[QuadratAnnotation] | None = None,
    catalog: TaxonomyCatalog | None = None,
    dataset_name: str | None = None,
) -> Path:
    """Export a zero-dependency 6-sheet CPCe-layout OpenXML (.xlsx) workbook with live Excel formulas."""
    return write_cpce_xlsx(
        batch,
        output_path,
        annotations=annotations,
        catalog=catalog,
        dataset_name=dataset_name,
    )
