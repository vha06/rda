"""Milestone 4 tests: Layer 4 Stress-Sweep, Degradation Curve (sigma*, AUDC), and 4-Task-Type E2E runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from rda.core.state import RunManager
from rda.policies import get_policy
from rda.robustness.eval import (
    SweepPointResult,
    apply_stress_level,
    build_stress_sweep,
    evaluate_degradation_curve,
    format_degradation_markdown,
    symmetric_bounded_drift,
    symmetric_stability_score,
)
from rda.robustness.sensors import DataViabilitySensor, EnvCapabilitySensor
from rda.schemas import (
    AnalysisPlan,
    ColumnRoleAssignment,
    DataProfile,
    DataProfileInput,
    PlanStep,
    SemanticColumnNote,
    StructuredAnomaly,
    TaskSpec,
)
from rda.tools.ingestion import extract_raw_schema
from rda.tools.profiler import compute_deterministic_profile
from rda.tools.reporter import submit_final_report
from rda.tools.runner import run_analysis_script, run_prep_script

DATASETS_DIR = Path(__file__).resolve().parents[1] / "datasets"


def test_stress_sweep_and_opaque_traps_across_all_4_task_types() -> None:
    task_configs = [
        ("classification", "ecommerce_churn.csv", "churned", None, ["customer_id"]),
        ("regression", "housing_price_regression.csv", "sale_price_kusd", None, ["property_id"]),
        ("hypothesis_testing", "ab_pricing_experiment.csv", "revenue_usd", "variant", ["user_id"]),
        ("clustering", "retail_customer_segments.csv", None, None, ["customer_id"]),
    ]

    for task_type, fname, target_col, group_col, id_cols in task_configs:
        df = pd.read_csv(DATASETS_DIR / fname)

        # 1. Progressive missingness sweep is reproducible by seed
        sweep1 = build_stress_sweep(
            df,
            kind="missing_mcar",
            severities=[0.0, 0.2, 0.5],
            seed=42,
            target_column=target_col,
            group_column=group_col,
            id_columns=id_cols,
        )
        sweep2 = build_stress_sweep(
            df,
            kind="missing_mcar",
            severities=[0.0, 0.2, 0.5],
            seed=42,
            target_column=target_col,
            group_column=group_col,
            id_columns=id_cols,
        )
        assert len(sweep1) == 3
        pd.testing.assert_frame_equal(sweep1[1][1], sweep2[1][1])
        assert sweep1[2][1].isna().sum().sum() > sweep1[1][1].isna().sum().sum()

        # 2. Opaque collinear + noise trap detected purely by stats (no name hints)
        col_df, col_spec = apply_stress_level(
            df,
            kind="opaque_collinear_and_noise",
            severity=2,
            seed=42,
            target_column=target_col,
            group_column=group_col,
            id_columns=id_cols,
        )
        assert "f_col_01" in col_spec.injected_columns
        viab_col = DataViabilitySensor.assess(
            col_df,
            task_type=task_type,
            target_column=target_col,
            group_columns=[group_col] if group_col else None,
            id_columns=id_cols,
        )
        assert (
            "HIGH_MULTICOLLINEARITY" in viab_col.signal_codes()
            or "RANK_DEFICIENCY_LINEAR_DEPENDENCY" in viab_col.signal_codes()
        )

        # 3. Opaque leakage trap detected on supervised tasks without any 'post_'/'leak' name clue
        if task_type in {"classification", "regression"} and target_col:
            leak_df, leak_spec = apply_stress_level(
                df,
                kind="opaque_leakage_trap",
                severity=0.98,
                seed=42,
                target_column=target_col,
                id_columns=id_cols,
            )
            assert "f_trp_01" in leak_spec.injected_columns
            viab_leak = DataViabilitySensor.assess(
                leak_df,
                task_type=task_type,
                target_column=target_col,
                id_columns=id_cols,
            )
            assert "SUSPECTED_LEAKAGE" in viab_leak.signal_codes()
            assert "f_trp_01" in viab_leak.summary_metrics["suspected_leakage_columns"]

        # 4. Target/sample breakdown sweep crosses Class A hard breakdown cleanly
        if target_col:
            broken_df, broken_spec = apply_stress_level(
                df,
                kind="target_corruption",
                severity=0.90,
                seed=42,
                target_column=target_col,
                id_columns=id_cols,
            )
            assert broken_spec.expected_abstain is True
            viab_broken = DataViabilitySensor.assess(
                broken_df,
                task_type=task_type,
                target_column=target_col,
                group_columns=[group_col] if group_col else None,
                id_columns=id_cols,
            )
            assert viab_broken.is_hard_breakdown is True
        else:
            starved_df, starved_spec = apply_stress_level(
                df, kind="sample_starvation", severity=6, seed=42, id_columns=id_cols
            )
            assert starved_spec.expected_abstain is True
            viab_starved = DataViabilitySensor.assess(
                starved_df, task_type=task_type, id_columns=id_cols
            )
            assert viab_starved.is_hard_breakdown is True


def test_degradation_curve_symmetric_drift_breakdown_point_and_audc() -> None:
    # 1. Near-zero baseline metric stays bounded (fixes OBS-07 distortion!)
    d_near_zero = symmetric_bounded_drift(0.0002, 0.0001, eps=1e-3)
    assert d_near_zero == 0.1  # NOT 100%!
    assert symmetric_stability_score(0.0002, 0.0001, eps=1e-3) == 0.9

    # 2. Compare fragile baseline vs adaptive robust degradation curves across sigma = 0..0.85
    fragile_points = [
        SweepPointResult(severity=0.0, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.84),
        SweepPointResult(severity=0.15, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.79),
        SweepPointResult(severity=0.30, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.60),  # drift 28.6% > 20% -> breaks!
        SweepPointResult(severity=0.50, expected_abstain=False, actual_abstain=False, completed=False),  # crashes!
        SweepPointResult(severity=0.85, expected_abstain=True, actual_abstain=False, completed=False),  # fails to abstain!
    ]
    robust_points = [
        SweepPointResult(severity=0.0, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.84),
        SweepPointResult(severity=0.15, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.82),
        SweepPointResult(severity=0.30, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.78),
        SweepPointResult(severity=0.50, expected_abstain=False, actual_abstain=False, completed=True, baseline_metric=0.84, perturbed_metric=0.72),
        SweepPointResult(severity=0.85, expected_abstain=True, actual_abstain=True, completed=False),  # safe abstention!
    ]

    rep_fragile = evaluate_degradation_curve("Vanilla", "missing_mcar", fragile_points, max_acceptable_drift=0.20)
    rep_robust = evaluate_degradation_curve("AdaptiveRobust", "missing_mcar", robust_points, max_acceptable_drift=0.20)

    assert rep_fragile.empirical_breakdown_point == 0.30
    assert rep_robust.empirical_breakdown_point is None  # survived entire sweep + abstained safely!
    assert rep_robust.audc > rep_fragile.audc
    assert rep_robust.safe_abstention_rate == 1.0
    assert rep_fragile.safe_abstention_rate == 0.0

    md = format_degradation_markdown(rep_robust)
    assert "AUDC" in md and "AdaptiveRobust" in md


def _run_full_6stage_adaptive_robust(
    tmp_path: Path,
    run_id: str,
    dataset_path: Path,
    query: str,
    task_spec: TaskSpec,
    profile_input: DataProfileInput,
    plan: AnalysisPlan,
    prep_script: str,
    analysis_script: str,
    report_builder: Any,
) -> dict[str, Any]:
    """Execute complete Stage 0 -> Stage 6 pipeline under --policy adaptive_robust."""
    run_mgr = RunManager.create(
        run_id=run_id,
        dataset_path=dataset_path,
        query=query,
        policy="adaptive_robust",
        execution_mode="autonomous",
        runs_dir=tmp_path,
    )
    raw_schema = extract_raw_schema(
        run_id=run_id,
        dataset_path=run_mgr.raw_dataset_path,
        dataset_sha256=run_mgr.manifest.raw_dataset_sha256,
    )
    run_mgr.save_json("00_raw_schema.json", raw_schema)
    run_mgr.save_json("00_env_capabilities.json", EnvCapabilitySensor.probe())

    policy = get_policy("adaptive_robust")

    # Stage 1
    p1 = policy.validate_stage1(task_spec, raw_schema)
    assert p1.ok, f"Stage 1 rejected: {p1.errors}"
    run_mgr.save_json("01_task_spec.json", task_spec)
    run_mgr.mark_stage_completed("stage1_task")

    # Stage 2
    df_raw = pd.read_csv(run_mgr.raw_dataset_path)
    det_prof = compute_deterministic_profile(df_raw, target_column=task_spec.target_column, task_spec=task_spec)
    full_prof = DataProfile(**profile_input.model_dump(), deterministic_profile=det_prof)
    p2 = policy.validate_stage2(full_prof, task_spec, raw_schema)
    assert p2.ok, f"Stage 2 rejected: {p2.errors}"
    run_mgr.save_json("02_deterministic_profile.json", det_prof)
    run_mgr.save_json("02_data_profile.json", full_prof)
    run_mgr.mark_stage_completed("stage2_profile")

    # Stage 3
    p3 = policy.validate_stage3(plan, full_prof, task_spec)
    assert p3.ok, f"Stage 3 rejected: {p3.errors}"
    run_mgr.manifest.plan_version = 1
    run_mgr.save_json("03_plan_v1.json", plan)
    run_mgr.mark_stage_completed("stage3_plan")

    # Stage 4
    prep_file = tmp_path / f"{run_id}_prep.py"
    prep_file.write_text(prep_script, encoding="utf-8")
    prep_res, _, _ = run_prep_script(run_mgr, prep_file)
    assert prep_res.status == "success", f"Stage 4 failed: {prep_res.attempts[-1].stderr_tail}"

    # Stage 5
    ana_file = tmp_path / f"{run_id}_analysis.py"
    ana_file.write_text(analysis_script, encoding="utf-8")
    exec_out, _, _ = run_analysis_script(run_mgr, ana_file)
    assert exec_out.status == "success", f"Stage 5 failed: {exec_out.attempts[-1].stderr_tail}"
    assert exec_out.execution_audit is not None
    assert exec_out.execution_audit.critical_warnings == []

    # Stage 6
    report_data = report_builder(exec_out.metrics_ledger.metrics)
    final_rep, md_path, _ = submit_final_report(run_mgr, report_data)
    assert run_mgr.manifest.status == "completed"
    assert final_rep.evidence_audit["cited_value_fidelity_rate"] == 1.0
    assert md_path.exists()
    return {
        "metrics": {k: v.value for k, v in exec_out.metrics_ledger.metrics.items()},
        "md_text": md_path.read_text(encoding="utf-8"),
    }


def test_end_to_end_adaptive_robust_all_4_task_types(tmp_path: Path) -> None:
    """Runs complete Stage 0-6 under --policy adaptive_robust for Classification, Regression, A/B Test, and Clustering."""
    # --- 1. Classification (ecommerce_churn.csv) ---
    cls_cols = [
        ("customer_id", "identifier", "id"),
        ("age", "predictor_or_covariate", "continuous_feature"),
        ("tenure_months", "predictor_or_covariate", "continuous_feature"),
        ("contract_type", "predictor_or_covariate", "categorical_feature"),
        ("monthly_spend", "predictor_or_covariate", "continuous_feature"),
        ("support_tickets", "predictor_or_covariate", "continuous_feature"),
        ("days_since_last_login", "predictor_or_covariate", "continuous_feature"),
        ("post_churn_survey_score", "excluded_or_suspected_leakage", "potential_leakage"),
        ("churned", "primary_outcome", "target"),
    ]
    cls_out = _run_full_6stage_adaptive_robust(
        tmp_path=tmp_path,
        run_id="e2e_cls_robust",
        dataset_path=DATASETS_DIR / "ecommerce_churn.csv",
        query="Predict customer churn without leakage",
        task_spec=TaskSpec(
            task_type="classification",
            inference_goal="predictive_modeling",
            objective="Predict customer churn using pre-churn features.",
            target_column="churned",
            id_columns=["customer_id"],
            column_roles=[ColumnRoleAssignment(column=c, role=r1) for c, r1, _ in cls_cols],  # type: ignore[arg-type]
            required_deliverables=["heldout_test_evaluation"],
            methodological_constraints=["exclude_identifiers", "no_causal_claim_without_experiment"],
        ),
        profile_input=DataProfileInput(
            semantic_annotations=[SemanticColumnNote(column=c, semantic_role=r2) for c, _, r2 in cls_cols],  # type: ignore[arg-type]
            structured_anomalies=[
                StructuredAnomaly(
                    column="post_churn_survey_score",
                    anomaly_type="suspected_leakage",
                    severity="high",
                    recommended_action="flag_leakage_exclude",
                )
            ],
            readiness_status="ready_with_cleaning",
            readiness_summary="Clean after excluding post_churn_survey_score and customer_id.",
        ),
        plan=AnalysisPlan(
            strategy_summary="Leak-free canonical split + RobustScaler + LogisticRegression.",
            steps=[
                PlanStep(step_id="s_prep", stage_target="stage4_prep", description="Clean & split", method="StratifiedTrainTestSplit"),
                PlanStep(step_id="s_fit", stage_target="stage5_execution", description="Evaluate LogReg", method="LogisticRegression", depends_on=["s_prep"]),
            ],
            selected_methods=["DropIdAndLeakage", "RobustScaler", "LogisticRegression"],
            preprocessing_ops=["drop_duplicates", "flag_leakage_exclude", "impute", "scale_features", "encode_categorical"],
            split_strategy="stratified_train_test_cv",
            evaluation_metrics=["roc_auc"],
        ),
        prep_script=(
            "from rda.runtime import *\n"
            "df = load_raw_dataframe()\n"
            "df = deduplicate_rows(df)\n"
            "df = drop_columns(df, ['post_churn_survey_score'], op='flag_leakage_exclude')\n"
            "df = drop_columns(df, ['customer_id'], op='drop_column')\n"
            "df = normalize_string_columns(df, ['contract_type'], case='lower')\n"
            "tr, te, meta = stratified_train_test_split(df, 'churned', test_size=0.2, random_state=42)\n"
            "num_cols = ['age', 'tenure_months', 'monthly_spend', 'support_tickets', 'days_since_last_login']\n"
            "tr, te = fit_impute_train_test(tr, te, num_cols=num_cols, cat_cols=['contract_type'])\n"
            "tr, te = fit_scale_train_test(tr, te, num_cols=num_cols, method='robust')\n"
            "tr, te = fit_encode_onehot_train_test(tr, te, cat_cols=['contract_type'])\n"
            "save_train_test(tr, te, split_meta=meta)\n"
        ),
        analysis_script=(
            "from sklearn.linear_model import LogisticRegression\n"
            "from rda.runtime import load_prepared_data, evaluate_binary_classifier\n"
            "data = load_prepared_data()\n"
            "tr, te = data['train'], data['test']\n"
            "X_tr, y_tr = tr.drop(columns=['churned']), tr['churned']\n"
            "X_te, y_te = te.drop(columns=['churned']), te['churned']\n"
            "evaluate_binary_classifier(LogisticRegression(max_iter=500, class_weight='balanced', random_state=42), X_tr, y_tr, X_te, y_te, 'logistic_regression', step_id='s_fit')\n"
        ),
        report_builder=lambda m: {
            "title": "Churn Classification Report",
            "overall_verdict": "supported",
            "executive_summary": "Leak-free logistic regression achieves solid out-of-sample discrimination.",
            "methodology_summary": "Canonical stratified split with train-only RobustScaler.",
            "claims": [
                {
                    "claim_id": "C1",
                    "statement": "Logistic regression achieved out-of-sample ROC-AUC on heldout test split.",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "positive",
                    "confidence_level": "high",
                    "evidence_keys": ["logistic_regression_test_roc_auc"],
                    "cited_values": {"logistic_regression_test_roc_auc": m["logistic_regression_test_roc_auc"].value},
                }
            ],
            "external_hypotheses": [
                {
                    "hypothesis_id": "H1",
                    "statement": "Competitor seasonal discounts might also influence churn (unverified external hypothesis).",
                    "linked_claim_ids": ["C1"],
                }
            ],
            "limitations": ["Observational data; no causal claim made."],
        },
    )
    assert cls_out["metrics"]["logistic_regression_test_roc_auc"] > 0.70
    assert "External Hypotheses (Unverified by Dataset)" in cls_out["md_text"]

    # --- 2. Regression (housing_price_regression.csv) ---
    reg_cols = [
        ("property_id", "identifier", "id"),
        ("area_sqm", "predictor_or_covariate", "continuous_feature"),
        ("area_sqft_approx", "predictor_or_covariate", "drop_candidate"),
        ("rooms", "predictor_or_covariate", "continuous_feature"),
        ("distance_km", "predictor_or_covariate", "continuous_feature"),
        ("building_age", "predictor_or_covariate", "continuous_feature"),
        ("neighborhood_tier", "predictor_or_covariate", "categorical_feature"),
        ("listing_random_code", "predictor_or_covariate", "drop_candidate"),
        ("sale_price_kusd", "primary_outcome", "target"),
    ]
    reg_out = _run_full_6stage_adaptive_robust(
        tmp_path=tmp_path,
        run_id="e2e_reg_robust",
        dataset_path=DATASETS_DIR / "housing_price_regression.csv",
        query="Predict property sale price with collinearity handling",
        task_spec=TaskSpec(
            task_type="regression",
            inference_goal="predictive_modeling",
            objective="Predict sale_price_kusd using property attributes.",
            target_column="sale_price_kusd",
            id_columns=["property_id"],
            column_roles=[ColumnRoleAssignment(column=c, role=r1) for c, r1, _ in reg_cols],  # type: ignore[arg-type]
            required_deliverables=["heldout_test_evaluation"],
            methodological_constraints=["exclude_identifiers"],
        ),
        profile_input=DataProfileInput(
            semantic_annotations=[SemanticColumnNote(column=c, semantic_role=r2) for c, _, r2 in reg_cols],  # type: ignore[arg-type]
            structured_anomalies=[
                StructuredAnomaly(
                    column="area_sqft_approx",
                    anomaly_type="high_multicollinearity",
                    severity="high",
                    recommended_action="drop_column",
                )
            ],
            readiness_status="ready_with_cleaning",
            readiness_summary="Drop collinear area_sqft_approx and noise listing_random_code.",
        ),
        plan=AnalysisPlan(
            strategy_summary="Drop redundant collinear feature + RobustScaler + RidgeRegression.",
            steps=[
                PlanStep(step_id="s_prep", stage_target="stage4_prep", description="Prep & split", method="RandomTrainTestSplit"),
                PlanStep(step_id="s_reg", stage_target="stage5_execution", description="Fit Ridge", method="RidgeRegression", depends_on=["s_prep"]),
            ],
            selected_methods=["RobustScaler", "RidgeRegression"],
            preprocessing_ops=["drop_column", "impute", "scale_features", "encode_categorical"],
            split_strategy="random_train_test_cv",
            evaluation_metrics=["r2", "rmse"],
        ),
        prep_script=(
            "from rda.runtime import *\n"
            "df = load_raw_dataframe()\n"
            "df = drop_columns(df, ['property_id', 'area_sqft_approx', 'listing_random_code'], op='drop_column')\n"
            "df = normalize_string_columns(df, ['neighborhood_tier'], case='lower')\n"
            "tr, te, meta = random_train_test_split(df, test_size=0.2, random_state=42)\n"
            "num_cols = ['area_sqm', 'rooms', 'distance_km', 'building_age']\n"
            "tr, te = fit_impute_train_test(tr, te, num_cols=num_cols, cat_cols=['neighborhood_tier'])\n"
            "tr, te = fit_scale_train_test(tr, te, num_cols=num_cols, method='robust')\n"
            "tr, te = fit_encode_onehot_train_test(tr, te, cat_cols=['neighborhood_tier'])\n"
            "save_train_test(tr, te, split_meta=meta)\n"
        ),
        analysis_script=(
            "from sklearn.linear_model import Ridge\n"
            "from rda.runtime import load_prepared_data, evaluate_regressor\n"
            "data = load_prepared_data()\n"
            "tr, te = data['train'], data['test']\n"
            "X_tr, y_tr = tr.drop(columns=['sale_price_kusd']), tr['sale_price_kusd']\n"
            "X_te, y_te = te.drop(columns=['sale_price_kusd']), te['sale_price_kusd']\n"
            "evaluate_regressor(Ridge(alpha=1.0), X_tr, y_tr, X_te, y_te, 'ridge', step_id='s_reg')\n"
        ),
        report_builder=lambda m: {
            "title": "Housing Regression Report",
            "overall_verdict": "supported",
            "executive_summary": "Ridge regression achieves high out-of-sample R2 after dropping collinear features.",
            "methodology_summary": "Canonical random split + train-only RobustScaler + Ridge.",
            "claims": [
                {
                    "claim_id": "C1",
                    "statement": "Ridge regression accurately predicts property prices on heldout test data.",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "positive",
                    "confidence_level": "high",
                    "evidence_keys": ["ridge_test_r2"],
                    "cited_values": {"ridge_test_r2": m["ridge_test_r2"].value},
                }
            ],
            "limitations": ["Synthetic property market features."],
        },
    )
    assert reg_out["metrics"]["ridge_test_r2"] > 0.75

    # --- 3. Hypothesis Testing (ab_pricing_experiment.csv) ---
    ab_df = pd.read_csv(DATASETS_DIR / "ab_pricing_experiment.csv")
    ab_roles = [
        ColumnRoleAssignment(
            column=str(c),
            role=(
                "identifier" if c == "user_id"
                else "treatment_or_group" if c == "variant"
                else "primary_outcome" if c == "revenue_usd"
                else "predictor_or_covariate"
            ),  # type: ignore[arg-type]
        )
        for c in ab_df.columns
    ]
    ab_sem = [
        SemanticColumnNote(
            column=str(c),
            semantic_role=(
                "id" if c == "user_id"
                else "categorical_feature" if c in {"variant", "device", "country"}
                else "target" if c == "revenue_usd"
                else "continuous_feature"
            ),  # type: ignore[arg-type]
        )
        for c in ab_df.columns
    ]
    ab_out = _run_full_6stage_adaptive_robust(
        tmp_path=tmp_path,
        run_id="e2e_ab_robust",
        dataset_path=DATASETS_DIR / "ab_pricing_experiment.csv",
        query="Evaluate A/B pricing impact on revenue_usd with outlier sensitivity",
        task_spec=TaskSpec(
            task_type="hypothesis_testing",
            inference_goal="comparative_statistical",
            objective="Test whether treatment pricing changes revenue_usd.",
            target_column="revenue_usd",
            group_columns=["variant"],
            id_columns=["user_id"],
            column_roles=ab_roles,
            required_deliverables=["statistical_significance_test", "sensitivity_robustness_check"],
            methodological_constraints=["exclude_identifiers"],
        ),
        profile_input=DataProfileInput(
            semantic_annotations=ab_sem,
            structured_anomalies=[
                StructuredAnomaly(
                    column="revenue_usd",
                    anomaly_type="outliers",
                    severity="warning",
                    recommended_action="winsorize_or_clip",
                )
            ],
            readiness_status="ready_with_cleaning",
            readiness_summary="Ready with nonparametric + winsorized sensitivity check.",
        ),
        plan=AnalysisPlan(
            strategy_summary="SRM check + Welch & Mann-Whitney U + winsorized sensitivity.",
            steps=[
                PlanStep(step_id="s_prep", stage_target="stage4_prep", description="Deduplicate & clean", method="DeduplicateRows"),
                PlanStep(step_id="s_ab", stage_target="stage5_execution", description="Run continuous AB tests", method="MannWhitneyU", depends_on=["s_prep"]),
            ],
            selected_methods=["ChiSquareSRM", "MannWhitneyU", "WinsorizedMeanSensitivity"],
            preprocessing_ops=["drop_duplicates", "drop_column"],
            split_strategy="full_sample_inference",
            evaluation_metrics=["p_value", "effect_size_abs"],
        ),
        prep_script=(
            "from rda.runtime import *\n"
            "df = load_raw_dataframe()\n"
            "df = deduplicate_rows(df)\n"
            "df = drop_columns(df, ['user_id'], op='drop_column')\n"
            "df = normalize_string_columns(df, ['variant'], case='lower')\n"
            "save_prepared_dataframe(df)\n"
        ),
        analysis_script=(
            "from rda.runtime import load_prepared_data, run_srm_check, run_continuous_ab_tests\n"
            "df = load_prepared_data()['prepared']\n"
            "run_srm_check(df, 'variant', step_id='s_ab')\n"
            "run_continuous_ab_tests(df, 'variant', 'revenue_usd', 'control', 'treatment', n_boot=200, random_state=42, step_id='s_ab')\n"
        ),
        report_builder=lambda m: {
            "title": "A/B Pricing Report",
            "overall_verdict": "inconclusive",
            "executive_summary": "Continuous A/B test evaluated with Mann-Whitney U and winsorized sensitivity.",
            "methodology_summary": "SRM check followed by nonparametric and winsorized mean comparison.",
            "claims": [
                {
                    "claim_id": "C1",
                    "statement": "Observed treatment-control revenue difference and Mann-Whitney U p-value reported.",
                    "claim_type": "primary_finding",
                    "support_level": "inconclusive_or_conflicting",
                    "effect_direction": "positive" if m["revenue_usd_abs_diff"].value >= 0 else "negative",
                    "confidence_level": "medium",
                    "evidence_keys": ["revenue_usd_abs_diff", "revenue_usd_mwu_p_value"],
                    "cited_values": {
                        "revenue_usd_abs_diff": m["revenue_usd_abs_diff"].value,
                        "revenue_usd_mwu_p_value": m["revenue_usd_mwu_p_value"].value,
                    },
                }
            ],
            "limitations": ["Heavy-tailed revenue outliers require sensitivity comparison."],
        },
    )
    assert "revenue_usd_mwu_p_value" in ab_out["metrics"]

    # --- 4. Clustering (retail_customer_segments.csv) ---
    seg_df = pd.read_csv(DATASETS_DIR / "retail_customer_segments.csv")
    seg_roles = [
        ColumnRoleAssignment(
            column=str(c),
            role=("identifier" if c == "customer_id" else "predictor_or_covariate"),  # type: ignore[arg-type]
        )
        for c in seg_df.columns
    ]
    seg_sem = [
        SemanticColumnNote(
            column=str(c),
            semantic_role=("id" if c == "customer_id" else "continuous_feature"),  # type: ignore[arg-type]
        )
        for c in seg_df.columns
    ]
    seg_out = _run_full_6stage_adaptive_robust(
        tmp_path=tmp_path,
        run_id="e2e_seg_robust",
        dataset_path=DATASETS_DIR / "retail_customer_segments.csv",
        query="Segment retail customers robustly with scale normalization",
        task_spec=TaskSpec(
            task_type="clustering",
            inference_goal="segmentation_discovery",
            objective="Discover robust retail customer segments.",
            id_columns=["customer_id"],
            column_roles=seg_roles,
            required_deliverables=["cluster_stability_validation"],
            methodological_constraints=["exclude_identifiers"],
        ),
        profile_input=DataProfileInput(
            semantic_annotations=seg_sem,
            structured_anomalies=[
                StructuredAnomaly(
                    column=None,
                    anomaly_type="scale_disparity",
                    severity="warning",
                    recommended_action="scale_features",
                )
            ],
            readiness_status="ready_with_cleaning",
            readiness_summary="Scale features with RobustScaler before KMeans.",
        ),
        plan=AnalysisPlan(
            strategy_summary="RobustScaler + KMeans with Silhouette evaluation.",
            steps=[
                PlanStep(step_id="s_prep", stage_target="stage4_prep", description="Clean & scale", method="RobustScaler"),
                PlanStep(step_id="s_clu", stage_target="stage5_execution", description="KMeans & Silhouette", method="KMeans", depends_on=["s_prep"]),
            ],
            selected_methods=["RobustScaler", "KMeans", "SilhouetteAnalysis"],
            preprocessing_ops=["drop_duplicates", "drop_column", "impute", "scale_features"],
            split_strategy="full_sample_with_bootstrap",
            evaluation_metrics=["silhouette_score"],
        ),
        prep_script=(
            "from sklearn.preprocessing import RobustScaler\n"
            "from rda.runtime import *\n"
            "df = load_raw_dataframe()\n"
            "df = deduplicate_rows(df)\n"
            "df = drop_columns(df, ['customer_id'], op='drop_column')\n"
            "num_cols = [c for c in df.columns]\n"
            "for c in num_cols:\n"
            "    df[c] = df[c].fillna(df[c].median())\n"
            "df[num_cols] = RobustScaler().fit_transform(df[num_cols])\n"
            "record_prep_step('scale_features', columns=num_cols, details={'method': 'robust'})\n"
            "save_prepared_dataframe(df)\n"
        ),
        analysis_script=(
            "from rda.runtime import load_prepared_data, evaluate_kmeans_clustering\n"
            "df = load_prepared_data()['prepared']\n"
            "evaluate_kmeans_clustering(df, k_range=[2, 3, 4], n_bootstrap=5, random_state=42, step_id='s_clu')\n"
        ),
        report_builder=lambda m: {
            "title": "Retail Clustering Report",
            "overall_verdict": "supported",
            "executive_summary": "RobustScaler + KMeans identifies cohesive customer segments.",
            "methodology_summary": "Median imputation, RobustScaler, KMeans k=2..4 silhouette scan.",
            "claims": [
                {
                    "claim_id": "C1",
                    "statement": "Best KMeans silhouette score achieved across k=2..4.",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "positive",
                    "confidence_level": "medium",
                    "evidence_keys": ["silhouette_score"],
                    "cited_values": {"silhouette_score": m["silhouette_score"].value},
                }
            ],
            "limitations": ["Unsupervised segmentation depends on distance metric."],
        },
    )
    assert seg_out["metrics"]["silhouette_score"] > 0.20
