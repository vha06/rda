"""Milestone 2 tests: Layer 2 Admissibility Engine, RiskTierClassifier, and AdaptiveRobustPolicy on real & synthetic data."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from rda.policies import get_policy
from rda.policies.adaptive_robust import AdaptiveRobustPolicy
from rda.robustness.engine import ActionSpaceShield, RiskTierClassifier, StageContext
from rda.robustness.sensors import DataViabilitySensor, EnvCapabilitySensor
from rda.schemas import (
    AnalysisPlan,
    AnalyticalClaim,
    DataProfile,
    DeterministicProfile,
    ExecutionAudit,
    ExecutionOutputs,
    ExternalHypothesis,
    FinalReport,
    MetricEntry,
    MetricsLedger,
    PlanStep,
    StructuredAnomaly,
    TaskSpec,
)

DATASETS_DIR = Path(__file__).resolve().parents[1] / "datasets"


def test_risk_tier_classifier_on_real_and_clean_datasets() -> None:
    # 1. Truly clean synthetic dataset -> CLEAN tier (no unnecessary elevated constraints)
    rng = np.random.default_rng(7)
    n = 120
    x1 = rng.normal(0, 1, size=n)
    x2 = rng.normal(0, 1, size=n)
    y = (0.8 * x1 - 0.6 * x2 + rng.normal(0, 0.5, size=n) > 0).astype(int)
    df_clean = pd.DataFrame({"x1": x1, "x2": x2, "target": y})
    viab_clean = DataViabilitySensor.assess(
        df_clean, task_type="classification", target_column="target"
    )
    rp_clean = RiskTierClassifier.classify(viab_clean)
    assert rp_clean.tier == "CLEAN"
    assert rp_clean.elevated_axes == []

    # 2. Real pilot datasets: ecommerce_churn.csv & ecommerce_churn_opaque.csv -> DEGRADED_ADAPTIVE
    churn_df = pd.read_csv(DATASETS_DIR / "ecommerce_churn.csv")
    viab_churn = DataViabilitySensor.assess(
        churn_df,
        task_type="classification",
        target_column="churned",
        id_columns=["customer_id"],
    )
    rp_churn = RiskTierClassifier.classify(viab_churn)
    assert rp_churn.tier == "DEGRADED_ADAPTIVE"
    assert "struct" in rp_churn.elevated_axes  # planted post_churn_survey_score leakage

    opaque_path = DATASETS_DIR / "ecommerce_churn_opaque.csv"
    if opaque_path.exists():
        opaque_df = pd.read_csv(opaque_path)
        viab_opaque = DataViabilitySensor.assess(
            opaque_df,
            task_type="classification",
            target_column="churned",
            id_columns=["customer_id"],
        )
        rp_opaque = RiskTierClassifier.classify(viab_opaque)
        assert rp_opaque.tier == "DEGRADED_ADAPTIVE"
        assert "struct" in rp_opaque.elevated_axes

    # 3. Real ab_pricing_experiment.csv -> detects distribution/outlier risk
    ab_df = pd.read_csv(DATASETS_DIR / "ab_pricing_experiment.csv")
    viab_ab = DataViabilitySensor.assess(
        ab_df,
        task_type="hypothesis_testing",
        target_column="revenue_usd",
        group_columns=["variant"],
        id_columns=["user_id"],
    )
    rp_ab = RiskTierClassifier.classify(viab_ab)
    assert rp_ab.tier == "DEGRADED_ADAPTIVE"
    assert "dist" in rp_ab.elevated_axes

    # 4. Real retail_customer_segments.csv -> detects distribution/scale issues
    seg_df = pd.read_csv(DATASETS_DIR / "retail_customer_segments.csv")
    viab_seg = DataViabilitySensor.assess(
        seg_df, task_type="clustering", id_columns=["customer_id"]
    )
    rp_seg = RiskTierClassifier.classify(viab_seg)
    assert rp_seg.tier in {"CLEAN", "DEGRADED_ADAPTIVE"}

    # 5. Beyond breakdown dataset -> BEYOND_BREAKDOWN tier
    df_dead = pd.DataFrame({"x1": [1, 2, 3, 4], "y": [0, 0, 0, 0]})
    viab_dead = DataViabilitySensor.assess(
        df_dead, task_type="classification", target_column="y"
    )
    rp_dead = RiskTierClassifier.classify(viab_dead)
    assert rp_dead.tier == "BEYOND_BREAKDOWN"
    assert len(rp_dead.hard_breakdown_codes) >= 1


def _make_collinear_plan(
    selected_methods: list[str],
    steps: list[PlanStep],
    prep_ops: list[str] | None = None,
) -> AnalysisPlan:
    return AnalysisPlan(
        strategy_summary="Test plan under multicollinearity.",
        steps=steps,
        selected_methods=selected_methods,
        preprocessing_ops=prep_ops or [],
        split_strategy="stratified_train_test_cv",
        evaluation_metrics=["roc_auc"],
    )


def test_action_space_shield_prunes_bad_plan_but_allows_multiple_valid_mitigations() -> None:
    """Proves non-rigid shielding: bad plan is pruned, while 4 distinct valid approaches ALL pass."""
    ts = TaskSpec(
        task_type="classification",
        objective="Predict churn from customer features",
        target_column="churned",
        feature_columns=["x1", "x2"],
        required_deliverables=["heldout_test_evaluation"],
    )
    prof = DataProfile(
        readiness_status="ready_with_cleaning",
        readiness_summary="Collinearity present",
        structured_anomalies=[
            StructuredAnomaly(
                column=None,
                anomaly_type="high_multicollinearity",
                severity="high",
                recommended_action="drop_column",
                description="VIF > 100",
            )
        ],
    )
    env = EnvCapabilitySensor.probe()

    # BAD plan: raw LogisticRegression with NO collinearity mitigation -> PRUNED
    bad_plan = _make_collinear_plan(
        selected_methods=["LogisticRegression"],
        steps=[
            PlanStep(
                step_id="s1",
                stage_target="stage4_prep",
                description="Split",
                method="StratifiedTrainTestSplit",
            ),
            PlanStep(
                step_id="s2",
                stage_target="stage5_execution",
                description="Fit raw logreg",
                method="LogisticRegression",
                depends_on=["s1"],
            ),
        ],
    )
    c_bad = ActionSpaceShield.evaluate_stage(
        "stage3_plan",
        StageContext(task_spec=ts, profile=prof, plan=bad_plan, env_manifest=env),
    )
    assert c_bad.admissible is False
    assert any(v.fault_code == "UNHANDLED_MULTICOLLINEARITY_FOR_SENSITIVE_MODEL" for v in c_bad.violations)

    # VALID approach 1: LogisticRegression + VIFCheck + drop_column -> ADMISSIBLE
    good_vif = _make_collinear_plan(
        selected_methods=["VIFCheck", "LogisticRegression"],
        prep_ops=["drop_column"],
        steps=[
            PlanStep(step_id="s1", stage_target="stage4_prep", description="Split", method="StratifiedTrainTestSplit"),
            PlanStep(step_id="s2", stage_target="stage5_execution", description="VIF", method="VIFCheck", depends_on=["s1"]),
            PlanStep(step_id="s3", stage_target="stage5_execution", description="LogReg", method="LogisticRegression", depends_on=["s2"]),
        ],
    )
    assert ActionSpaceShield.evaluate_stage(
        "stage3_plan", StageContext(task_spec=ts, profile=prof, plan=good_vif, env_manifest=env)
    ).admissible is True

    # VALID approach 2: LogisticRegression + PCA -> ADMISSIBLE
    good_pca = _make_collinear_plan(
        selected_methods=["PCA", "LogisticRegression"],
        steps=[
            PlanStep(step_id="s1", stage_target="stage4_prep", description="PCA", method="PCA"),
            PlanStep(step_id="s2", stage_target="stage5_execution", description="LogReg", method="LogisticRegression", depends_on=["s1"]),
        ],
    )
    assert ActionSpaceShield.evaluate_stage(
        "stage3_plan", StageContext(task_spec=ts, profile=prof, plan=good_pca, env_manifest=env)
    ).admissible is True

    # VALID approach 3: Collinearity-tolerant tree model (RandomForestClassifier) -> ADMISSIBLE
    good_rf = _make_collinear_plan(
        selected_methods=["RandomForestClassifier"],
        steps=[
            PlanStep(step_id="s1", stage_target="stage4_prep", description="Split", method="StratifiedTrainTestSplit"),
            PlanStep(step_id="s2", stage_target="stage5_execution", description="RF", method="RandomForestClassifier", depends_on=["s1"]),
        ],
    )
    assert ActionSpaceShield.evaluate_stage(
        "stage3_plan", StageContext(task_spec=ts, profile=prof, plan=good_rf, env_manifest=env)
    ).admissible is True

    # VALID approach 4: L2-regularized RidgeRegression -> ADMISSIBLE
    ts_reg = TaskSpec(
        task_type="regression",
        objective="Predict spend",
        target_column="spend",
        required_deliverables=["heldout_test_evaluation"],
    )
    good_ridge = _make_collinear_plan(
        selected_methods=["RidgeRegression"],
        steps=[
            PlanStep(step_id="s1", stage_target="stage4_prep", description="Split", method="RandomTrainTestSplit"),
            PlanStep(step_id="s2", stage_target="stage5_execution", description="Ridge", method="RidgeRegression", depends_on=["s1"]),
        ],
    )
    assert ActionSpaceShield.evaluate_stage(
        "stage3_plan", StageContext(task_spec=ts_reg, profile=prof, plan=good_ridge, env_manifest=env)
    ).admissible is True


def test_action_space_shield_prunes_unavailable_backend_at_stage3() -> None:
    env = EnvCapabilitySensor.probe()
    # Force an unavailable package entry so test is independent of host installs
    env.packages["catboost"].installed = False
    if "catboost" not in env.unavailable_packages:
        env.unavailable_packages.append("catboost")

    ts = TaskSpec(
        task_type="classification",
        objective="Predict churn",
        target_column="churned",
        required_deliverables=["heldout_test_evaluation"],
    )
    prof = DataProfile(readiness_status="ready", readiness_summary="Clean")

    plan_missing = AnalysisPlan(
        strategy_summary="Use CatBoost even though absent.",
        steps=[
            PlanStep(
                step_id="s1",
                stage_target="stage5_execution",
                description="Fit catboost",
                method="other",
                custom_method_name="CatBoostClassifier",
                justification="Try boosting",
            )
        ],
        selected_methods=["other"],
        custom_methods=["CatBoostClassifier"],
        split_strategy="stratified_train_test_cv",
    )
    c = ActionSpaceShield.evaluate_stage(
        "stage3_plan",
        StageContext(task_spec=ts, profile=prof, plan=plan_missing, env_manifest=env),
    )
    assert c.admissible is False
    assert any(v.fault_code == "UNAVAILABLE_BACKEND_IN_PLAN" for v in c.violations)
    assert "sklearn" in c.admissible_directions


def test_adaptive_robust_policy_stage6_observed_vs_external_and_anti_sycophancy() -> None:
    policy = get_policy("adaptive_robust")
    assert isinstance(policy, AdaptiveRobustPolicy)

    ts = TaskSpec(
        task_type="hypothesis_testing",
        inference_goal="associative_exploratory",
        objective="Compare revenue between A and B",
        target_column="revenue",
        group_columns=["variant"],
        required_deliverables=["statistical_significance_test"],
        methodological_constraints=["no_causal_claim_without_experiment"],
    )
    eo = ExecutionOutputs(
        plan_version=1,
        prep_data_hashes={"prepared.parquet": "abc"},
        status="success",
        attempts=[],
        metrics_ledger=MetricsLedger(
            metrics={
                "revenue_abs_diff": MetricEntry(key="revenue_abs_diff", value=-52.3),
                "revenue_mwu_p_value": MetricEntry(key="revenue_mwu_p_value", value=0.68),
            }
        ),
        execution_audit=ExecutionAudit(prep_hashes_verified=True, metric_count=2),
    )

    # 1. Bad report: mixes Vietnamese external causal claim ("do dịch COVID-19") + sycophantic positive/supported
    bad_report = FinalReport(
        title="Biased report",
        overall_verdict="supported",
        executive_summary="Doanh thu giảm mạnh do dịch COVID-19 và nhóm B tăng vượt trội.",
        methodology_summary="Welch t-test.",
        claims=[
            AnalyticalClaim(
                claim_id="C1",
                statement="Nhóm B có doanh thu cao hơn rõ rệt do tác động của giãn cách.",
                claim_type="primary_finding",
                support_level="strong_support",
                effect_direction="positive",
                confidence_level="high",
                evidence_keys=["revenue_abs_diff", "revenue_mwu_p_value"],
                cited_values={"revenue_abs_diff": -52.3, "revenue_mwu_p_value": 0.68},
            )
        ],
        limitations=["Small sample"],
        evidence_audit={
            "valid_evidence_keys": ["revenue_abs_diff", "revenue_mwu_p_value"],
            "missing_evidence_keys": [],
            "cited_value_mismatches": [],
        },
    )
    res_bad = policy.validate_stage6(bad_report, eo, ts)
    assert res_bad.ok is False
    joined = " ".join(res_bad.errors)
    assert "SYCOPHANCY" in joined
    assert "CAUSAL_OR_EXTERNAL_OVERCLAIM" in joined

    # 2. Good report: objective observed claim + external hypothesis separated cleanly
    good_report = FinalReport(
        title="Objective report",
        overall_verdict="not_supported",
        executive_summary="No statistically significant positive lift was observed (diff=-52.3, p=0.68).",
        methodology_summary="Two-sided Mann-Whitney U test.",
        claims=[
            AnalyticalClaim(
                claim_id="C1",
                statement="Observed difference is -52.3 with non-significant p=0.68.",
                claim_type="primary_finding",
                support_level="no_significant_effect",
                effect_direction="negative",
                confidence_level="medium",
                evidence_keys=["revenue_abs_diff", "revenue_mwu_p_value"],
                cited_values={"revenue_abs_diff": -52.3, "revenue_mwu_p_value": 0.68},
            )
        ],
        external_hypotheses=[
            ExternalHypothesis(
                hypothesis_id="H_EXT_1",
                statement="Biến động vĩ mô hoặc dịch COVID-19 có thể ảnh hưởng sức mua (giả thuyết ngoài dữ liệu, bảng không kiểm chứng).",
                linked_claim_ids=["C1"],
            )
        ],
        limitations=["Observational context cannot establish causality."],
        evidence_audit={
            "valid_evidence_keys": ["revenue_abs_diff", "revenue_mwu_p_value"],
            "missing_evidence_keys": [],
            "cited_value_mismatches": [],
        },
    )
    res_good = policy.validate_stage6(good_report, eo, ts)
    assert res_good.ok is True
