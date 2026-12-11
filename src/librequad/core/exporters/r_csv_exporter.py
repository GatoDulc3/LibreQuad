"""R (vegan & tidyverse) CSV matrix exporters and pure-stdlib .xlsx workbook writer."""

from __future__ import annotations

import csv
import math
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from librequad.core.exporters.ods_exporter import col_letter
from librequad.core.models import EcologicalDomain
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


def _xlsx_sheet_xml(rows: list[list[object]]) -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
    ]
    for r_idx, row in enumerate(rows, start=1):
        parts.append(f'<row r="{r_idx}">')
        for c_idx, val in enumerate(row, start=1):
            ref = f"{col_letter(c_idx)}{r_idx}"
            if val is None or val == "":
                continue
            if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
                parts.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                parts.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(str(val))}</t></is></c>'
                )
        parts.append("</row>")
    parts.append("</sheetData></worksheet>")
    return "".join(parts)


def export_batch_to_xlsx(batch: BatchStats, output_path: str | Path) -> Path:
    """Export a zero-dependency OpenXML (.xlsx) multi-sheet summary workbook for colleagues."""
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    sheet1: list[list[object]] = [
        ["Code", "Category", "Major_Group", "Domain", "Total_Points", "Mean_Valid_Pct", "SD_Valid_Pct", "SE_Valid_Pct"]
    ]
    for s in batch.subcategory_summaries:
        sheet1.append(
            [
                s.code,
                s.name,
                s.major_code,
                s.domain.value,
                s.total_count,
                round(s.mean_valid_pct, 4),
                round(s.sd_valid_pct, 4),
                round(s.se_valid_pct, 4),
            ]
        )

    sheet2: list[list[object]] = [
        [
            "Quadrat",
            "Site",
            "Transect",
            "Valid_Points",
            "Biotic_Pct",
            "Substrate_Pct",
            "Live_Coral_Pct",
            "TWS_Excluded_Pct",
            "Richness_S",
            "Shannon_ln",
            "Simpson_1_minus_D",
            "Pielou_J",
        ]
    ]
    for qs in batch.quadrat_stats:
        sheet2.append(
            [
                qs.quadrat_id,
                qs.site_id,
                qs.transect_id,
                qs.valid_bottom_points,
                round(qs.biotic_cover_valid_pct, 4),
                round(qs.substrate_cover_valid_pct, 4),
                round(qs.live_coral_cover_valid_pct, 4),
                round(qs.excluded_tws_total_pct, 4),
                qs.richness_s,
                round(qs.shannon_ln, 4),
                round(qs.simpson_1_minus_d, 4),
                round(qs.pielou_j, 4) if qs.pielou_j is not None else "",
            ]
        )

    sheet3: list[list[object]] = [
        ["Code", "Name", "Domain", "N_Areas", "Total_Area_cm2", "Mean_Area_cm2", "N_Lines", "Total_Length_cm"]
    ]
    for sr in batch.shape_summaries:
        sheet3.append(
            [
                sr.code,
                sr.name,
                sr.domain.value,
                sr.area_shape_count,
                round(sr.total_area_cm2, 4),
                round(sr.mean_area_cm2, 4),
                sr.line_shape_count,
                round(sr.total_length_cm, 4),
            ]
        )

    sheets = [
        ("Summary_3Domains", sheet1),
        ("Per_Quadrat_Diversity", sheet2),
        ("Areas_Lengths", sheet3),
    ]

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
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
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        + "".join(
            f'<sheet name="{xml_escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _) in enumerate(sheets, start=1)
        )
        + "</sheets></workbook>"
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
        + "</Relationships>"
    )

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("xl/workbook.xml", wb_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels.encode("utf-8"))
        for i, (_, rows) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _xlsx_sheet_xml(rows).encode("utf-8"))

    return out
