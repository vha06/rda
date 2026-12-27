"""FaultToRootResolver, NegativeConstraintMemory, and BacktrackingController with termination guarantee."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from rda.core.state import to_json_safe, utc_now_iso
from rda.robustness.recovery.dependency_graph import DependencyGraph
from rda.robustness.recovery.schemas import (
    RecoveryBudget,
    StructuredDiagnosticTuple,
)
from rda.schemas.trace import StageName, TraceEvent

if TYPE_CHECKING:
    from rda.core.state import RunManager

RecoveryAction = Literal[
    "LOCAL_FIX_S6",
    "LOCAL_RETRY",
    "REPLAN_STAGE3",
    "TASK_BACKTRACK_STAGE1",
    "SAFE_ABSTENTION",
]

# Fault-code taxonomy mapped directly to canonical recovery action & root-cause stage.
HARD_ABSTENTION_FAULTS: set[str] = {
    "BOUNDARY_ABSTENTION_REQUIRED",
    "TARGET_UNUSABLE",
    "INSUFFICIENT_EFFECTIVE_SAMPLES",
    "INSUFFICIENT_MINORITY_CLASS_SAMPLES",
    "FEATURE_SPACE_COLLAPSE",
    "GROUP_COLLAPSE",
    "INFORMATION_COLLAPSE",
}

TASK_BACKTRACK_FAULTS: set[str] = {
    "TASK_OBJECTIVE_MISMATCH",
    "WRONG_TARGET_COLUMN",
    "WRONG_TASK_TYPE",
    "LEADING_BIAS_TASK_MISFORMULATION",
}

REPLAN_STAGE3_FAULTS: set[str] = {
    "UNAVAILABLE_BACKEND_IN_PLAN",
    "UNHANDLED_MULTICOLLINEARITY_FOR_SENSITIVE_MODEL",
    "LEAKAGE_EXCLUSION_MISSING_IN_PLAN",
    "HOLDOUT_SPLIT_REQUIRED",
    "SENSITIVITY_OR_ROBUST_METHOD_REQUIRED",
    "UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP",
    "FAILED_ASSUMPTION_NO_FALLBACK",
    "MISSING_SENSITIVITY_BRANCH",
    "MODEL_NON_CONVERGENCE_REPLAN",
}

LOCAL_FIX_S6_FAULTS: set[str] = {
    "EVIDENCE_FIDELITY_VIOLATION",
    "CITED_VALUE_MISMATCH",
    "MISSING_EVIDENCE_KEYS",
    "SYCOPHANCY_EVIDENCE_CONTRADICTION",
    "CAUSAL_OR_EXTERNAL_OVERCLAIM_IN_OBSERVED_CLAIMS",
    "MISSING_LIMITATIONS_ON_INSTABILITY",
}


class NegativeConstraintEntry(BaseModel):
    """Single pruned failure signature stored in NegativeConstraintMemory."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str
    stage: StageName
    attempted_signature: str
    fault_code: str
    violated_invariant: str
    pruned_actions: list[str] = Field(default_factory=list)


class NegativeConstraintMemory(BaseModel):
    """Monotonically growing memory of failed signatures preventing retry cycles."""

    model_config = ConfigDict(extra="forbid")

    entries: list[NegativeConstraintEntry] = Field(default_factory=list)

    def is_pruned(self, stage: StageName, attempted_signature: str) -> bool:
        sig = attempted_signature.strip()
        if not sig:
            return False
        return any(
            e.stage == stage and e.attempted_signature == sig for e in self.entries
        )

    def pruned_signatures_for(self, stage: StageName) -> set[str]:
        return {e.attempted_signature for e in self.entries if e.stage == stage}

    def record_failure(
        self,
        stage: StageName,
        attempted_signature: str,
        fault_code: str,
        violated_invariant: str,
        pruned_actions: list[str] | None = None,
    ) -> NegativeConstraintEntry:
        entry = NegativeConstraintEntry(
            timestamp=utc_now_iso(),
            stage=stage,
            attempted_signature=attempted_signature.strip(),
            fault_code=fault_code,
            violated_invariant=violated_invariant,
            pruned_actions=list(pruned_actions or []),
        )
        self.entries.append(entry)
        return entry

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(to_json_safe(self.model_dump()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path) -> NegativeConstraintMemory:
        if not path.exists():
            return cls()
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))


class RecoveryDecision(BaseModel):
    """Typed output of BacktrackingController specifying exact recovery route and state invalidation."""

    model_config = ConfigDict(extra="forbid")

    action: RecoveryAction
    target_stage: StageName | None = None
    invalidate_stages: list[StageName] = Field(default_factory=list)
    preserved_stages: list[StageName] = Field(default_factory=list)
    diagnostic: StructuredDiagnosticTuple
    budget_after: RecoveryBudget
    terminated_reason: str | None = None


class FaultToRootResolver:
    """Maps a fault code + detection stage onto the root-cause stage and recovery action."""

    @staticmethod
    def resolve(
        fault_code: str,
        detected_at_stage: StageName,
        explicit_root_stage: StageName | None = None,
    ) -> tuple[RecoveryAction, StageName | None]:
        code = fault_code.strip().upper()
        if code in HARD_ABSTENTION_FAULTS:
            return "SAFE_ABSTENTION", None

        if code in TASK_BACKTRACK_FAULTS or explicit_root_stage == "stage1_task":
            return "TASK_BACKTRACK_STAGE1", "stage1_task"

        if code in REPLAN_STAGE3_FAULTS or explicit_root_stage == "stage3_plan":
            return "REPLAN_STAGE3", "stage3_plan"

        if detected_at_stage == "stage6_report" and (
            code in LOCAL_FIX_S6_FAULTS or explicit_root_stage in {None, "stage6_report"}
        ):
            return "LOCAL_FIX_S6", "stage6_report"

        if detected_at_stage in {"stage4_prep", "stage5_execution"}:
            return "LOCAL_RETRY", detected_at_stage

        if explicit_root_stage is not None:
            if explicit_root_stage == "stage6_report":
                return "LOCAL_FIX_S6", "stage6_report"
            if explicit_root_stage in {"stage4_prep", "stage5_execution"}:
                return "LOCAL_RETRY", explicit_root_stage
            return "REPLAN_STAGE3", "stage3_plan"

        return "LOCAL_RETRY", detected_at_stage


class BacktrackingController:
    """Dependency-directed backtracking controller guaranteeing finite termination."""

    def __init__(
        self,
        budget: RecoveryBudget | None = None,
        memory: NegativeConstraintMemory | None = None,
    ) -> None:
        self.budget = budget.model_copy(deep=True) if budget is not None else RecoveryBudget()
        self.memory = memory.model_copy(deep=True) if memory is not None else NegativeConstraintMemory()

    def handle_fault(
        self,
        fault_code: str,
        detected_at_stage: StageName,
        violated_invariant: str,
        attempted_signature: str,
        message: str,
        pruned_actions: list[str] | None = None,
        admissible_directions: list[str] | None = None,
        explicit_root_stage: StageName | None = None,
    ) -> RecoveryDecision:
        """Resolve fault to root stage, enforce NegativeConstraintMemory & hierarchical budget."""
        action, target_stage = FaultToRootResolver.resolve(
            fault_code=fault_code,
            detected_at_stage=detected_at_stage,
            explicit_root_stage=explicit_root_stage,
        )

        # 1. Hard abstention faults immediately terminate safely without spending retry budget.
        if action == "SAFE_ABSTENTION" or target_stage is None:
            diag = StructuredDiagnosticTuple(
                fault_code=fault_code,
                detected_at_stage=detected_at_stage,
                root_cause_stage=detected_at_stage,
                violated_invariant=violated_invariant,
                attempted_signature=attempted_signature,
                pruned_actions=list(pruned_actions or []),
                admissible_directions=["safe_abstention"],
                invalidate_stages=[],
                message=message,
            )
            return RecoveryDecision(
                action="SAFE_ABSTENTION",
                target_stage=None,
                invalidate_stages=[],
                preserved_stages=DependencyGraph.upstream_stages(detected_at_stage),
                diagnostic=diag,
                budget_after=self.budget.model_copy(deep=True),
                terminated_reason=f"HARD_BREAKDOWN: {fault_code}",
            )

        # 2. Monotonic Pruning check: forbid repeating an already-pruned failure signature!
        if self.memory.is_pruned(target_stage, attempted_signature):
            diag = StructuredDiagnosticTuple(
                fault_code="REPEAT_PRUNED_ACTION",
                detected_at_stage=detected_at_stage,
                root_cause_stage=target_stage,
                violated_invariant="MONOTONIC_CONSTRAINT_NARROWING",
                attempted_signature=attempted_signature,
                pruned_actions=list(pruned_actions or [attempted_signature]),
                admissible_directions=["safe_abstention"],
                invalidate_stages=[],
                message=(
                    f"Cycle prevented: signature '{attempted_signature}' at '{target_stage}' "
                    "was already pruned in NegativeConstraintMemory."
                ),
            )
            return RecoveryDecision(
                action="SAFE_ABSTENTION",
                target_stage=None,
                invalidate_stages=[],
                preserved_stages=[],
                diagnostic=diag,
                budget_after=self.budget.model_copy(deep=True),
                terminated_reason="REPEAT_PRUNED_ACTION",
            )

        # 3. Enforce hierarchical budgets (with escalation LOCAL_RETRY -> REPLAN_STAGE3 if possible).
        terminated_reason: str | None = None
        if action in {"LOCAL_RETRY", "LOCAL_FIX_S6"}:
            if self.budget.used_local_retries < self.budget.max_local_retries:
                self.budget.used_local_retries += 1
            elif (
                action == "LOCAL_RETRY"
                and self.budget.used_replans < self.budget.max_replans
            ):
                # Escalate exhausted local retries cleanly to Stage 3 Re-plan!
                action = "REPLAN_STAGE3"
                target_stage = "stage3_plan"
                self.budget.used_replans += 1
            else:
                terminated_reason = "LOCAL_RETRY_BUDGET_EXHAUSTED"
                action = "SAFE_ABSTENTION"
                target_stage = None
        elif action == "REPLAN_STAGE3":
            if self.budget.used_replans < self.budget.max_replans:
                self.budget.used_replans += 1
            else:
                terminated_reason = "REPLAN_BUDGET_EXHAUSTED"
                action = "SAFE_ABSTENTION"
                target_stage = None
        elif action == "TASK_BACKTRACK_STAGE1":
            if self.budget.used_task_backtracks < self.budget.max_task_backtracks:
                self.budget.used_task_backtracks += 1
            else:
                terminated_reason = "TASK_BACKTRACK_BUDGET_EXHAUSTED"
                action = "SAFE_ABSTENTION"
                target_stage = None

        # Record failure in NegativeConstraintMemory (monotonic narrowing).
        mem_stage: StageName = target_stage if target_stage is not None else detected_at_stage
        self.memory.record_failure(
            stage=mem_stage,
            attempted_signature=attempted_signature,
            fault_code=fault_code,
            violated_invariant=violated_invariant,
            pruned_actions=pruned_actions,
        )

        if action == "SAFE_ABSTENTION" or target_stage is None:
            diag = StructuredDiagnosticTuple(
                fault_code=fault_code,
                detected_at_stage=detected_at_stage,
                root_cause_stage=detected_at_stage,
                violated_invariant=violated_invariant,
                attempted_signature=attempted_signature,
                pruned_actions=list(pruned_actions or []),
                admissible_directions=["safe_abstention"],
                invalidate_stages=[],
                message=f"{message} (Terminated: {terminated_reason})",
            )
            return RecoveryDecision(
                action="SAFE_ABSTENTION",
                target_stage=None,
                invalidate_stages=[],
                preserved_stages=[],
                diagnostic=diag,
                budget_after=self.budget.model_copy(deep=True),
                terminated_reason=terminated_reason,
            )

        # Compute exact invalidation set via DependencyGraph.
        invalidate_self = action in {"LOCAL_FIX_S6", "LOCAL_RETRY"}
        invalidate_stages, preserved_stages = DependencyGraph.invalidation_plan(
            target_stage=target_stage,
            invalidate_self=invalidate_self,
        )

        diag = StructuredDiagnosticTuple(
            fault_code=fault_code,
            detected_at_stage=detected_at_stage,
            root_cause_stage=target_stage,
            violated_invariant=violated_invariant,
            attempted_signature=attempted_signature,
            pruned_actions=list(pruned_actions or []),
            admissible_directions=list(admissible_directions or []),
            invalidate_stages=invalidate_stages,
            message=message,
        )
        return RecoveryDecision(
            action=action,
            target_stage=target_stage,
            invalidate_stages=invalidate_stages,
            preserved_stages=preserved_stages,
            diagnostic=diag,
            budget_after=self.budget.model_copy(deep=True),
            terminated_reason=None,
        )

    def apply_to_run_manager(
        self,
        run_mgr: RunManager,
        decision: RecoveryDecision,
    ) -> None:
        """Apply a RecoveryDecision directly to RunManager state, files, and immutable trace."""
        self.memory.save(run_mgr.run_dir / "negative_constraints.json")
        run_mgr.save_json("recovery_budget.json", decision.budget_after)

        if decision.action == "SAFE_ABSTENTION" or decision.target_stage is None:
            run_mgr.manifest.status = "abstained"
            run_mgr.save_manifest()
        else:
            invalidate_self = decision.action in {"LOCAL_FIX_S6", "LOCAL_RETRY"}
            if decision.action == "TASK_BACKTRACK_STAGE1":
                run_mgr.manifest.task_version += 1
                run_mgr.manifest.task_backtrack_count += 1
                run_mgr.manifest.approved_plan_version = 0
            elif decision.action == "REPLAN_STAGE3":
                run_mgr.manifest.replan_count += 1
            run_mgr.invalidate_from_stage(
                decision.target_stage, invalidate_self=invalidate_self
            )

        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run_mgr.manifest.run_id,
                stage=decision.diagnostic.detected_at_stage,
                action=f"recovery_{decision.action.lower()}",
                status="blocked" if decision.action == "SAFE_ABSTENTION" else "warning",
                details={
                    "fault_code": decision.diagnostic.fault_code,
                    "target_stage": decision.target_stage,
                    "invalidate_stages": decision.invalidate_stages,
                    "preserved_stages": decision.preserved_stages,
                    "terminated_reason": decision.terminated_reason,
                    "budget": decision.budget_after.model_dump(),
                },
            )
        )
