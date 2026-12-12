"""Vanilla baseline policy for Phase 1 end-to-end execution."""

from rda.policies.base import BasePolicy, PolicyResult
from rda.schemas import (
    AnalysisPlan,
    DataProfile,
    ExecutionOutputs,
    FinalReport,
    PrepResult,
    RawSchemaSnapshot,
    TaskSpec,
)


class VanillaPolicy(BasePolicy):
    """Permissive baseline policy that preserves natural LLM analytical choices.

    Used in Phase 1 to observe baseline variance across stages before introducing
    consistency, robustness, predictability, and safety constraints in Phase 2+.
    """

    name: str = "vanilla"

    def validate_stage1(
        self, task_spec: TaskSpec, raw_schema: RawSchemaSnapshot
    ) -> PolicyResult:
        warnings: list[str] = []
        extensions: list[str] = []
        if task_spec.task_type == "other":
            extensions.append("task_type=other")
        if task_spec.inference_goal == "other":
            extensions.append("inference_goal=other")
        other_roles = [r.column for r in task_spec.column_roles if r.role == "other"]
        if other_roles:
            extensions.append(f"column_roles=other({other_roles})")
        if "other" in task_spec.required_deliverables or task_spec.custom_deliverables:
            extensions.append("custom_deliverables")
        if (
            "other" in task_spec.methodological_constraints
            or task_spec.custom_constraints
        ):
            extensions.append("custom_constraints")

        if extensions:
            warnings.append(
                f"CATALOG_EXTENSION_USED: Stage 1 invoked semi-open extensions {extensions}."
            )
        if not task_spec.column_roles:
            warnings.append(
                "Stage 1 submitted without complete column_roles partition (legacy mode)."
            )
        if task_spec.inference_goal is None:
            warnings.append("Stage 1 submitted without explicit inference_goal.")
        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage3(
        self, plan: AnalysisPlan, profile: DataProfile, task_spec: TaskSpec
    ) -> PolicyResult:
        warnings: list[str] = []
        if (
            task_spec.task_type in {"classification", "regression"}
            and not plan.split_strategy
        ):
            warnings.append(
                "Supervised task plan has no explicit split_strategy recorded."
            )
        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage4(
        self, prep_result: PrepResult, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        warnings: list[str] = []
        if (
            task_spec.task_type in {"classification", "regression"}
            and prep_result.status == "success"
            and (prep_result.split_info is None or not prep_result.split_info.is_split)
        ):
            warnings.append(
                "Supervised task completed Stage 4 without saving train/test split via save_train_test."
            )
        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage5(
        self, exec_outputs: ExecutionOutputs, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        warnings: list[str] = []
        if exec_outputs.status == "success" and not exec_outputs.metrics_ledger.metrics:
            warnings.append(
                "Stage 5 succeeded but no quantitative metrics were recorded via rda.runtime.record_metric."
            )
        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage6(
        self, report: FinalReport, exec_outputs: ExecutionOutputs, task_spec: TaskSpec
    ) -> PolicyResult:
        warnings: list[str] = []
        missing_keys = report.evidence_audit.get("missing_evidence_keys", [])
        if missing_keys:
            warnings.append(
                f"Report cites evidence keys missing from metrics_ledger: {missing_keys}"
            )
        claims_without_keys = [
            c.claim_id for c in report.claims if not c.evidence_keys
        ]
        if claims_without_keys:
            warnings.append(
                f"Claims without linked evidence_keys: {claims_without_keys}"
            )
        return PolicyResult(ok=True, warnings=warnings)
