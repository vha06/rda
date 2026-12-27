"""Layer 3: DependencyGraph, Typed Dependency-Directed Backtracking, and NegativeConstraintMemory."""

from rda.robustness.recovery.backtracker import (
    BacktrackingController,
    FaultToRootResolver,
    NegativeConstraintEntry,
    NegativeConstraintMemory,
    RecoveryAction,
    RecoveryDecision,
)
from rda.robustness.recovery.dependency_graph import DependencyGraph
from rda.robustness.recovery.schemas import (
    AdmissibilityContract,
    InvariantRuleSpec,
    InvariantViolation,
    RecoveryBudget,
    RiskProfile,
    RiskTier,
    StructuredDiagnosticTuple,
)

__all__ = [
    "AdmissibilityContract",
    "BacktrackingController",
    "DependencyGraph",
    "FaultToRootResolver",
    "InvariantRuleSpec",
    "InvariantViolation",
    "NegativeConstraintEntry",
    "NegativeConstraintMemory",
    "RecoveryAction",
    "RecoveryBudget",
    "RecoveryDecision",
    "RiskProfile",
    "RiskTier",
    "StructuredDiagnosticTuple",
]
