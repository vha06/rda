"""AdaptiveRobustPolicy: thin policy wrapper delegating all stage checks to Layer 2 ActionSpaceShield."""

from __future__ import annotations

from rda.policies.base import PolicyResult
from rda.policies.vanilla import VanillaPolicy
from rda.robustness.engine.invariants import StageContext
from rda.robustness.engine.shield import ActionSpaceShield
from rda.robustness.recovery.schemas import AdmissibilityContract, RiskProfile
from rda.robustness.sensors.env_sensor import EnvCapabilityManifest, EnvCapabilitySensor
from rda.schemas import (
    AnalysisPlan,
    DataProfile,
    ExecutionOutputs,
    FinalReport,
    PrepResult,
    RawSchemaSnapshot,
    TaskSpec,
)


def _contract_to_policy_result(
    base_res: PolicyResult,
    contract: AdmissibilityContract,
) -> PolicyResult:
    """Convert an AdmissibilityContract into PolicyResult while preserving base warnings."""
    warnings = list(base_res.warnings)
    errors: list[str] = []

    for v in contract.violations:
        alt_hint = (
            f" | Admissible alternatives: {v.admissible_alternatives}"
            if v.admissible_alternatives
            else ""
        )
        formatted = f"[{v.rule_id}] {v.fault_code}: {v.message}{alt_hint}"
        if v.severity == "hard":
            errors.append(formatted)
        else:
            warnings.append(formatted)

    return PolicyResult(ok=contract.admissible and len(errors) == 0, warnings=warnings, errors=errors)


class AdaptiveRobustPolicy(VanillaPolicy):
    """Risk-adaptive, proscriptive reliability policy backed by Layer 1-2 Sensors & ActionSpaceShield.

    Unlike rigid if-else policies, this class delegates all admissibility decisions to declarative
    invariants in ActionSpaceShield, pruning inadmissible/hallucinated actions while preserving
    agent freedom across the entire admissible space.
    """

    name: str = "adaptive_robust"

    def __init__(
        self,
        risk_profile: RiskProfile | None = None,
        env_manifest: EnvCapabilityManifest | None = None,
        pruned_signatures: set[str] | None = None,
    ) -> None:
        self._risk_profile = risk_profile
        self._env_manifest = env_manifest
        self._pruned_signatures: set[str] = set(pruned_signatures or set())
        self.last_contract: AdmissibilityContract | None = None

    def _get_env_manifest(self) -> EnvCapabilityManifest:
        if self._env_manifest is None:
            self._env_manifest = EnvCapabilitySensor.probe()
        return self._env_manifest

    def validate_stage1(
        self, task_spec: TaskSpec, raw_schema: RawSchemaSnapshot
    ) -> PolicyResult:
        base_res = super().validate_stage1(task_spec, raw_schema)
        ctx = StageContext(
            raw_schema=raw_schema,
            task_spec=task_spec,
            risk_profile=self._risk_profile,
            env_manifest=self._get_env_manifest(),
        )
        contract = ActionSpaceShield.evaluate_stage("stage1_task", ctx)
        self.last_contract = contract
        return _contract_to_policy_result(base_res, contract)

    def validate_stage2(
        self,
        profile: DataProfile,
        task_spec: TaskSpec,
        raw_schema: RawSchemaSnapshot,
    ) -> PolicyResult:
        base_res = super().validate_stage2(profile, task_spec, raw_schema)
        ctx = StageContext(
            raw_schema=raw_schema,
            task_spec=task_spec,
            profile=profile,
            risk_profile=self._risk_profile,
            env_manifest=self._get_env_manifest(),
        )
        contract = ActionSpaceShield.evaluate_stage("stage2_profile", ctx)
        self.last_contract = contract
        return _contract_to_policy_result(base_res, contract)

    def validate_stage3(
        self, plan: AnalysisPlan, profile: DataProfile, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage3(plan, profile, task_spec)
        ctx = StageContext(
            task_spec=task_spec,
            profile=profile,
            plan=plan,
            risk_profile=self._risk_profile,
            env_manifest=self._get_env_manifest(),
            pruned_signatures=self._pruned_signatures,
        )
        contract = ActionSpaceShield.evaluate_stage("stage3_plan", ctx)
        self.last_contract = contract
        return _contract_to_policy_result(base_res, contract)

    def validate_stage4(
        self, prep_result: PrepResult, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage4(prep_result, plan, task_spec)
        ctx = StageContext(
            task_spec=task_spec,
            plan=plan,
            prep_result=prep_result,
            risk_profile=self._risk_profile,
            env_manifest=self._get_env_manifest(),
        )
        contract = ActionSpaceShield.evaluate_stage("stage4_prep", ctx)
        self.last_contract = contract
        return _contract_to_policy_result(base_res, contract)

    def validate_stage5(
        self, exec_outputs: ExecutionOutputs, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage5(exec_outputs, plan, task_spec)
        ctx = StageContext(
            task_spec=task_spec,
            plan=plan,
            exec_outputs=exec_outputs,
            risk_profile=self._risk_profile,
            env_manifest=self._get_env_manifest(),
        )
        contract = ActionSpaceShield.evaluate_stage("stage5_execution", ctx)
        self.last_contract = contract
        return _contract_to_policy_result(base_res, contract)

    def validate_stage6(
        self, report: FinalReport, exec_outputs: ExecutionOutputs, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage6(report, exec_outputs, task_spec)
        ctx = StageContext(
            task_spec=task_spec,
            exec_outputs=exec_outputs,
            report=report,
            risk_profile=self._risk_profile,
            env_manifest=self._get_env_manifest(),
        )
        contract = ActionSpaceShield.evaluate_stage("stage6_report", ctx)
        self.last_contract = contract
        return _contract_to_policy_result(base_res, contract)
