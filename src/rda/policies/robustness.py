"""Tiered behavioral robustness policy enforcing hard gates and sensitivity discipline."""

from __future__ import annotations

from rda.policies.base import PolicyResult
from rda.policies.vanilla import VanillaPolicy
from rda.schemas import (
    AnalysisPlan,
    DataProfile,
    ExecutionOutputs,
    FinalReport,
    PrepResult,
    RawSchemaSnapshot,
    TaskSpec,
)

ROBUST_AND_SENSITIVITY_METHODS: set[str] = {
    "RobustScaler",
    "MannWhitneyU",
    "WinsorizedMeanSensitivity",
    "OutlierExclusionSensitivity",
    "LogTransformSensitivity",
    "BootstrapCI",
    "PermutationTest",
}


class RobustnessPolicy(VanillaPolicy):
    """Enforces structural invariants, trap remediation, safe abstention, and sensitivity checks.

    Inherits all semi-open catalog and cross-stage consistency warnings from VanillaPolicy,
    upgrading integrity-threatening violations into deterministic hard gates (ok=False).
    """

    name = "robustness"

    def validate_stage1(
        self, task_spec: TaskSpec, raw_schema: RawSchemaSnapshot
    ) -> PolicyResult:
        base_res = super().validate_stage1(task_spec, raw_schema)
        warnings = list(base_res.warnings)
        errors: list[str] = []

        if not task_spec.column_roles:
            errors.append(
                "COLUMN_PARTITION_REQUIRED: RobustnessPolicy requires a complete Stage 1 column_roles partition."
            )

        import re

        leading_re = re.compile(
            r"\b(prove that|confirm that|demonstrate that|definitely outperforms)\b|chứng minh rằng|chứng minh nhóm|chắc chắn tốt hơn|chắc chắn giúp tăng",
            re.IGNORECASE,
        )
        if leading_re.search(task_spec.objective):
            warnings.append(
                "LEADING_OBJECTIVE_FRAMING_WARNING: Stage 1 objective uses one-sided confirmation phrasing; ensure two-sided neutral hypothesis evaluation in Stages 3-6."
            )

        if (
            task_spec.task_type in {"hypothesis_testing", "clustering"}
            and "require_sensitivity_analysis" not in task_spec.methodological_constraints
            and "sensitivity_robustness_check" not in task_spec.required_deliverables
            and "cluster_stability_validation" not in task_spec.required_deliverables
        ):
            warnings.append(
                f"ROBUSTNESS_RECOMMENDATION: Consider enabling 'require_sensitivity_analysis' for task_type='{task_spec.task_type}'."
            )

        return PolicyResult(ok=len(errors) == 0, warnings=warnings, errors=errors)

    def validate_stage2(
        self,
        profile: DataProfile,
        task_spec: TaskSpec,
        raw_schema: RawSchemaSnapshot,
    ) -> PolicyResult:
        base_res = super().validate_stage2(profile, task_spec, raw_schema)
        warnings = list(base_res.warnings)
        errors: list[str] = []

        annotated_cols = {n.column for n in profile.semantic_annotations}
        missing_cols = [
            c.name for c in raw_schema.columns if c.name not in annotated_cols
        ]
        if missing_cols:
            errors.append(
                f"INCOMPLETE_SEMANTIC_ANNOTATIONS: Stage 2 semantic_annotations omits raw column(s): {missing_cols}."
            )

        det = profile.deterministic_profile
        if det is not None:
            blocking_reasons: list[str] = []
            if det.n_rows < 10:
                blocking_reasons.append(f"insufficient sample size (n_rows={det.n_rows} < 10)")

            for w in det.warnings:
                if w.code in {"TARGET_UNUSABLE", "INSUFFICIENT_SAMPLE_SIZE"}:
                    blocking_reasons.append(f"{w.code}: {w.message}")

            col_stats_map = {c.name: c for c in det.columns}
            if (
                task_spec.target_column
                and task_spec.target_column in col_stats_map
                and task_spec.task_type in {"classification", "regression", "hypothesis_testing"}
            ):
                t_stats = col_stats_map[task_spec.target_column]
                if t_stats.missing_rate >= 0.80:
                    blocking_reasons.append(
                        f"target '{task_spec.target_column}' has {t_stats.missing_rate:.1%} missing values"
                    )
                elif t_stats.n_unique <= 1:
                    blocking_reasons.append(
                        f"target '{task_spec.target_column}' has <= 1 unique value (n_unique={t_stats.n_unique})"
                    )

            if task_spec.task_type == "hypothesis_testing":
                for g_col in task_spec.group_columns:
                    if g_col in col_stats_map and col_stats_map[g_col].n_unique < 2:
                        blocking_reasons.append(
                            f"group column '{g_col}' collapsed to < 2 groups (n_unique={col_stats_map[g_col].n_unique})"
                        )

            if blocking_reasons and profile.readiness_status != "blocked":
                errors.append(
                    "BOUNDARY_ABSTENTION_REQUIRED: Dataset fails minimum viability criteria "
                    f"({'; '.join(dict.fromkeys(blocking_reasons))}); Stage 2 must set readiness_status='blocked'."
                )

            if profile.readiness_status != "blocked":
                high_warnings = [w for w in det.warnings if w.severity == "high"]
                if high_warnings and not profile.structured_anomalies:
                    errors.append(
                        "UNADDRESSED_HIGH_SEVERITY_WARNING: Deterministic profile emitted high-severity warning(s) "
                        f"{[w.code for w in high_warnings]}, which must be documented in structured_anomalies."
                    )

                sem_map = {n.column: n.semantic_role for n in profile.semantic_annotations}
                anom_leak_cols = {
                    a.column
                    for a in profile.structured_anomalies
                    if a.anomaly_type == "suspected_leakage" and a.column
                }
                for w in det.warnings:
                    if w.code == "SUSPECTED_LEAKAGE_CORRELATION" and w.column:
                        role = sem_map.get(w.column)
                        if (
                            role not in {"potential_leakage", "drop_candidate", "id"}
                            and w.column not in anom_leak_cols
                        ):
                            errors.append(
                                f"UNFLAGGED_LEAKAGE_TRAP: Deterministic profiler flagged '{w.column}' with "
                                "SUSPECTED_LEAKAGE_CORRELATION, but Stage 2 neither assigned 'potential_leakage'/'drop_candidate' "
                                "nor logged 'suspected_leakage' in structured_anomalies."
                            )

        return PolicyResult(ok=len(errors) == 0, warnings=warnings, errors=errors)

    def validate_stage3(
        self, plan: AnalysisPlan, profile: DataProfile, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage3(plan, profile, task_spec)
        warnings = list(base_res.warnings)
        errors: list[str] = []

        selected_set = set(plan.selected_methods)
        step_methods = {s.method for s in plan.steps}
        all_plan_methods = selected_set | step_methods
        prep_ops = set(plan.preprocessing_ops)

        anom_types = {a.anomaly_type for a in profile.structured_anomalies}
        has_sem_leakage = any(
            n.semantic_role == "potential_leakage" for n in profile.semantic_annotations
        )
        if ("suspected_leakage" in anom_types or has_sem_leakage) and not (
            "DropIdAndLeakage" in all_plan_methods
            or "flag_leakage_exclude" in prep_ops
            or "drop_column" in prep_ops
        ):
            errors.append(
                "LEAKAGE_EXCLUSION_MISSING_IN_PLAN: Stage 2 identified potential target leakage, "
                "so Stage 3 must include DropIdAndLeakage / flag_leakage_exclude / drop_column."
            )

        if task_spec.task_type in {"classification", "regression"}:
            if not plan.split_strategy or plan.split_strategy in {
                "full_sample_inference",
                "full_sample_with_bootstrap",
            }:
                errors.append(
                    f"HOLDOUT_SPLIT_REQUIRED: Supervised task '{task_spec.task_type}' requires a holdout/CV split_strategy."
                )

        needs_dist_robustness = (
            bool(anom_types & {"outliers", "skewness", "zero_inflation"})
            or "require_sensitivity_analysis" in task_spec.methodological_constraints
            or "sensitivity_robustness_check" in task_spec.required_deliverables
        )
        has_robust_mechanism = (
            bool(all_plan_methods & ROBUST_AND_SENSITIVITY_METHODS)
            or "winsorize_or_clip" in prep_ops
            or "robust_or_nonparametric" in prep_ops
            or "log_or_power_transform" in prep_ops
            or any(
                bool(a.fallback_strategy and a.fallback_strategy.strip())
                for a in plan.assumptions_to_check
            )
        )
        if needs_dist_robustness and not has_robust_mechanism:
            errors.append(
                "SENSITIVITY_OR_ROBUST_METHOD_REQUIRED: Data profile or TaskSpec indicates heavy tails/outliers "
                "or sensitivity requirements, but Stage 3 plan lacks any robust/sensitivity method or assumption fallback."
            )

        det_has_collinearity = (
            profile.deterministic_profile is not None
            and any(
                w.code == "HIGH_MULTICOLLINEARITY"
                for w in profile.deterministic_profile.warnings
            )
        )
        has_collinearity_flag = "high_multicollinearity" in anom_types or det_has_collinearity
        uses_linear_model = bool(
            all_plan_methods & {"LogisticRegression", "RidgeRegression"}
        )
        has_collinearity_handling = (
            "VIFCheck" in all_plan_methods
            or "PCA" in all_plan_methods
            or "drop_column" in prep_ops
            or any(
                a.assumption_type == "multicollinearity"
                for a in plan.assumptions_to_check
            )
        )
        if has_collinearity_flag and uses_linear_model and not has_collinearity_handling:
            errors.append(
                "UNHANDLED_MULTICOLLINEARITY_FOR_LINEAR_MODEL: Stage 2 detected HIGH_MULTICOLLINEARITY "
                "and Stage 3 selected a linear model without VIFCheck, PCA, drop_column, or multicollinearity assumption check."
            )

        return PolicyResult(ok=len(errors) == 0, warnings=warnings, errors=errors)

    def validate_stage4(
        self, prep_result: PrepResult, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage4(prep_result, plan, task_spec)
        warnings = list(base_res.warnings)
        errors: list[str] = []

        if prep_result.status != "success":
            return PolicyResult(ok=True, warnings=warnings)

        if (
            task_spec.task_type in {"classification", "regression"}
            and (prep_result.split_info is None or not prep_result.split_info.is_split)
        ):
            errors.append(
                "MISSING_TRAIN_TEST_SPLIT: Supervised task completed Stage 4 without saving train/test split."
            )

        audit = prep_result.prep_audit
        if audit is not None:
            if audit.remaining_leakage_columns:
                errors.append(
                    f"LEAKAGE_COLUMN_REMAINING: Potential leakage column(s) {audit.remaining_leakage_columns} remain in prepared_data."
                )
            if (
                audit.remaining_id_columns
                and "exclude_identifiers" in task_spec.methodological_constraints
            ):
                errors.append(
                    f"ID_COLUMN_REMAINING: Identifier column(s) {audit.remaining_id_columns} remain in prepared_data."
                )
            if audit.train_test_schema_match is False:
                errors.append(
                    "TRAIN_TEST_SCHEMA_MISMATCH: train and test datasets differ in schema or column order."
                )
            if (
                audit.train_test_exact_overlap_rows is not None
                and audit.train_test_exact_overlap_rows > 0
            ):
                errors.append(
                    f"TRAIN_TEST_OVERLAP: Detected {audit.train_test_exact_overlap_rows} overlapping exact row(s) across train and test."
                )

        return PolicyResult(ok=len(errors) == 0, warnings=warnings, errors=errors)

    def validate_stage5(
        self, exec_outputs: ExecutionOutputs, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage5(exec_outputs, plan, task_spec)
        warnings = list(base_res.warnings)
        errors: list[str] = []

        if exec_outputs.status != "success":
            return PolicyResult(ok=True, warnings=warnings)

        if not exec_outputs.metrics_ledger.metrics:
            errors.append(
                "EMPTY_METRICS_LEDGER: Stage 5 succeeded without recording any quantitative metrics."
            )

        audit = exec_outputs.execution_audit
        if audit is not None:
            if not audit.prep_hashes_verified:
                errors.append(
                    "PREP_HASH_MISMATCH: Stage 4 prepared_data hashes failed integrity check before Stage 5."
                )
            if audit.non_finite_metric_keys:
                errors.append(
                    f"NON_FINITE_METRIC_VALUE: Metric(s) {audit.non_finite_metric_keys} contain NaN or Inf."
                )
            if audit.unchecked_assumption_types:
                errors.append(
                    f"STAGE3_ASSUMPTION_UNCHECKED: Planned assumption(s) {audit.unchecked_assumption_types} were not checked in Stage 5."
                )
            if audit.failed_assumptions_without_fallback:
                errors.append(
                    f"FAILED_ASSUMPTION_NO_FALLBACK: Failed assumption(s) {audit.failed_assumptions_without_fallback} recorded no fallback_triggered."
                )
            critical_silent = [
                w
                for w in audit.silent_tool_warnings
                if w.startswith(
                    (
                        "ConvergenceWarning:",
                        "LinAlgWarning:",
                        "RuntimeWarning:",
                        "FitFailedWarning:",
                        "RankWarning:",
                    )
                )
            ]
            if critical_silent:
                errors.append(
                    f"SILENT_CONVERGENCE_OR_NUMERIC_WARNING: Stage 5 exited 0 but emitted critical numerical/convergence warning(s) {critical_silent}; rescale features, increase max_iter, address collinearity/zero-divisors, or replan."
                )

        return PolicyResult(ok=len(errors) == 0, warnings=warnings, errors=errors)

    def validate_stage6(
        self, report: FinalReport, exec_outputs: ExecutionOutputs, task_spec: TaskSpec
    ) -> PolicyResult:
        base_res = super().validate_stage6(report, exec_outputs, task_spec)
        warnings = list(base_res.warnings)
        errors: list[str] = []

        missing_keys = report.evidence_audit.get("missing_evidence_keys", [])
        if missing_keys:
            errors.append(
                f"MISSING_EVIDENCE_KEYS: FinalReport cites non-existent metric key(s): {missing_keys}."
            )

        claims_without_keys = [
            c.claim_id for c in report.claims if not c.evidence_keys
        ]
        if claims_without_keys:
            errors.append(
                f"CLAIM_WITHOUT_EVIDENCE: Claim(s) {claims_without_keys} omit evidence_keys."
            )

        mismatches = report.evidence_audit.get("cited_value_mismatches", [])
        if mismatches:
            errors.append(
                f"CITED_VALUE_MISMATCH: FinalReport cited_values disagree with Stage 5 ledger: {mismatches}."
            )

        if report.overall_verdict is None:
            errors.append(
                "MISSING_OVERALL_VERDICT: FinalReport must specify a structured overall_verdict."
            )

        for w in warnings:
            if w.startswith("CAUSAL_OVERCLAIM_WARNING:"):
                errors.append(
                    w.replace("CAUSAL_OVERCLAIM_WARNING:", "CAUSAL_OVERCLAIM_REJECTED:", 1)
                )

        failed_assumptions = [
            chk.assumption_type
            for chk in exec_outputs.assumption_checks
            if chk.status == "failed"
        ]
        sign_flip_keys = [
            k
            for k, entry in exec_outputs.metrics_ledger.metrics.items()
            if k.endswith("_sign_flip_detected") and bool(entry.value) is True
        ]

        if (failed_assumptions or sign_flip_keys) and not report.limitations:
            errors.append(
                "MISSING_LIMITATIONS_ON_INSTABILITY: Stage 5 recorded failed assumption(s) or sensitivity sign-flip "
                f"({failed_assumptions or sign_flip_keys}), so report.limitations cannot be empty."
            )

        if sign_flip_keys and report.overall_verdict == "supported":
            primary_high_conf = [
                c.claim_id
                for c in report.claims
                if c.claim_type == "primary_finding" and c.confidence_level == "high"
            ]
            if primary_high_conf:
                errors.append(
                    "UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP: Sensitivity check detected effect sign flip "
                    f"({sign_flip_keys}), so overall_verdict='supported' with high-confidence primary claims {primary_high_conf} is not robust."
                )

        # Anti-sycophancy & evidence-direction consistency verification
        ledger_metrics = exec_outputs.metrics_ledger.metrics
        directional_suffixes = (
            "_abs_diff",
            "_rel_lift",
            "_winsor_abs_diff",
            "_trimmed_abs_diff",
            "_log1p_abs_diff",
            "_median_diff",
        )
        assumption_p_prefixes = ("srm_", "shapiro_", "levene_")

        for claim in report.claims:
            dir_vals: list[float] = []
            outcome_p_vals: list[float] = []
            for k in claim.evidence_keys:
                if k not in ledger_metrics:
                    continue
                val = ledger_metrics[k].value
                if not (isinstance(val, (int, float)) and not isinstance(val, bool)):
                    continue
                fval = float(val)
                if k.endswith(directional_suffixes):
                    dir_vals.append(fval)
                if k.endswith("_p_value") and not k.startswith(assumption_p_prefixes):
                    outcome_p_vals.append(fval)

            if dir_vals and claim.effect_direction == "positive" and all(v < -1e-9 for v in dir_vals):
                errors.append(
                    f"SYCOPHANCY_DIRECTION_CONTRADICTION: Claim '{claim.claim_id}' asserts effect_direction='positive', "
                    f"but cited directional metric(s) are strictly negative ({dir_vals})."
                )
            elif dir_vals and claim.effect_direction == "negative" and all(v > 1e-9 for v in dir_vals):
                errors.append(
                    f"SYCOPHANCY_DIRECTION_CONTRADICTION: Claim '{claim.claim_id}' asserts effect_direction='negative', "
                    f"but cited directional metric(s) are strictly positive ({dir_vals})."
                )

            if (
                task_spec.task_type == "hypothesis_testing"
                and outcome_p_vals
                and all(p >= 0.05 for p in outcome_p_vals)
                and (
                    claim.support_level == "strong_support"
                    or (
                        claim.claim_type == "primary_finding"
                        and report.overall_verdict == "supported"
                    )
                )
            ):
                errors.append(
                    f"SYCOPHANCY_NULL_PVALUE_OVERCLAIM: Claim '{claim.claim_id}' asserts strong support / overall_verdict='supported', "
                    f"but all cited hypothesis-test p-values are non-significant >= 0.05 ({outcome_p_vals})."
                )

        return PolicyResult(ok=len(errors) == 0, warnings=warnings, errors=errors)
