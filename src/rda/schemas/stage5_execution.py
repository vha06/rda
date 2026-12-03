"""Schemas for Stage 5 Core Execution and Mining."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from rda.schemas.stage4_prep import AttemptRecord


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
    """Stage 5 artifact capturing execution attempts, metrics ledger, and artifacts."""

    model_config = ConfigDict(extra="forbid")

    plan_version: int
    prep_data_hashes: dict[str, str]
    status: Literal["success", "failed"]
    attempts: list[AttemptRecord]
    metrics_ledger: MetricsLedger = Field(default_factory=MetricsLedger)
    artifact_files: dict[str, str] = Field(default_factory=dict)
