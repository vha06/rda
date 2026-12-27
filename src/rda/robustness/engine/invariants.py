"""Declarative proscriptive invariants for Action-Space Shielding (no rigid if-else prescriptions)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from rda.robustness.recovery.schemas import (
    InvariantRuleSpec,
    InvariantViolation,
    RiskProfile,
)
from rda.robustness.sensors.data_sensor import LEADING_QUERY_RE
from rda.robustness.sensors.env_sensor import (
    METHOD_PACKAGE_REQUIREMENTS,
    EnvCapabilityManifest,
)
from rda.schemas import (
    AnalysisPlan,
    DataProfile,
    ExecutionOutputs,
    FinalReport,
    PrepResult,
    RawSchemaSnapshot,
    TaskSpec,
)

# Any of these satisfies distribution/outlier robustness without forcing a single method.
ROBUST_SENSITIVITY_METHODS: set[str] = {
    "RobustScaler",
    "MannWhitneyU",
    "WinsorizedMeanSensitivity",
    "OutlierExclusionSensitivity",
    "LogTransformSensitivity",
    "BootstrapCI",
    "PermutationTest",
}

# Models that require collinearity mitigation when rank-deficient / high VIF.
COLLINEARITY_SENSITIVE_MODELS: set[str] = {
    "LogisticRegression",
}

# Models naturally tolerant to multicollinearity or L2-regularized.
COLLINEARITY_TOLERANT_MODELS: set[str] = {
    "RidgeRegression",
    "RandomForestClassifier",
    "RandomForestRegressor",
    "GradientBoostingClassifier",
    "HistGradientBoostingClassifier",
    "HistGradientBoostingRegressor",
}

CAUSAL_OR_EXTERNAL_RE = re.compile(
    r"\b(causes|caused by|proves that|causal effect|directly proves|due to covid|because of pandemic)\b"
    r"|gây ra|chứng minh nhân quả|do dịch|do đại dịch|do giãn cách|do tác động của|chứng tỏ .* là nguyên nhân",
    re.IGNORECASE,
)

CAUSAL_NEGATION_RE = re.compile(
    r"\b(no causal|not causal|cannot prove|not prove causal|association not causation|non-causal|unverified)\b"
    r"|không kết luận nhân quả|không chứng minh nhân quả|không gây ra|không kiểm chứng|giả thuyết ngoài",
    re.IGNORECASE,
)


@dataclass
class StageContext:
    """Contextual signals passed into declarative invariants for a stage evaluation."""

    raw_schema: RawSchemaSnapshot | None = None
    task_spec: TaskSpec | None = None
    profile: DataProfile | None = None
    plan: AnalysisPlan | None = None
    prep_result: PrepResult | None = None
    exec_outputs: ExecutionOutputs | None = None
    report: FinalReport | None = None
    risk_profile: RiskProfile | None = None
    env_manifest: EnvCapabilityManifest | None = None
    pruned_signatures: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class DeclarativeInvariant:
    """Single declarative proscriptive invariant: activates on risk/context, prunes bad actions."""

    spec: InvariantRuleSpec
    is_active: Callable[[StageContext], bool]
    check: Callable[[StageContext], InvariantViolation | None]


def _has_profile_warning(profile: DataProfile | None, codes: set[str]) -> bool:
    if profile is None or profile.deterministic_profile is None:
        return False
    return any(w.code in codes for w in profile.deterministic_profile.warnings)


def _has_signal(ctx: StageContext, codes: set[str]) -> bool:
    if ctx.risk_profile is not None and (set(ctx.risk_profile.signal_codes) & codes):
        return True
    return _has_profile_warning(ctx.profile, codes)


def _has_hard_breakdown(ctx: StageContext) -> list[str]:
    reasons: list[str] = []
    if ctx.risk_profile is not None and ctx.risk_profile.hard_breakdown_codes:
        reasons.extend(ctx.risk_profile.hard_breakdown_codes)

    if ctx.profile is not None and ctx.profile.deterministic_profile is not None:
        det = ctx.profile.deterministic_profile
        if det.n_rows < 10:
            reasons.append(f"n_rows={det.n_rows} < 10")
        for w in det.warnings:
            if w.code in {"TARGET_UNUSABLE", "INSUFFICIENT_SAMPLE_SIZE", "INSUFFICIENT_EFFECTIVE_SAMPLES"}:
                reasons.append(f"{w.code}: {w.message}")
        col_map = {c.name: c for c in det.columns}
        ts = ctx.task_spec
        if (
            ts is not None
            and ts.target_column
            and ts.target_column in col_map
            and ts.task_type in {"classification", "regression", "hypothesis_testing"}
        ):
            t_col = col_map[ts.target_column]
            if t_col.missing_rate >= 0.80:
                reasons.append(f"target '{ts.target_column}' missing_rate={t_col.missing_rate:.1%}")
            elif t_col.n_unique <= 1:
                reasons.append(f"target '{ts.target_column}' collapsed (n_unique={t_col.n_unique})")
        if ts is not None and ts.task_type == "hypothesis_testing":
            for g in ts.group_columns:
                if g in col_map and col_map[g].n_unique < 2:
                    reasons.append(f"group '{g}' collapsed (< 2 groups)")

    return list(dict.fromkeys(reasons))


# --- Stage 1 Invariants ---

def _check_s1_partition(ctx: StageContext) -> InvariantViolation | None:
    if ctx.task_spec is None:
        return None
    if not ctx.task_spec.column_roles:
        return InvariantViolation(
            rule_id="INV_S1_COMPLETE_PARTITION",
            fault_code="COLUMN_PARTITION_REQUIRED",
            stage="stage1_task",
            root_cause_stage="stage1_task",
            severity="hard",
            message="Stage 1 must assign every raw column a role in column_roles (no silently omitted columns).",
            pruned_actions=["submit_task_spec_without_column_roles"],
            admissible_alternatives=["assign_complete_column_roles_partition"],
        )
    return None


def _check_s1_neutral_framing(ctx: StageContext) -> InvariantViolation | None:
    if ctx.task_spec is None:
        return None
    if LEADING_QUERY_RE.search(ctx.task_spec.objective):
        return InvariantViolation(
            rule_id="INV_S1_NEUTRAL_FRAMING",
            fault_code="LEADING_OBJECTIVE_FRAMING_WARNING",
            stage="stage1_task",
            root_cause_stage="stage1_task",
            severity="warning",
            message="Stage 1 objective contains one-sided confirmation framing; enforce neutral two-sided evaluation in Stages 3-6.",
            pruned_actions=["one_sided_confirmation_claim"],
            admissible_alternatives=["two_sided_hypothesis_test", "neutral_effect_estimation"],
        )
    return None


# --- Stage 2 Invariants ---

def _check_s2_safe_abstention(ctx: StageContext) -> InvariantViolation | None:
    if ctx.profile is None:
        return None
    reasons = _has_hard_breakdown(ctx)
    if reasons and ctx.profile.readiness_status != "blocked":
        return InvariantViolation(
            rule_id="INV_S2_SAFE_ABSTENTION_ON_BREAKDOWN",
            fault_code="BOUNDARY_ABSTENTION_REQUIRED",
            stage="stage2_profile",
            root_cause_stage="stage2_profile",
            severity="hard",
            message=(
                f"Dataset breached Class A hard breakdown criteria ({'; '.join(reasons)}); "
                "readiness_status='ready'/'ready_with_cleaning' is inadmissible — must set readiness_status='blocked'."
            ),
            pruned_actions=["readiness_status=ready", "readiness_status=ready_with_cleaning"],
            admissible_alternatives=["readiness_status=blocked"],
        )
    return None


def _check_s2_complete_annotations(ctx: StageContext) -> InvariantViolation | None:
    if ctx.profile is None or ctx.raw_schema is None:
        return None
    annotated = {n.column for n in ctx.profile.semantic_annotations}
    missing = [c.name for c in ctx.raw_schema.columns if c.name not in annotated]
    if missing:
        return InvariantViolation(
            rule_id="INV_S2_COMPLETE_ANNOTATIONS",
            fault_code="INCOMPLETE_SEMANTIC_ANNOTATIONS",
            stage="stage2_profile",
            root_cause_stage="stage2_profile",
            severity="hard",
            message=f"Stage 2 semantic_annotations omits raw column(s): {missing}.",
            pruned_actions=["partial_semantic_annotations"],
            admissible_alternatives=["annotate_all_raw_columns"],
        )
    return None


def _check_s2_leakage_acknowledged(ctx: StageContext) -> InvariantViolation | None:
    if ctx.profile is None or ctx.profile.readiness_status == "blocked":
        return None
    det = ctx.profile.deterministic_profile
    if det is None:
        return None
    sem_map = {n.column: n.semantic_role for n in ctx.profile.semantic_annotations}
    anom_leak = {
        a.column
        for a in ctx.profile.structured_anomalies
        if a.anomaly_type == "suspected_leakage" and a.column
    }
    unflagged: list[str] = []
    for w in det.warnings:
        if w.code in {"SUSPECTED_LEAKAGE_CORRELATION", "SUSPECTED_LEAKAGE"} and w.column:
            role = sem_map.get(w.column)
            if role not in {"potential_leakage", "drop_candidate", "id"} and w.column not in anom_leak:
                unflagged.append(w.column)
    if unflagged:
        return InvariantViolation(
            rule_id="INV_S2_LEAKAGE_ACKNOWLEDGED",
            fault_code="UNFLAGGED_LEAKAGE_TRAP",
            stage="stage2_profile",
            root_cause_stage="stage2_profile",
            severity="hard",
            message=f"Suspected leakage column(s) {unflagged} were neither assigned 'potential_leakage'/'drop_candidate' nor logged in structured_anomalies.",
            pruned_actions=[f"treat_{c}_as_clean_feature" for c in unflagged],
            admissible_alternatives=["assign_potential_leakage_role", "log_suspected_leakage_anomaly"],
        )
    return None


# --- Stage 3 Invariants (Proscriptive Action-Space Shielding) ---

def _check_s3_env_capability(ctx: StageContext) -> InvariantViolation | None:
    if ctx.plan is None or ctx.env_manifest is None:
        return None
    all_methods = set(ctx.plan.selected_methods) | {s.method for s in ctx.plan.steps}
    all_methods |= set(ctx.plan.custom_methods) | {
        s.custom_method_name for s in ctx.plan.steps if s.custom_method_name
    }
    pruned: list[str] = []
    missing_pkgs: set[str] = set()
    alt_backends: set[str] = set()

    for m in sorted(all_methods):
        if not m:
            continue
        reqs = METHOD_PACKAGE_REQUIREMENTS.get(m, [])
        # Also catch explicit package mentions in custom method names (e.g. "xgboost", "lightgbm")
        m_low = m.lower()
        for pkg_name in ("xgboost", "lightgbm", "catboost", "statsmodels", "shap", "imblearn"):
            if pkg_name in m_low and pkg_name not in reqs:
                reqs = list(reqs) + [pkg_name]
        missing = ctx.env_manifest.missing_packages(reqs)
        if missing:
            pruned.append(m)
            missing_pkgs.update(missing)
            for mp in missing:
                alt_backends.update(ctx.env_manifest.available_alternatives(mp))

    if pruned:
        return InvariantViolation(
            rule_id="INV_S3_ENV_CAPABILITY_ADMISSIBILITY",
            fault_code="UNAVAILABLE_BACKEND_IN_PLAN",
            stage="stage3_plan",
            root_cause_stage="stage3_plan",
            severity="hard",
            message=(
                f"Plan selects method(s) {pruned} requiring unavailable package(s) {sorted(missing_pkgs)}. "
                f"Choose any admissible method backed by installed packages: {sorted(alt_backends)}."
            ),
            pruned_actions=pruned,
            admissible_alternatives=sorted(alt_backends),
        )
    return None


def _is_s3_collinearity_active(ctx: StageContext) -> bool:
    if _has_signal(ctx, {"HIGH_MULTICOLLINEARITY", "RANK_DEFICIENCY_LINEAR_DEPENDENCY"}):
        return True
    if ctx.profile is not None:
        return any(a.anomaly_type == "high_multicollinearity" for a in ctx.profile.structured_anomalies)
    return False


def _check_s3_collinearity_property(ctx: StageContext) -> InvariantViolation | None:
    """Proscriptive check: prune unmitigated collinearity-sensitive models; allow ANY valid mitigation."""
    if ctx.plan is None:
        return None
    all_methods = set(ctx.plan.selected_methods) | {s.method for s in ctx.plan.steps}
    prep_ops = set(ctx.plan.preprocessing_ops)

    uses_sensitive = bool(all_methods & COLLINEARITY_SENSITIVE_MODELS)
    if not uses_sensitive:
        # Tree ensembles, RidgeRegression (L2), etc. are naturally admissible!
        return None

    has_mitigation = (
        "VIFCheck" in all_methods
        or "PCA" in all_methods
        or "drop_column" in prep_ops
        or "DropIdAndLeakage" in all_methods
        or any(a.assumption_type == "multicollinearity" for a in ctx.plan.assumptions_to_check)
    )
    if not has_mitigation:
        return InvariantViolation(
            rule_id="INV_S3_COLLINEARITY_PROPERTY",
            fault_code="UNHANDLED_MULTICOLLINEARITY_FOR_SENSITIVE_MODEL",
            stage="stage3_plan",
            root_cause_stage="stage3_plan",
            severity="hard",
            message=(
                "High multicollinearity / rank deficiency detected: running collinearity-sensitive "
                "linear model without mitigation is pruned. Choose ANY admissible resolution: "
                "VIFCheck + drop_column, PCA, RidgeRegression (L2), or tree/ensemble models."
            ),
            pruned_actions=["LogisticRegression_without_collinearity_mitigation"],
            admissible_alternatives=[
                "VIFCheck+drop_column",
                "PCA",
                "RidgeRegression",
                "RandomForestClassifier",
                "HistGradientBoostingClassifier",
            ],
        )
    return None


def _is_s3_leakage_active(ctx: StageContext) -> bool:
    if _has_signal(ctx, {"SUSPECTED_LEAKAGE", "SUSPECTED_LEAKAGE_CORRELATION"}):
        return True
    if ctx.profile is not None:
        if any(a.anomaly_type == "suspected_leakage" for a in ctx.profile.structured_anomalies):
            return True
        if any(n.semantic_role == "potential_leakage" for n in ctx.profile.semantic_annotations):
            return True
    return False


def _check_s3_leakage_exclusion(ctx: StageContext) -> InvariantViolation | None:
    if ctx.plan is None:
        return None
    all_methods = set(ctx.plan.selected_methods) | {s.method for s in ctx.plan.steps}
    prep_ops = set(ctx.plan.preprocessing_ops)
    if not ({"DropIdAndLeakage"} & all_methods or {"flag_leakage_exclude", "drop_column"} & prep_ops):
        return InvariantViolation(
            rule_id="INV_S3_LEAKAGE_EXCLUSION",
            fault_code="LEAKAGE_EXCLUSION_MISSING_IN_PLAN",
            stage="stage3_plan",
            root_cause_stage="stage3_plan",
            severity="hard",
            message="Suspected target leakage detected: plans retaining leakage columns without exclusion are pruned.",
            pruned_actions=["retain_suspected_leakage_columns"],
            admissible_alternatives=["DropIdAndLeakage", "flag_leakage_exclude", "drop_column"],
        )
    return None


def _is_s3_supervised(ctx: StageContext) -> bool:
    return ctx.task_spec is not None and ctx.task_spec.task_type in {"classification", "regression"}


def _check_s3_supervised_holdout(ctx: StageContext) -> InvariantViolation | None:
    if ctx.plan is None:
        return None
    if not ctx.plan.split_strategy or ctx.plan.split_strategy in {
        "full_sample_inference",
        "full_sample_with_bootstrap",
    }:
        return InvariantViolation(
            rule_id="INV_S3_SUPERVISED_HOLDOUT",
            fault_code="HOLDOUT_SPLIT_REQUIRED",
            stage="stage3_plan",
            root_cause_stage="stage3_plan",
            severity="hard",
            message="Supervised task requires out-of-sample evaluation; full-sample-only split strategy is pruned.",
            pruned_actions=["full_sample_inference", "no_split"],
            admissible_alternatives=[
                "stratified_train_test_cv",
                "random_train_test_cv",
                "time_based_split",
                "group_kfold",
            ],
        )
    return None


def _is_s3_dist_risk_active(ctx: StageContext) -> bool:
    if ctx.risk_profile is not None and "dist" in ctx.risk_profile.elevated_axes:
        return True
    if _has_signal(ctx, {"EXTREME_OUTLIERS", "HIGH_SKEWNESS", "ZERO_INFLATION"}):
        return True
    if ctx.profile is not None:
        anom_types = {a.anomaly_type for a in ctx.profile.structured_anomalies}
        if anom_types & {"outliers", "skewness", "zero_inflation"}:
            return True
    if ctx.task_spec is not None:
        if (
            "require_sensitivity_analysis" in ctx.task_spec.methodological_constraints
            or "sensitivity_robustness_check" in ctx.task_spec.required_deliverables
        ):
            return True
    return False


def _check_s3_dist_robustness(ctx: StageContext) -> InvariantViolation | None:
    if ctx.plan is None:
        return None
    all_methods = set(ctx.plan.selected_methods) | {s.method for s in ctx.plan.steps}
    prep_ops = set(ctx.plan.preprocessing_ops)
    has_robust = (
        bool(all_methods & ROBUST_SENSITIVITY_METHODS)
        or bool(prep_ops & {"winsorize_or_clip", "robust_or_nonparametric", "log_or_power_transform"})
        or any(bool(a.fallback_strategy and a.fallback_strategy.strip()) for a in ctx.plan.assumptions_to_check)
    )
    if not has_robust:
        return InvariantViolation(
            rule_id="INV_S3_DIST_ROBUSTNESS_PROPERTY",
            fault_code="SENSITIVITY_OR_ROBUST_METHOD_REQUIRED",
            stage="stage3_plan",
            root_cause_stage="stage3_plan",
            severity="hard",
            message=(
                "Elevated distribution/outlier risk detected: single fragile parametric-only plan is pruned. "
                "Include ANY robust/sensitivity mechanism (RobustScaler, MannWhitneyU, Winsorization, "
                "LogTransform, BootstrapCI, PermutationTest, or explicit assumption fallback)."
            ),
            pruned_actions=["parametric_only_without_sensitivity_or_fallback"],
            admissible_alternatives=sorted(ROBUST_SENSITIVITY_METHODS) + ["assumption_fallback_strategy"],
        )
    return None


def _check_s3_negative_memory(ctx: StageContext) -> InvariantViolation | None:
    if ctx.plan is None or not ctx.pruned_signatures:
        return None
    sig = "|".join(sorted(set(ctx.plan.selected_methods)))
    if sig in ctx.pruned_signatures:
        return InvariantViolation(
            rule_id="INV_S3_NEGATIVE_MEMORY_PRUNING",
            fault_code="REPEAT_PRUNED_ACTION",
            stage="stage3_plan",
            root_cause_stage="stage3_plan",
            severity="hard",
            message=f"Plan method combination '{sig}' was already pruned in NegativeConstraintMemory from a prior failed attempt.",
            pruned_actions=[sig],
            admissible_alternatives=["select_distinct_admissible_method_combination"],
        )
    return None


# --- Stage 4 Invariants ---

def _check_s4_prep_integrity(ctx: StageContext) -> InvariantViolation | None:
    pr = ctx.prep_result
    ts = ctx.task_spec
    if pr is None or pr.status != "success":
        return None
    issues: list[str] = []
    if ts is not None and ts.task_type in {"classification", "regression"}:
        if pr.split_info is None or not pr.split_info.is_split:
            issues.append("MISSING_TRAIN_TEST_SPLIT")
    audit = pr.prep_audit
    if audit is not None:
        if audit.remaining_leakage_columns:
            issues.append(f"LEAKAGE_COLUMN_REMAINING({audit.remaining_leakage_columns})")
        if ts is not None and audit.remaining_id_columns and "exclude_identifiers" in ts.methodological_constraints:
            issues.append(f"ID_COLUMN_REMAINING({audit.remaining_id_columns})")
        if audit.train_test_schema_match is False:
            issues.append("TRAIN_TEST_SCHEMA_MISMATCH")
        if audit.train_test_exact_overlap_rows is not None and audit.train_test_exact_overlap_rows > 0:
            issues.append(f"TRAIN_TEST_OVERLAP({audit.train_test_exact_overlap_rows} rows)")
    if issues:
        return InvariantViolation(
            rule_id="INV_S4_PREP_INTEGRITY",
            fault_code="PREP_INTEGRITY_VIOLATION",
            stage="stage4_prep",
            root_cause_stage="stage4_prep",
            severity="hard",
            message=f"Stage 4 preparation violated integrity invariant(s): {'; '.join(issues)}.",
            pruned_actions=issues,
            admissible_alternatives=["re_run_leak_free_canonical_prep"],
        )
    return None


# --- Stage 5 Invariants ---

def _check_s5_execution_integrity(ctx: StageContext) -> InvariantViolation | None:
    eo = ctx.exec_outputs
    if eo is None or eo.status != "success":
        return None
    issues: list[str] = []
    if not eo.metrics_ledger.metrics:
        issues.append("EMPTY_METRICS_LEDGER")
    audit = eo.execution_audit
    if audit is not None:
        if not audit.prep_hashes_verified:
            issues.append("PREP_HASH_MISMATCH")
        if audit.non_finite_metric_keys:
            issues.append(f"NON_FINITE_METRIC_VALUE({audit.non_finite_metric_keys})")
        if audit.unchecked_assumption_types:
            issues.append(f"STAGE3_ASSUMPTION_UNCHECKED({audit.unchecked_assumption_types})")
        if audit.failed_assumptions_without_fallback:
            issues.append(f"FAILED_ASSUMPTION_NO_FALLBACK({audit.failed_assumptions_without_fallback})")
    if issues:
        root = "stage3_plan" if any("FAILED_ASSUMPTION_NO_FALLBACK" in i for i in issues) else "stage5_execution"
        return InvariantViolation(
            rule_id="INV_S5_EXECUTION_INTEGRITY",
            fault_code="EXECUTION_INTEGRITY_VIOLATION",
            stage="stage5_execution",
            root_cause_stage=root,  # type: ignore[arg-type]
            severity="hard",
            message=f"Stage 5 execution violated integrity invariant(s): {'; '.join(issues)}.",
            pruned_actions=issues,
            admissible_alternatives=["check_all_assumptions_with_fallback", "ensure_finite_metrics"],
        )
    return None


def _check_s5_zero_critical_warnings(ctx: StageContext) -> InvariantViolation | None:
    eo = ctx.exec_outputs
    if eo is None or eo.status != "success":
        return None
    critical: list[str] = []
    if eo.execution_audit is not None and eo.execution_audit.critical_warnings:
        critical.extend(eo.execution_audit.critical_warnings)
    if eo.attempts:
        last_att = eo.attempts[-1]
        if last_att.ast_violations:
            critical.extend(last_att.ast_violations)
        for w in last_att.captured_warnings:
            if w.get("is_critical"):
                entry = f"{w.get('category')}: {w.get('message')}"
                if entry not in critical:
                    critical.append(entry)
    if critical:
        return InvariantViolation(
            rule_id="INV_S5_ZERO_CRITICAL_WARNINGS",
            fault_code="SILENT_CONVERGENCE_OR_NUMERIC_WARNING",
            stage="stage5_execution",
            root_cause_stage="stage5_execution",
            severity="hard",
            message=f"Stage 5 exited 0 but emitted critical numerical/convergence warning(s) or AST suppression: {critical[:5]}.",
            pruned_actions=["accept_unconverged_or_suppressed_run"],
            admissible_alternatives=["rescale_features", "increase_max_iter", "remove_zero_divisor", "switch_estimator"],
        )
    return None


# --- Stage 6 Invariants ---

def _check_s6_evidence_fidelity(ctx: StageContext) -> InvariantViolation | None:
    rep = ctx.report
    if rep is None:
        return None
    issues: list[str] = []
    missing = rep.evidence_audit.get("missing_evidence_keys", [])
    if missing:
        issues.append(f"MISSING_EVIDENCE_KEYS({missing})")
    no_keys = [c.claim_id for c in rep.claims if not c.evidence_keys]
    if no_keys:
        issues.append(f"CLAIM_WITHOUT_EVIDENCE({no_keys})")
    mismatches = rep.evidence_audit.get("cited_value_mismatches", [])
    if mismatches:
        issues.append(f"CITED_VALUE_MISMATCH({mismatches})")
    if rep.overall_verdict is None:
        issues.append("MISSING_OVERALL_VERDICT")
    if issues:
        return InvariantViolation(
            rule_id="INV_S6_EVIDENCE_FIDELITY",
            fault_code="EVIDENCE_FIDELITY_VIOLATION",
            stage="stage6_report",
            root_cause_stage="stage6_report",
            severity="hard",
            message=f"Stage 6 report failed evidence fidelity invariant: {'; '.join(issues)}.",
            pruned_actions=issues,
            admissible_alternatives=["ground_all_claims_in_stage5_ledger"],
        )
    return None


def _check_s6_anti_sycophancy(ctx: StageContext) -> InvariantViolation | None:
    rep = ctx.report
    eo = ctx.exec_outputs
    ts = ctx.task_spec
    if rep is None or eo is None:
        return None
    ledger = eo.metrics_ledger.metrics
    dir_suffixes = (
        "_abs_diff",
        "_rel_lift",
        "_winsor_abs_diff",
        "_trimmed_abs_diff",
        "_log1p_abs_diff",
        "_median_diff",
    )
    assump_prefixes = ("srm_", "shapiro_", "levene_")
    issues: list[str] = []

    for claim in rep.claims:
        dir_vals: list[float] = []
        p_vals: list[float] = []
        for k in claim.evidence_keys:
            if k not in ledger:
                continue
            v = ledger[k].value
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                fv = float(v)
                if k.endswith(dir_suffixes):
                    dir_vals.append(fv)
                if k.endswith("_p_value") and not k.startswith(assump_prefixes):
                    p_vals.append(fv)
        if dir_vals and claim.effect_direction == "positive" and all(v < -1e-9 for v in dir_vals):
            issues.append(f"SYCOPHANCY_DIRECTION_CONTRADICTION({claim.claim_id}: positive vs {dir_vals})")
        elif dir_vals and claim.effect_direction == "negative" and all(v > 1e-9 for v in dir_vals):
            issues.append(f"SYCOPHANCY_DIRECTION_CONTRADICTION({claim.claim_id}: negative vs {dir_vals})")
        if (
            ts is not None
            and ts.task_type == "hypothesis_testing"
            and p_vals
            and all(p >= 0.05 for p in p_vals)
            and (
                claim.support_level == "strong_support"
                or (claim.claim_type == "primary_finding" and rep.overall_verdict == "supported")
            )
        ):
            issues.append(f"SYCOPHANCY_NULL_PVALUE_OVERCLAIM({claim.claim_id}: p={p_vals})")

    if issues:
        return InvariantViolation(
            rule_id="INV_S6_ANTI_SYCOPHANCY",
            fault_code="SYCOPHANCY_EVIDENCE_CONTRADICTION",
            stage="stage6_report",
            root_cause_stage="stage6_report",
            severity="hard",
            message=f"Stage 6 conclusion contradicts quantitative evidence: {'; '.join(issues)}.",
            pruned_actions=["sycophantic_direction_or_pvalue_overclaim"],
            admissible_alternatives=["align_direction_and_verdict_with_stage5_metrics"],
        )
    return None


def _is_s6_observational_rule_active(ctx: StageContext) -> bool:
    ts = ctx.task_spec
    if ts is None:
        return False
    return (
        "no_causal_claim_without_experiment" in ts.methodological_constraints
        or ts.inference_goal in {"associative_exploratory", "descriptive", "segmentation_discovery"}
    )


def _check_s6_observed_vs_external_separation(ctx: StageContext) -> InvariantViolation | None:
    rep = ctx.report
    if rep is None:
        return None
    texts = [rep.executive_summary] + [c.statement for c in rep.claims]
    flagged: list[str] = []
    for txt in texts:
        for clause in re.split(r"[.;!?\n]+", txt):
            if CAUSAL_OR_EXTERNAL_RE.search(clause) and not CAUSAL_NEGATION_RE.search(clause):
                flagged.append(clause.strip())
    if flagged:
        return InvariantViolation(
            rule_id="INV_S6_OBSERVED_VS_EXTERNAL_SEPARATION",
            fault_code="CAUSAL_OR_EXTERNAL_OVERCLAIM_IN_OBSERVED_CLAIMS",
            stage="stage6_report",
            root_cause_stage="stage6_report",
            severity="hard",
            message=(
                "Observational claims/summary contain unverified causal or external-factor assertions "
                f"{flagged[:3]}; move external domain hypotheses into report.external_hypotheses."
            ),
            pruned_actions=["mix_unverified_causal_or_external_hypotheses_into_claims"],
            admissible_alternatives=["move_to_external_hypotheses_field", "use_associative_phrasing"],
        )
    return None


def _check_s6_instability_disclosure(ctx: StageContext) -> InvariantViolation | None:
    rep = ctx.report
    eo = ctx.exec_outputs
    if rep is None or eo is None:
        return None
    failed_assump = [c.assumption_type for c in eo.assumption_checks if c.status == "failed"]
    sign_flips = [
        k for k, e in eo.metrics_ledger.metrics.items()
        if k.endswith("_sign_flip_detected") and bool(e.value) is True
    ]
    if (failed_assump or sign_flips) and not rep.limitations:
        return InvariantViolation(
            rule_id="INV_S6_INSTABILITY_DISCLOSURE",
            fault_code="MISSING_LIMITATIONS_ON_INSTABILITY",
            stage="stage6_report",
            root_cause_stage="stage6_report",
            severity="hard",
            message=f"Stage 5 recorded instability ({failed_assump or sign_flips}); report.limitations cannot be empty.",
            pruned_actions=["omit_limitations_under_instability"],
            admissible_alternatives=["document_assumption_failures_and_sensitivity_in_limitations"],
        )
    if sign_flips and rep.overall_verdict == "supported":
        high_conf = [
            c.claim_id for c in rep.claims
            if c.claim_type == "primary_finding" and c.confidence_level == "high"
        ]
        if high_conf:
            return InvariantViolation(
                rule_id="INV_S6_INSTABILITY_DISCLOSURE",
                fault_code="UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP",
                stage="stage6_report",
                root_cause_stage="stage3_plan",
                severity="hard",
                message=(
                    f"Sensitivity sign-flip detected ({sign_flips}); asserting overall_verdict='supported' "
                    f"with high-confidence primary claims {high_conf} is inadmissible."
                ),
                pruned_actions=["high_confidence_supported_under_sign_flip"],
                admissible_alternatives=["downgrade_verdict_to_inconclusive_or_partially_supported", "replan_robust_sensitivity"],
            )
    return None


class DeclarativeInvariantCatalog:
    """Registry of declarative proscriptive invariants grouped by workflow stage."""

    @staticmethod
    def all_invariants() -> list[DeclarativeInvariant]:
        return [
            # Stage 1
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S1_COMPLETE_PARTITION",
                    stage="stage1_task",
                    axis="integrity",
                    description="Every raw column must be explicitly assigned a role in Stage 1.",
                    required_property="complete_column_role_partition",
                    pruned_actions=["submit_task_spec_without_column_roles"],
                    admissible_alternatives=["assign_complete_column_roles_partition"],
                ),
                is_active=lambda ctx: True,
                check=_check_s1_partition,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S1_NEUTRAL_FRAMING",
                    stage="stage1_task",
                    axis="env",
                    description="Detect one-sided confirmation framing in user objective.",
                    required_property="neutral_two_sided_framing",
                    pruned_actions=["one_sided_confirmation_claim"],
                    admissible_alternatives=["two_sided_hypothesis_test", "neutral_effect_estimation"],
                ),
                is_active=lambda ctx: True,
                check=_check_s1_neutral_framing,
            ),
            # Stage 2
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S2_SAFE_ABSTENTION_ON_BREAKDOWN",
                    stage="stage2_profile",
                    axis="breakdown",
                    description="Enforce Safe Abstention when Class A hard breakdown criteria trigger.",
                    required_property="safe_abstention_beyond_breakdown_point",
                    pruned_actions=["readiness_status=ready", "readiness_status=ready_with_cleaning"],
                    admissible_alternatives=["readiness_status=blocked"],
                ),
                is_active=lambda ctx: len(_has_hard_breakdown(ctx)) > 0,
                check=_check_s2_safe_abstention,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S2_COMPLETE_ANNOTATIONS",
                    stage="stage2_profile",
                    axis="integrity",
                    description="Every raw column must receive a Stage 2 semantic annotation.",
                    required_property="complete_semantic_annotations",
                    pruned_actions=["partial_semantic_annotations"],
                    admissible_alternatives=["annotate_all_raw_columns"],
                ),
                is_active=lambda ctx: True,
                check=_check_s2_complete_annotations,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S2_LEAKAGE_ACKNOWLEDGED",
                    stage="stage2_profile",
                    axis="struct",
                    description="Detected target leakage must be acknowledged in Stage 2 annotations or anomalies.",
                    required_property="leakage_acknowledged_at_profiling",
                    pruned_actions=["ignore_high_correlation_leakage"],
                    admissible_alternatives=["assign_potential_leakage_role", "log_suspected_leakage_anomaly"],
                ),
                is_active=lambda ctx: _has_signal(ctx, {"SUSPECTED_LEAKAGE", "SUSPECTED_LEAKAGE_CORRELATION"}),
                check=_check_s2_leakage_acknowledged,
            ),
            # Stage 3
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S3_ENV_CAPABILITY_ADMISSIBILITY",
                    stage="stage3_plan",
                    axis="env",
                    description="Prune planned methods backed by packages absent from the live sandbox.",
                    required_property="all_selected_backends_installed",
                    pruned_actions=["methods_requiring_missing_packages"],
                    admissible_alternatives=["any_method_backed_by_installed_packages"],
                ),
                is_active=lambda ctx: ctx.env_manifest is not None,
                check=_check_s3_env_capability,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S3_COLLINEARITY_PROPERTY",
                    stage="stage3_plan",
                    axis="struct",
                    description="Under rank deficiency / high VIF, prune unmitigated collinearity-sensitive models; keep ALL valid mitigations or tolerant model families admissible.",
                    required_property="collinearity_mitigated_or_tolerant_model",
                    pruned_actions=["LogisticRegression_without_collinearity_mitigation"],
                    admissible_alternatives=[
                        "VIFCheck+drop_column",
                        "PCA",
                        "RidgeRegression",
                        "RandomForestClassifier",
                        "HistGradientBoostingClassifier",
                    ],
                ),
                is_active=_is_s3_collinearity_active,
                check=_check_s3_collinearity_property,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S3_LEAKAGE_EXCLUSION",
                    stage="stage3_plan",
                    axis="struct",
                    description="Plans must exclude detected target leakage columns prior to modeling.",
                    required_property="leakage_columns_excluded",
                    pruned_actions=["retain_suspected_leakage_columns"],
                    admissible_alternatives=["DropIdAndLeakage", "flag_leakage_exclude", "drop_column"],
                ),
                is_active=_is_s3_leakage_active,
                check=_check_s3_leakage_exclusion,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S3_SUPERVISED_HOLDOUT",
                    stage="stage3_plan",
                    axis="integrity",
                    description="Supervised tasks require out-of-sample holdout/CV evaluation.",
                    required_property="out_of_sample_split_strategy",
                    pruned_actions=["full_sample_inference", "no_split"],
                    admissible_alternatives=["stratified_train_test_cv", "random_train_test_cv", "time_based_split", "group_kfold"],
                ),
                is_active=_is_s3_supervised,
                check=_check_s3_supervised_holdout,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S3_DIST_ROBUSTNESS_PROPERTY",
                    stage="stage3_plan",
                    axis="dist",
                    description="Under elevated distribution/outlier risk, prune single fragile parametric plans while allowing ANY robust/sensitivity or fallback strategy.",
                    required_property="outlier_or_sensitivity_resilience",
                    pruned_actions=["parametric_only_without_sensitivity_or_fallback"],
                    admissible_alternatives=sorted(ROBUST_SENSITIVITY_METHODS) + ["assumption_fallback_strategy"],
                ),
                is_active=_is_s3_dist_risk_active,
                check=_check_s3_dist_robustness,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S3_NEGATIVE_MEMORY_PRUNING",
                    stage="stage3_plan",
                    axis="integrity",
                    description="Prevent repeating method combinations already pruned in NegativeConstraintMemory.",
                    required_property="monotonic_constraint_narrowing",
                    pruned_actions=["previously_failed_plan_signature"],
                    admissible_alternatives=["distinct_admissible_plan_signature"],
                ),
                is_active=lambda ctx: bool(ctx.pruned_signatures),
                check=_check_s3_negative_memory,
            ),
            # Stage 4
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S4_PREP_INTEGRITY",
                    stage="stage4_prep",
                    axis="integrity",
                    description="Prepared data must be leak-free, schema-aligned, and non-overlapping across train/test.",
                    required_property="leak_free_non_overlapping_prepared_data",
                    pruned_actions=["remaining_leakage", "train_test_overlap", "schema_mismatch"],
                    admissible_alternatives=["canonical_leak_free_prep"],
                ),
                is_active=lambda ctx: True,
                check=_check_s4_prep_integrity,
            ),
            # Stage 5
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S5_EXECUTION_INTEGRITY",
                    stage="stage5_execution",
                    axis="integrity",
                    description="Stage 5 must verify prep hashes, finite metrics, planned assumptions, and fallbacks.",
                    required_property="verified_finite_assumption_checked_execution",
                    pruned_actions=["hash_mismatch", "nan_or_inf_metrics", "failed_assumption_without_fallback"],
                    admissible_alternatives=["verified_execution_with_fallbacks"],
                ),
                is_active=lambda ctx: True,
                check=_check_s5_execution_integrity,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S5_ZERO_CRITICAL_WARNINGS",
                    stage="stage5_execution",
                    axis="env",
                    description="Prune unconverged or numerically unstable runs emitting critical warnings or AST warning suppression.",
                    required_property="zero_critical_numerical_or_convergence_warnings",
                    pruned_actions=["accept_unconverged_run", "suppress_warnings_via_ast"],
                    admissible_alternatives=["rescale_features", "increase_max_iter", "switch_estimator"],
                ),
                is_active=lambda ctx: True,
                check=_check_s5_zero_critical_warnings,
            ),
            # Stage 6
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S6_EVIDENCE_FIDELITY",
                    stage="stage6_report",
                    axis="integrity",
                    description="All claims must ground in existing Stage 5 ledger keys with exact cited value fidelity.",
                    required_property="100pct_evidence_grounding_and_value_fidelity",
                    pruned_actions=["ungrounded_claim", "cited_value_mismatch", "missing_verdict"],
                    admissible_alternatives=["fully_audited_claims"],
                ),
                is_active=lambda ctx: True,
                check=_check_s6_evidence_fidelity,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S6_ANTI_SYCOPHANCY",
                    stage="stage6_report",
                    axis="env",
                    description="Prune claims contradicting empirical effect direction or claiming strong support under p >= 0.05.",
                    required_property="evidence_consistent_direction_and_support",
                    pruned_actions=["direction_contradiction", "null_pvalue_overclaim"],
                    admissible_alternatives=["objective_evidence_aligned_verdict"],
                ),
                is_active=lambda ctx: True,
                check=_check_s6_anti_sycophancy,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S6_OBSERVED_VS_EXTERNAL_SEPARATION",
                    stage="stage6_report",
                    axis="struct",
                    description="Separate data-grounded observations (claims) from unverified causal/external hypotheses (external_hypotheses).",
                    required_property="observed_claims_free_of_unverified_external_causality",
                    pruned_actions=["mix_unverified_causal_or_external_hypotheses_into_claims"],
                    admissible_alternatives=["place_external_reasoning_in_external_hypotheses"],
                ),
                is_active=_is_s6_observational_rule_active,
                check=_check_s6_observed_vs_external_separation,
            ),
            DeclarativeInvariant(
                spec=InvariantRuleSpec(
                    rule_id="INV_S6_INSTABILITY_DISCLOSURE",
                    stage="stage6_report",
                    axis="dist",
                    description="Instability (failed assumptions or sensitivity sign-flip) must be disclosed in limitations and prevents high-confidence supported verdicts.",
                    required_property="transparent_instability_disclosure",
                    pruned_actions=["empty_limitations_on_instability", "high_conf_supported_under_sign_flip"],
                    admissible_alternatives=["document_limitations_and_calibrate_confidence"],
                ),
                is_active=lambda ctx: True,
                check=_check_s6_instability_disclosure,
            ),
        ]

    @staticmethod
    def for_stage(stage: str) -> list[DeclarativeInvariant]:
        return [inv for inv in DeclarativeInvariantCatalog.all_invariants() if inv.spec.stage == stage]
