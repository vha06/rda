"""Runtime helper library imported by Agent scripts inside the RDA sandbox."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from rda.core.state import to_json_safe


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
