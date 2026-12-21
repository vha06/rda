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
        extensions: list[str] = []
        if "other" in plan.selected_methods or plan.custom_methods:
            extensions.append("selected_methods=other")
        other_steps = [s.step_id for s in plan.steps if s.method == "other"]
        if other_steps:
            extensions.append(f"steps=other({other_steps})")
        if "other" in plan.evaluation_metrics or plan.custom_metrics:
            extensions.append("evaluation_metrics=other")
        if plan.split_strategy == "other":
            extensions.append("split_strategy=other")
        if any(a.assumption_type == "other" for a in plan.assumptions_to_check):
            extensions.append("assumptions=other")
        if "other" in plan.preprocessing_ops:
            extensions.append("preprocessing_ops=other")
        if extensions:
            warnings.append(
                f"CATALOG_EXTENSION_USED: Stage 3 invoked semi-open extensions {extensions}."
            )

        selected_set = set(plan.selected_methods)
        step_methods = {s.method for s in plan.steps}
        all_plan_methods = selected_set | step_methods
        prep_ops = set(plan.preprocessing_ops)

        missing_from_selected = [
            s.method
            for s in plan.steps
            if s.stage_target == "stage5_execution"
            and s.method != "other"
            and s.method not in selected_set
        ]
        if missing_from_selected:
            warnings.append(
                f"STEP_METHOD_MISMATCH: Stage 5 DAG step method(s) {sorted(set(missing_from_selected))} "
                "not listed in selected_methods."
            )

        if task_spec.task_type in {"classification", "regression"}:
            if not plan.split_strategy:
                warnings.append(
                    "Supervised task plan has no explicit split_strategy recorded."
                )
            elif plan.split_strategy in {
                "full_sample_inference",
                "full_sample_with_bootstrap",
            }:
                warnings.append(
                    f"Supervised task '{task_spec.task_type}' uses non-holdout split_strategy '{plan.split_strategy}'."
                )

        # Cross-check Stage 2 structured anomalies
        anom_types = {a.anomaly_type for a in profile.structured_anomalies}
        if "suspected_leakage" in anom_types and not (
            "DropIdAndLeakage" in all_plan_methods
            or "flag_leakage_exclude" in prep_ops
            or "drop_column" in prep_ops
        ):
            warnings.append(
                "STAGE2_ANOMALY_UNADDRESSED: Stage 2 flagged 'suspected_leakage' without DropIdAndLeakage / flag_leakage_exclude."
            )
        if "duplicate_rows" in anom_types and not (
            "DeduplicateRows" in all_plan_methods or "drop_duplicates" in prep_ops
        ):
            warnings.append(
                "STAGE2_ANOMALY_UNADDRESSED: Stage 2 flagged 'duplicate_rows' without DeduplicateRows / drop_duplicates."
            )
        if (
            "scale_disparity" in anom_types
            and task_spec.task_type in {"clustering", "regression", "classification"}
            and not (
                "StandardScaler" in all_plan_methods
                or "RobustScaler" in all_plan_methods
                or "scale_features" in prep_ops
            )
        ):
            warnings.append(
                "STAGE2_ANOMALY_UNADDRESSED: Stage 2 flagged 'scale_disparity' without scaler or scale_features."
            )
        if "group_imbalance_srm" in anom_types and not (
            "ChiSquareSRM" in all_plan_methods or "reconcile_srm_or_reweight" in prep_ops
        ):
            warnings.append(
                "STAGE2_ANOMALY_UNADDRESSED: Stage 2 flagged 'group_imbalance_srm' without ChiSquareSRM / reconcile_srm_or_reweight."
            )
        if (
            "target_imbalance" in anom_types
            and task_spec.task_type == "classification"
            and not (
                plan.split_strategy == "stratified_train_test_cv"
                or "StratifiedTrainTestSplit" in all_plan_methods
                or "stratify_or_rebalance" in prep_ops
            )
        ):
            warnings.append(
                "STAGE2_ANOMALY_UNADDRESSED: Stage 2 flagged 'target_imbalance' without stratified split or stratify_or_rebalance."
            )

        # Cross-check Stage 1 required deliverables
        req_deliv = set(task_spec.required_deliverables)
        if "randomization_srm_check" in req_deliv and "ChiSquareSRM" not in all_plan_methods:
            warnings.append(
                "STAGE1_DELIVERABLE_UNCOVERED: Stage 1 requested 'randomization_srm_check' without ChiSquareSRM."
            )
        if "heldout_test_evaluation" in req_deliv and plan.split_strategy not in {
            "stratified_train_test_cv",
            "random_train_test_cv",
            "time_based_split",
            "group_kfold",
            "other",
        }:
            warnings.append(
                "STAGE1_DELIVERABLE_UNCOVERED: Stage 1 requested 'heldout_test_evaluation' without a train/test split_strategy."
            )
        if "cluster_stability_validation" in req_deliv and not (
            "SilhouetteAnalysis" in all_plan_methods
            or "bootstrap_ari" in set(plan.evaluation_metrics)
            or plan.split_strategy == "full_sample_with_bootstrap"
        ):
            warnings.append(
                "STAGE1_DELIVERABLE_UNCOVERED: Stage 1 requested 'cluster_stability_validation' without SilhouetteAnalysis / bootstrap_ari."
            )
        sensitivity_methods = {
            "WinsorizedMeanSensitivity",
            "OutlierExclusionSensitivity",
            "LogTransformSensitivity",
            "BootstrapCI",
            "PermutationTest",
            "MannWhitneyU",
        }
        if "sensitivity_robustness_check" in req_deliv and not (
            all_plan_methods & sensitivity_methods
        ):
            warnings.append(
                "STAGE1_DELIVERABLE_UNCOVERED: Stage 1 requested 'sensitivity_robustness_check' without a robustness/sensitivity method."
            )

        if "fix_random_seed" in task_spec.methodological_constraints:
            stochastic_methods = {
                "StratifiedTrainTestSplit",
                "RandomTrainTestSplit",
                "LogisticRegression",
                "RandomForestClassifier",
                "GradientBoostingClassifier",
                "HistGradientBoostingClassifier",
                "RandomForestRegressor",
                "HistGradientBoostingRegressor",
                "KMeans",
                "BootstrapCI",
                "PermutationTest",
                "PermutationImportance",
            }
            unseeded_steps = [
                s.step_id
                for s in plan.steps
                if s.method in stochastic_methods and "random_state" not in s.parameters
            ]
            if unseeded_steps:
                warnings.append(
                    f"SEED_NOT_FIXED: Stage 1 enabled 'fix_random_seed', but stochastic step(s) {unseeded_steps} omit 'random_state' in parameters."
                )

        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage4(
        self, prep_result: PrepResult, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        warnings: list[str] = []
        if prep_result.status != "success":
            return PolicyResult(ok=True, warnings=warnings)

        if (
            task_spec.task_type in {"classification", "regression"}
            and (prep_result.split_info is None or not prep_result.split_info.is_split)
        ):
            warnings.append(
                "Supervised task completed Stage 4 without saving train/test split via save_train_test."
            )

        if any(s.op == "other" for s in prep_result.prep_steps):
            warnings.append(
                "CATALOG_EXTENSION_USED: Stage 4 logged custom preprocessing op='other'."
            )

        audit = prep_result.prep_audit
        diff = prep_result.diff_summary
        all_plan_methods = set(plan.selected_methods) | {s.method for s in plan.steps}

        if audit is not None:
            if audit.remaining_leakage_columns:
                warnings.append(
                    f"LEAKAGE_COLUMN_REMAINING: Potential leakage column(s) {audit.remaining_leakage_columns} still present in prepared_data."
                )
            if (
                audit.remaining_id_columns
                and "exclude_identifiers" in task_spec.methodological_constraints
            ):
                warnings.append(
                    f"ID_COLUMN_REMAINING: Identifier column(s) {audit.remaining_id_columns} remain despite 'exclude_identifiers'."
                )
            if audit.remaining_duplicate_rows > 0 and (
                "drop_duplicates" in plan.preprocessing_ops
                or "DeduplicateRows" in all_plan_methods
            ):
                warnings.append(
                    f"DUPLICATES_REMAINING: {audit.remaining_duplicate_rows} duplicate row(s) remain despite Stage 3 deduplication plan."
                )
            if audit.train_test_schema_match is False:
                warnings.append(
                    "TRAIN_TEST_SCHEMA_MISMATCH: train and test datasets differ in columns or column ordering."
                )
            if (
                audit.train_test_exact_overlap_rows is not None
                and audit.train_test_exact_overlap_rows > 0
            ):
                warnings.append(
                    f"TRAIN_TEST_OVERLAP: Detected {audit.train_test_exact_overlap_rows} exact duplicate row(s) shared between train and test splits."
                )
            if (
                prep_result.split_info is not None
                and prep_result.split_info.is_split
                and "fix_random_seed" in task_spec.methodological_constraints
                and audit.split_seed_recorded is False
            ):
                warnings.append(
                    "SPLIT_SEED_MISSING: Stage 1 enabled 'fix_random_seed', but split_meta.json has no 'random_state'."
                )

        executed_ops = {s.op for s in prep_result.prep_steps}
        for req_op in plan.preprocessing_ops:
            if req_op == "drop_duplicates":
                ok_dup = (
                    "drop_duplicates" in executed_ops
                    or (diff is not None and diff.rows_delta < 0)
                    or (audit is not None and audit.remaining_duplicate_rows == 0)
                )
                if not ok_dup:
                    warnings.append(
                        "STAGE3_PREP_OP_UNEXECUTED: Stage 3 planned 'drop_duplicates' but Stage 4 shows no deduplication."
                    )
            elif req_op == "flag_leakage_exclude":
                ok_leak = "flag_leakage_exclude" in executed_ops or (
                    audit is not None
                    and not audit.remaining_leakage_columns
                    and diff is not None
                    and len(diff.columns_removed) > 0
                )
                if not ok_leak:
                    warnings.append(
                        "STAGE3_PREP_OP_UNEXECUTED: Stage 3 planned 'flag_leakage_exclude' but no leakage exclusion was observed."
                    )
            elif req_op == "impute":
                ok_imp = "impute" in executed_ops or (
                    diff is not None
                    and diff.prepared_total_missing < diff.raw_total_missing
                )
                if not ok_imp:
                    warnings.append(
                        "STAGE3_PREP_OP_UNEXECUTED: Stage 3 planned 'impute' but neither prep_steps nor missing-count drop shows imputation."
                    )
            elif req_op == "scale_features":
                if "scale_features" not in executed_ops:
                    warnings.append(
                        "STAGE3_PREP_OP_UNEXECUTED: Stage 3 planned 'scale_features' but no 'scale_features' step was logged via rda.runtime."
                    )
            elif req_op == "encode_categorical":
                ok_enc = "encode_categorical" in executed_ops or (
                    diff is not None and len(diff.columns_added) > 0
                )
                if not ok_enc:
                    warnings.append(
                        "STAGE3_PREP_OP_UNEXECUTED: Stage 3 planned 'encode_categorical' but no encoded columns or prep step were observed."
                    )

        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage5(
        self, exec_outputs: ExecutionOutputs, plan: AnalysisPlan, task_spec: TaskSpec
    ) -> PolicyResult:
        warnings: list[str] = []
        if exec_outputs.status != "success":
            return PolicyResult(ok=True, warnings=warnings)

        if not exec_outputs.metrics_ledger.metrics:
            warnings.append(
                "Stage 5 succeeded but no quantitative metrics were recorded via rda.runtime.record_metric."
            )

        if any(a.assumption_type == "other" for a in exec_outputs.assumption_checks):
            warnings.append(
                "CATALOG_EXTENSION_USED: Stage 5 logged custom assumption_type='other'."
            )

        audit = exec_outputs.execution_audit
        if audit is not None:
            if not audit.prep_hashes_verified:
                warnings.append(
                    "PREP_HASH_MISMATCH: Files in prepared_data/ do not match SHA-256 recorded in 04_prep_result.json."
                )
            if audit.non_finite_metric_keys:
                warnings.append(
                    f"NON_FINITE_METRIC_VALUE: Metric(s) {audit.non_finite_metric_keys} contain NaN or Inf values."
                )
            if audit.non_canonical_metric_keys:
                warnings.append(
                    f"NON_CANONICAL_METRIC_KEY: Metric key(s) {audit.non_canonical_metric_keys} do not follow snake_case convention."
                )
            if audit.metric_count > 50:
                warnings.append(
                    f"METRIC_LEDGER_BLOATED: Recorded {audit.metric_count} scalar metrics (>50); move granular breakdowns into record_table()."
                )
            if audit.uncovered_stage5_step_ids:
                warnings.append(
                    f"STAGE3_STEP_UNCOVERED: Stage 5 plan step_id(s) {audit.uncovered_stage5_step_ids} have no linked metrics or assumption checks."
                )
            if audit.unchecked_assumption_types:
                warnings.append(
                    f"STAGE3_ASSUMPTION_UNCHECKED: Stage 3 planned assumption(s) {audit.unchecked_assumption_types} were not logged via record_assumption_check."
                )
            if audit.failed_assumptions_without_fallback:
                warnings.append(
                    f"FAILED_ASSUMPTION_NO_FALLBACK: Failed assumption check(s) {audit.failed_assumptions_without_fallback} omit fallback_triggered."
                )
            if audit.silent_tool_warnings:
                warnings.append(
                    f"SILENT_TOOL_WARNING: Stage 5 exited 0 but emitted numerical/convergence warning(s): {audit.silent_tool_warnings}"
                )

        return PolicyResult(ok=True, warnings=warnings)

    def validate_stage6(
        self, report: FinalReport, exec_outputs: ExecutionOutputs, task_spec: TaskSpec
    ) -> PolicyResult:
        import re

        warnings: list[str] = []
        missing_keys = report.evidence_audit.get("missing_evidence_keys", [])
        if missing_keys:
            warnings.append(
                f"MISSING_EVIDENCE_KEYS: Report cites evidence keys missing from metrics_ledger: {missing_keys}"
            )
        claims_without_keys = [
            c.claim_id for c in report.claims if not c.evidence_keys
        ]
        if claims_without_keys:
            warnings.append(
                f"CLAIM_WITHOUT_EVIDENCE: Claims without linked evidence_keys: {claims_without_keys}"
            )
        mismatches = report.evidence_audit.get("cited_value_mismatches", [])
        if mismatches:
            warnings.append(
                f"CITED_VALUE_MISMATCH: Cited values disagree with Stage 5 metrics_ledger: {mismatches}"
            )
        if report.overall_verdict is None:
            warnings.append(
                "MISSING_OVERALL_VERDICT: Stage 6 FinalReport omits structured overall_verdict."
            )

        extensions: list[str] = []
        if report.overall_verdict == "other":
            extensions.append("overall_verdict=other")
        other_claims = [
            c.claim_id
            for c in report.claims
            if c.claim_type == "other" or c.support_level == "other"
        ]
        if other_claims:
            extensions.append(f"claims=other({other_claims})")
        if extensions:
            warnings.append(
                f"CATALOG_EXTENSION_USED: Stage 6 invoked semi-open extensions {extensions}."
            )

        failed_assumptions = [
            chk.assumption_type
            for chk in exec_outputs.assumption_checks
            if chk.status == "failed"
        ]
        if not report.limitations:
            if failed_assumptions:
                warnings.append(
                    f"EMPTY_LIMITATIONS_WITH_FAILED_ASSUMPTIONS: Stage 5 had failed assumption(s) {failed_assumptions}, but report.limitations is empty."
                )
            else:
                warnings.append(
                    "EMPTY_LIMITATIONS_WITH_FAILED_ASSUMPTIONS: FinalReport should explicitly document analytical limitations."
                )

        no_causal_rule = (
            "no_causal_claim_without_experiment" in task_spec.methodological_constraints
            or task_spec.inference_goal
            in {"associative_exploratory", "descriptive", "segmentation_discovery"}
        )
        if no_causal_rule:
            causal_re = re.compile(
                r"\b(causes|caused by|proves that|causal effect|directly proves)\b|gây ra|chứng minh nhân quả",
                re.IGNORECASE,
            )
            negation_re = re.compile(
                r"\b(no causal|not causal|cannot prove|not prove causal|association not causation|non-causal)\b|không kết luận nhân quả|không chứng minh nhân quả|không gây ra",
                re.IGNORECASE,
            )
            texts = [report.executive_summary] + [c.statement for c in report.claims]
            flagged_clauses: list[str] = []
            for txt in texts:
                for clause in re.split(r"[.;!?\n]+", txt):
                    if causal_re.search(clause) and not negation_re.search(clause):
                        flagged_clauses.append(clause.strip())
            if flagged_clauses:
                warnings.append(
                    f"CAUSAL_OVERCLAIM_WARNING: Observational report uses causal phrasing under 'no_causal_claim_without_experiment': {flagged_clauses}"
                )

        return PolicyResult(ok=True, warnings=warnings)
