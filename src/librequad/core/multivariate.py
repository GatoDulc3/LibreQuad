"""Multivariate ecological analysis engine (PCA, PCoA, Dissimilarity, UPGMA) for multi-quadrat matrices.

100% pure NumPy + Python stdlib implementation aligned with LibreQuad's 3-Domain Ecological Model
(BIOTIC / SUBSTRATE / EXCLUDED-TWS) and standard numerical ecology conventions (Legendre & Legendre,
2012; Legendre & Gallagher, 2001; R `vegan`).
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from librequad.core.exporters.multivariate_exporter import (
    export_multivariate_to_csv,
    export_multivariate_to_ods,
)
from librequad.core.models import EcologicalDomain, TaxonomyCatalog
from librequad.core.multivariate_io import (
    MultivariateSample,
    SampleVariableInfo,
    apply_sample_grouping,
    classify_multivariate_domain,
    derive_group_label,
    discover_and_merge_taxonomy,
    ensure_unique_sample_ids,
    extract_species_whitelist,
    inspect_sample_variables,
    load_multivariate_samples,
    load_samples_from_csv_matrix,
    samples_from_annotations,
)
from librequad.core.stats import analyze_quadrat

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



def build_multivariate_matrix(
    samples: Sequence[MultivariateSample],
    catalog: TaxonomyCatalog,
    *,
    domain_scope: str = "biotic",
    tax_level: str = "subcategory",
    metric: str = "pct_valid",
    excluded_codes: Collection[str] = (),
    species_whitelist: Collection[str] | None = None,
    domain_overrides: Mapping[str, EcologicalDomain] | None = None,
    drop_empty_columns: bool = True,
    drop_empty_samples: bool = True,
) -> MultivariateMatrix:
    """Construct an N x P data matrix respecting the 3-Domain Ecological Model.

    - `domain_scope`: `'biotic'` (living organisms only) or `'valid_bottom'` (biotic + abiotic substrate; TWS excluded).
    - `tax_level`: `'subcategory'` (species / morphotypes) or `'major'` (major functional groups).
    - `metric`: `'pct_valid'` (% valid bottom), `'pct_biotic'` (% biotic cover), `'count'` (points), or `'area_cm2'`.
    - `excluded_codes`: optional user-unchecked variable codes to omit from the matrix.
    - `species_whitelist`: optional strict set of allowed species/category codes; all other codes are omitted.
    - `domain_overrides`: optional explicit user domain assignments (`code -> EcologicalDomain`).
    """
    if domain_scope not in ("biotic", "valid_bottom"):
        raise ValueError("domain_scope must be 'biotic' or 'valid_bottom'.")
    if tax_level not in ("subcategory", "major"):
        raise ValueError("tax_level must be 'subcategory' or 'major'.")
    if metric not in ("pct_valid", "pct_biotic", "count", "area_cm2"):
        raise ValueError("metric must be 'pct_valid', 'pct_biotic', 'count', or 'area_cm2'.")

    blocked_keys = {c.strip().upper() for c in excluded_codes if c.strip()}
    whitelist_keys: set[str] | None = (
        {c.strip().upper() for c in species_whitelist if c.strip()}
        if species_whitelist is not None
        else None
    )
    norm_overrides: dict[str, EcologicalDomain] = {
        k.strip().upper(): v for k, v in (domain_overrides or {}).items() if k.strip()
    }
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
        if whitelist_keys is not None and vkey not in whitelist_keys:
            return None
        resolved_dom = classify_multivariate_domain(
            code,
            name,
            catalog=catalog,
            fallback_domain=dom,
            major_code=major_code,
            domain_overrides=norm_overrides,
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
                        domain_overrides=norm_overrides,
                    )
                    # In strict whitelist mode, non-whitelisted unlisted codes must not inflate biotic count
                    if (
                        whitelist_keys is not None
                        and cr.code.strip().upper() not in whitelist_keys
                        and eff_dom == EcologicalDomain.BIOTIC
                        and catalog.get_subcategory(cr.code) is None
                    ):
                        eff_dom = EcologicalDomain.SUBSTRATE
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
    species_whitelist: Collection[str] | None = None,
    domain_overrides: Mapping[str, EcologicalDomain] | None = None,
) -> MultivariateSuiteReport:
    """Build matrix and run PCA, Dissimilarity, PCoA, and UPGMA clustering in one cohesive pipeline."""
    mat = build_multivariate_matrix(
        samples,
        catalog,
        domain_scope=domain_scope,
        tax_level=tax_level,
        metric=metric,
        excluded_codes=excluded_codes,
        species_whitelist=species_whitelist,
        domain_overrides=domain_overrides,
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


