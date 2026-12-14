"""Runtime helper library imported by Agent scripts inside the RDA sandbox."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from rda.core.state import to_json_safe, utc_now_iso
from rda.schemas.stage4_prep import PrepStepRecord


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
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    raise ValueError(f"Unsupported tabular format '{suffix}' at {path}")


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
) -> pd.DataFrame:
    """Drop specified columns if present and record the exclusion."""
    existing = [c for c in columns if c in df.columns]
    out = df.drop(columns=existing).copy()
    _maybe_record_prep_step(
        op,
        columns=existing,
        details={"requested": list(columns), "dropped_count": len(existing)},
    )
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
