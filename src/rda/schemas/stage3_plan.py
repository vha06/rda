"""Schemas for Stage 3 Analytical Planning and Bounded Re-planning backed by Stage 3 semi-open catalog."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rda.catalogs.stage2_catalog import RecommendedAction
from rda.catalogs.stage3_catalog import (
    STAGE3_CATALOG_VERSION,
    AssumptionTypeId,
    EvaluationMetricId,
    MethodId,
    SplitStrategyId,
)


class PlanStep(BaseModel):
    """Single node in the analytical execution DAG."""

    model_config = ConfigDict(extra="forbid")

    step_id: str
    stage_target: Literal["stage4_prep", "stage5_execution"]
    description: str
    method: MethodId
    custom_method_name: str | None = None
    justification: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_other_method(self) -> PlanStep:
        if self.method == "other":
            if not (self.custom_method_name and self.custom_method_name.strip()):
                raise ValueError(
                    f"PlanStep '{self.step_id}' with method='other' requires a non-empty custom_method_name."
                )
            if not (self.justification and self.justification.strip()):
                raise ValueError(
                    f"PlanStep '{self.step_id}' with method='other' requires a non-empty justification."
                )
        return self


class AssumptionCheck(BaseModel):
    """Statistical or methodological assumption and its fallback strategy."""

    model_config = ConfigDict(extra="forbid")

    assumption_type: AssumptionTypeId | None = None
    assumption: str
    check_method: str
    fallback_strategy: str
    justification: str | None = None

    @model_validator(mode="after")
    def _validate_other_assumption(self) -> AssumptionCheck:
        if self.assumption_type == "other" and not (
            self.justification and self.justification.strip()
        ):
            raise ValueError(
                "AssumptionCheck with assumption_type='other' requires a non-empty justification."
            )
        return self


class ReplanTrigger(BaseModel):
    """Explicit justification required when transitioning back to Stage 3 for re-planning."""

    model_config = ConfigDict(extra="forbid")

    source_stage: Literal["stage4_prep", "stage5_execution", "stage6_report"]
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

    catalog_version: str = STAGE3_CATALOG_VERSION
    version: int = 1
    strategy_summary: str
    steps: list[PlanStep] = Field(min_length=1)
    preprocessing_ops: list[RecommendedAction] = Field(default_factory=list)
    preprocessing_decisions: dict[str, Any] = Field(default_factory=dict)
    selected_methods: list[MethodId] = Field(min_length=1)
    custom_methods: list[str] = Field(default_factory=list)
    evaluation_metrics: list[EvaluationMetricId] = Field(default_factory=list)
    custom_metrics: list[str] = Field(default_factory=list)
    assumptions_to_check: list[AssumptionCheck] = Field(default_factory=list)
    split_strategy: SplitStrategyId | None = None
    split_strategy_justification: str | None = None
    split_details: str | None = None

    @model_validator(mode="after")
    def _validate_other_extensions(self) -> AnalysisPlan:
        if "other" in self.selected_methods and not [
            x for x in self.custom_methods if x and x.strip()
        ]:
            raise ValueError(
                "AnalysisPlan selected_methods includes 'other' so non-empty custom_methods is required."
            )
        if "other" in self.evaluation_metrics and not [
            x for x in self.custom_metrics if x and x.strip()
        ]:
            raise ValueError(
                "AnalysisPlan evaluation_metrics includes 'other' so non-empty custom_metrics is required."
            )
        if self.split_strategy == "other" and not (
            self.split_strategy_justification and self.split_strategy_justification.strip()
        ):
            raise ValueError(
                "AnalysisPlan with split_strategy='other' requires a non-empty split_strategy_justification."
            )
        return self
