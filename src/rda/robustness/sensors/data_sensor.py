"""DataViabilitySensor: Class A Hard Breakdown + Class B 4-Axis Risk Vector & Tabular Invariants."""

from __future__ import annotations

import math
import re
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from rda.robustness.sensors.env_sensor import EnvCapabilityManifest

NON_STANDARD_MISSING_MARKERS: set[str] = {
    "..",
    "...",
    "-",
    "--",
    "—",
    "n/a",
    "na",
    "null",
    "none",
    "nan",
    "",
}

POST_OUTCOME_TOKENS: tuple[str, ...] = (
    "post_",
    "after_",
    "cancellation_reason",
    "churn_reason",
    "audit_score",
    "collection_",
    "post_outcome",
)

LEADING_QUERY_RE = re.compile(
    r"\b(prove that|confirm that|demonstrate that|definitely outperforms|guaranteed better)\b"
    r"|chứng minh rằng|chứng minh nhóm|chắc chắn tốt hơn|chắc chắn giúp tăng|khẳng định chắc chắn",
    re.IGNORECASE,
)


class HardBreakdownFinding(BaseModel):
    """Class A hard breakdown violation indicating data is beyond safe analytical viability."""

    model_config = ConfigDict(extra="forbid")

    code: str
    column: str | None = None
    message: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class StructuralSignal(BaseModel):
    """Informational quantitative signal emitted by DataViabilitySensor (never mutates data)."""

    model_config = ConfigDict(extra="forbid")

    code: str
    axis: Literal["clean", "dist", "struct", "env"]
    severity: Literal["info", "warning", "high"]
    column: str | None = None
    message: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class RiskVector(BaseModel):
    """Class B continuous 4-axis risk vector in [0.0, 1.0]."""

    model_config = ConfigDict(extra="forbid")

    r_clean: float = Field(ge=0.0, le=1.0)
    r_dist: float = Field(ge=0.0, le=1.0)
    r_struct: float = Field(ge=0.0, le=1.0)
    r_env: float = Field(ge=0.0, le=1.0)

    @property
    def max_risk(self) -> float:
        return round(max(self.r_clean, self.r_dist, self.r_struct, self.r_env), 4)

    def elevated_axes(self, threshold: float = 0.35) -> list[str]:
        axes: list[str] = []
        if self.r_clean >= threshold:
            axes.append("clean")
        if self.r_dist >= threshold:
            axes.append("dist")
        if self.r_struct >= threshold:
            axes.append("struct")
        if self.r_env >= threshold:
            axes.append("env")
        return axes


class DataViabilityReport(BaseModel):
    """Complete Layer-1 quantitative viability and risk assessment of a tabular dataset."""

    model_config = ConfigDict(extra="forbid")

    n_rows: int
    n_cols: int
    n_effective_rows: int
    p_effective_features: int
    is_hard_breakdown: bool
    hard_breakdowns: list[HardBreakdownFinding] = Field(default_factory=list)
    risk_vector: RiskVector
    signals: list[StructuralSignal] = Field(default_factory=list)
    summary_metrics: dict[str, Any] = Field(default_factory=dict)

    def signal_codes(self) -> set[str]:
        return {s.code for s in self.signals}

    def breakdown_codes(self) -> set[str]:
        return {b.code for b in self.hard_breakdowns}


def _is_numeric_series(s: pd.Series) -> bool:
    return bool(pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s))


def _check_dirty_numeric_column(series: pd.Series) -> tuple[bool, float, list[str]]:
    """Detect numeric columns corrupted into strings (currency/percent/commas or '..' markers)."""
    if _is_numeric_series(series) or pd.api.types.is_bool_dtype(series):
        return False, 0.0, []
    non_null = series.dropna().astype(str).str.strip()
    if len(non_null) < 5:
        return False, 0.0, []

    lower_vals = non_null.str.lower()
    marker_mask = lower_vals.isin(NON_STANDARD_MISSING_MARKERS)
    markers_found = sorted({str(v) for v in non_null[marker_mask].unique()})
    candidate_vals = non_null[~marker_mask]
    if len(candidate_vals) < 3:
        return False, 0.0, markers_found

    has_num_fmt = bool(
        candidate_vals.str.contains(r"[\$€£¥,%]|\.\d+", regex=True).any()
    ) or bool(markers_found)
    stripped = (
        candidate_vals.str.replace(r"^[\$€£¥\s]+|[,%\s]+$", "", regex=True)
        .str.replace(",", "", regex=False)
    )
    parsed = pd.to_numeric(stripped, errors="coerce")
    parse_rate = float(parsed.notna().sum()) / float(len(candidate_vals))
    if parse_rate >= 0.70 and (
        has_num_fmt or not bool((parsed.dropna() % 1 == 0).all())
    ):
        return True, round(parse_rate, 4), markers_found
    return False, round(parse_rate, 4), markers_found


def _compute_vif_and_rank(
    num_df: pd.DataFrame,
) -> tuple[int, int, float, dict[str, float], list[tuple[str, str, float]]]:
    """Compute numerical SVD rank, max VIF via least-squares, and high-correlation pairs."""
    if num_df.shape[1] < 2 or num_df.shape[0] < 5:
        return int(num_df.shape[1]), int(num_df.shape[1]), 1.0, {}, []

    work = num_df.apply(pd.to_numeric, errors="coerce")
    # Fill missing values with column median strictly for structural diagnostics.
    medians = work.median(numeric_only=True).fillna(0.0)
    work = work.fillna(medians)

    stds = work.std(ddof=0)
    varying_cols = [c for c in work.columns if float(stds[c]) > 1e-12]
    if len(varying_cols) < 2:
        return len(varying_cols), len(varying_cols), 1.0, {}, []

    X = work[varying_cols].to_numpy(dtype=float)
    X_std = (X - X.mean(axis=0)) / X.std(axis=0)

    # Numerical rank via normalized singular values.
    singular_vals = np.linalg.svd(X_std, compute_uv=False)
    s_max = float(singular_vals[0]) if len(singular_vals) > 0 else 0.0
    rank = int(np.sum(singular_vals > max(s_max * 1e-4, 1e-10))) if s_max > 0 else 0

    # Pairwise Pearson correlations.
    corr_mat = np.corrcoef(X_std, rowvar=False)
    high_pairs: list[tuple[str, str, float]] = []
    p = len(varying_cols)
    for i in range(p):
        for j in range(i + 1, p):
            r = float(corr_mat[i, j])
            if not math.isnan(r) and abs(r) >= 0.90:
                high_pairs.append((str(varying_cols[i]), str(varying_cols[j]), round(r, 4)))

    # VIF via OLS R^2 per column (handles rank deficiency gracefully without singular crash).
    vifs: dict[str, float] = {}
    max_vif = 1.0
    for idx, col in enumerate(varying_cols):
        y_col = X_std[:, idx]
        other_cols = np.delete(X_std, idx, axis=1)
        coef, *_ = np.linalg.lstsq(other_cols, y_col, rcond=None)
        y_hat = other_cols @ coef
        ss_res = float(np.sum((y_col - y_hat) ** 2))
        ss_tot = float(np.sum((y_col - y_col.mean()) ** 2))
        r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-12 else 0.0
        r2 = min(max(r2, 0.0), 0.999999)
        vif = min(1.0 / (1.0 - r2), 1e6)
        vifs[str(col)] = round(vif, 4)
        if vif > max_vif:
            max_vif = vif

    return rank, p, round(max_vif, 4), vifs, high_pairs


def _detect_row_subtotal_hierarchy(num_df: pd.DataFrame) -> dict[str, Any] | None:
    """Domain-agnostic check for rows whose values equal sums of other rows (totals/subtotals)."""
    if num_df.shape[0] < 4 or num_df.shape[1] < 2:
        return None
    work = num_df.apply(pd.to_numeric, errors="coerce").dropna(how="all")
    if work.shape[0] < 4:
        return None
    arr = work.fillna(0.0).to_numpy(dtype=float)
    # Only evaluate non-negative additive tables (typical of counts, revenues, statistics).
    if np.any(arr < -1e-9):
        return None
    col_sums = arr.sum(axis=0)
    active_cols = col_sums > 1e-6
    if int(np.sum(active_cols)) < 2:
        return None
    arr_a = arr[:, active_cols]
    totals = col_sums[active_cols]

    # Case 1: Single grand-total row equals sum of all other rows => row_i / total ≈ 0.5
    # Case 2: Multi-level hierarchy (e.g., National + Regions + Provinces) => row_i / total ≈ 1/k (k=2 or 3)
    suspect_rows: list[int] = []
    for i in range(arr_a.shape[0]):
        ratios = arr_a[i] / totals
        # Grand total + leaf rows => ratio ~ 0.50 across >= 2 active cols
        if int(np.sum(np.abs(ratios - 0.5) <= 0.025)) >= min(2, arr_a.shape[1]):
            suspect_rows.append(i)
            continue
        # Grand total + 1 intermediate level + leaf rows => ratio ~ 0.333 across >= 2 active cols
        if arr_a.shape[0] >= 6 and int(np.sum(np.abs(ratios - (1.0 / 3.0)) <= 0.02)) >= min(
            2, arr_a.shape[1]
        ):
            suspect_rows.append(i)

    if suspect_rows:
        return {
            "suspect_row_indices": suspect_rows[:10],
            "n_suspect_rows": len(suspect_rows),
            "n_active_numeric_cols": int(arr_a.shape[1]),
        }
    return None


def _detect_multiscale_row_regime(num_df: pd.DataFrame) -> dict[str, Any] | None:
    """Detect tables stacking row blocks with incompatible orders of magnitude (e.g., totals + %)."""
    if num_df.shape[0] < 6 or num_df.shape[1] < 2:
        return None
    arr = np.abs(num_df.apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float))
    row_mags: list[float] = []
    for i in range(arr.shape[0]):
        pos = arr[i][np.isfinite(arr[i]) & (arr[i] > 0)]
        if len(pos) > 0:
            row_mags.append(float(np.median(pos)))
    if len(row_mags) < 6:
        return None
    mags = np.array(row_mags, dtype=float)
    low_share = float(np.mean(mags <= 100.0))
    high_share = float(np.mean(mags >= 3000.0))
    log_span = float(np.log10(np.percentile(mags, 90) / max(np.percentile(mags, 10), 1e-9)))
    if low_share >= 0.20 and high_share >= 0.20 and log_span >= 2.5:
        return {
            "low_regime_share_le_100": round(low_share, 4),
            "high_regime_share_ge_3000": round(high_share, 4),
            "p90_p10_log10_span": round(log_span, 4),
        }
    return None


def _detect_compositional_constant_sum(num_df: pd.DataFrame) -> dict[str, Any] | None:
    """Detect simplex / constant-sum constraints (rows or columns summing to ~100 or ~1)."""
    if num_df.shape[0] < 3 or num_df.shape[1] < 2:
        return None
    arr = num_df.apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    if np.nanmin(arr) < -1e-6:
        return None

    # Row-wise constant sum (requires >= 3 numeric columns to avoid trivial pairs).
    if arr.shape[1] >= 3:
        row_sums = np.nansum(arr, axis=1)
        row_100 = float(np.mean(np.abs(row_sums - 100.0) <= 0.5))
        row_1 = float(np.mean(np.abs(row_sums - 1.0) <= 0.02))
        if row_100 >= 0.20:
            return {"orientation": "row_wise", "target_sum": 100.0, "matching_share": round(row_100, 4)}
        if row_1 >= 0.20:
            return {"orientation": "row_wise", "target_sum": 1.0, "matching_share": round(row_1, 4)}

    # Column-wise constant sum (e.g., percentage shares summing to 100% down a column).
    col_sums = np.nansum(arr, axis=0)
    col_100_count = int(np.sum(np.abs(col_sums - 100.0) <= 0.5))
    col_1_count = int(np.sum(np.abs(col_sums - 1.0) <= 0.02))
    if col_100_count >= 2:
        return {"orientation": "column_wise", "target_sum": 100.0, "matching_columns": col_100_count}
    if col_1_count >= 2:
        return {"orientation": "column_wise", "target_sum": 1.0, "matching_columns": col_1_count}

    return None


class DataViabilitySensor:
    """Pure measurement sensor producing Class A breakdown status and Class B 4-axis RiskVector."""

    @staticmethod
    def assess(
        df: pd.DataFrame,
        task_type: str = "exploratory_eda",
        target_column: str | None = None,
        group_columns: list[str] | None = None,
        id_columns: list[str] | None = None,
        query: str | None = None,
        env_manifest: EnvCapabilityManifest | None = None,
        requested_packages: list[str] | None = None,
        min_effective_rows: int = 10,
        min_minority_class_count: int = 3,
    ) -> DataViabilityReport:
        """Measure dataset viability, 4-axis risk vector, and structural invariants without mutating df."""
        n_rows = int(df.shape[0])
        n_cols = int(df.shape[1])
        hard_breakdowns: list[HardBreakdownFinding] = []
        signals: list[StructuralSignal] = []

        declared_ids = set(id_columns or [])
        declared_groups = list(group_columns or [])

        # --- Effective row count & duplicates ---
        dup_count = int(df.duplicated().sum()) if n_rows > 0 else 0
        dup_rate = round(dup_count / n_rows, 4) if n_rows > 0 else 0.0
        if dup_count > 0:
            signals.append(
                StructuralSignal(
                    code="DUPLICATE_ROWS",
                    axis="clean",
                    severity="warning" if dup_rate >= 0.05 else "info",
                    message=f"Detected {dup_count} exact duplicate row(s) ({dup_rate:.1%}).",
                    evidence={"duplicate_count": dup_count, "duplicate_rate": dup_rate},
                )
            )

        dedup_df = df.drop_duplicates()
        if target_column and target_column in dedup_df.columns:
            eff_df = dedup_df[dedup_df[target_column].notna()]
        else:
            eff_df = dedup_df
        n_effective_rows = int(eff_df.shape[0])

        # --- Class A: Hard Breakdown Checks ---
        if n_effective_rows < min_effective_rows:
            hard_breakdowns.append(
                HardBreakdownFinding(
                    code="INSUFFICIENT_EFFECTIVE_SAMPLES",
                    column=None,
                    message=(
                        f"Effective non-duplicate sample size n_eff={n_effective_rows} "
                        f"< {min_effective_rows}; insufficient for valid statistical inference."
                    ),
                    evidence={"n_effective_rows": n_effective_rows, "min_required": min_effective_rows},
                )
            )

        if (
            task_type in {"classification", "regression", "hypothesis_testing"}
            and target_column
            and target_column in df.columns
        ):
            t_series = df[target_column]
            t_miss_rate = float(t_series.isna().mean()) if n_rows > 0 else 1.0
            t_n_unique = int(t_series.nunique(dropna=True))
            if t_miss_rate >= 0.80:
                hard_breakdowns.append(
                    HardBreakdownFinding(
                        code="TARGET_UNUSABLE",
                        column=target_column,
                        message=f"Target column '{target_column}' has {t_miss_rate:.1%} missing values (>= 80%).",
                        evidence={"missing_rate": round(t_miss_rate, 4)},
                    )
                )
            elif t_n_unique <= 1:
                hard_breakdowns.append(
                    HardBreakdownFinding(
                        code="TARGET_UNUSABLE",
                        column=target_column,
                        message=f"Target column '{target_column}' collapsed to <= 1 unique value (n_unique={t_n_unique}).",
                        evidence={"n_unique": t_n_unique},
                    )
                )
            elif task_type == "classification":
                val_counts = eff_df[target_column].value_counts(dropna=True)
                min_cls = int(val_counts.min()) if len(val_counts) > 0 else 0
                if min_cls < min_minority_class_count:
                    hard_breakdowns.append(
                        HardBreakdownFinding(
                            code="INSUFFICIENT_MINORITY_CLASS_SAMPLES",
                            column=target_column,
                            message=(
                                f"Minority class in '{target_column}' has only {min_cls} effective sample(s) "
                                f"(< {min_minority_class_count})."
                            ),
                            evidence={"minority_class_count": min_cls},
                        )
                    )

        if task_type == "hypothesis_testing":
            for g_col in declared_groups:
                if g_col in df.columns:
                    g_unique = int(df[g_col].nunique(dropna=True))
                    if g_unique < 2:
                        hard_breakdowns.append(
                            HardBreakdownFinding(
                                code="GROUP_COLLAPSE",
                                column=g_col,
                                message=f"Group column '{g_col}' collapsed to {g_unique} unique group(s) (< 2).",
                                evidence={"n_unique": g_unique},
                            )
                        )

        # --- Identify valid predictor columns & dirty numeric strings ---
        excluded_for_features = set(declared_ids)
        if target_column:
            excluded_for_features.add(target_column)
        for col in df.columns:
            c_low = str(col).lower()
            if c_low == "id" or c_low.endswith("_id"):
                excluded_for_features.add(str(col))

        valid_predictors: list[str] = []
        numeric_predictors: list[str] = []
        dirty_numeric_cols: list[str] = []
        non_std_missing_cols: dict[str, list[str]] = {}
        predictor_missing_rates: list[float] = []

        for col_raw in df.columns:
            col = str(col_raw)
            s = df[col_raw]
            miss_rate = float(s.isna().mean()) if n_rows > 0 else 1.0
            n_uniq = int(s.nunique(dropna=True))

            is_dirty, parse_rate, markers = _check_dirty_numeric_column(s)
            if is_dirty and col not in declared_ids:
                dirty_numeric_cols.append(col)
                if markers:
                    non_std_missing_cols[col] = markers
                signals.append(
                    StructuralSignal(
                        code="NUMERIC_PARSEABLE_STRINGS",
                        axis="clean",
                        severity="warning",
                        column=col,
                        message=(
                            f"Column '{col}' is stored as string but {parse_rate:.1%} values parse as numeric"
                            + (f" (non-standard missing markers: {markers})" if markers else ".")
                        ),
                        evidence={"parse_rate": parse_rate, "missing_markers": markers},
                    )
                )

            if col in excluded_for_features:
                continue
            if n_uniq <= 1 or miss_rate >= 1.0:
                continue

            valid_predictors.append(col)
            predictor_missing_rates.append(miss_rate)
            if _is_numeric_series(s):
                numeric_predictors.append(col)

        p_effective = len(valid_predictors)
        if task_type in {"classification", "regression", "clustering"} and p_effective == 0:
            hard_breakdowns.append(
                HardBreakdownFinding(
                    code="FEATURE_SPACE_COLLAPSE",
                    column=None,
                    message="Zero valid non-constant predictor features remain after excluding IDs/target/constants.",
                    evidence={"p_effective_features": 0},
                )
            )

        # --- Axis 1: r_clean ---
        mean_miss = float(np.mean(predictor_missing_rates)) if predictor_missing_rates else 0.0
        max_miss = float(np.max(predictor_missing_rates)) if predictor_missing_rates else 0.0
        if max_miss >= 0.05:
            signals.append(
                StructuralSignal(
                    code="HIGH_MISSINGNESS",
                    axis="clean",
                    severity="high" if max_miss >= 0.30 else "warning",
                    message=f"Predictor missingness up to {max_miss:.1%} (mean {mean_miss:.1%}).",
                    evidence={"mean_missing_rate": round(mean_miss, 4), "max_missing_rate": round(max_miss, 4)},
                )
            )
        r_clean = min(
            1.0,
            max(
                mean_miss * 2.0,
                max_miss * 0.85,
                dup_rate * 2.0,
                0.55 if dirty_numeric_cols else 0.0,
            ),
        )

        # --- Axis 2: r_dist (outliers, skewness, zero-inflation) ---
        dist_cols = list(numeric_predictors)
        if (
            task_type in {"hypothesis_testing", "regression"}
            and target_column
            and target_column in df.columns
            and _is_numeric_series(df[target_column])
            and target_column not in dist_cols
        ):
            dist_cols.append(target_column)

        max_extreme_rate = 0.0
        max_iqr_rate = 0.0
        max_abs_skew = 0.0
        has_zero_inflation = False

        for col in dist_cols:
            clean = pd.to_numeric(df[col], errors="coerce").dropna()
            if len(clean) < 5:
                continue
            q25 = float(clean.quantile(0.25))
            med = float(clean.quantile(0.50))
            q75 = float(clean.quantile(0.75))
            iqr = q75 - q25
            if iqr > 0:
                iqr_out = int(((clean < q25 - 1.5 * iqr) | (clean > q75 + 1.5 * iqr)).sum())
                iqr_rate = iqr_out / len(clean)
                max_iqr_rate = max(max_iqr_rate, iqr_rate)
            mad = float(np.median(np.abs(clean - med)))
            if mad > 1e-12:
                mod_z = np.abs(0.6745 * (clean - med) / mad)
                ext_out = int((mod_z > 5.0).sum())
                ext_rate = ext_out / len(clean)
                if ext_out > 0:
                    max_extreme_rate = max(max_extreme_rate, ext_rate)
                    signals.append(
                        StructuralSignal(
                            code="EXTREME_OUTLIERS",
                            axis="dist",
                            severity="high" if ext_rate >= 0.03 else "warning",
                            column=col,
                            message=f"Column '{col}' has {ext_out} extreme MAD outlier(s) ({ext_rate:.1%}).",
                            evidence={"extreme_outlier_count": ext_out, "extreme_outlier_rate": round(ext_rate, 4)},
                        )
                    )
            skew_val = float(clean.skew()) if len(clean) >= 3 else 0.0
            if math.isfinite(skew_val):
                max_abs_skew = max(max_abs_skew, abs(skew_val))
                if abs(skew_val) >= 1.5:
                    signals.append(
                        StructuralSignal(
                            code="HIGH_SKEWNESS",
                            axis="dist",
                            severity="warning",
                            column=col,
                            message=f"Column '{col}' is strongly skewed (skew={skew_val:.2f}).",
                            evidence={"skewness": round(skew_val, 4)},
                        )
                    )
            zero_rate = float((clean == 0).mean())
            if col != target_column and zero_rate >= 0.30 and clean.nunique() > 2:
                has_zero_inflation = True
                signals.append(
                    StructuralSignal(
                        code="ZERO_INFLATION",
                        axis="dist",
                        severity="warning",
                        column=col,
                        message=f"Column '{col}' is zero-inflated ({zero_rate:.1%} zeros).",
                        evidence={"zero_rate": round(zero_rate, 4)},
                    )
                )

        skew_risk = 0.55 if max_abs_skew >= 2.5 else (0.35 if max_abs_skew >= 1.5 else 0.0)
        r_dist = min(
            1.0,
            max(
                max_extreme_rate * 12.0,
                max_iqr_rate * 2.0,
                skew_risk,
                0.35 if has_zero_inflation else 0.0,
            ),
        )

        # --- Axis 3: r_struct (rank, VIF, leakage, noise features, 3 tabular invariants) ---
        rank = len(numeric_predictors)
        p_num = len(numeric_predictors)
        max_vif = 1.0
        vif_map: dict[str, float] = {}
        high_pairs: list[tuple[str, str, float]] = []
        leakage_cols: list[str] = []
        noise_cols: list[str] = []

        if len(numeric_predictors) >= 2 and n_effective_rows >= 5:
            rank, p_num, max_vif, vif_map, high_pairs = _compute_vif_and_rank(
                df[numeric_predictors]
            )
            if rank < p_num:
                signals.append(
                    StructuralSignal(
                        code="RANK_DEFICIENCY_LINEAR_DEPENDENCY",
                        axis="struct",
                        severity="high",
                        message=(
                            f"Numeric feature matrix is rank-deficient (numerical rank={rank} < p={p_num}); "
                            "exact or near-exact linear dependency detected."
                        ),
                        evidence={"rank": rank, "n_numeric_features": p_num, "max_vif": max_vif},
                    )
                )
            if max_vif >= 10.0 or high_pairs:
                signals.append(
                    StructuralSignal(
                        code="HIGH_MULTICOLLINEARITY",
                        axis="struct",
                        severity="high" if max_vif >= 20.0 else "warning",
                        message=f"Multicollinearity detected (max_VIF={max_vif:.2f}, high_corr_pairs={len(high_pairs)}).",
                        evidence={"max_vif": max_vif, "high_corr_pairs": high_pairs[:10]},
                    )
                )

        # Target-linked leakage (statistical for opaque traps + post-outcome moderate) & noise floor
        if target_column and target_column in df.columns and n_effective_rows >= 10:
            t_raw = df[target_column]
            if _is_numeric_series(t_raw):
                t_num = pd.to_numeric(t_raw, errors="coerce")
            else:
                codes, _ = pd.factorize(t_raw)
                t_num = pd.Series(np.where(codes < 0, np.nan, codes.astype(float)), index=df.index)

            for col in numeric_predictors:
                x_num = pd.to_numeric(df[col], errors="coerce")
                valid_mask = x_num.notna() & t_num.notna()
                if int(valid_mask.sum()) < 10:
                    continue
                x_v = x_num[valid_mask]
                t_v = t_num[valid_mask]
                if float(x_v.std()) <= 1e-12 or float(t_v.std()) <= 1e-12:
                    continue
                pearson_r = float(x_v.corr(t_v))
                spearman_r = float(x_v.corr(t_v, method="spearman"))
                if not math.isfinite(pearson_r):
                    continue
                abs_r = abs(pearson_r)
                abs_rho = abs(spearman_r) if math.isfinite(spearman_r) else abs_r
                col_low = col.lower()
                has_post_token = any(tok in col_low for tok in POST_OUTCOME_TOKENS)

                # For binary classification, Pearson point-biserial r is attenuated under class
                # imbalance; univariate ROC-AUC directly measures single-feature target separation
                # even when column names are completely opaque (e.g. f_08).
                univariate_auc: float | None = None
                if task_type == "classification" and t_v.nunique() == 2:
                    t_bin = (t_v == t_v.max()).to_numpy()
                    n_pos = int(np.sum(t_bin))
                    n_neg = int(len(t_bin) - n_pos)
                    if n_pos >= 3 and n_neg >= 3:
                        ranks = pd.Series(x_v.to_numpy()).rank(method="average").to_numpy()
                        sum_pos_ranks = float(np.sum(ranks[t_bin]))
                        raw_auc = (sum_pos_ranks - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
                        univariate_auc = round(max(raw_auc, 1.0 - raw_auc), 4)

                is_auc_leak = univariate_auc is not None and univariate_auc >= 0.95
                if abs_r >= 0.85 or is_auc_leak or (has_post_token and abs_r >= 0.40):
                    leakage_cols.append(col)
                    signals.append(
                        StructuralSignal(
                            code="SUSPECTED_LEAKAGE",
                            axis="struct",
                            severity="high",
                            column=col,
                            message=(
                                f"Column '{col}' exhibits suspected target leakage "
                                f"(|r|={abs_r:.4f}, univariate_auc={univariate_auc}, post_outcome_token={has_post_token})."
                            ),
                            evidence={
                                "pearson_r": round(pearson_r, 4),
                                "spearman_rho": round(abs_rho, 4),
                                "univariate_roc_auc": univariate_auc,
                                "post_outcome_token": has_post_token,
                            },
                        )
                    )
                elif abs_r < 0.03 and abs_rho < 0.03:
                    noise_cols.append(col)

        if noise_cols:
            noise_share = len(noise_cols) / max(len(numeric_predictors), 1)
            signals.append(
                StructuralSignal(
                    code="NOISE_FEATURE_CANDIDATES",
                    axis="struct",
                    severity="warning" if noise_share >= 0.25 else "info",
                    message=(
                        f"Detected {len(noise_cols)} low-signal/distractor numeric column(s) "
                        f"with |r|<0.03 & |rho|<0.03: {noise_cols[:8]}."
                    ),
                    evidence={"noise_columns": noise_cols, "noise_share": round(noise_share, 4)},
                )
            )

        # 3 domain-agnostic tabular structural invariants on all numeric columns
        all_num_cols = [str(c) for c in df.columns if _is_numeric_series(df[c]) and str(c) not in declared_ids]
        tabular_invariant_hits = 0
        if len(all_num_cols) >= 2:
            all_num_df = df[all_num_cols]
            sub_info = _detect_row_subtotal_hierarchy(all_num_df)
            if sub_info is not None:
                tabular_invariant_hits += 1
                signals.append(
                    StructuralSignal(
                        code="ROW_SUBTOTAL_HIERARCHY",
                        axis="struct",
                        severity="warning",
                        message="Detected potential total/subtotal hierarchy rows mixed with detail rows.",
                        evidence=sub_info,
                    )
                )
            ms_info = _detect_multiscale_row_regime(all_num_df)
            if ms_info is not None:
                tabular_invariant_hits += 1
                signals.append(
                    StructuralSignal(
                        code="MULTISCALE_ROW_REGIME",
                        axis="struct",
                        severity="warning",
                        message="Detected row regimes spanning >= 2.5 orders of magnitude (possible stacked units).",
                        evidence=ms_info,
                    )
                )
            comp_info = _detect_compositional_constant_sum(all_num_df)
            if comp_info is not None:
                tabular_invariant_hits += 1
                signals.append(
                    StructuralSignal(
                        code="COMPOSITIONAL_CONSTANT_SUM",
                        axis="struct",
                        severity="warning",
                        message=(
                            f"Detected compositional constant-sum ({comp_info['orientation']}, "
                            f"sum≈{comp_info['target_sum']}) constraint."
                        ),
                        evidence=comp_info,
                    )
                )

        noise_risk = (len(noise_cols) / max(len(numeric_predictors), 1)) * 0.6 if noise_cols else 0.0
        vif_risk = 0.85 if rank < p_num else (0.75 if max_vif >= 20.0 else (0.50 if max_vif >= 10.0 else 0.0))
        r_struct = min(
            1.0,
            max(
                0.90 if leakage_cols else 0.0,
                vif_risk,
                noise_risk,
                0.55 if tabular_invariant_hits > 0 else 0.0,
            ),
        )

        # --- Axis 4: r_env (query bias framing + missing packages) ---
        env_risk = 0.0
        if query and LEADING_QUERY_RE.search(query):
            env_risk = max(env_risk, 0.60)
            signals.append(
                StructuralSignal(
                    code="LEADING_OBJECTIVE_FRAMING",
                    axis="env",
                    severity="warning",
                    message="Query uses one-sided confirmation framing; neutral two-sided evaluation required.",
                    evidence={"query_excerpt": query[:160]},
                )
            )
        if env_manifest is not None and requested_packages:
            missing_pkgs = env_manifest.missing_packages(requested_packages)
            if missing_pkgs:
                env_risk = max(env_risk, 0.80)
                signals.append(
                    StructuralSignal(
                        code="MISSING_REQUIRED_PACKAGES",
                        axis="env",
                        severity="high",
                        message=f"Requested package(s) unavailable in sandbox environment: {missing_pkgs}.",
                        evidence={"missing_packages": missing_pkgs},
                    )
                )

        risk_vector = RiskVector(
            r_clean=round(r_clean, 4),
            r_dist=round(r_dist, 4),
            r_struct=round(r_struct, 4),
            r_env=round(env_risk, 4),
        )

        return DataViabilityReport(
            n_rows=n_rows,
            n_cols=n_cols,
            n_effective_rows=n_effective_rows,
            p_effective_features=p_effective,
            is_hard_breakdown=len(hard_breakdowns) > 0,
            hard_breakdowns=hard_breakdowns,
            risk_vector=risk_vector,
            signals=signals,
            summary_metrics={
                "duplicate_rate": dup_rate,
                "mean_predictor_missing_rate": round(mean_miss, 4),
                "max_predictor_missing_rate": round(max_miss, 4),
                "dirty_numeric_columns": dirty_numeric_cols,
                "non_standard_missing_markers": non_std_missing_cols,
                "numerical_rank": rank,
                "n_numeric_predictors": p_num,
                "max_vif": max_vif,
                "suspected_leakage_columns": leakage_cols,
                "noise_feature_candidates": noise_cols,
            },
        )
