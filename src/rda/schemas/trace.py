"""Schemas for execution tracing and run manifest management."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

StageName = Literal[
    "stage0_ingest",
    "stage1_task",
    "stage2_profile",
    "stage3_plan",
    "stage4_prep",
    "stage5_execution",
    "stage6_report",
]


class TraceEvent(BaseModel):
    """Single immutable audit event appended to trace.jsonl."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str
    run_id: str
    stage: StageName
    action: str
    status: Literal["success", "failed", "warning", "blocked"]
    duration_ms: float | None = None
    artifact_path: str | None = None
    artifact_sha256: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class RunManifest(BaseModel):
    """Persistent state and lifecycle metadata for a single analysis run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    created_at: str
    updated_at: str
    query: str
    policy: str = "vanilla"
    execution_mode: Literal["interactive", "autonomous"] = "interactive"
    raw_dataset_filename: str
    raw_dataset_sha256: str
    current_stage: StageName = "stage0_ingest"
    completed_stages: list[StageName] = Field(default_factory=list)
    plan_version: int = 0
    approved_plan_version: int = 0
    plan_approval_note: str | None = None
    replan_count: int = 0
    max_replans: int = 2
    task_version: int = 1
    task_backtrack_count: int = 0
    prep_attempts: int = 0
    analysis_attempts: int = 0
    status: Literal["in_progress", "completed", "failed", "abstained"] = "in_progress"
