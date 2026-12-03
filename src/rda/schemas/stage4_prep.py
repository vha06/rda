"""Schemas for Stage 4 Data Preparation and Execution Attempts."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SplitInfo(BaseModel):
    """Metadata describing train/test splitting if performed in Stage 4."""

    model_config = ConfigDict(extra="forbid")

    is_split: bool = False
    train_rows: int | None = None
    test_rows: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PrepDiffSummary(BaseModel):
    """Deterministic structural diff between raw dataset and prepared dataset(s)."""

    model_config = ConfigDict(extra="forbid")

    raw_rows: int
    raw_cols: int
    prepared_rows: int
    prepared_cols: int
    rows_delta: int
    columns_added: list[str] = Field(default_factory=list)
    columns_removed: list[str] = Field(default_factory=list)
    raw_total_missing: int
    prepared_total_missing: int
    output_files: dict[str, str] = Field(default_factory=dict)


class AttemptRecord(BaseModel):
    """Execution record for a single sandboxed script attempt."""

    model_config = ConfigDict(extra="forbid")

    attempt: int
    script_snapshot: str
    script_sha256: str
    exit_code: int
    duration_sec: float
    stdout_tail: str
    stderr_tail: str
    timestamp: str


class PrepResult(BaseModel):
    """Stage 4 artifact recording preparation attempts, diff, and split state."""

    model_config = ConfigDict(extra="forbid")

    plan_version: int
    status: Literal["success", "failed"]
    attempts: list[AttemptRecord]
    diff_summary: PrepDiffSummary | None = None
    split_info: SplitInfo | None = None
