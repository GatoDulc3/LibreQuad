"""Multivariate ecological report exporters (LibreOffice Calc .ods and R-ready CSV suite)."""

from __future__ import annotations

import csv
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from librequad.core.exporters.ods_exporter import (
    OdsCell,
    _build_content_xml,
    _build_manifest_xml,
    _build_styles_xml,
    int_cell,
    num_cell,
    str_cell,
)

if TYPE_CHECKING:
    from librequad.core.multivariate import MultivariateSuiteReport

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
