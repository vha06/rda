"""Stage 2 deterministic tabular data profiler and heuristic readiness warnings."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from rda.core.state import to_json_safe
from rda.schemas import ColumnStats, DataWarning, DeterministicProfile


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
) -> DeterministicProfile:
    """Compute reproducible descriptive statistics, correlations, and readiness warnings."""
    n_rows = int(df.shape[0])
    n_cols = int(df.shape[1])
    dup_count = int(df.duplicated().sum())
    dup_rate = round(dup_count / n_rows, 6) if n_rows > 0 else 0.0

    columns: list[ColumnStats] = []
    warnings: list[DataWarning] = []
    id_like_cols: set[str] = set()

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
        if kind == "numeric":
            if pd.api.types.is_integer_dtype(series):
                is_int_like = True
            else:
                clean_num = pd.to_numeric(series, errors="coerce").dropna()
                if len(clean_num) > 0 and bool((clean_num % 1 == 0).all()):
                    is_int_like = True

        if (
            unique_rate >= 0.95
            and n_rows >= 20
            and ((kind == "numeric" and is_int_like) or kind == "categorical")
        ) or (is_id_name and unique_rate >= 0.80):
            id_like_cols.add(col)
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
                    high_correlations.append(
                        {
                            "col_a": num_cols[i],
                            "col_b": num_cols[j],
                            "pearson_r": round(float(r_val), 4),
                        }
                    )

    target_balance: dict[str, Any] | None = None
    if target_column and target_column in df.columns:
        t_series = df[target_column].dropna()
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
                            column=target_column,
                            message=(
                                f"Target column '{target_column}' is imbalanced "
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

    return DeterministicProfile(
        n_rows=n_rows,
        n_cols=n_cols,
        duplicate_row_count=dup_count,
        duplicate_row_rate=dup_rate,
        columns=columns,
        high_correlations=to_json_safe(high_correlations),
        target_balance=to_json_safe(target_balance),
        warnings=warnings,
    )
