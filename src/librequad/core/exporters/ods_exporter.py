"""Native OASIS OpenDocument Spreadsheet (.ods) exporter for LibreOffice Calc with live OpenFormula formulas."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from librequad.core.models import EcologicalDomain, QuadratAnnotation, TaxonomyCatalog
from librequad.core.sampling import make_point_label
from librequad.core.stats import BatchStats


def col_letter(col_idx_1based: int) -> str:
    """Convert 1-based column index to spreadsheet column letters ('A', 'B', ..., 'AA')."""
    return make_point_label(col_idx_1based, style="alpha")


@dataclass(slots=True)
class OdsCell:
    """Typed cell representation supporting strings, floats, integers, and OpenFormula expressions."""

    value: str | float | int | None
    style: str = "ce-default"
    formula: str | None = None
    decimals: int = 2


def str_cell(text: str, style: str = "ce-default") -> OdsCell:
    return OdsCell(value=text, style=style)


def int_cell(val: int, style: str = "ce-int", formula: str | None = None) -> OdsCell:
    return OdsCell(value=int(val), style=style, formula=formula, decimals=0)


def num_cell(val: float | None, style: str = "ce-num", formula: str | None = None, decimals: int = 2) -> OdsCell:
    if val is None or not math.isfinite(val):
        return OdsCell(value="N/A", style="ce-default")
    return OdsCell(value=float(val), style=style, formula=formula, decimals=decimals)


def _xml_attr(val: str) -> str:
    return xml_escape(val, {'"': "&quot;"})


def _render_cell_xml(cell: OdsCell) -> str:
    style_attr = f' table:style-name="{_xml_attr(cell.style)}"' if cell.style else ""
    formula_attr = f' table:formula="{_xml_attr(cell.formula)}"' if cell.formula else ""

    if isinstance(cell.value, bool) or cell.value is None:
        return f"<table:table-cell{style_attr}/>"

    if isinstance(cell.value, (int, float)):
        v_num = float(cell.value)
        disp = f"{int(round(v_num))}" if cell.decimals == 0 else f"{v_num:.{cell.decimals}f}"
        return (
            f'<table:table-cell{style_attr}{formula_attr} office:value-type="float" '
            f'office:value="{v_num:.8g}"><text:p>{xml_escape(disp)}</text:p></table:table-cell>'
        )

    txt = xml_escape(str(cell.value))
    return (
        f'<table:table-cell{style_attr}{formula_attr} office:value-type="string">'
        f"<text:p>{txt}</text:p></table:table-cell>"
    )


def _pick_ods_col_style(max_chars: int) -> str:
    if max_chars <= 10:
        return "co-narrow"
    if max_chars <= 18:
        return "co-std"
    if max_chars <= 28:
        return "co-med"
    return "co-wide"


def _render_sheet_xml(sheet_name: str, rows: list[list[OdsCell]]) -> str:
    max_cols = max((len(r) for r in rows), default=1)
    parts: list[str] = [f'<table:table table:name="{_xml_attr(sheet_name)}">']

    # Compute content-aware column widths (sample up to first 200 rows for speed)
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

    # Run-length encode consecutive identical column styles
    col_styles = [_pick_ods_col_style(n) for n in col_max_len]
    idx = 0
    while idx < len(col_styles):
        st = col_styles[idx]
        run = 1
        while idx + run < len(col_styles) and col_styles[idx + run] == st:
            run += 1
        if run == 1:
            parts.append(f'<table:table-column table:style-name="{st}"/>')
        else:
            parts.append(f'<table:table-column table:style-name="{st}" table:number-columns-repeated="{run}"/>')
        idx += run

    for row in rows:
        parts.append("<table:table-row>")
        for cell in row:
            parts.append(_render_cell_xml(cell))
        parts.append("</table:table-row>")

    parts.append("</table:table>")
    return "".join(parts)


def _build_styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-styles '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
        'office:version="1.2">'
        "<office:styles>"
        '<style:default-style style:family="table-cell">'
        '<style:text-properties style:font-name="Liberation Sans" fo:font-size="10pt"/>'
        "</style:default-style>"
        '<style:style style:name="QAQC-Warn" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#FFF3CD"/>'
        '<style:text-properties fo:color="#856404" fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="QAQC-Crit" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#F8D7DA"/>'
        '<style:text-properties fo:color="#721C24" fo:font-weight="bold"/>'
        "</style:style>"
        "</office:styles>"
        "</office:document-styles>"
    )


def _build_manifest_xml(*, include_settings: bool = False) -> str:
    settings_entry = (
        '<manifest:file-entry manifest:full-path="settings.xml" manifest:media-type="text/xml"/>'
        if include_settings
        else ""
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
        'manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" '
        'manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
        '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
        f"{settings_entry}"
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
        "</manifest:manifest>"
    )


def _build_settings_xml(
    freeze_map: dict[str, tuple[int, int]],
    *,
    active_sheet: str = "Data Summary",
) -> str:
    """Build ODF 1.2 `settings.xml` with LibreOffice Calc Freeze Panes per sheet."""
    table_entries: list[str] = []
    for s_name, (fx, fy) in freeze_map.items():
        h_mode = 2 if fx > 0 else 0
        v_mode = 2 if fy > 0 else 0
        active_range = 3 if (fx > 0 and fy > 0) else (2 if fy > 0 else 1)
        table_entries.append(
            f'<config:config-item-map-entry config:name="{_xml_attr(s_name)}">'
            f'<config:config-item config:name="HorizontalSplitMode" config:type="short">{h_mode}</config:config-item>'
            f'<config:config-item config:name="VerticalSplitMode" config:type="short">{v_mode}</config:config-item>'
            f'<config:config-item config:name="HorizontalSplitPosition" config:type="int">{fx}</config:config-item>'
            f'<config:config-item config:name="VerticalSplitPosition" config:type="int">{fy}</config:config-item>'
            f'<config:config-item config:name="ActiveSplitRange" config:type="short">{active_range}</config:config-item>'
            "</config:config-item-map-entry>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-settings '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0" '
        'xmlns:ooo="http://openoffice.org/2004/office" '
        'office:version="1.2">'
        "<office:settings>"
        '<config:config-item-set config:name="ooo:view-settings">'
        '<config:config-item-map-indexed config:name="Views">'
        "<config:config-item-map-entry>"
        '<config:config-item config:name="ViewId" config:type="string">view1</config:config-item>'
        '<config:config-item-map-named config:name="Tables">'
        f'{"".join(table_entries)}'
        "</config:config-item-map-named>"
        f'<config:config-item config:name="ActiveTable" config:type="string">{_xml_attr(active_sheet)}</config:config-item>'
        "</config:config-item-map-entry>"
        "</config:config-item-map-indexed>"
        "</config:config-item-set>"
        "</office:settings>"
        "</office:document-settings>"
    )


def _build_content_xml(
    sheets: list[tuple[str, list[list[OdsCell]]]],
    *,
    autofilter_sheets: Sequence[str] | None = None,
) -> str:
    sheet_blocks = "".join(_render_sheet_xml(name, rows) for name, rows in sheets)
    db_ranges_xml = ""
    if autofilter_sheets:
        af_set = set(autofilter_sheets)
        db_entries: list[str] = []
        db_idx = 0
        for name, rows in sheets:
            if name not in af_set or not rows:
                continue
            max_cols = max((len(r) for r in rows), default=1)
            q_name = "'" + name.replace("'", "''") + "'"
            addr = f"{q_name}.A1:{q_name}.{col_letter(max_cols)}{len(rows)}"
            db_entries.append(
                f'<table:database-range table:name="__Anonymous_Sheet_DB__{db_idx}" '
                f'table:target-range-address="{_xml_attr(addr)}" '
                'table:display-filter-buttons="true"/>'
            )
            db_idx += 1
        if db_entries:
            db_ranges_xml = f"<table:database-ranges>{''.join(db_entries)}</table:database-ranges>"

    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
        'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
        'xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0" '
        'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2" '
        'office:version="1.2">'
        "<office:automatic-styles>"
        '<number:number-style style:name="N-dec2">'
        '<number:number number:decimal-places="2" number:min-integer-digits="1"/>'
        "</number:number-style>"
        '<number:number-style style:name="N-dec4">'
        '<number:number number:decimal-places="4" number:min-integer-digits="1"/>'
        "</number:number-style>"
        '<number:number-style style:name="N-int">'
        '<number:number number:decimal-places="0" number:min-integer-digits="1"/>'
        "</number:number-style>"
        '<style:style style:name="co-narrow" style:family="table-column">'
        '<style:table-column-properties style:column-width="2.4cm"/>'
        "</style:style>"
        '<style:style style:name="co-std" style:family="table-column">'
        '<style:table-column-properties style:column-width="3.4cm"/>'
        "</style:style>"
        '<style:style style:name="co-med" style:family="table-column">'
        '<style:table-column-properties style:column-width="5.2cm"/>'
        "</style:style>"
        '<style:style style:name="co-wide" style:family="table-column">'
        '<style:table-column-properties style:column-width="8.2cm"/>'
        "</style:style>"
        '<style:style style:name="ce-default" style:family="table-cell"/>'
        '<style:style style:name="ce-num" style:family="table-cell" style:data-style-name="N-dec2">'
        '<style:paragraph-properties fo:text-align="end"/>'
        "</style:style>"
        '<style:style style:name="ce-idx" style:family="table-cell" style:data-style-name="N-dec4">'
        '<style:paragraph-properties fo:text-align="end"/>'
        "</style:style>"
        '<style:style style:name="ce-int" style:family="table-cell" style:data-style-name="N-int">'
        '<style:paragraph-properties fo:text-align="end"/>'
        "</style:style>"
        '<style:style style:name="ce-hdr-main" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#1D3557" fo:padding="0.12cm"/>'
        '<style:text-properties fo:color="#FFFFFF" fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-hdr-biotic" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#2D6A4F" fo:padding="0.10cm"/>'
        '<style:text-properties fo:color="#FFFFFF" fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-hdr-sub" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#8D6E63" fo:padding="0.10cm"/>'
        '<style:text-properties fo:color="#FFFFFF" fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-hdr-tws" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#5C677D" fo:padding="0.10cm"/>'
        '<style:text-properties fo:color="#FFFFFF" fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-total-lbl" style:family="table-cell">'
        '<style:table-cell-properties fo:background-color="#E9ECEF"/>'
        '<style:text-properties fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-total-num" style:family="table-cell" style:data-style-name="N-dec2">'
        '<style:table-cell-properties fo:background-color="#E9ECEF"/>'
        '<style:paragraph-properties fo:text-align="end"/>'
        '<style:text-properties fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-total-int" style:family="table-cell" style:data-style-name="N-int">'
        '<style:table-cell-properties fo:background-color="#E9ECEF"/>'
        '<style:paragraph-properties fo:text-align="end"/>'
        '<style:text-properties fo:font-weight="bold"/>'
        "</style:style>"
        '<style:style style:name="ce-qaqc-tws" style:family="table-cell" style:data-style-name="N-dec2">'
        '<style:paragraph-properties fo:text-align="end"/>'
        '<style:map style:condition="cell-content()&gt;20" style:apply-style-name="QAQC-Crit"/>'
        '<style:map style:condition="cell-content()&gt;10" style:apply-style-name="QAQC-Warn"/>'
        "</style:style>"
        "</office:automatic-styles>"
        "<office:body><office:spreadsheet>"
        f"{sheet_blocks}"
        f"{db_ranges_xml}"
        "</office:spreadsheet></office:body>"
        "</office:document-content>"
    )


def _domain_label(dom: EcologicalDomain, lang: str) -> str:
    es = lang == "es"
    if dom == EcologicalDomain.BIOTIC:
        return "BIÓTICO" if es else "BIOTIC"
    if dom == EcologicalDomain.SUBSTRATE:
        return "SUSTRATO" if es else "SUBSTRATE"
    return "TWS (EXCLUIDO)" if es else "TWS (EXCLUDED)"


def _domain_hdr_style(dom: EcologicalDomain) -> str:
    if dom == EcologicalDomain.BIOTIC:
        return "ce-hdr-biotic"
    if dom == EcologicalDomain.SUBSTRATE:
        return "ce-hdr-sub"
    return "ce-hdr-tws"


def export_batch_to_ods(
    batch: BatchStats,
    output_path: str | Path,
    *,
    lang: str = "es",
    annotations: Sequence[QuadratAnnotation] | None = None,
    catalog: TaxonomyCatalog | None = None,
    dataset_name: str | None = None,
    layout: str = "cpce",
) -> Path:
    """Generate a multi-tab native LibreOffice Calc (.ods) workbook with live OpenFormula formulas.

    Defaults to `layout='cpce'` (6 CPCe-compatible sheets with strictly biotic Shannon & Simpson);
    pass `layout='3domains'` for the compact 3-domain summary tabs.
    """
    if layout.strip().lower() == "cpce":
        from librequad.core.exporters.cpce_workbook import write_cpce_ods

        return write_cpce_ods(
            batch,
            output_path,
            annotations=annotations,
            catalog=catalog,
            dataset_name=dataset_name,
        )

    es = lang.strip().lower() == "es"
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    k = batch.quadrat_count

    # ------------------------------------------------------------------
    # Sheet 1: Resumen_Lote / Batch_Summary
    # ------------------------------------------------------------------
    s1_name = "Resumen_Lote" if es else "Batch_Summary"
    s1: list[list[OdsCell]] = [
        [
            str_cell(
                f"LibreQuad — {'Resumen Ecológico de 3 Dominios' if es else '3-Domain Ecological Summary'} (N={k})",
                "ce-hdr-main",
            )
        ],
        [],
        [
            str_cell("Indicador Global" if es else "Global Metric", "ce-hdr-main"),
            str_cell("Dominio" if es else "Domain", "ce-hdr-main"),
            str_cell("Media (%)" if es else "Mean (%)", "ce-hdr-main"),
            str_cell("DE (SD)" if es else "SD", "ce-hdr-main"),
            str_cell("EE (SE)" if es else "SE", "ce-hdr-main"),
        ],
        [
            str_cell("Cobertura Biótica Total (sobre fondo válido)" if es else "Total Biotic Cover (% valid bottom)", "ce-total-lbl"),
            str_cell(_domain_label(EcologicalDomain.BIOTIC, lang), "ce-hdr-biotic"),
            num_cell(batch.mean_biotic_valid_pct, "ce-total-num"),
            num_cell(batch.sd_biotic_valid_pct, "ce-num"),
            num_cell(batch.se_biotic_valid_pct, "ce-num"),
        ],
        [
            str_cell("Sustrato Abiótico Libre (sobre fondo válido)" if es else "Free Abiotic Substrate (% valid bottom)", "ce-total-lbl"),
            str_cell(_domain_label(EcologicalDomain.SUBSTRATE, lang), "ce-hdr-sub"),
            num_cell(batch.mean_substrate_valid_pct, "ce-total-num"),
            num_cell(batch.sd_substrate_valid_pct, "ce-num"),
            num_cell(batch.se_substrate_valid_pct, "ce-num"),
        ],
        [
            str_cell("Coral Vivo (modo compatibilidad CPCe)" if es else "Live Coral (CPCe compatibility)", "ce-default"),
            str_cell(_domain_label(EcologicalDomain.BIOTIC, lang), "ce-default"),
            num_cell(batch.mean_live_coral_valid_pct, "ce-num"),
            num_cell(batch.sd_live_coral_valid_pct, "ce-num"),
            num_cell(batch.se_live_coral_valid_pct, "ce-num"),
        ],
        [
            str_cell("Artefactos / No Observable (TWS sobre total)" if es else "Artifacts / TWS (% of total points)", "ce-default"),
            str_cell(_domain_label(EcologicalDomain.EXCLUDED, lang), "ce-hdr-tws"),
            num_cell(batch.mean_tws_total_pct, "ce-num"),
            str_cell("—"),
            str_cell("—"),
        ],
        [
            str_cell("Verificación Fondo Válido (Biota + Sustrato)" if es else "Valid Bottom Check (Biota + Substrate)", "ce-total-lbl"),
            str_cell("100% FONDO" if es else "100% BOTTOM", "ce-total-lbl"),
            num_cell(
                batch.mean_biotic_valid_pct + batch.mean_substrate_valid_pct,
                "ce-total-num",
                formula="of:=SUM([.C4:.C5])",
            ),
            str_cell("—"),
            str_cell("—"),
        ],
        [],
        [
            str_cell("Biodiversidad (Exclusivamente sobre BIOTA)" if es else "Biodiversity (Strictly BIOTIC taxa)", "ce-hdr-biotic"),
            str_cell("Media Cuadrantes" if es else "Quadrat Mean", "ce-hdr-biotic"),
            str_cell("DE Cuadrantes" if es else "Quadrat SD", "ce-hdr-biotic"),
            str_cell("Acumulado Lote (Pooled)" if es else "Pooled Batch", "ce-hdr-biotic"),
        ],
        [
            str_cell("Riqueza de especies vivas (S)" if es else "Living Species Richness (S)"),
            num_cell(batch.mean_richness_s),
            num_cell(batch.sd_richness_s),
            int_cell(batch.pooled_richness_s),
        ],
        [
            str_cell("Shannon-Wiener H' (base ln)" if es else "Shannon-Wiener H' (ln)"),
            num_cell(batch.mean_shannon_ln, "ce-idx", decimals=4),
            num_cell(batch.sd_shannon_ln, "ce-idx", decimals=4),
            num_cell(batch.pooled_shannon_ln, "ce-idx", decimals=4),
        ],
        [
            str_cell("Diversidad de Simpson (1 - D)" if es else "Simpson Diversity (1 - D)"),
            num_cell(batch.mean_simpson_1_minus_d, "ce-idx", decimals=4),
            num_cell(batch.sd_simpson_1_minus_d, "ce-idx", decimals=4),
            num_cell(batch.pooled_simpson_1_minus_d, "ce-idx", decimals=4),
        ],
        [
            str_cell("Equitatividad de Pielou (J')" if es else "Pielou Evenness (J')"),
            num_cell(batch.mean_pielou_j, "ce-idx", decimals=4),
            str_cell("—"),
            num_cell(batch.pooled_pielou_j, "ce-idx", decimals=4),
        ],
        [],
        [
            str_cell("Código" if es else "Code", "ce-hdr-main"),
            str_cell("Grupo Funcional Mayor" if es else "Major Functional Group", "ce-hdr-main"),
            str_cell("Dominio" if es else "Domain", "ce-hdr-main"),
            str_cell("Puntos" if es else "Points", "ce-hdr-main"),
            str_cell("Media % Fondo" if es else "Mean % Bottom", "ce-hdr-main"),
            str_cell("DE (SD)" if es else "SD", "ce-hdr-main"),
            str_cell("EE (SE)" if es else "SE", "ce-hdr-main"),
            str_cell("Media % Biótico" if es else "Mean % Biotic", "ce-hdr-main"),
        ],
    ]
    for ms in batch.major_summaries:
        s1.append(
            [
                str_cell(ms.code),
                str_cell(ms.name),
                str_cell(_domain_label(ms.domain, lang), _domain_hdr_style(ms.domain)),
                int_cell(ms.total_count),
                num_cell(ms.mean_valid_pct),
                num_cell(ms.sd_valid_pct),
                num_cell(ms.se_valid_pct),
                num_cell(ms.mean_biotic_pct),
            ]
        )

    # ------------------------------------------------------------------
    # Sheet 2: Cobertura_Por_Cuadrante (% Fondo Válido + live AVERAGE/STDEV/SUM formulas!)
    # ------------------------------------------------------------------
    s2_name = "Cobertura_Por_Cuadrante" if es else "Per_Quadrat_Cover"
    q_headers = [str_cell(qs.quadrat_id, "ce-hdr-main") for qs in batch.quadrat_stats]
    s2: list[list[OdsCell]] = [
        [
            str_cell("Código" if es else "Code", "ce-hdr-main"),
            str_cell("Categoría / Especie" if es else "Category / Species", "ce-hdr-main"),
            str_cell("Grupo" if es else "Group", "ce-hdr-main"),
            str_cell("Dominio" if es else "Domain", "ce-hdr-main"),
            *q_headers,
            str_cell("Media (%)" if es else "Mean (%)", "ce-hdr-main"),
            str_cell("DE (SD)" if es else "SD", "ce-hdr-main"),
        ]
    ]

    valid_subs = [s for s in batch.subcategory_summaries if s.domain != EcologicalDomain.EXCLUDED]
    first_q_col = col_letter(5)  # Column E
    last_q_col = col_letter(4 + max(1, k))

    sub_q_lookup = [
        {r.code.upper(): r.pct_valid_bottom for r in qs.subcategory_rows}
        for qs in batch.quadrat_stats
    ]

    for row_offset, sub_s in enumerate(valid_subs):
        excel_row = 2 + row_offset
        q_cells: list[OdsCell] = []
        for qi in range(k):
            val = sub_q_lookup[qi].get(sub_s.code.upper(), 0.0)
            q_cells.append(num_cell(val))

        avg_f = f"of:=AVERAGE([.{first_q_col}{excel_row}:.{last_q_col}{excel_row}])" if k >= 1 else None
        sd_f = f"of:=STDEV([.{first_q_col}{excel_row}:.{last_q_col}{excel_row}])" if k >= 2 else None
        s2.append(
            [
                str_cell(sub_s.code),
                str_cell(sub_s.name),
                str_cell(sub_s.major_code),
                str_cell(_domain_label(sub_s.domain, lang), _domain_hdr_style(sub_s.domain)),
                *q_cells,
                num_cell(sub_s.mean_valid_pct, "ce-total-num", formula=avg_f),
                num_cell(sub_s.sd_valid_pct, "ce-num", formula=sd_f),
            ]
        )

    if valid_subs and k >= 1:
        last_data_row = 1 + len(valid_subs)
        sum_row_idx = last_data_row + 1
        sum_cells: list[OdsCell] = []
        for qi in range(k):
            c_let = col_letter(5 + qi)
            col_total = batch.quadrat_stats[qi].biotic_cover_valid_pct + batch.quadrat_stats[qi].substrate_cover_valid_pct
            sum_cells.append(
                num_cell(col_total, "ce-total-num", formula=f"of:=SUM([.{c_let}2:.{c_let}{last_data_row}])")
            )
        mean_col_let = col_letter(5 + k)
        s2.append(
            [
                str_cell("TOTAL", "ce-total-lbl"),
                str_cell("Fondo Válido (Biota + Sustrato)" if es else "Valid Bottom (Biota + Substrate)", "ce-total-lbl"),
                str_cell("", "ce-total-lbl"),
                str_cell("100%", "ce-total-lbl"),
                *sum_cells,
                num_cell(
                    batch.mean_biotic_valid_pct + batch.mean_substrate_valid_pct,
                    "ce-total-num",
                    formula=f"of:=AVERAGE([.{first_q_col}{sum_row_idx}:.{last_q_col}{sum_row_idx}])",
                ),
                str_cell("—", "ce-total-lbl"),
            ]
        )

    # ------------------------------------------------------------------
    # Sheet 3: Comunidad_Biotica (Strictly BIOTIC counts & diversity per quadrat)
    # ------------------------------------------------------------------
    s3_name = "Comunidad_Biotica" if es else "Biotic_Community"
    s3: list[list[OdsCell]] = [
        [
            str_cell("Cuadrante" if es else "Quadrat", "ce-hdr-biotic"),
            str_cell("Sitio" if es else "Site", "ce-hdr-biotic"),
            str_cell("Transecta" if es else "Transect", "ce-hdr-biotic"),
            str_cell("Puntos Bióticos" if es else "Biotic Points", "ce-hdr-biotic"),
            str_cell("% Cobertura Biótica" if es else "% Biotic Cover", "ce-hdr-biotic"),
            str_cell("Riqueza (S)" if es else "Richness (S)", "ce-hdr-biotic"),
            str_cell("Shannon H' (ln)", "ce-hdr-biotic"),
            str_cell("Shannon H' (log2)", "ce-hdr-biotic"),
            str_cell("Shannon H' (log10)", "ce-hdr-biotic"),
            str_cell("Simpson (1 - D)", "ce-hdr-biotic"),
            str_cell("Dominancia (D)" if es else "Dominance (D)", "ce-hdr-biotic"),
            str_cell("Pielou (J')", "ce-hdr-biotic"),
        ]
    ]
    for qs in batch.quadrat_stats:
        s3.append(
            [
                str_cell(qs.quadrat_id),
                str_cell(qs.site_id),
                str_cell(qs.transect_id),
                int_cell(qs.biotic_points),
                num_cell(qs.biotic_cover_valid_pct),
                int_cell(qs.richness_s),
                num_cell(qs.shannon_ln, "ce-idx", decimals=4),
                num_cell(qs.shannon_log2, "ce-idx", decimals=4),
                num_cell(qs.shannon_log10, "ce-idx", decimals=4),
                num_cell(qs.simpson_1_minus_d, "ce-idx", decimals=4),
                num_cell(qs.simpson_dominance_d, "ce-idx", decimals=4),
                num_cell(qs.pielou_j, "ce-idx", decimals=4),
            ]
        )

    # ------------------------------------------------------------------
    # Sheet 4: Sustratos_Habitat (Discriminated Abiotic Substrates + EXIF/GPS)
    # ------------------------------------------------------------------
    s4_name = "Sustratos_Habitat" if es else "Substrates_Habitat"
    sub_cats = [s for s in batch.subcategory_summaries if s.domain == EcologicalDomain.SUBSTRATE]
    s4_hdr = [
        str_cell("Cuadrante" if es else "Quadrat", "ce-hdr-sub"),
        str_cell("Sitio" if es else "Site", "ce-hdr-sub"),
        str_cell("Transecta" if es else "Transect", "ce-hdr-sub"),
        str_cell("Latitud GPS" if es else "GPS Lat", "ce-hdr-sub"),
        str_cell("Longitud GPS" if es else "GPS Lon", "ce-hdr-sub"),
        str_cell("Profundidad (m)" if es else "Depth (m)", "ce-hdr-sub"),
        str_cell("% Biota Total" if es else "% Total Biota", "ce-hdr-biotic"),
        str_cell("% Sustrato Libre Total" if es else "% Free Substrate", "ce-hdr-sub"),
        *[str_cell(f"{sc.code} (%)", "ce-hdr-sub") for sc in sub_cats],
    ]
    s4: list[list[OdsCell]] = [s4_hdr]
    for qi, qs in enumerate(batch.quadrat_stats):
        s4.append(
            [
                str_cell(qs.quadrat_id),
                str_cell(qs.site_id),
                str_cell(qs.transect_id),
                num_cell(qs.gps_lat, "ce-idx", decimals=5) if qs.gps_lat is not None else str_cell(""),
                num_cell(qs.gps_lon, "ce-idx", decimals=5) if qs.gps_lon is not None else str_cell(""),
                num_cell(qs.depth_m) if qs.depth_m is not None else str_cell(""),
                num_cell(qs.biotic_cover_valid_pct),
                num_cell(qs.substrate_cover_valid_pct),
                *[num_cell(sub_q_lookup[qi].get(sc.code.upper(), 0.0)) for sc in sub_cats],
            ]
        )

    # ------------------------------------------------------------------
    # Sheet 5: Areas_y_Longitudes (Planar cm² & Linear cm)
    # ------------------------------------------------------------------
    s5_name = "Areas_y_Longitudes" if es else "Areas_and_Lengths"
    s5: list[list[OdsCell]] = [
        [
            str_cell("Código" if es else "Code", "ce-hdr-main"),
            str_cell("Categoría / Especie" if es else "Category / Species", "ce-hdr-main"),
            str_cell("Dominio" if es else "Domain", "ce-hdr-main"),
            str_cell("N Colonias/Parches" if es else "N Area Shapes", "ce-hdr-main"),
            str_cell("Área Total (cm²)" if es else "Total Area (cm²)", "ce-hdr-main"),
            str_cell("Área Media (cm²)" if es else "Mean Area (cm²)", "ce-hdr-main"),
            str_cell("Perímetro Total (cm)" if es else "Total Perimeter (cm)", "ce-hdr-main"),
            str_cell("N Líneas" if es else "N Lines", "ce-hdr-main"),
            str_cell("Longitud Total (cm)" if es else "Total Length (cm)", "ce-hdr-main"),
            str_cell("Longitud Media (cm)" if es else "Mean Length (cm)", "ce-hdr-main"),
        ]
    ]
    for sr in batch.shape_summaries:
        s5.append(
            [
                str_cell(sr.code),
                str_cell(sr.name),
                str_cell(_domain_label(sr.domain, lang), _domain_hdr_style(sr.domain)),
                int_cell(sr.area_shape_count),
                num_cell(sr.total_area_cm2),
                num_cell(sr.mean_area_cm2),
                num_cell(sr.total_perimeter_cm),
                int_cell(sr.line_shape_count),
                num_cell(sr.total_length_cm),
                num_cell(sr.mean_length_cm),
            ]
        )
    if batch.shape_summaries:
        end_r = 1 + len(batch.shape_summaries)
        s5.append(
            [
                str_cell("TOTAL", "ce-total-lbl"),
                str_cell("", "ce-total-lbl"),
                str_cell("", "ce-total-lbl"),
                int_cell(
                    sum(s.area_shape_count for s in batch.shape_summaries),
                    "ce-total-int",
                    formula=f"of:=SUM([.D2:.D{end_r}])",
                ),
                num_cell(
                    sum(s.total_area_cm2 for s in batch.shape_summaries),
                    "ce-total-num",
                    formula=f"of:=SUM([.E2:.E{end_r}])",
                ),
                str_cell("—", "ce-total-lbl"),
                num_cell(
                    sum(s.total_perimeter_cm for s in batch.shape_summaries),
                    "ce-total-num",
                    formula=f"of:=SUM([.G2:.G{end_r}])",
                ),
                int_cell(
                    sum(s.line_shape_count for s in batch.shape_summaries),
                    "ce-total-int",
                    formula=f"of:=SUM([.H2:.H{end_r}])",
                ),
                num_cell(
                    sum(s.total_length_cm for s in batch.shape_summaries),
                    "ce-total-num",
                    formula=f"of:=SUM([.I2:.I{end_r}])",
                ),
                str_cell("—", "ce-total-lbl"),
            ]
        )

    # ------------------------------------------------------------------
    # Sheet 6: Calidad_TWS (Photo QC, excluded TWS, unassigned)
    # ------------------------------------------------------------------
    s6_name = "Calidad_TWS" if es else "Photo_QC_TWS"
    s6: list[list[OdsCell]] = [
        [
            str_cell("Cuadrante" if es else "Quadrat", "ce-hdr-tws"),
            str_cell("Puntos Totales" if es else "Total Points", "ce-hdr-tws"),
            str_cell("Puntos Fondo Válido" if es else "Valid Bottom Points", "ce-hdr-tws"),
            str_cell("Puntos TWS (Excluidos)" if es else "Excluded TWS Points", "ce-hdr-tws"),
            str_cell("% TWS", "ce-hdr-tws"),
            str_cell("Sin Asignar" if es else "Unassigned", "ce-hdr-tws"),
            str_cell("Estado Calidad" if es else "QC Status", "ce-hdr-tws"),
        ]
    ]
    for qs in batch.quadrat_stats:
        qc_flag = ("ALERTA >20% TWS" if es else "WARN >20% TWS") if qs.tws_quality_warning else "OK"
        s6.append(
            [
                str_cell(qs.quadrat_id),
                int_cell(qs.total_points),
                int_cell(qs.valid_bottom_points),
                int_cell(qs.excluded_tws_points),
                num_cell(qs.excluded_tws_total_pct),
                int_cell(qs.unassigned_points),
                str_cell(qc_flag),
            ]
        )

    sheets = [
        (s1_name, s1),
        (s2_name, s2),
        (s3_name, s3),
        (s4_name, s4),
        (s5_name, s5),
        (s6_name, s6),
    ]

    with zipfile.ZipFile(out, "w") as zf:
        # OASIS ODF spec requires uncompressed 'mimetype' as the very first ZIP entry
        zinfo = zipfile.ZipInfo("mimetype")
        zinfo.compress_type = zipfile.ZIP_STORED
        zf.writestr(zinfo, b"application/vnd.oasis.opendocument.spreadsheet")
        zf.writestr("META-INF/manifest.xml", _build_manifest_xml().encode("utf-8"), zipfile.ZIP_DEFLATED)
        zf.writestr("styles.xml", _build_styles_xml().encode("utf-8"), zipfile.ZIP_DEFLATED)
        zf.writestr("content.xml", _build_content_xml(sheets).encode("utf-8"), zipfile.ZIP_DEFLATED)

    return out


def open_in_libreoffice_calc(ods_path: str | Path) -> bool:
    """Launch LibreOffice Calc (or system default spreadsheet handler) on `ods_path` asynchronously."""
    target = Path(ods_path).resolve()
    if not target.is_file():
        return False

    try:
        for exe in ("libreoffice", "soffice"):
            found = shutil.which(exe)
            if found:
                subprocess.Popen([found, "--calc", str(target)], start_new_session=True)
                return True
        if sys.platform.startswith("linux") and shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(target)], start_new_session=True)
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(target)], start_new_session=True)
            return True
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
            return True
    except OSError:
        return False
    return False
