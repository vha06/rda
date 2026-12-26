"""Schemas for Stage 4 Data Preparation, Execution Attempts, and PrepAudit."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PrepOpId = Literal[
    "drop_duplicates",
    "drop_column",
    "flag_leakage_exclude",
    "normalize_strings",
    "impute",
    "scale_features",
    "collapse_rare_categories",
    "encode_categorical",
    "log_or_power_transform",
    "winsorize_or_clip",
    "train_test_split",
    "other",
]


class PrepStepRecord(BaseModel):
    """Structured record of a deterministic or custom preprocessing step in Stage 4."""

    model_config = ConfigDict(extra="forbid")

    op: PrepOpId
    columns: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    justification: str | None = None
    timestamp: str | None = None

    @model_validator(mode="after")
    def _validate_other_justification(self) -> PrepStepRecord:
        if self.op == "other" and not (
            self.justification and self.justification.strip()
        ):
            raise ValueError(
                "PrepStepRecord with op='other' requires a non-empty justification."
            )
        return self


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
    output_columns: list[str] = Field(default_factory=list)
    raw_total_missing: int
    prepared_total_missing: int
    output_files: dict[str, str] = Field(default_factory=dict)


class PrepAudit(BaseModel):
    """Automated post-preparation structural and leakage integrity audit."""

    model_config = ConfigDict(extra="forbid")

    remaining_id_columns: list[str] = Field(default_factory=list)
    remaining_leakage_columns: list[str] = Field(default_factory=list)
    remaining_duplicate_rows: int = 0
    train_test_schema_match: bool | None = None
    train_test_exact_overlap_rows: int | None = None
    split_seed_recorded: bool | None = None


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
    failure_category: Literal[
        "missing_dependency",
        "timeout",
        "syntax_error",
        "runtime_exception",
    ] | None = None
    missing_packages: list[str] = Field(default_factory=list)
    remediation_hint: str | None = None
    tool_warnings: list[str] = Field(default_factory=list)


class PrepResult(BaseModel):
    """Stage 4 artifact recording preparation attempts, diff, steps, split, and audit."""

    model_config = ConfigDict(extra="forbid")

    plan_version: int
    status: Literal["success", "failed"]
    attempts: list[AttemptRecord]
    diff_summary: PrepDiffSummary | None = None
    split_info: SplitInfo | None = None
    prep_steps: list[PrepStepRecord] = Field(default_factory=list)
    prep_audit: PrepAudit | None = None
