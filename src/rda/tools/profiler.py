"""Stage 2 deterministic tabular data profiler and heuristic readiness warnings."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
from scipy.stats import chisquare

from rda.core.state import to_json_safe
from rda.schemas import ColumnStats, DataWarning, DeterministicProfile, TaskSpec


def _infer_column_kind(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    n_unique = series.nunique(dropna=True)
    n_non_null = int(series.notna().sum())
    if n_non_null > 0 and n_unique > 30 and (n_unique / n_non_null) > 0.7:
        avg_len = series.dropna().astype(str).str.len().mean()
        if avg_len and avg_len > 25:
            return "text"
    return "categorical"


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, 6)


def compute_deterministic_profile(
    df: pd.DataFrame,
    target_column: str | None = None,
    task_spec: TaskSpec | None = None,
) -> DeterministicProfile:
    """Compute reproducible descriptive statistics, correlations, and readiness warnings."""
    n_rows = int(df.shape[0])
    n_cols = int(df.shape[1])
    dup_count = int(df.duplicated().sum())
    dup_rate = round(dup_count / n_rows, 6) if n_rows > 0 else 0.0

    effective_target = target_column
    declared_ids: set[str] = set()
    declared_groups: list[str] = []
    if task_spec is not None:
        if not effective_target:
            effective_target = task_spec.target_column
        declared_ids.update(task_spec.id_columns)
        declared_groups.extend(task_spec.group_columns)
        for cr in task_spec.column_roles:
            if cr.role == "identifier":
                declared_ids.add(cr.column)
            elif cr.role == "treatment_or_group" and cr.column not in declared_groups:
                declared_groups.append(cr.column)
            elif cr.role == "primary_outcome" and not effective_target:
                effective_target = cr.column

    columns: list[ColumnStats] = []
    warnings: list[DataWarning] = []
    id_like_cols: set[str] = set(declared_ids)

    if n_rows < 15:
        warnings.append(
            DataWarning(
                code="INSUFFICIENT_SAMPLE_SIZE",
                severity="high",
                column=None,
                message=(
                    f"Dataset has only {n_rows} row(s) (< 15), insufficient for reliable "
                    "statistical inference or train/test modeling."
                ),
            )
        )

    if dup_count > 0:
        warnings.append(
            DataWarning(
                code="DUPLICATE_ROWS",
                severity="warning",
                column=None,
                message=f"Detected {dup_count} exact duplicate row(s) ({dup_rate:.2%}).",
            )
        )

    for col_name in df.columns:
        col = str(col_name)
        series = df[col_name]
        kind = _infer_column_kind(series)
        missing_count = int(series.isna().sum())
        missing_rate = round(missing_count / n_rows, 6) if n_rows > 0 else 0.0
        n_unique = int(series.nunique(dropna=True))
        non_null = n_rows - missing_count
        unique_rate = round(n_unique / non_null, 6) if non_null > 0 else 0.0

        stats_kwargs: dict[str, Any] = {
            "name": col,
            "dtype": str(series.dtype),
            "inferred_kind": kind,
            "missing_count": missing_count,
            "missing_rate": missing_rate,
            "n_unique": n_unique,
            "unique_rate": unique_rate,
        }

        if n_unique <= 1:
            warnings.append(
                DataWarning(
                    code="CONSTANT_COLUMN",
                    severity="warning",
                    column=col,
                    message=f"Column '{col}' has <= 1 unique non-null value.",
                )
            )

        if missing_rate >= 0.30:
            warnings.append(
                DataWarning(
                    code="HIGH_MISSINGNESS",
                    severity="high",
                    column=col,
                    message=f"Column '{col}' has {missing_rate:.1%} missing values.",
                )
            )
        elif missing_rate >= 0.05:
            warnings.append(
                DataWarning(
                    code="HIGH_MISSINGNESS",
                    severity="warning",
                    column=col,
                    message=f"Column '{col}' has {missing_rate:.1%} missing values.",
                )
            )

        col_lower = col.lower()
        is_id_name = col_lower == "id" or col_lower.endswith("_id")
        is_int_like = False
        is_dirty_numeric_str = False
        dirty_numeric_parse_rate = 0.0
        if kind == "numeric":
            if pd.api.types.is_integer_dtype(series):
                is_int_like = True
            else:
                clean_num = pd.to_numeric(series, errors="coerce").dropna()
                if len(clean_num) > 0 and bool((clean_num % 1 == 0).all()):
                    is_int_like = True
        elif kind in {"categorical", "text"} and non_null >= 5 and not is_id_name:
            raw_str = series.dropna().astype(str).str.strip()
            has_num_fmt = bool(raw_str.str.contains(r"[\$€£¥,%]|\.\d+", regex=True).any())
            stripped_num = (
                raw_str.str.replace(r"^[\$€£¥\s]+|[,%\s]+$", "", regex=True)
                .str.replace(",", "", regex=False)
            )
            parsed_num = pd.to_numeric(stripped_num, errors="coerce")
            dirty_numeric_parse_rate = float(parsed_num.notna().sum()) / float(len(raw_str))
            if dirty_numeric_parse_rate >= 0.70 and (
                has_num_fmt or not bool((parsed_num.dropna() % 1 == 0).all())
            ):
                is_dirty_numeric_str = True

        if (
            unique_rate >= 0.95
            and n_rows >= 20
            and (
                (kind == "numeric" and is_int_like)
                or (kind == "categorical" and not is_dirty_numeric_str)
            )
        ) or (is_id_name and unique_rate >= 0.80):
            id_like_cols.add(col)
            if col not in declared_ids:
                warnings.append(
                    DataWarning(
                        code="POSSIBLE_ID_COLUMN",
                        severity="warning",
                        column=col,
                        message=(
                            f"Column '{col}' has very high uniqueness ({unique_rate:.1%}); "
                            "check whether it is an identifier rather than an analytical feature."
                        ),
                    )
                )

        if kind == "numeric":
            clean = pd.to_numeric(series, errors="coerce").dropna()
            if len(clean) > 0:
                q25 = float(clean.quantile(0.25))
                median = float(clean.quantile(0.50))
                q75 = float(clean.quantile(0.75))
                iqr = q75 - q25
                lower = q25 - 1.5 * iqr
                upper = q75 + 1.5 * iqr
                outlier_count = int(((clean < lower) | (clean > upper)).sum()) if iqr > 0 else 0
                skew_val = _safe_float(clean.skew()) if len(clean) >= 3 else None
                zero_rate = round(int((clean == 0).sum()) / len(clean), 4)

                stats_kwargs.update(
                    {
                        "mean": _safe_float(clean.mean()),
                        "std": _safe_float(clean.std(ddof=1)) if len(clean) > 1 else 0.0,
                        "min": _safe_float(clean.min()),
                        "q25": _safe_float(q25),
                        "median": _safe_float(median),
                        "q75": _safe_float(q75),
                        "max": _safe_float(clean.max()),
                        "skewness": skew_val,
                        "iqr_outlier_count": outlier_count,
                        "zero_rate": zero_rate,
                    }
                )

                if col not in id_like_cols:
                    if skew_val is not None and abs(skew_val) >= 1.5:
                        warnings.append(
                            DataWarning(
                                code="HIGH_SKEWNESS",
                                severity="warning",
                                column=col,
                                message=f"Numeric column '{col}' is strongly skewed (skew={skew_val:.2f}).",
                            )
                        )
                    if outlier_count > 0:
                        warnings.append(
                            DataWarning(
                                code="EXTREME_OUTLIERS",
                                severity="info" if outlier_count < 5 else "warning",
                                column=col,
                                message=f"Column '{col}' has {outlier_count} IQR outlier(s).",
                            )
                        )
                    if (
                        col != effective_target
                        and zero_rate >= 0.30
                        and len(clean) >= 10
                        and clean.nunique() > 2
                    ):
                        warnings.append(
                            DataWarning(
                                code="ZERO_INFLATION",
                                severity="warning",
                                column=col,
                                message=(
                                    f"Numeric column '{col}' is zero-inflated "
                                    f"(zero_rate={zero_rate:.1%})."
                                ),
                            )
                        )
        elif kind in {"categorical", "boolean"}:
            vc = series.dropna().astype(str).value_counts().head(5)
            stats_kwargs["top_values"] = [
                {"value": k, "count": int(v)} for k, v in vc.items()
            ]
            if kind == "categorical":
                raw_vals = series.dropna().astype(str)
                norm_vals = raw_vals.str.strip().str.lower()
                if norm_vals.nunique() < raw_vals.nunique():
                    warnings.append(
                        DataWarning(
                            code="STRING_WHITESPACE_OR_CASING",
                            severity="warning",
                            column=col,
                            message=(
                                f"Column '{col}' has inconsistent whitespace or casing "
                                f"({raw_vals.nunique()} raw vs {norm_vals.nunique()} normalized categories)."
                            ),
                        )
                    )
        if is_dirty_numeric_str and col not in id_like_cols:
            warnings.append(
                DataWarning(
                    code="NUMERIC_PARSEABLE_STRINGS",
                    severity="warning",
                    column=col,
                    message=(
                        f"Column '{col}' has string/object dtype, but {dirty_numeric_parse_rate:.1%} of non-null values "
                        "parse as numeric after stripping currency/formatting symbols."
                    ),
                )
            )

        columns.append(ColumnStats(**stats_kwargs))

    high_correlations: list[dict[str, Any]] = []
    num_cols = [
        c.name for c in columns if c.inferred_kind == "numeric" and c.name not in id_like_cols
    ]
    if len(num_cols) >= 2:
        corr_matrix = df[num_cols].corr(numeric_only=True)
        for i in range(len(num_cols)):
            for j in range(i + 1, len(num_cols)):
                r_val = corr_matrix.iloc[i, j]
                if pd.notna(r_val) and abs(float(r_val)) >= 0.75:
                    col_a = num_cols[i]
                    col_b = num_cols[j]
                    r_float = float(r_val)
                    high_correlations.append(
                        {
                            "col_a": col_a,
                            "col_b": col_b,
                            "pearson_r": round(r_float, 4),
                        }
                    )
                    if effective_target and (
                        col_a == effective_target or col_b == effective_target
                    ):
                        if abs(r_float) >= 0.90:
                            feat_col = col_b if col_a == effective_target else col_a
                            warnings.append(
                                DataWarning(
                                    code="SUSPECTED_LEAKAGE_CORRELATION",
                                    severity="high",
                                    column=feat_col,
                                    message=(
                                        f"Feature '{feat_col}' has extreme correlation with target "
                                        f"'{effective_target}' (r={r_float:.4f}); inspect for target leakage."
                                    ),
                                )
                            )
                    elif abs(r_float) >= 0.85:
                        warnings.append(
                            DataWarning(
                                code="HIGH_MULTICOLLINEARITY",
                                severity="warning",
                                column=col_a,
                                message=(
                                    f"Numeric features '{col_a}' and '{col_b}' are strongly collinear "
                                    f"(r={r_float:.4f})."
                                ),
                            )
                        )

    feat_stds = [
        (c.name, c.std)
        for c in columns
        if c.inferred_kind == "numeric"
        and c.name not in id_like_cols
        and c.name != effective_target
        and c.std is not None
        and c.std > 0
    ]
    if len(feat_stds) >= 2:
        min_col, min_std = min(feat_stds, key=lambda item: item[1])
        max_col, max_std = max(feat_stds, key=lambda item: item[1])
        if min_std > 0 and (max_std / min_std) >= 100.0:
            ratio = max_std / min_std
            warnings.append(
                DataWarning(
                    code="SCALE_DISPARITY",
                    severity="warning",
                    column=None,
                    message=(
                        f"Numeric feature scales span {ratio:.1f}x "
                        f"('{max_col}' std={max_std:.3g} vs '{min_col}' std={min_std:.3g}); scaling may be required."
                    ),
                )
            )

    target_balance: dict[str, Any] | None = None
    if effective_target and effective_target in df.columns:
        t_raw = df[effective_target]
        t_missing_rate = (
            float(t_raw.isna().sum()) / float(n_rows) if n_rows > 0 else 1.0
        )
        t_series = t_raw.dropna()
        t_nunique = int(t_series.nunique())
        if t_missing_rate >= 0.80 or t_nunique <= 1:
            warnings.append(
                DataWarning(
                    code="TARGET_UNUSABLE",
                    severity="high",
                    column=effective_target,
                    message=(
                        f"Target column '{effective_target}' is analytically unusable "
                        f"(missing_rate={t_missing_rate:.1%}, n_unique={t_nunique})."
                    ),
                )
            )
        if len(t_series) > 0:
            if t_series.nunique() <= 20 or not pd.api.types.is_numeric_dtype(t_series):
                counts = t_series.astype(str).value_counts()
                total = int(counts.sum())
                dist = {
                    k: {"count": int(v), "rate": round(int(v) / total, 4)}
                    for k, v in counts.items()
                }
                minority_rate = min(item["rate"] for item in dist.values())
                target_balance = {
                    "kind": "categorical",
                    "classes": dist,
                    "minority_rate": minority_rate,
                }
                if minority_rate < 0.25 and len(dist) >= 2:
                    warnings.append(
                        DataWarning(
                            code="CLASS_IMBALANCE",
                            severity="warning",
                            column=effective_target,
                            message=(
                                f"Target column '{effective_target}' is imbalanced "
                                f"(minority class rate={minority_rate:.1%})."
                            ),
                        )
                    )
            else:
                target_balance = {
                    "kind": "continuous",
                    "mean": _safe_float(t_series.mean()),
                    "std": _safe_float(t_series.std(ddof=1)),
                    "skewness": _safe_float(t_series.skew()),
                }

    group_balance: dict[str, Any] | None = None
    for grp_col in declared_groups:
        if grp_col not in df.columns:
            continue
        g_series = df[grp_col].dropna()
        if len(g_series) == 0 or not (2 <= g_series.nunique() <= 20):
            continue
        g_counts = g_series.astype(str).value_counts()
        g_total = int(g_counts.sum())
        chi2_stat, p_val = chisquare(list(g_counts.values))
        is_srm = bool(p_val < 0.001)
        group_balance = {
            "column": grp_col,
            "total": g_total,
            "groups": {
                k: {"count": int(v), "rate": round(int(v) / g_total, 4)}
                for k, v in g_counts.items()
            },
            "srm_chi2": round(float(chi2_stat), 4),
            "srm_p_value": round(float(p_val), 6),
            "is_srm_flagged": is_srm,
        }
        if is_srm:
            warnings.append(
                DataWarning(
                    code="GROUP_IMBALANCE_SRM",
                    severity="high",
                    column=grp_col,
                    message=(
                        f"Group column '{grp_col}' shows significant sample ratio mismatch vs equal allocation "
                        f"(chi2={chi2_stat:.2f}, p={p_val:.2e})."
                    ),
                )
            )
        break

    return DeterministicProfile(
        n_rows=n_rows,
        n_cols=n_cols,
        duplicate_row_count=dup_count,
        duplicate_row_rate=dup_rate,
        columns=columns,
        high_correlations=to_json_safe(high_correlations),
        target_balance=to_json_safe(target_balance),
        group_balance=to_json_safe(group_balance),
        warnings=warnings,
    )
