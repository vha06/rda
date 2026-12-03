"""Base interface for pluggable reliability policy hooks."""

from abc import ABC
from pydantic import BaseModel, Field

from rda.schemas import (
    AnalysisPlan,
    DataProfile,
    ExecutionOutputs,
    FinalReport,
    PrepResult,
    RawSchemaSnapshot,
    TaskSpec,
)


class PolicyResult(BaseModel):
    """Validation result returned by a reliability policy hook."""

    ok: bool = True
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class BasePolicy(ABC):
    """Abstract base class for stage-level reliability policies."""

    name: str = "base"

    def validate_stage1(
        self, task_spec: TaskSpec, raw_schema: RawSchemaSnapshot
    ) -> PolicyResult:
        return PolicyResult()

    def validate_stage2(
        self,
        profile: DataProfile,
        task_spec: TaskSpec,
        raw_schema: RawSchemaSnapshot,
    ) -> PolicyResult:
        return PolicyResult()

    def validate_stage3(
        self, plan: AnalysisPlan, profile: DataProfile, task_spec: TaskSpec
    ) -> PolicyResult:
        return PolicyResult()

    def validate_stage4(
        self, prep_result: PrepResult, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        return PolicyResult()

    def validate_stage5(
        self, exec_outputs: ExecutionOutputs, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        return PolicyResult()

    def validate_stage6(
        self, report: FinalReport, exec_outputs: ExecutionOutputs, task_spec: TaskSpec
    ) -> PolicyResult:
        return PolicyResult()
