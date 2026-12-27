"""Shared typed schemas for Layer 2 (Admissibility Engine) and Layer 3 (Recovery & Backtracking)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from rda.robustness.sensors.data_sensor import RiskVector
from rda.schemas.trace import StageName

RiskTier = Literal["CLEAN", "DEGRADED_ADAPTIVE", "BEYOND_BREAKDOWN"]


class RiskProfile(BaseModel):
    """Adaptive risk profile derived from Layer-1 sensors."""

    model_config = ConfigDict(extra="forbid")

    tier: RiskTier
    elevated_axes: list[str] = Field(default_factory=list)
    hard_breakdown_codes: list[str] = Field(default_factory=list)
    signal_codes: list[str] = Field(default_factory=list)
    risk_vector: RiskVector
    unavailable_packages: list[str] = Field(default_factory=list)


class InvariantRuleSpec(BaseModel):
    """Declarative metadata for a proscriptive admissibility invariant."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    stage: StageName
    axis: Literal["clean", "dist", "struct", "env", "integrity", "breakdown"]
    description: str
    required_property: str
    pruned_actions: list[str] = Field(default_factory=list)
    admissible_alternatives: list[str] = Field(default_factory=list)


class InvariantViolation(BaseModel):
    """Structured violation when a submitted artifact breaches a declarative invariant."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    fault_code: str
    stage: StageName
    root_cause_stage: StageName
    severity: Literal["warning", "hard"] = "hard"
    message: str
    pruned_actions: list[str] = Field(default_factory=list)
    admissible_alternatives: list[str] = Field(default_factory=list)


class AdmissibilityContract(BaseModel):
    """Contract emitted by ActionSpaceShield specifying pruned vs admissible action space."""

    model_config = ConfigDict(extra="forbid")

    stage: StageName
    risk_tier: RiskTier
    elevated_axes: list[str] = Field(default_factory=list)
    active_rules: list[InvariantRuleSpec] = Field(default_factory=list)
    pruned_actions: list[str] = Field(default_factory=list)
    required_properties: list[str] = Field(default_factory=list)
    admissible_directions: list[str] = Field(default_factory=list)
    violations: list[InvariantViolation] = Field(default_factory=list)
    admissible: bool = True

    def hard_violations(self) -> list[InvariantViolation]:
        return [v for v in self.violations if v.severity == "hard"]

    def warning_violations(self) -> list[InvariantViolation]:
        return [v for v in self.violations if v.severity == "warning"]


class StructuredDiagnosticTuple(BaseModel):
    """Standardized fault diagnostic feeding Layer-3 typed backtracking and memory."""

    model_config = ConfigDict(extra="forbid")

    fault_code: str
    detected_at_stage: StageName
    root_cause_stage: StageName
    violated_invariant: str
    attempted_signature: str
    pruned_actions: list[str] = Field(default_factory=list)
    admissible_directions: list[str] = Field(default_factory=list)
    invalidate_stages: list[StageName] = Field(default_factory=list)
    message: str


class RecoveryBudget(BaseModel):
    """Hierarchical bounded budgets guaranteeing finite termination."""

    model_config = ConfigDict(extra="forbid")

    max_local_retries: int = 3
    max_replans: int = 2
    max_task_backtracks: int = 1
    used_local_retries: int = 0
    used_replans: int = 0
    used_task_backtracks: int = 0
