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

    def validate_stage2(
        self,
        profile: DataProfile,
        task_spec: TaskSpec,
        raw_schema: RawSchemaSnapshot,
    ) -> PolicyResult:
        warnings: list[str] = []
        extensions: list[str] = []
        other_roles = [
            n.column for n in profile.semantic_annotations if n.semantic_role == "other"
        ]
        if other_roles:
            extensions.append(f"semantic_role=other({other_roles})")
        other_anoms = [
            a.column or "<dataset>"
            for a in profile.structured_anomalies
            if a.anomaly_type == "other" or a.recommended_action == "other"
        ]
        if other_anoms:
            extensions.append(f"structured_anomalies=other({other_anoms})")
        if extensions:
            warnings.append(
                f"CATALOG_EXTENSION_USED: Stage 2 invoked semi-open extensions {extensions}."
            )

        annotated_cols = {n.column for n in profile.semantic_annotations}
        missing_cols = [
            c.name for c in raw_schema.columns if c.name not in annotated_cols
        ]
        if missing_cols:
            warnings.append(
                f"Stage 2 semantic_annotations omits raw column(s): {missing_cols}."
            )

        expected_semantic_map: dict[str, set[str]] = {
            "identifier": {"id", "drop_candidate"},
            "primary_outcome": {"target"},
            "secondary_outcome": {"target", "continuous_feature", "categorical_feature", "ordinal_feature", "potential_leakage"},
            "treatment_or_group": {"categorical_feature", "ordinal_feature"},
            "time_index": {"datetime", "ordinal_feature", "continuous_feature"},
            "excluded_or_suspected_leakage": {"potential_leakage", "drop_candidate", "id"},
            "predictor_or_covariate": {
                "continuous_feature",
                "categorical_feature",
                "ordinal_feature",
                "datetime",
                "potential_leakage",
                "drop_candidate",
                "other",
            },
        }
        s1_roles = {r.column: r.role for r in task_spec.column_roles}
        for note in profile.semantic_annotations:
            s1_role = s1_roles.get(note.column)
            if s1_role and s1_role in expected_semantic_map:
                if note.semantic_role not in expected_semantic_map[s1_role]:
                    warnings.append(
                        f"STAGE1_STAGE2_ROLE_SHIFT: Column '{note.column}' shifted from "
                        f"Stage 1 role '{s1_role}' to Stage 2 semantic_role '{note.semantic_role}'."
                    )

        if profile.deterministic_profile is not None:
            high_warnings = [
                w for w in profile.deterministic_profile.warnings if w.severity == "high"
            ]
            if high_warnings and not profile.structured_anomalies:
                warnings.append(
                    "Stage 2 deterministic profile reported high-severity warning(s), "
                    "but structured_anomalies is empty."
                )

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
