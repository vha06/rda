"""Schema for Stage 0 deterministic data ingestion."""

from typing import Any

from pydantic import BaseModel, ConfigDict


class RawColumnInfo(BaseModel):
    """Basic deterministic metadata for a raw dataset column."""

    model_config = ConfigDict(extra="forbid")

    name: str
    dtype: str
    non_null_count: int
    null_count: int
    n_unique: int
    sample_values: list[Any]


class RawSchemaSnapshot(BaseModel):
    """Deterministic snapshot captured during Stage 0 ingestion."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    dataset_filename: str
    dataset_sha256: str
    n_rows: int
    n_cols: int
    columns: list[RawColumnInfo]
    sample_rows: list[dict[str, Any]]
