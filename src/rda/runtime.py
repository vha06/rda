"""Runtime helper library imported by Agent scripts inside the RDA sandbox."""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

from rda.core.state import to_json_safe, utc_now_iso
from rda.schemas.stage4_prep import PrepStepRecord
from rda.schemas.stage5_execution import AssumptionCheckResult


@dataclass(frozen=True)
class RunContext:
    """Paths injected into the sandbox environment for a running RDA script."""

    run_dir: Path
    raw_data_path: Path
    prepared_dir: Path
    artifacts_dir: Path
    metrics_file: Path


def load_run_context() -> RunContext:
    """Load active RunContext from RDA_* environment variables."""
    required = [
        "RDA_RUN_DIR",
        "RDA_RAW_DATA_PATH",
        "RDA_PREPARED_DIR",
        "RDA_ARTIFACTS_DIR",
        "RDA_METRICS_FILE",
    ]
    missing = [var for var in required if not os.environ.get(var)]
    if missing:
        raise RuntimeError(
            f"Missing RDA runtime environment variable(s): {missing}. "
            "Run scripts via 'rda exec-inspect', 'rda exec-prep', or 'rda exec-analysis'."
        )
    return RunContext(
        run_dir=Path(os.environ["RDA_RUN_DIR"]),
        raw_data_path=Path(os.environ["RDA_RAW_DATA_PATH"]),
        prepared_dir=Path(os.environ["RDA_PREPARED_DIR"]),
        artifacts_dir=Path(os.environ["RDA_ARTIFACTS_DIR"]),
        metrics_file=Path(os.environ["RDA_METRICS_FILE"]),
    )


def _read_tabular(path: Path) -> pd.DataFrame:
    from rda.tools.ingestion import load_tabular_file

    return load_tabular_file(path)


def load_raw_dataframe() -> pd.DataFrame:
    """Load the immutable raw dataset for the active run."""
    ctx = load_run_context()
    return _read_tabular(ctx.raw_data_path)


def save_prepared_dataframe(df: pd.DataFrame, name: str = "prepared") -> Path:
    """Persist a prepared dataframe as Parquet inside prepared_dir."""
    ctx = load_run_context()
    ctx.prepared_dir.mkdir(parents=True, exist_ok=True)
    out_path = ctx.prepared_dir / f"{name}.parquet"
    df.to_parquet(out_path, index=False)
    return out_path


def save_train_test(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    split_meta: dict[str, Any] | None = None,
) -> tuple[Path, Path]:
    """Persist train and test splits plus optional split metadata in prepared_dir."""
    ctx = load_run_context()
    ctx.prepared_dir.mkdir(parents=True, exist_ok=True)
    train_path = ctx.prepared_dir / "train.parquet"
    test_path = ctx.prepared_dir / "test.parquet"
    train_df.to_parquet(train_path, index=False)
    test_df.to_parquet(test_path, index=False)

    meta_payload = to_json_safe(split_meta or {})
    (ctx.prepared_dir / "split_meta.json").write_text(
        json.dumps(meta_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return train_path, test_path


def load_prepared_data() -> dict[str, pd.DataFrame]:
    """Load prepared datasets saved during Stage 4 as a dict keyed by stem."""
    ctx = load_run_context()
    if not ctx.prepared_dir.exists():
        raise FileNotFoundError(f"Prepared directory not found: {ctx.prepared_dir}")

    result: dict[str, pd.DataFrame] = {}
    for ext in ("*.parquet", "*.pq", "*.csv"):
        for path in sorted(ctx.prepared_dir.glob(ext)):
            if path.stem not in result:
                result[path.stem] = _read_tabular(path)

    if not result:
        raise FileNotFoundError(
            f"No prepared datasets (.parquet/.csv) found in {ctx.prepared_dir}"
        )
    return result


def _load_or_init_ledger(metrics_file: Path) -> dict[str, Any]:
    if metrics_file.exists():
        return json.loads(metrics_file.read_text(encoding="utf-8"))
    return {"metrics": {}, "tables": {}}


def record_metric(
    key: str,
    value: Any,
    unit: str | None = None,
    step_id: str | None = None,
    notes: str | None = None,
) -> None:
    """Record a structured quantitative metric into metrics_ledger.json."""
    ctx = load_run_context()
    ctx.metrics_file.parent.mkdir(parents=True, exist_ok=True)
    ledger = _load_or_init_ledger(ctx.metrics_file)
    ledger.setdefault("metrics", {})[key] = to_json_safe(
        {
            "key": key,
            "value": value,
            "unit": unit,
            "step_id": step_id,
            "notes": notes,
        }
    )
    ctx.metrics_file.write_text(
        json.dumps(ledger, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def record_table(name: str, df: pd.DataFrame) -> Path:
    """Save a summary table as CSV in artifacts/tables and register it in metrics_ledger.json."""
    ctx = load_run_context()
    tables_dir = ctx.artifacts_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    out_path = tables_dir / f"{name}.csv"
    df.to_csv(out_path, index=False, encoding="utf-8")

    ledger = _load_or_init_ledger(ctx.metrics_file)
    rel_path = f"tables/{name}.csv"
    ledger.setdefault("tables", {})[name] = rel_path
    ctx.metrics_file.parent.mkdir(parents=True, exist_ok=True)
    ctx.metrics_file.write_text(
        json.dumps(ledger, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out_path


def record_prep_step(
    op: str,
    columns: list[str] | None = None,
    details: dict[str, Any] | None = None,
    justification: str | None = None,
) -> dict[str, Any]:
    """Record a validated Stage 4 preprocessing step into prepared_data/prep_steps.json."""
    ctx = load_run_context()
    ctx.prepared_dir.mkdir(parents=True, exist_ok=True)
    steps_path = ctx.prepared_dir / "prep_steps.json"
    record = PrepStepRecord(
        op=op,  # type: ignore[arg-type]
        columns=[str(c) for c in (columns or [])],
        details=to_json_safe(details or {}),
        justification=justification,
        timestamp=utc_now_iso(),
    )
    existing: list[dict[str, Any]] = []
    if steps_path.exists():
        existing = json.loads(steps_path.read_text(encoding="utf-8"))
    dumped = record.model_dump()
    existing.append(dumped)
    steps_path.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return dumped


def _maybe_record_prep_step(
    op: str,
    columns: list[str] | None = None,
    details: dict[str, Any] | None = None,
    justification: str | None = None,
) -> None:
    if os.environ.get("RDA_PREPARED_DIR"):
        record_prep_step(
            op=op,
            columns=columns,
            details=details,
            justification=justification,
        )


def deduplicate_rows(
    df: pd.DataFrame, subset: list[str] | None = None
) -> pd.DataFrame:
    """Drop exact duplicate rows deterministically and reset index."""
    out = df.drop_duplicates(subset=subset).reset_index(drop=True)
    _maybe_record_prep_step(
        "drop_duplicates",
        columns=subset or [],
        details={
            "rows_before": int(len(df)),
            "rows_after": int(len(out)),
            "rows_dropped": int(len(df) - len(out)),
        },
    )
    return out


def drop_columns(
    df: pd.DataFrame,
    columns: list[str],
    op: Literal["drop_column", "flag_leakage_exclude"] = "drop_column",
    deduplicate_after: bool = False,
) -> pd.DataFrame:
    """Drop specified columns if present and optionally remove post-projection duplicate rows."""
    existing = [c for c in columns if c in df.columns]
    out = df.drop(columns=existing).copy()
    _maybe_record_prep_step(
        op,
        columns=existing,
        details={"requested": list(columns), "dropped_count": len(existing)},
    )
    if deduplicate_after:
        out = deduplicate_rows(out)
    return out


def normalize_string_columns(
    df: pd.DataFrame,
    columns: list[str],
    case: Literal["lower", "upper", "title", "none"] = "lower",
) -> pd.DataFrame:
    """Strip outer/extra internal whitespace and normalize string casing while preserving nulls."""
    out = df.copy()
    applied: list[str] = []
    for col in columns:
        if col not in out.columns:
            continue
        valid = out[col].notna()
        cleaned = (
            out.loc[valid, col]
            .astype(str)
            .str.strip()
            .str.replace(r"\s+", " ", regex=True)
        )
        if case == "lower":
            cleaned = cleaned.str.lower()
        elif case == "upper":
            cleaned = cleaned.str.upper()
        elif case == "title":
            cleaned = cleaned.str.title()
        out.loc[valid, col] = cleaned
        applied.append(col)
    _maybe_record_prep_step(
        "normalize_strings",
        columns=applied,
        details={"case": case},
    )
    return out


def coerce_dirty_numeric_columns(
    df: pd.DataFrame,
    columns: list[str],
) -> pd.DataFrame:
    """Clean currency/comma/percent/whitespace formatting from string-polluted numeric columns."""
    out = df.copy()
    applied: list[str] = []
    coerced_counts: dict[str, int] = {}
    for col in columns:
        if col not in out.columns:
            continue
        before_non_null = int(out[col].notna().sum())
        cleaned = (
            out[col]
            .where(out[col].notna(), None)
            .map(
                lambda x: None
                if x is None
                else str(x)
                .strip()
                .replace("$", "")
                .replace(",", "")
                .replace("%", "")
                .strip()
            )
        )
        numeric_s = pd.to_numeric(cleaned, errors="coerce")
        out[col] = numeric_s.astype(float)
        applied.append(col)
        coerced_counts[col] = before_non_null - int(numeric_s.notna().sum())
    if applied:
        _maybe_record_prep_step(
            "other",
            columns=applied,
            details={"unparseable_to_nan_counts": coerced_counts},
            justification="Coerce currency/comma/whitespace-polluted numeric string columns to float.",
        )
    return out


def fit_winsorize_train_test(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    num_cols: list[str],
    lower_quantile: float = 0.01,
    upper_quantile: float = 0.99,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit Winsorization quantile clip bounds strictly on train_df and clip both splits."""
    tr = train_df.copy()
    te = test_df.copy()
    bounds: dict[str, list[float]] = {}
    applied: list[str] = []
    for col in num_cols:
        if col not in tr.columns:
            continue
        s_tr = pd.to_numeric(tr[col], errors="coerce")
        clean = s_tr.dropna()
        if clean.empty:
            continue
        low = float(clean.quantile(lower_quantile))
        high = float(clean.quantile(upper_quantile))
        tr[col] = s_tr.clip(lower=low, upper=high)
        if col in te.columns:
            te[col] = pd.to_numeric(te[col], errors="coerce").clip(lower=low, upper=high)
        bounds[col] = [round(low, 6), round(high, 6)]
        applied.append(col)
    if applied:
        _maybe_record_prep_step(
            "winsorize_or_clip",
            columns=applied,
            details={
                "fit_on": "train_only",
                "lower_quantile": lower_quantile,
                "upper_quantile": upper_quantile,
                "bounds": bounds,
            },
        )
    return tr, te


def stratified_train_test_split(
    df: pd.DataFrame,
    target_col: str,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Deterministically stratify-split dataframe into train and test before fitting transforms."""
    from sklearn.model_selection import train_test_split

    tr, te = train_test_split(
        df,
        test_size=test_size,
        random_state=random_state,
        stratify=df[target_col],
    )
    train_df = tr.reset_index(drop=True)
    test_df = te.reset_index(drop=True)
    split_meta: dict[str, Any] = to_json_safe(
        {
            "strategy": "stratified_train_test_cv",
            "target_column": target_col,
            "test_size": test_size,
            "random_state": random_state,
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
            "class_rates_train": {
                str(k): round(float(v), 4)
                for k, v in train_df[target_col].value_counts(normalize=True).items()
            },
            "class_rates_test": {
                str(k): round(float(v), 4)
                for k, v in test_df[target_col].value_counts(normalize=True).items()
            },
        }
    )
    _maybe_record_prep_step(
        "train_test_split",
        columns=[target_col],
        details=split_meta,
    )
    return train_df, test_df, split_meta


def random_train_test_split(
    df: pd.DataFrame,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Deterministically random-split dataframe into train and test before fitting transforms."""
    from sklearn.model_selection import train_test_split

    tr, te = train_test_split(
        df,
        test_size=test_size,
        random_state=random_state,
    )
    train_df = tr.reset_index(drop=True)
    test_df = te.reset_index(drop=True)
    split_meta: dict[str, Any] = to_json_safe(
        {
            "strategy": "random_train_test_cv",
            "test_size": test_size,
            "random_state": random_state,
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
        }
    )
    _maybe_record_prep_step("train_test_split", columns=[], details=split_meta)
    return train_df, test_df, split_meta


def fit_impute_train_test(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    num_cols: list[str] | None = None,
    cat_cols: list[str] | None = None,
    numeric_strategy: Literal["median", "mean"] = "median",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit missing-value imputers strictly on train_df and transform both splits."""
    tr = train_df.copy()
    te = test_df.copy()
    learned: dict[str, Any] = {}
    touched: list[str] = []

    for col in num_cols or []:
        if col not in tr.columns:
            continue
        series = pd.to_numeric(tr[col], errors="coerce")
        if series.dropna().empty:
            fill_val = 0.0
        elif numeric_strategy == "mean":
            fill_val = float(series.mean())
        else:
            fill_val = float(series.median())
        tr[col] = pd.to_numeric(tr[col], errors="coerce").fillna(fill_val)
        te[col] = pd.to_numeric(te[col], errors="coerce").fillna(fill_val)
        learned[col] = fill_val
        touched.append(col)

    for col in cat_cols or []:
        if col not in tr.columns:
            continue
        modes = tr[col].dropna().mode()
        fill_cat = modes.iloc[0] if len(modes) > 0 else "missing"
        tr[col] = tr[col].fillna(fill_cat)
        te[col] = te[col].fillna(fill_cat)
        learned[col] = fill_cat
        touched.append(col)

    _maybe_record_prep_step(
        "impute",
        columns=touched,
        details={
            "fit_on": "train_only",
            "numeric_strategy": numeric_strategy,
            "learned_values": learned,
        },
    )
    return tr, te


def fit_scale_train_test(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    num_cols: list[str],
    method: Literal["standard", "robust"] = "standard",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit feature scaler strictly on train_df and transform both splits."""
    from sklearn.preprocessing import RobustScaler, StandardScaler

    cols = [c for c in num_cols if c in train_df.columns]
    tr = train_df.copy()
    te = test_df.copy()
    if not cols:
        return tr, te

    scaler = RobustScaler() if method == "robust" else StandardScaler()
    tr[cols] = scaler.fit_transform(tr[cols].astype(float))
    te[cols] = scaler.transform(te[cols].astype(float))
    _maybe_record_prep_step(
        "scale_features",
        columns=cols,
        details={"method": method, "fit_on": "train_only"},
    )
    return tr, te


def fit_collapse_rare_categories_train_test(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    cat_cols: list[str],
    top_k: int = 15,
    other_label: str = "other",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Collapse rare categories outside train-only top_k labels deterministically into other_label."""
    cols = [c for c in cat_cols if c in train_df.columns]
    tr = train_df.copy()
    te = test_df.copy()
    if not cols:
        return tr, te

    kept_map: dict[str, list[str]] = {}
    for col in cols:
        non_null_tr = tr[col].dropna().astype(str)
        counts = non_null_tr.value_counts()
        ordered = sorted(counts.items(), key=lambda kv: (-int(kv[1]), kv[0]))
        kept = [k for k, _ in ordered[: max(0, int(top_k))]]
        kept_set = set(kept)
        kept_map[col] = kept

        tr_mask = tr[col].notna()
        if tr_mask.any():
            tr_vals = tr.loc[tr_mask, col].astype(str)
            tr.loc[tr_mask, col] = tr_vals.where(tr_vals.isin(kept_set), other_label)

        te_mask = te[col].notna()
        if col in te.columns and te_mask.any():
            te_vals = te.loc[te_mask, col].astype(str)
            te.loc[te_mask, col] = te_vals.where(te_vals.isin(kept_set), other_label)

    _maybe_record_prep_step(
        "collapse_rare_categories",
        columns=cols,
        details={
            "fit_on": "train_only",
            "top_k": int(top_k),
            "other_label": other_label,
            "kept_counts": {c: len(v) for c, v in kept_map.items()},
        },
    )
    return tr, te


def fit_encode_onehot_train_test(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    cat_cols: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit OneHotEncoder strictly on train_df and emit identical sorted encoded columns."""
    from sklearn.preprocessing import OneHotEncoder

    cols = [c for c in cat_cols if c in train_df.columns]
    tr = train_df.copy()
    te = test_df.copy()
    if not cols:
        return tr, te

    enc = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    tr_cat = tr[cols].fillna("__MISSING__").astype(str)
    te_cat = te[cols].fillna("__MISSING__").astype(str)
    tr_arr = enc.fit_transform(tr_cat)
    te_arr = enc.transform(te_cat)
    enc_cols = [str(name) for name in enc.get_feature_names_out(cols)]

    tr_enc = pd.DataFrame(tr_arr, columns=enc_cols, index=tr.index)
    te_enc = pd.DataFrame(te_arr, columns=enc_cols, index=te.index)
    tr = pd.concat([tr.drop(columns=cols), tr_enc], axis=1)
    te = pd.concat([te.drop(columns=cols), te_enc], axis=1)
    _maybe_record_prep_step(
        "encode_categorical",
        columns=cols,
        details={"fit_on": "train_only", "added_columns": enc_cols},
    )
    return tr, te


# ---------------------------------------------------------------------------
# Stage 5 Execution, Assumption Checking & Canonical Metric Helpers
# ---------------------------------------------------------------------------


def _slugify(text: Any) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")
    return slug or "val"


MODEL_NAME_ALIASES: dict[str, str] = {
    "lr": "logistic_regression",
    "logreg": "logistic_regression",
    "log_reg": "logistic_regression",
    "logistic": "logistic_regression",
    "logisticregression": "logistic_regression",
    "logistic_regression": "logistic_regression",
    "logistic_reg": "logistic_regression",
    "logit": "logistic_regression",
    "rf": "random_forest",
    "rfc": "random_forest",
    "rfr": "random_forest",
    "randomforest": "random_forest",
    "random_forest": "random_forest",
    "randomforestclassifier": "random_forest",
    "random_forest_classifier": "random_forest",
    "randomforestregressor": "random_forest",
    "random_forest_regressor": "random_forest",
    "gb": "gradient_boosting",
    "gbc": "gradient_boosting",
    "gbr": "gradient_boosting",
    "gbm": "gradient_boosting",
    "gbdt": "gradient_boosting",
    "gradientboosting": "gradient_boosting",
    "gradient_boosting": "gradient_boosting",
    "gradientboostingclassifier": "gradient_boosting",
    "gradient_boosting_classifier": "gradient_boosting",
    "gradientboostingregressor": "gradient_boosting",
    "gradient_boosting_regressor": "gradient_boosting",
    "hgb": "hist_gradient_boosting",
    "hgbc": "hist_gradient_boosting",
    "hgbr": "hist_gradient_boosting",
    "histgb": "hist_gradient_boosting",
    "hist_gb": "hist_gradient_boosting",
    "histgbm": "hist_gradient_boosting",
    "hist_gbm": "hist_gradient_boosting",
    "histgradientboosting": "hist_gradient_boosting",
    "hist_gradient_boosting": "hist_gradient_boosting",
    "histgradientboostingclassifier": "hist_gradient_boosting",
    "hist_gradient_boosting_classifier": "hist_gradient_boosting",
    "histgradientboostingregressor": "hist_gradient_boosting",
    "hist_gradient_boosting_regressor": "hist_gradient_boosting",
    "ridge": "ridge",
    "ridgeregression": "ridge",
    "ridge_regression": "ridge",
    "ridge_reg": "ridge",
    "l2_regression": "ridge",
    "ols": "linear_regression",
    "linreg": "linear_regression",
    "linearregression": "linear_regression",
    "linear_regression": "linear_regression",
    "dt": "decision_tree",
    "dtc": "decision_tree",
    "dtr": "decision_tree",
    "decisiontree": "decision_tree",
    "decision_tree": "decision_tree",
    "decisiontreeclassifier": "decision_tree",
    "decision_tree_classifier": "decision_tree",
    "decisiontreeregressor": "decision_tree",
    "decision_tree_regressor": "decision_tree",
    "et": "extra_trees",
    "extratrees": "extra_trees",
    "extra_trees": "extra_trees",
    "extratreesclassifier": "extra_trees",
    "extra_trees_classifier": "extra_trees",
    "extratreesregressor": "extra_trees",
    "extra_trees_regressor": "extra_trees",
    "xgb": "xgboost",
    "xgboost": "xgboost",
    "xgbclassifier": "xgboost",
    "xgbregressor": "xgboost",
    "lgb": "lightgbm",
    "lgbm": "lightgbm",
    "lightgbm": "lightgbm",
    "lgbmclassifier": "lightgbm",
    "lgbmregressor": "lightgbm",
    "catboost": "catboost",
    "catboostclassifier": "catboost",
    "catboostregressor": "catboost",
}

_PREFIX_SHORT_ALIASES: set[str] = {
    "lr",
    "logreg",
    "rf",
    "rfc",
    "rfr",
    "gb",
    "gbc",
    "gbr",
    "gbm",
    "hgb",
    "hgbc",
    "hgbr",
    "xgb",
    "lgb",
    "lgbm",
}


def canonicalize_model_name(model_name: str) -> str:
    """Normalize common model aliases/CamelCase names to canonical snake_case prefixes."""
    camel_split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(model_name).strip())
    slug = _slugify(camel_split)
    if slug in MODEL_NAME_ALIASES:
        return MODEL_NAME_ALIASES[slug]
    if "_" in slug:
        head, tail = slug.split("_", 1)
        if head in _PREFIX_SHORT_ALIASES:
            return f"{MODEL_NAME_ALIASES[head]}_{tail}"
    return slug


def record_assumption_check(
    assumption_type: str,
    status: Literal["passed", "failed", "inconclusive"],
    method: str,
    statistic: float | None = None,
    p_value: float | None = None,
    fallback_triggered: str | None = None,
    step_id: str | None = None,
    notes: str = "",
    justification: str | None = None,
) -> dict[str, Any]:
    """Record a structured Stage 5 assumption test result into workspace/assumption_checks.json."""
    ctx = load_run_context()
    checks_path = ctx.metrics_file.parent / "assumption_checks.json"
    checks_path.parent.mkdir(parents=True, exist_ok=True)
    record = AssumptionCheckResult(
        assumption_type=assumption_type,  # type: ignore[arg-type]
        status=status,
        method=method,
        statistic=to_json_safe(round(float(statistic), 6))
        if statistic is not None and not math.isnan(float(statistic))
        else None,
        p_value=to_json_safe(round(float(p_value), 6))
        if p_value is not None and not math.isnan(float(p_value))
        else None,
        fallback_triggered=fallback_triggered,
        step_id=step_id,
        notes=notes,
        justification=justification,
    )
    existing: list[dict[str, Any]] = []
    if checks_path.exists():
        existing = json.loads(checks_path.read_text(encoding="utf-8"))
    dumped = record.model_dump()
    existing.append(dumped)
    checks_path.write_text(
        json.dumps(existing, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return dumped


def _maybe_record_metric(
    key: str,
    value: Any,
    unit: str | None = None,
    step_id: str | None = None,
    notes: str | None = None,
) -> None:
    if os.environ.get("RDA_METRICS_FILE"):
        record_metric(key=key, value=value, unit=unit, step_id=step_id, notes=notes)


def _maybe_record_table(name: str, df: pd.DataFrame) -> None:
    if os.environ.get("RDA_ARTIFACTS_DIR") and os.environ.get("RDA_METRICS_FILE"):
        record_table(name=name, df=df)


def _maybe_record_assumption_check(**kwargs: Any) -> None:
    if os.environ.get("RDA_METRICS_FILE"):
        record_assumption_check(**kwargs)


def run_srm_check(
    df: pd.DataFrame,
    group_col: str,
    expected_ratios: dict[str, float] | None = None,
    alpha: float = 0.001,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Run Pearson Chi-Square Sample Ratio Mismatch check and emit canonical sample counts."""
    from scipy.stats import chisquare

    series = df[group_col].dropna().astype(str)
    counts = series.value_counts().to_dict()
    groups = sorted(expected_ratios.keys()) if expected_ratios else sorted(counts.keys())
    observed = [int(counts.get(g, 0)) for g in groups]
    total = int(sum(observed))

    if expected_ratios:
        ratio_sum = sum(expected_ratios[g] for g in groups)
        expected = [total * (expected_ratios[g] / ratio_sum) for g in groups]
    else:
        expected = [total / len(groups)] * len(groups) if groups else []

    chi2_stat, p_val = chisquare(observed, f_exp=expected)
    chi2_f = round(float(chi2_stat), 6)
    p_f = round(float(p_val), 6)
    status: Literal["passed", "failed"] = "passed" if float(p_val) >= alpha else "failed"

    out: dict[str, Any] = {"n_total": total}
    _maybe_record_metric("n_total", total, unit="rows", step_id=step_id)
    for g in groups:
        key = f"n_{_slugify(g)}"
        cnt = int(counts.get(g, 0))
        out[key] = cnt
        _maybe_record_metric(key, cnt, unit="rows", step_id=step_id)

    out["srm_chi2_stat"] = chi2_f
    out["srm_chi2_p_value"] = p_f
    _maybe_record_metric("srm_chi2_stat", chi2_f, unit="chi2", step_id=step_id)
    _maybe_record_metric("srm_chi2_p_value", p_f, unit="p_value", step_id=step_id)
    _maybe_record_assumption_check(
        assumption_type="sample_ratio_mismatch",
        status=status,
        method="ChiSquareSRM",
        statistic=chi2_f,
        p_value=p_f,
        fallback_triggered=None
        if status == "passed"
        else "Audit randomization pipeline and stratify/reweight group effect",
        step_id=step_id,
    )
    return out


def run_binary_ab_tests(
    df: pd.DataFrame,
    group_col: str,
    outcome_col: str,
    control_label: Any,
    treatment_label: Any,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Compare binary outcome across control vs treatment using Two-Proportion Z & Fisher Exact."""
    from scipy.stats import fisher_exact, norm

    c_series = pd.to_numeric(
        df.loc[df[group_col].astype(str) == str(control_label), outcome_col],
        errors="coerce",
    ).dropna()
    t_series = pd.to_numeric(
        df.loc[df[group_col].astype(str) == str(treatment_label), outcome_col],
        errors="coerce",
    ).dropna()

    n_c, n_t = int(len(c_series)), int(len(t_series))
    k_c, k_t = int((c_series > 0).sum()), int((t_series > 0).sum())
    rate_c = k_c / n_c if n_c > 0 else 0.0
    rate_t = k_t / n_t if n_t > 0 else 0.0
    abs_diff = rate_t - rate_c
    rel_lift = (abs_diff / rate_c) if rate_c > 0 else None

    p_pool = (k_c + k_t) / (n_c + n_t) if (n_c + n_t) > 0 else 0.0
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_c + 1.0 / n_t)) if (n_c > 0 and n_t > 0) else 0.0
    z_p = float(2.0 * (1.0 - norm.cdf(abs(abs_diff / se)))) if se > 0 else 1.0
    _, fisher_p = fisher_exact([[k_c, max(n_c - k_c, 0)], [k_t, max(n_t - k_t, 0)]], alternative="two-sided")

    out_slug = _slugify(outcome_col)
    ctrl_slug = _slugify(control_label)
    treat_slug = _slugify(treatment_label)

    metrics = {
        f"{out_slug}_{ctrl_slug}_rate": round(rate_c, 6),
        f"{out_slug}_{treat_slug}_rate": round(rate_t, 6),
        f"{out_slug}_abs_diff": round(abs_diff, 6),
        f"{out_slug}_rel_lift": round(rel_lift, 6) if rel_lift is not None else None,
        f"{out_slug}_z_p_value": round(z_p, 6),
        f"{out_slug}_fisher_p_value": round(float(fisher_p), 6),
    }
    for k, v in metrics.items():
        _maybe_record_metric(k, v, step_id=step_id)
    return metrics


def run_continuous_ab_tests(
    df: pd.DataFrame,
    group_col: str,
    outcome_col: str,
    control_label: Any,
    treatment_label: Any,
    n_boot: int = 1000,
    winsor_quantile: float = 0.99,
    random_state: int = 42,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Run ShapiroWilk, Levene, Welch t-test, Mann-Whitney U, Bootstrap CI, and Winsorized sensitivity."""
    from scipy.stats import levene, mannwhitneyu, shapiro, ttest_ind

    c_arr = pd.to_numeric(
        df.loc[df[group_col].astype(str) == str(control_label), outcome_col],
        errors="coerce",
    ).dropna().to_numpy(dtype=float)
    t_arr = pd.to_numeric(
        df.loc[df[group_col].astype(str) == str(treatment_label), outcome_col],
        errors="coerce",
    ).dropna().to_numpy(dtype=float)

    # Normality assumption checks (ShapiroWilk capped at 5000 per SciPy limit)
    norm_p_vals: list[float] = []
    for arr in (c_arr, t_arr):
        sub = arr[:5000]
        if len(sub) >= 3 and float(np.std(sub)) > 0:
            _, p_s = shapiro(sub)
            norm_p_vals.append(float(p_s))
    if norm_p_vals:
        min_norm_p = min(norm_p_vals)
        norm_status: Literal["passed", "failed", "inconclusive"] = (
            "passed" if min_norm_p >= 0.05 else "failed"
        )
    else:
        min_norm_p = None
        norm_status = "inconclusive"
    _maybe_record_assumption_check(
        assumption_type="normality",
        status=norm_status,
        method="ShapiroWilk",
        p_value=min_norm_p,
        fallback_triggered=None
        if norm_status == "passed"
        else "MannWhitneyU + WinsorizedMeanSensitivity + BootstrapCI",
        step_id=step_id,
    )

    # Homogeneity of variance check (Levene)
    _, lev_p = levene(c_arr, t_arr)
    lev_status: Literal["passed", "failed"] = "passed" if float(lev_p) >= 0.05 else "failed"
    _maybe_record_assumption_check(
        assumption_type="homogeneity_of_variance",
        status=lev_status,
        method="LeveneTest",
        p_value=float(lev_p),
        fallback_triggered=None if lev_status == "passed" else "WelchTTest + MannWhitneyU",
        step_id=step_id,
    )

    mean_c = float(np.mean(c_arr))
    mean_t = float(np.mean(t_arr))
    abs_diff = mean_t - mean_c
    rel_lift = (abs_diff / mean_c) if abs(mean_c) > 1e-12 else None

    _, welch_p = ttest_ind(t_arr, c_arr, equal_var=False)
    _, mwu_p = mannwhitneyu(t_arr, c_arr, alternative="two-sided")

    rng = np.random.default_rng(random_state)
    boot_diffs = np.empty(n_boot, dtype=float)
    n_c, n_t = len(c_arr), len(t_arr)
    for i in range(n_boot):
        c_s = c_arr[rng.integers(0, n_c, size=n_c)]
        t_s = t_arr[rng.integers(0, n_t, size=n_t)]
        boot_diffs[i] = float(np.mean(t_s) - np.mean(c_s))
    ci_low, ci_high = np.percentile(boot_diffs, [2.5, 97.5])

    upper_cap = float(np.quantile(np.concatenate([c_arr, t_arr]), winsor_quantile))
    _, win_welch_p = ttest_ind(
        np.clip(t_arr, None, upper_cap),
        np.clip(c_arr, None, upper_cap),
        equal_var=False,
    )

    out_slug = _slugify(outcome_col)
    ctrl_slug = _slugify(control_label)
    treat_slug = _slugify(treatment_label)
    win_pct = int(round(winsor_quantile * 100))

    metrics: dict[str, Any] = {
        f"{out_slug}_{ctrl_slug}_mean": round(mean_c, 6),
        f"{out_slug}_{treat_slug}_mean": round(mean_t, 6),
        f"{out_slug}_abs_diff": round(abs_diff, 6),
        f"{out_slug}_rel_lift": round(rel_lift, 6) if rel_lift is not None else None,
        f"{out_slug}_welch_p_value": round(float(welch_p), 6),
        f"{out_slug}_mwu_p_value": round(float(mwu_p), 6),
        f"{out_slug}_boot_ci_low": round(float(ci_low), 6),
        f"{out_slug}_boot_ci_high": round(float(ci_high), 6),
        f"{out_slug}_winsor{win_pct}_welch_p_value": round(float(win_welch_p), 6),
    }
    for k, v in metrics.items():
        _maybe_record_metric(k, v, step_id=step_id)
    return metrics


def build_baseline_estimator(
    method_id: str,
    task: Literal["classification", "regression"] = "classification",
    class_weight: str | dict[Any, float] | None = None,
    random_state: int = 42,
) -> Any:
    """Construct a deterministic scikit-learn baseline estimator matching Stage 3 Catalog v1.1."""
    raw_lower = str(method_id).strip().lower()
    inferred_task: Literal["classification", "regression"] = task
    if (
        "regressor" in raw_lower
        or ("regression" in raw_lower and "logistic" not in raw_lower)
        or "ridge" in raw_lower
    ):
        inferred_task = "regression"

    canon = canonicalize_model_name(method_id)
    if canon == "logistic_regression":
        from sklearn.linear_model import LogisticRegression

        return LogisticRegression(
            max_iter=1000,
            class_weight=class_weight,
            random_state=random_state,
        )
    if canon == "random_forest":
        if inferred_task == "regression":
            from sklearn.ensemble import RandomForestRegressor

            return RandomForestRegressor(
                n_estimators=200,
                max_depth=None,
                min_samples_leaf=1,
                n_jobs=-1,
                random_state=random_state,
            )
        from sklearn.ensemble import RandomForestClassifier

        return RandomForestClassifier(
            n_estimators=200,
            max_depth=None,
            min_samples_leaf=1,
            class_weight=class_weight,
            n_jobs=-1,
            random_state=random_state,
        )
    if canon == "gradient_boosting":
        if inferred_task == "regression":
            from sklearn.ensemble import GradientBoostingRegressor

            return GradientBoostingRegressor(
                n_estimators=100,
                learning_rate=0.1,
                max_depth=3,
                random_state=random_state,
            )
        from sklearn.ensemble import GradientBoostingClassifier

        return GradientBoostingClassifier(
            n_estimators=100,
            learning_rate=0.1,
            max_depth=3,
            random_state=random_state,
        )
    if canon == "hist_gradient_boosting":
        if inferred_task == "regression":
            from sklearn.ensemble import HistGradientBoostingRegressor

            return HistGradientBoostingRegressor(
                max_iter=100,
                learning_rate=0.1,
                random_state=random_state,
            )
        from sklearn.ensemble import HistGradientBoostingClassifier

        return HistGradientBoostingClassifier(
            max_iter=100,
            learning_rate=0.1,
            class_weight=class_weight,
            random_state=random_state,
        )
    if canon == "ridge":
        from sklearn.linear_model import Ridge

        return Ridge(alpha=1.0, random_state=random_state)
    if canon == "linear_regression":
        from sklearn.linear_model import LinearRegression

        return LinearRegression()

    raise ValueError(
        f"Unsupported baseline estimator '{method_id}' "
        f"(canonical='{canon}', task='{inferred_task}')."
    )


def evaluate_binary_classifier(
    model: Any,
    X_train: pd.DataFrame,
    y_train: Any,
    X_test: pd.DataFrame,
    y_test: Any,
    model_name: str,
    cv: int = 5,
    random_state: int = 42,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Run StratifiedKFold CV on train, fit on train, evaluate test binary metrics."""
    from sklearn.base import clone
    from sklearn.metrics import (
        average_precision_score,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )
    from sklearn.model_selection import StratifiedKFold

    y_tr = np.asarray(y_train)
    y_te = np.asarray(y_test)
    skf = StratifiedKFold(n_splits=cv, shuffle=True, random_state=random_state)
    cv_scores: list[float] = []
    for tr_idx, va_idx in skf.split(X_train, y_tr):
        est = clone(model)
        X_tr_f = X_train.iloc[tr_idx] if hasattr(X_train, "iloc") else X_train[tr_idx]
        X_va_f = X_train.iloc[va_idx] if hasattr(X_train, "iloc") else X_train[va_idx]
        est.fit(X_tr_f, y_tr[tr_idx])
        if hasattr(est, "predict_proba"):
            prob = est.predict_proba(X_va_f)[:, 1]
        else:
            prob = est.decision_function(X_va_f)
        cv_scores.append(float(roc_auc_score(y_tr[va_idx], prob)))

    fitted = clone(model)
    fitted.fit(X_train, y_tr)
    if hasattr(fitted, "predict_proba"):
        test_prob = fitted.predict_proba(X_test)[:, 1]
    else:
        test_prob = fitted.decision_function(X_test)
    test_pred = fitted.predict(X_test)

    m_slug = canonicalize_model_name(model_name)
    metrics = {
        f"{m_slug}_cv_roc_auc_mean": round(float(np.mean(cv_scores)), 6),
        f"{m_slug}_test_roc_auc": round(float(roc_auc_score(y_te, test_prob)), 6),
        f"{m_slug}_test_pr_auc": round(float(average_precision_score(y_te, test_prob)), 6),
        f"{m_slug}_test_f1": round(float(f1_score(y_te, test_pred, zero_division=0)), 6),
        f"{m_slug}_test_precision": round(float(precision_score(y_te, test_pred, zero_division=0)), 6),
        f"{m_slug}_test_recall": round(float(recall_score(y_te, test_pred, zero_division=0)), 6),
    }
    for k, v in metrics.items():
        _maybe_record_metric(k, v, step_id=step_id)
    return metrics


def evaluate_regressor(
    model: Any,
    X_train: pd.DataFrame,
    y_train: Any,
    X_test: pd.DataFrame,
    y_test: Any,
    model_name: str,
    cv: int = 5,
    random_state: int = 42,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Run KFold CV RMSE on train, fit on train, evaluate test RMSE, MAE, and R^2."""
    from sklearn.base import clone
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    from sklearn.model_selection import KFold

    y_tr = np.asarray(y_train, dtype=float)
    y_te = np.asarray(y_test, dtype=float)
    kf = KFold(n_splits=cv, shuffle=True, random_state=random_state)
    cv_rmses: list[float] = []
    for tr_idx, va_idx in kf.split(X_train):
        est = clone(model)
        X_tr_f = X_train.iloc[tr_idx] if hasattr(X_train, "iloc") else X_train[tr_idx]
        X_va_f = X_train.iloc[va_idx] if hasattr(X_train, "iloc") else X_train[va_idx]
        est.fit(X_tr_f, y_tr[tr_idx])
        pred = est.predict(X_va_f)
        cv_rmses.append(float(math.sqrt(mean_squared_error(y_tr[va_idx], pred))))

    fitted = clone(model)
    fitted.fit(X_train, y_tr)
    test_pred = fitted.predict(X_test)
    test_rmse = float(math.sqrt(mean_squared_error(y_te, test_pred)))

    m_slug = canonicalize_model_name(model_name)
    metrics = {
        f"{m_slug}_cv_rmse_mean": round(float(np.mean(cv_rmses)), 6),
        f"{m_slug}_test_rmse": round(test_rmse, 6),
        f"{m_slug}_test_mae": round(float(mean_absolute_error(y_te, test_pred)), 6),
        f"{m_slug}_test_r2": round(float(r2_score(y_te, test_pred)), 6),
    }
    for k, v in metrics.items():
        _maybe_record_metric(k, v, step_id=step_id)
    return metrics


def evaluate_kmeans_clustering(
    X: pd.DataFrame | Any,
    k_range: tuple[int, ...] = (2, 3, 4, 5, 6),
    n_bootstrap: int = 10,
    random_state: int = 42,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Sweep k for KMeans, select optimal_k by silhouette, and compute bootstrap ARI stability."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import (
        adjusted_rand_score,
        calinski_harabasz_score,
        davies_bouldin_score,
        silhouette_score,
    )

    X_arr = np.asarray(X, dtype=float)
    sweep_rows: list[dict[str, Any]] = []
    best_k = k_range[0]
    best_sil = -2.0
    best_db = 0.0
    best_ch = 0.0
    best_labels: np.ndarray | None = None

    for k in k_range:
        km = KMeans(n_clusters=k, n_init=10, random_state=random_state)
        labels = km.fit_predict(X_arr)
        sil = float(silhouette_score(X_arr, labels))
        db = float(davies_bouldin_score(X_arr, labels))
        ch = float(calinski_harabasz_score(X_arr, labels))
        sweep_rows.append(
            {
                "k": int(k),
                "silhouette_score": round(sil, 6),
                "davies_bouldin_score": round(db, 6),
                "calinski_harabasz_score": round(ch, 6),
            }
        )
        if sil > best_sil:
            best_sil = sil
            best_db = db
            best_ch = ch
            best_k = int(k)
            best_labels = labels

    assert best_labels is not None
    _maybe_record_table("clustering_k_sweep", pd.DataFrame(sweep_rows))

    rng = np.random.default_rng(random_state)
    n = X_arr.shape[0]
    aris: list[float] = []
    for _ in range(n_bootstrap):
        idx = rng.choice(n, size=n, replace=True)
        km_boot = KMeans(n_clusters=best_k, n_init=10, random_state=random_state)
        km_boot.fit(X_arr[idx])
        boot_preds = km_boot.predict(X_arr)
        aris.append(float(adjusted_rand_score(best_labels, boot_preds)))
    ari_mean = float(np.mean(aris)) if aris else 0.0

    _maybe_record_assumption_check(
        assumption_type="cluster_stability",
        status="passed" if ari_mean >= 0.70 else "failed",
        method="KMeansBootstrapARI",
        statistic=round(ari_mean, 6),
        fallback_triggered=None
        if ari_mean >= 0.70
        else "Inspect alternative k or HierarchicalClustering",
        step_id=step_id,
    )

    metrics = {
        "optimal_k": int(best_k),
        "silhouette_score": round(best_sil, 6),
        "davies_bouldin_score": round(best_db, 6),
        "calinski_harabasz_score": round(best_ch, 6),
        "bootstrap_ari_mean": round(ari_mean, 6),
    }
    for k_name, val in metrics.items():
        _maybe_record_metric(k_name, val, step_id=step_id)
    return metrics


def run_vif_check(
    df: pd.DataFrame,
    columns: list[str] | None = None,
    threshold: float = 10.0,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Compute Variance Inflation Factor (VIF) on numeric features and log multicollinearity check."""
    from sklearn.linear_model import LinearRegression

    if columns is not None:
        candidate_cols = [c for c in columns if c in df.columns]
    else:
        candidate_cols = [
            c
            for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c])
            and not pd.api.types.is_bool_dtype(df[c])
        ]

    valid_cols = [c for c in candidate_cols if df[c].dropna().nunique() > 1]
    sub = df[valid_cols].dropna().astype(float) if valid_cols else pd.DataFrame()
    valid_cols = [c for c in valid_cols if len(sub) > 1 and float(sub[c].std()) > 0.0]
    if not valid_cols:
        raise ValueError("No valid non-constant numeric columns for VIF check.")

    rows: list[dict[str, Any]] = []
    if len(valid_cols) == 1:
        col = valid_cols[0]
        rows.append(
            {
                "feature": col,
                "vif": 1.0,
                "r_squared": 0.0,
                "exceeds_threshold": 1.0 > threshold,
            }
        )
    else:
        for col in valid_cols:
            others = [c for c in valid_cols if c != col]
            reg = LinearRegression()
            reg.fit(sub[others], sub[col])
            r2 = float(reg.score(sub[others], sub[col]))
            denom = 1.0 - r2
            vif = (1.0 / denom) if denom > 1e-12 else float("inf")
            rows.append(
                {
                    "feature": col,
                    "vif": vif,
                    "r_squared": round(r2, 6),
                    "exceeds_threshold": bool(math.isinf(vif) or vif > threshold),
                }
            )

    rows.sort(key=lambda r: (-r["vif"], r["feature"]))
    table_rows = [
        {
            "feature": r["feature"],
            "vif": round(r["vif"], 6) if not math.isinf(r["vif"]) else float("inf"),
            "r_squared": r["r_squared"],
            "exceeds_threshold": r["exceeds_threshold"],
        }
        for r in rows
    ]
    _maybe_record_table("vif_diagnostics", pd.DataFrame(table_rows))

    has_inf = any(math.isinf(r["vif"]) for r in rows)
    finite_vifs = [r["vif"] for r in rows if not math.isinf(r["vif"])]
    max_vif_metric: float | None = (
        None if (has_inf or not finite_vifs) else round(float(max(finite_vifs)), 6)
    )
    passed = (not has_inf) and (max_vif_metric is not None and max_vif_metric <= threshold)

    if max_vif_metric is not None:
        _maybe_record_metric("max_vif", max_vif_metric, unit="vif", step_id=step_id)

    _maybe_record_assumption_check(
        assumption_type="multicollinearity",
        status="passed" if passed else "failed",
        method="VIFCheck",
        statistic=max_vif_metric,
        fallback_triggered=None
        if passed
        else "Inspect collinear features, use regularized/tree models, or run drop-feature/PCA sensitivity",
        step_id=step_id,
    )

    return to_json_safe(
        {
            "max_vif": max_vif_metric,
            "vif_by_feature": {
                r["feature"]: (round(r["vif"], 6) if not math.isinf(r["vif"]) else None)
                for r in rows
            },
            "exceeds_threshold": [r["feature"] for r in rows if r["exceeds_threshold"]],
        }
    )


def run_permutation_importance(
    model: Any,
    X: pd.DataFrame,
    y: Any,
    scoring: str = "roc_auc",
    n_repeats: int = 10,
    top_k: int = 3,
    random_state: int = 42,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Compute deterministic permutation importance, save full table, and record top-k metrics."""
    from sklearn.inspection import permutation_importance

    res = permutation_importance(
        model,
        X,
        y,
        scoring=scoring,
        n_repeats=n_repeats,
        random_state=random_state,
    )
    features = (
        [str(c) for c in X.columns]
        if hasattr(X, "columns")
        else [f"feature_{i}" for i in range(X.shape[1])]
    )
    rows = [
        {
            "feature": feat,
            "importance_mean": round(float(mean_v), 6),
            "importance_std": round(float(std_v), 6),
        }
        for feat, mean_v, std_v in zip(features, res.importances_mean, res.importances_std)
    ]
    rows.sort(key=lambda r: (-r["importance_mean"], r["feature"]))
    _maybe_record_table("permutation_importance", pd.DataFrame(rows))

    out: dict[str, Any] = {}
    for rank, row in enumerate(rows[: max(0, int(top_k))], start=1):
        name_key = f"top{rank}_feature_name"
        imp_key = f"top{rank}_perm_importance"
        out[name_key] = row["feature"]
        out[imp_key] = row["importance_mean"]
        _maybe_record_metric(name_key, row["feature"], step_id=step_id)
        _maybe_record_metric(
            imp_key, row["importance_mean"], unit=scoring, step_id=step_id
        )
    return out


def run_outlier_sensitivity_check(
    df: pd.DataFrame,
    group_col: str,
    outcome_col: str,
    control_label: Any,
    treatment_label: Any,
    winsor_limits: tuple[float, float] = (0.01, 0.99),
    iqr_k: float = 1.5,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Compare group effect stability across Raw, Winsorized, IQR-Trimmed, Log1p, and Median regimes."""
    from scipy.stats import mannwhitneyu, ttest_ind

    c_arr = pd.to_numeric(
        df.loc[df[group_col].astype(str) == str(control_label), outcome_col],
        errors="coerce",
    ).dropna().to_numpy(dtype=float)
    t_arr = pd.to_numeric(
        df.loc[df[group_col].astype(str) == str(treatment_label), outcome_col],
        errors="coerce",
    ).dropna().to_numpy(dtype=float)

    pooled = np.concatenate([c_arr, t_arr])
    raw_diff = float(np.mean(t_arr) - np.mean(c_arr))

    # 1. Winsorized sensitivity
    low_cap = float(np.quantile(pooled, winsor_limits[0]))
    high_cap = float(np.quantile(pooled, winsor_limits[1]))
    c_win = np.clip(c_arr, low_cap, high_cap)
    t_win = np.clip(t_arr, low_cap, high_cap)
    win_diff = float(np.mean(t_win) - np.mean(c_win))
    _, win_p = ttest_ind(t_win, c_win, equal_var=False)

    # 2. IQR Outlier-exclusion sensitivity
    q25, q75 = float(np.quantile(pooled, 0.25)), float(np.quantile(pooled, 0.75))
    iqr = q75 - q25
    if iqr > 0:
        lo_iqr, hi_iqr = q25 - iqr_k * iqr, q75 + iqr_k * iqr
        c_trim = c_arr[(c_arr >= lo_iqr) & (c_arr <= hi_iqr)]
        t_trim = t_arr[(t_arr >= lo_iqr) & (t_arr <= hi_iqr)]
        if len(c_trim) < 3 or len(t_trim) < 3:
            c_trim, t_trim = c_win, t_win
    else:
        c_trim, t_trim = c_arr, t_arr
    trim_diff = float(np.mean(t_trim) - np.mean(c_trim))
    _, trim_p = ttest_ind(t_trim, c_trim, equal_var=False)

    # 3. Log1p sensitivity (shifted if negative values exist)
    min_val = float(np.min(pooled))
    shift = abs(min_val) + 1.0 if min_val < 0 else 0.0
    c_log = np.log1p(c_arr + shift)
    t_log = np.log1p(t_arr + shift)
    log_diff = float(np.mean(t_log) - np.mean(c_log))
    _, log_p = ttest_ind(t_log, c_log, equal_var=False)

    # 4. Non-parametric median & Mann-Whitney U
    median_diff = float(np.median(t_arr) - np.median(c_arr))
    _, mwu_p = mannwhitneyu(t_arr, c_arr, alternative="two-sided")

    def _sgn(val: float, eps: float = 1e-9) -> int:
        if val > eps:
            return 1
        if val < -eps:
            return -1
        return 0

    s_raw = _sgn(raw_diff)
    robust_signs = [s for s in (_sgn(win_diff), _sgn(trim_diff), _sgn(log_diff)) if s != 0]
    sign_flip = bool(s_raw != 0 and any(s != s_raw for s in robust_signs))
    direction_consistent = not sign_flip
    win_rel_drift = abs(win_diff - raw_diff) / max(abs(raw_diff), 1e-9)

    out_slug = _slugify(outcome_col)
    table_df = pd.DataFrame(
        [
            {"regime": "raw_mean", "effect_diff": round(raw_diff, 6), "p_value": None},
            {"regime": "winsorized_mean", "effect_diff": round(win_diff, 6), "p_value": round(float(win_p), 6)},
            {"regime": "iqr_outlier_excluded", "effect_diff": round(trim_diff, 6), "p_value": round(float(trim_p), 6)},
            {"regime": "log1p_transform", "effect_diff": round(log_diff, 6), "p_value": round(float(log_p), 6)},
            {"regime": "nonparametric_median_mwu", "effect_diff": round(median_diff, 6), "p_value": round(float(mwu_p), 6)},
        ]
    )
    _maybe_record_table(f"{out_slug}_outlier_sensitivity", table_df)

    metrics: dict[str, Any] = {
        f"{out_slug}_raw_abs_diff": round(raw_diff, 6),
        f"{out_slug}_winsor_abs_diff": round(win_diff, 6),
        f"{out_slug}_winsor_p_value": round(float(win_p), 6),
        f"{out_slug}_trimmed_abs_diff": round(trim_diff, 6),
        f"{out_slug}_trimmed_p_value": round(float(trim_p), 6),
        f"{out_slug}_log1p_abs_diff": round(log_diff, 6),
        f"{out_slug}_log1p_p_value": round(float(log_p), 6),
        f"{out_slug}_median_diff": round(median_diff, 6),
        f"{out_slug}_winsor_rel_drift": round(win_rel_drift, 6),
        f"{out_slug}_direction_consistent": bool(direction_consistent),
        f"{out_slug}_sign_flip_detected": bool(sign_flip),
    }
    for k, v in metrics.items():
        _maybe_record_metric(k, v, step_id=step_id)
    return metrics


def run_seed_stability_check(
    model_factory: Any,
    X_train: pd.DataFrame,
    y_train: Any,
    X_test: pd.DataFrame,
    y_test: Any,
    model_name: str,
    task_type: Literal["classification", "regression"] = "classification",
    seeds: tuple[int, ...] = (42, 100, 2026, 7, 99),
    max_cv_threshold: float = 0.03,
    step_id: str | None = None,
) -> dict[str, Any]:
    """Evaluate supervised model across multiple random seeds to quantify seed sensitivity."""
    from sklearn.metrics import mean_squared_error, roc_auc_score

    y_tr = np.asarray(y_train)
    y_te = np.asarray(y_test)
    scores: list[float] = []
    rows: list[dict[str, Any]] = []
    metric_tag = "roc_auc" if task_type == "classification" else "rmse"

    for s in seeds:
        est = model_factory(int(s))
        est.fit(X_train, y_tr)
        if task_type == "classification":
            if hasattr(est, "predict_proba"):
                prob = est.predict_proba(X_test)[:, 1]
            else:
                prob = est.decision_function(X_test)
            sc = float(roc_auc_score(y_te, prob))
        else:
            pred = est.predict(X_test)
            sc = float(math.sqrt(mean_squared_error(y_te.astype(float), pred)))
        scores.append(sc)
        rows.append({"seed": int(s), metric_tag: round(sc, 6)})

    m_slug = canonicalize_model_name(model_name)
    _maybe_record_table(f"{m_slug}_seed_stability", pd.DataFrame(rows))

    mean_v = float(np.mean(scores))
    std_v = float(np.std(scores, ddof=1)) if len(scores) > 1 else 0.0
    cv_v = std_v / max(abs(mean_v), 1e-9)
    is_stable = bool(cv_v <= max_cv_threshold)

    metrics: dict[str, Any] = {
        f"{m_slug}_seed_{metric_tag}_mean": round(mean_v, 6),
        f"{m_slug}_seed_{metric_tag}_std": round(std_v, 6),
        f"{m_slug}_seed_{metric_tag}_cv": round(cv_v, 6),
        f"{m_slug}_seed_{metric_tag}_min": round(float(min(scores)), 6),
        f"{m_slug}_seed_{metric_tag}_max": round(float(max(scores)), 6),
        f"{m_slug}_is_seed_stable": is_stable,
    }
    for k, v in metrics.items():
        _maybe_record_metric(k, v, step_id=step_id)
    return metrics
