"""Schemas for Stage 5 Core Execution, Assumption Checks, and ExecutionAudit."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rda.catalogs.stage3_catalog import AssumptionTypeId
from rda.schemas.stage4_prep import AttemptRecord


class AssumptionCheckResult(BaseModel):
    """Structured outcome of a statistical or modeling assumption check in Stage 5."""

    model_config = ConfigDict(extra="forbid")

    assumption_type: AssumptionTypeId
    status: Literal["passed", "failed", "inconclusive"]
    method: str
    statistic: float | None = None
    p_value: float | None = None
    fallback_triggered: str | None = None
    step_id: str | None = None
    notes: str = ""
    justification: str | None = None

    @model_validator(mode="after")
    def _validate_other_justification(self) -> AssumptionCheckResult:
        if self.assumption_type == "other" and not (
            self.justification and self.justification.strip()
        ):
            raise ValueError(
                "AssumptionCheckResult with assumption_type='other' requires a non-empty justification."
            )
        return self


class ExecutionAudit(BaseModel):
    """Automated post-execution verification of prep hashes, metrics, steps, and assumptions."""

    model_config = ConfigDict(extra="forbid")

    prep_hashes_verified: bool = True
    metric_count: int = 0
    non_finite_metric_keys: list[str] = Field(default_factory=list)
    non_canonical_metric_keys: list[str] = Field(default_factory=list)
    covered_step_ids: list[str] = Field(default_factory=list)
    uncovered_stage5_step_ids: list[str] = Field(default_factory=list)
    checked_assumption_types: list[str] = Field(default_factory=list)
    unchecked_assumption_types: list[str] = Field(default_factory=list)
    failed_assumptions_without_fallback: list[str] = Field(default_factory=list)
    silent_tool_warnings: list[str] = Field(default_factory=list)


class MetricEntry(BaseModel):
    """Single quantitative metric recorded into metrics_ledger.json."""

    model_config = ConfigDict(extra="forbid")

    key: str
    value: float | int | str | bool | None
    unit: str | None = None
    step_id: str | None = None
    notes: str | None = None


class MetricsLedger(BaseModel):
    """Structured quantitative outputs collected from Stage 5 scripts."""

    model_config = ConfigDict(extra="forbid")

    metrics: dict[str, MetricEntry] = Field(default_factory=dict)
    tables: dict[str, str] = Field(default_factory=dict)


class ExecutionOutputs(BaseModel):
    """Stage 5 artifact capturing execution attempts, metrics ledger, assumptions, audit, and artifacts."""

    model_config = ConfigDict(extra="forbid")

    plan_version: int
    prep_data_hashes: dict[str, str]
    status: Literal["success", "failed"]
    attempts: list[AttemptRecord]
    metrics_ledger: MetricsLedger = Field(default_factory=MetricsLedger)
    assumption_checks: list[AssumptionCheckResult] = Field(default_factory=list)
    execution_audit: ExecutionAudit | None = None
    artifact_files: dict[str, str] = Field(default_factory=dict)
