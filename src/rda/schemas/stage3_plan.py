"""Schemas for Stage 3 Analytical Planning and Bounded Re-planning."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PlanStep(BaseModel):
    """Single node in the analytical execution DAG."""

    model_config = ConfigDict(extra="forbid")

    step_id: str
    stage_target: Literal["stage4_prep", "stage5_execution"]
    description: str
    method: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)


class AssumptionCheck(BaseModel):
    """Statistical or methodological assumption and its fallback strategy."""

    model_config = ConfigDict(extra="forbid")

    assumption: str
    check_method: str
    fallback_strategy: str


class ReplanTrigger(BaseModel):
    """Explicit justification required when transitioning back to Stage 3 for re-planning."""

    model_config = ConfigDict(extra="forbid")

    source_stage: Literal["stage4_prep", "stage5_execution"]
    reason_category: Literal[
        "assumption_violation",
        "data_insufficiency",
        "model_non_convergence",
        "methodological_issue",
        "other",
    ]
    evidence_summary: str
    from_plan_version: int
    timestamp: str | None = None


class AnalysisPlan(BaseModel):
    """DAG-based analytical plan submitted at Stage 3."""

    model_config = ConfigDict(extra="forbid")

    version: int = 1
    strategy_summary: str
    steps: list[PlanStep] = Field(min_length=1)
    preprocessing_decisions: dict[str, Any] = Field(default_factory=dict)
    selected_methods: list[str] = Field(min_length=1)
    evaluation_metrics: list[str] = Field(default_factory=list)
    assumptions_to_check: list[AssumptionCheck] = Field(default_factory=list)
    split_strategy: str | None = None
