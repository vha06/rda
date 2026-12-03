"""Stage 0 deterministic tabular dataset ingestion."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from rda.core.state import to_json_safe
from rda.schemas import RawColumnInfo, RawSchemaSnapshot


def load_tabular_file(path: Path) -> pd.DataFrame:
    """Load a CSV or Parquet tabular dataset."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".parquet", ".pq"}:
        return pd.read_parquet(path)
    raise ValueError(
        f"Unsupported dataset format '{suffix}'. Supported formats: .csv, .parquet"
    )


def extract_raw_schema(
    run_id: str,
    dataset_path: Path,
    dataset_sha256: str,
    n_sample_rows: int = 5,
) -> RawSchemaSnapshot:
    """Extract deterministic schema, basic null/unique counts, and sample rows."""
    df = load_tabular_file(dataset_path)
    columns: list[RawColumnInfo] = []
    for col in df.columns:
        series = df[col]
        non_null = series.dropna()
        samples = to_json_safe(non_null.head(3).tolist())
        columns.append(
            RawColumnInfo(
                name=str(col),
                dtype=str(series.dtype),
                non_null_count=int(series.notna().sum()),
                null_count=int(series.isna().sum()),
                n_unique=int(series.nunique(dropna=True)),
                sample_values=samples,
            )
        )

    sample_rows = to_json_safe(df.head(n_sample_rows).to_dict(orient="records"))
    return RawSchemaSnapshot(
        run_id=run_id,
        dataset_filename=dataset_path.name,
        dataset_sha256=dataset_sha256,
        n_rows=int(df.shape[0]),
        n_cols=int(df.shape[1]),
        columns=columns,
        sample_rows=sample_rows,
    )
