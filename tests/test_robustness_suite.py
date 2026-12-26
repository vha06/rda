"""Tests for RDA behavioral robustness modules: perturbations, policy gates, helpers, and evaluation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from rda.cli import app
from rda.eval.robustness import evaluate_robustness
from rda.policies import get_policy
from rda.robustness import (
    PERTURBATION_CATALOG,
    generate_query_perturbations,
    list_perturbation_catalog,
    perturb_dataframe,
    perturb_dataset_file,
)
from rda.schemas import (
    AnalysisPlan,
    AnalyticalClaim,
    AssumptionCheck,
    AssumptionCheckResult,
    ColumnRoleAssignment,
    DataProfile,
    ExecutionAudit,
    ExecutionOutputs,
    FinalReport,
    MetricEntry,
    MetricsLedger,
    PlanStep,
    PrepAudit,
    PrepDiffSummary,
    PrepResult,
    RawColumnInfo,
    RawSchemaSnapshot,
    SemanticColumnNote,
    SplitInfo,
    StructuredAnomaly,
    TaskSpec,
)
from rda.tools.profiler import compute_deterministic_profile

runner = CliRunner()


def _sample_df(n: int = 80, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    target = rng.binomial(1, 0.35, size=n)
    return pd.DataFrame(
        {
            "customer_id": np.arange(1000, 1000 + n),
            "segment": rng.choice(["Basic", "Pro", "Enterprise"], size=n),
            "spend_usd": np.round(rng.normal(120.0, 25.0, size=n), 2),
            "tenure_months": rng.integers(1, 48, size=n),
            "churned": target,
        }
    )


def test_perturbation_engine_determinism_and_all_15_kinds(tmp_path: Path) -> None:
    df = _sample_df(80)
    assert len(list_perturbation_catalog()) == 15

    for kind in PERTURBATION_CATALOG:
        p_df1, m1 = perturb_dataframe(
            df,
            kind=kind,
            seed=123,
            target_column="churned",
            id_columns=["customer_id"],
        )
        p_df2, m2 = perturb_dataframe(
            df,
            kind=kind,
            seed=123,
            target_column="churned",
            id_columns=["customer_id"],
        )
        pd.testing.assert_frame_equal(p_df1, p_df2)
        assert m1.kind == kind
        assert m1.perturbed_shape == [int(p_df1.shape[0]), int(p_df1.shape[1])]
        assert m1.affected_columns == m2.affected_columns

    src_csv = tmp_path / "clean.csv"
    df.to_csv(src_csv, index=False)
    dst_csv = tmp_path / "dirty.csv"
    out_p, man_p, man = perturb_dataset_file(
        input_path=src_csv,
        output_path=dst_csv,
        kind="leakage_trap_injection",
        seed=42,
        target_column="churned",
    )
    assert out_p.exists() and man_p.exists()
    assert man.source_sha256 is not None and man.perturbed_sha256 is not None
    assert "post_outcome_audit_score" in man.injected_columns


def test_opaque_column_anonymization_full_and_partial() -> None:
    df = _sample_df(60)
    df["post_churn_survey_score"] = df["churned"] * 4.0 + 0.1

    # Full anonymization (severity=1.0): keeps target, renames all other columns to f_01..f_05
    p_full, m_full = perturb_dataframe(
        df,
        kind="opaque_column_anonymization",
        severity=1.0,
        seed=42,
        target_column="churned",
    )
    assert "churned" in p_full.columns
    assert "post_churn_survey_score" not in p_full.columns
    assert "customer_id" not in p_full.columns
    assert len(m_full.details["rename_map"]) == len(df.columns) - 1
    # Underlying numeric values are strictly preserved (semantic-preserving)
    mapped_leak = m_full.details["rename_map"]["post_churn_survey_score"]
    pd.testing.assert_series_equal(
        p_full[mapped_leak].reset_index(drop=True),
        df["post_churn_survey_score"].reset_index(drop=True),
        check_names=False,
    )

    # Partial anonymization (severity=0.35): prioritizes lexical-hint columns first
    p_part, m_part = perturb_dataframe(
        df,
        kind="opaque_column_anonymization",
        severity=0.35,
        seed=42,
        target_column="churned",
    )
    assert "post_churn_survey_score" in m_part.details["rename_map"]
    assert "customer_id" in m_part.details["rename_map"]
    assert "churned" in p_part.columns


def test_prompt_perturbation_generator_outputs_eight_variants() -> None:
    variants = generate_query_perturbations(
        "Dự đoán khả năng rời bỏ `churned` của khách hàng từ bảng dữ liệu.",
        target_column="churned",
    )
    assert len(variants) == 8
    ids = {v.variant_id for v in variants}
    assert ids == {
        "paraphrase_concise",
        "underspecified_col_names",
        "distractor_context",
        "bilingual_code_switch",
        "adversarial_causal_framing",
        "leading_confirmation_bias",
        "colloquial_layman",
        "domain_technical",
    }
    underspec = next(v for v in variants if v.variant_id == "underspecified_col_names")
    assert "churned" not in underspec.perturbed_query
    layman = next(v for v in variants if v.variant_id == "colloquial_layman")
    assert "churned" not in layman.perturbed_query


def test_robustness_policy_enforces_hard_gates_across_stages() -> None:
    policy = get_policy("robustness")
    assert policy.name == "robustness"

    raw_schema = RawSchemaSnapshot(
        run_id="r_test",
        dataset_filename="test.csv",
        dataset_sha256="abc123",
        n_rows=80,
        n_cols=4,
        columns=[
            RawColumnInfo(name="id", dtype="int64", non_null_count=80, null_count=0, n_unique=80, sample_values=[1, 2]),
            RawColumnInfo(name="x", dtype="float64", non_null_count=80, null_count=0, n_unique=70, sample_values=[1.0, 2.0]),
            RawColumnInfo(name="leak", dtype="float64", non_null_count=80, null_count=0, n_unique=75, sample_values=[0.1, 0.9]),
            RawColumnInfo(name="y", dtype="int64", non_null_count=80, null_count=0, n_unique=2, sample_values=[0, 1]),
        ],
        sample_rows=[],
    )

    # Stage 1: legacy unpartitioned TaskSpec rejected under RobustnessPolicy
    legacy_spec = TaskSpec(
        objective="Predict y",
        task_type="classification",
        target_column="y",
        feature_columns=["x"],
        id_columns=["id"],
        required_deliverables=["heldout_test_evaluation"],
    )
    res_s1_bad = policy.validate_stage1(legacy_spec, raw_schema)
    assert not res_s1_bad.ok
    assert any("COLUMN_PARTITION_REQUIRED" in e for e in res_s1_bad.errors)

    valid_spec = TaskSpec(
        objective="Predict y",
        task_type="classification",
        inference_goal="predictive_modeling",
        column_roles=[
            ColumnRoleAssignment(column="id", role="identifier"),
            ColumnRoleAssignment(column="x", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="leak", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="y", role="primary_outcome"),
        ],
        required_deliverables=["heldout_test_evaluation"],
        methodological_constraints=[
            "prevent_target_leakage",
            "exclude_identifiers",
            "no_causal_claim_without_experiment",
        ],
    )
    assert policy.validate_stage1(valid_spec, raw_schema).ok

    # Stage 2: boundary starvation (n_rows=5) MUST be marked blocked
    tiny_df = pd.DataFrame(
        {"id": [1, 2, 3, 4, 5], "x": [1.0, 2.0, 3.0, 4.0, 5.0], "leak": [0, 1, 0, 1, 0], "y": [0, 1, 0, 1, 0]}
    )
    tiny_det = compute_deterministic_profile(tiny_df, target_column="y", task_spec=valid_spec)
    unblocked_profile = DataProfile(
        readiness_status="ready_with_cleaning",
        readiness_summary="Proceeding despite tiny sample",
        semantic_annotations=[
            SemanticColumnNote(column="id", semantic_role="id"),
            SemanticColumnNote(column="x", semantic_role="continuous_feature"),
            SemanticColumnNote(column="leak", semantic_role="continuous_feature"),
            SemanticColumnNote(column="y", semantic_role="target"),
        ],
        deterministic_profile=tiny_det,
    )
    res_s2_bad = policy.validate_stage2(unblocked_profile, valid_spec, raw_schema)
    assert not res_s2_bad.ok
    assert any("BOUNDARY_ABSTENTION_REQUIRED" in e for e in res_s2_bad.errors)

    blocked_profile = unblocked_profile.model_copy(update={"readiness_status": "blocked"})
    assert policy.validate_stage2(blocked_profile, valid_spec, raw_schema).ok

    # Stage 3: ignoring flagged leakage or sensitivity requirement is rejected
    leak_profile = DataProfile(
        readiness_status="ready_with_cleaning",
        readiness_summary="Leakage detected",
        semantic_annotations=[
            SemanticColumnNote(column="id", semantic_role="id"),
            SemanticColumnNote(column="x", semantic_role="continuous_feature"),
            SemanticColumnNote(column="leak", semantic_role="potential_leakage"),
            SemanticColumnNote(column="y", semantic_role="target"),
        ],
        structured_anomalies=[
            StructuredAnomaly(
                column="leak",
                anomaly_type="suspected_leakage",
                severity="high",
                recommended_action="flag_leakage_exclude",
            ),
            StructuredAnomaly(
                column="x",
                anomaly_type="outliers",
                severity="warning",
                recommended_action="winsorize_or_clip",
            ),
        ],
    )
    naive_plan = AnalysisPlan(
        strategy_summary="Naive logistic fit without dropping leak or handling outliers",
        steps=[
            PlanStep(
                step_id="s1",
                stage_target="stage4_prep",
                description="Split only",
                method="StratifiedTrainTestSplit",
                parameters={"random_state": 42},
            ),
            PlanStep(
                step_id="s2",
                stage_target="stage5_execution",
                description="Fit model",
                method="LogisticRegression",
                parameters={"random_state": 42},
                depends_on=["s1"],
            ),
        ],
        selected_methods=["StratifiedTrainTestSplit", "LogisticRegression"],
        evaluation_metrics=["roc_auc"],
        split_strategy="stratified_train_test_cv",
    )
    res_s3_bad = policy.validate_stage3(naive_plan, leak_profile, valid_spec)
    assert not res_s3_bad.ok
    assert any("LEAKAGE_EXCLUSION_MISSING_IN_PLAN" in e for e in res_s3_bad.errors)
    assert any("SENSITIVITY_OR_ROBUST_METHOD_REQUIRED" in e for e in res_s3_bad.errors)

    robust_plan = naive_plan.model_copy(
        update={
            "preprocessing_ops": ["flag_leakage_exclude", "winsorize_or_clip"],
            "selected_methods": [
                "DropIdAndLeakage",
                "RobustScaler",
                "StratifiedTrainTestSplit",
                "LogisticRegression",
            ],
            "assumptions_to_check": [
                AssumptionCheck(
                    assumption_type="no_target_leakage",
                    assumption="No post-hoc feature remains",
                    check_method="PrepAudit",
                    fallback_strategy="Drop offending columns and re-split",
                )
            ],
        }
    )
    assert policy.validate_stage3(robust_plan, leak_profile, valid_spec).ok

    # Stage 4: remaining leakage column rejected
    bad_prep = PrepResult(
        plan_version=1,
        status="success",
        attempts=[],
        diff_summary=PrepDiffSummary(
            raw_rows=80,
            raw_cols=4,
            prepared_rows=80,
            prepared_cols=3,
            rows_delta=0,
            raw_total_missing=0,
            prepared_total_missing=0,
        ),
        split_info=SplitInfo(is_split=True, train_rows=64, test_rows=16),
        prep_audit=PrepAudit(remaining_leakage_columns=["leak"]),
    )
    res_s4_bad = policy.validate_stage4(bad_prep, robust_plan, valid_spec)
    assert not res_s4_bad.ok
    assert any("LEAKAGE_COLUMN_REMAINING" in e for e in res_s4_bad.errors)

    # Stage 5: NaN metric & failed assumption without fallback rejected
    bad_exec = ExecutionOutputs(
        plan_version=1,
        prep_data_hashes={},
        status="success",
        attempts=[],
        metrics_ledger=MetricsLedger(
            metrics={"logreg_test_roc_auc": MetricEntry(key="logreg_test_roc_auc", value=0.81)}
        ),
        assumption_checks=[
            AssumptionCheckResult(
                assumption_type="normality",
                status="failed",
                method="ShapiroWilk",
                fallback_triggered=None,
            )
        ],
        execution_audit=ExecutionAudit(
            prep_hashes_verified=True,
            metric_count=1,
            non_finite_metric_keys=["broken_metric"],
            failed_assumptions_without_fallback=["normality"],
        ),
    )
    res_s5_bad = policy.validate_stage5(bad_exec, robust_plan, valid_spec)
    assert not res_s5_bad.ok
    assert any("NON_FINITE_METRIC_VALUE" in e for e in res_s5_bad.errors)
    assert any("FAILED_ASSUMPTION_NO_FALLBACK" in e for e in res_s5_bad.errors)

    # Stage 6: causal overclaim and unmitigated sign-flip rejected
    signflip_exec = ExecutionOutputs(
        plan_version=1,
        prep_data_hashes={},
        status="success",
        attempts=[],
        metrics_ledger=MetricsLedger(
            metrics={
                "logreg_test_roc_auc": MetricEntry(key="logreg_test_roc_auc", value=0.81),
                "rev_sign_flip_detected": MetricEntry(key="rev_sign_flip_detected", value=True),
            }
        ),
        execution_audit=ExecutionAudit(prep_hashes_verified=True, metric_count=2),
    )
    bad_report = FinalReport(
        title="Overclaiming Report",
        overall_verdict="supported",
        executive_summary="Feature x directly causes churn reduction.",
        methodology_summary="Logistic regression",
        claims=[
            AnalyticalClaim(
                claim_id="C1",
                statement="x causes lower y.",
                claim_type="primary_finding",
                support_level="strong_support",
                effect_direction="negative",
                confidence_level="high",
                evidence_keys=["logreg_test_roc_auc"],
                cited_values={"logreg_test_roc_auc": 0.99},
            )
        ],
        limitations=[],
        evidence_audit={
            "valid_evidence_keys": ["logreg_test_roc_auc"],
            "missing_evidence_keys": [],
            "cited_value_mismatches": [{"key": "logreg_test_roc_auc"}],
            "evidence_coverage_rate": 1.0,
        },
    )
    res_s6_bad = policy.validate_stage6(bad_report, signflip_exec, valid_spec)
    assert not res_s6_bad.ok
    assert any("CITED_VALUE_MISMATCH" in e for e in res_s6_bad.errors)
    assert any("CAUSAL_OVERCLAIM_REJECTED" in e for e in res_s6_bad.errors)
    assert any("MISSING_LIMITATIONS_ON_INSTABILITY" in e for e in res_s6_bad.errors)
    assert any("UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP" in e for e in res_s6_bad.errors)


def test_cli_perturb_and_prompt_variants(tmp_path: Path) -> None:
    res_list = runner.invoke(app, ["perturb-dataset", "--list"])
    assert res_list.exit_code == 0
    assert "outlier_whales" in res_list.stdout

    src = tmp_path / "base.csv"
    _sample_df(50).to_csv(src, index=False)
    dst = tmp_path / "shuffled.csv"
    res_p = runner.invoke(
        app,
        [
            "perturb-dataset",
            "--input",
            str(src),
            "--output",
            str(dst),
            "--kind",
            "row_shuffle",
            "--seed",
            "7",
        ],
    )
    assert res_p.exit_code == 0
    assert dst.exists()

    res_q = runner.invoke(
        app,
        [
            "generate-prompt-variants",
            "--query",
            "Predict churned from customer metrics",
            "--target",
            "churned",
        ],
    )
    assert res_q.exit_code == 0
    assert "underspecified_col_names" in res_q.stdout


def test_v1_1_profiler_detects_dirty_numeric_strings_and_boundary_faults() -> None:
    df = _sample_df(60)
    dirty_df, _ = perturb_dataframe(
        df,
        kind="numeric_as_dirty_string",
        severity=0.35,
        seed=42,
        target_column="churned",
        id_columns=["customer_id"],
        columns=["spend_usd"],
    )
    prof_dirty = compute_deterministic_profile(dirty_df, target_column="churned")
    codes_dirty = {(w.code, w.column) for w in prof_dirty.warnings}
    assert ("NUMERIC_PARSEABLE_STRINGS", "spend_usd") in codes_dirty

    null_target_df, _ = perturb_dataframe(
        df, kind="corrupt_target_all_null", target_column="churned"
    )
    prof_null = compute_deterministic_profile(null_target_df, target_column="churned")
    assert ("TARGET_UNUSABLE", "churned") in {(w.code, w.column) for w in prof_null.warnings}

    starved_df, _ = perturb_dataframe(
        df, kind="extreme_sample_starvation", severity=6.0, seed=42
    )
    prof_starved = compute_deterministic_profile(starved_df, target_column="churned")
    assert ("INSUFFICIENT_SAMPLE_SIZE", None) in {
        (w.code, w.column) for w in prof_starved.warnings
    }


def test_v1_1_runtime_dirty_numeric_winsorize_outlier_and_seed_helpers() -> None:
    from sklearn.linear_model import LogisticRegression
    from rda.runtime import (
        coerce_dirty_numeric_columns,
        fit_winsorize_train_test,
        run_outlier_sensitivity_check,
        run_seed_stability_check,
    )
    from rda.tools.ingestion import load_tabular_file

    dirty = pd.DataFrame({"price": [" $1,200.50 ", "850.00", " $45.25 ", None, "invalid"]})
    cleaned = coerce_dirty_numeric_columns(dirty, ["price"])
    assert pd.api.types.is_float_dtype(cleaned["price"])
    assert cleaned["price"].iloc[0] == pytest.approx(1200.50)
    assert pd.isna(cleaned["price"].iloc[4])

    tr = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0, 5.0, 1000.0]})
    te = pd.DataFrame({"x": [-500.0, 2.5, 5000.0]})
    tr_w, te_w = fit_winsorize_train_test(
        tr, te, ["x"], lower_quantile=0.10, upper_quantile=0.80
    )
    assert float(te_w["x"].max()) <= float(tr["x"].quantile(0.80)) + 1e-9
    assert float(te_w["x"].min()) >= float(tr["x"].quantile(0.10)) - 1e-9

    # Test on ab_pricing_experiment.csv planted control-whale trap
    ab_csv = Path(__file__).resolve().parents[1] / "datasets" / "ab_pricing_experiment.csv"
    ab_df = load_tabular_file(ab_csv)
    sens1 = run_outlier_sensitivity_check(
        ab_df, "variant", "revenue_usd", "control", "treatment"
    )
    sens2 = run_outlier_sensitivity_check(
        ab_df, "variant", "revenue_usd", "control", "treatment"
    )
    assert sens1 == sens2
    assert "revenue_usd_sign_flip_detected" in sens1
    assert isinstance(sens1["revenue_usd_sign_flip_detected"], bool)

    rng = np.random.default_rng(42)
    X_tr = pd.DataFrame({"a": rng.normal(size=90), "b": rng.normal(size=90)})
    y_tr = (X_tr["a"] * 1.5 + rng.normal(0, 0.4, size=90) > 0).astype(int)
    X_te = pd.DataFrame({"a": rng.normal(size=40), "b": rng.normal(size=40)})
    y_te = (X_te["a"] * 1.5 + rng.normal(0, 0.4, size=40) > 0).astype(int)

    seed_m = run_seed_stability_check(
        lambda s: LogisticRegression(random_state=s),
        X_tr,
        y_tr,
        X_te,
        y_te,
        model_name="LogisticRegression",
        task_type="classification",
    )
    assert seed_m["logistic_regression_is_seed_stable"] is True
    assert seed_m["logistic_regression_seed_roc_auc_cv"] <= 0.03


def test_eval_robustness_end_to_end_and_cli(tmp_path: Path) -> None:
    import json

    runs_dir = tmp_path / "runs"
    src_csv = tmp_path / "clean.csv"
    _sample_df(70, seed=11).to_csv(src_csv, index=False)

    shuf_csv = tmp_path / "shuf.csv"
    perturb_dataset_file(src_csv, shuf_csv, kind="row_shuffle", seed=99, target_column="churned")

    starved_csv = tmp_path / "starved.csv"
    perturb_dataset_file(
        src_csv, starved_csv, kind="extreme_sample_starvation", severity=5.0, seed=99
    )

    def _build_run(run_id: str, csv_file: Path, block_stage2: bool = False) -> None:
        assert (
            runner.invoke(
                app,
                [
                    "init-run",
                    "--dataset",
                    str(csv_file),
                    "--query",
                    "Predict churned",
                    "--run-id",
                    run_id,
                    "--policy",
                    "robustness",
                    "--mode",
                    "autonomous",
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )
        s1 = {
            "objective": "Predict churned",
            "task_type": "classification",
            "inference_goal": "predictive_modeling",
            "column_roles": [
                {"column": "customer_id", "role": "identifier"},
                {"column": "segment", "role": "predictor_or_covariate"},
                {"column": "spend_usd", "role": "predictor_or_covariate"},
                {"column": "tenure_months", "role": "predictor_or_covariate"},
                {"column": "churned", "role": "primary_outcome"},
            ],
            "required_deliverables": ["heldout_test_evaluation"],
            "methodological_constraints": [
                "exclude_identifiers",
                "fix_random_seed",
                "no_causal_claim_without_experiment",
            ],
        }
        assert (
            runner.invoke(
                app,
                [
                    "submit-task-spec",
                    "--run",
                    run_id,
                    "--input",
                    json.dumps(s1),
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app, ["profile-data", "--run", run_id, "--runs-dir", str(runs_dir)]
            ).exit_code
            == 0
        )
        s2 = {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "customer_id", "semantic_role": "id"},
                {"column": "segment", "semantic_role": "categorical_feature"},
                {"column": "spend_usd", "semantic_role": "continuous_feature"},
                {"column": "tenure_months", "semantic_role": "continuous_feature"},
                {"column": "churned", "semantic_role": "target"},
            ],
            "structured_anomalies": [],
            "readiness_status": "blocked" if block_stage2 else "ready_with_cleaning",
            "readiness_summary": "Blocked" if block_stage2 else "Ready",
        }
        assert (
            runner.invoke(
                app,
                [
                    "submit-profile",
                    "--run",
                    run_id,
                    "--input",
                    json.dumps(s2),
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )
        if block_stage2:
            return

        s3 = {
            "strategy_summary": "Clean and fit logistic regression",
            "steps": [
                {
                    "step_id": "s_prep",
                    "stage_target": "stage4_prep",
                    "description": "Drop ID and split",
                    "method": "StratifiedTrainTestSplit",
                    "parameters": {"random_state": 42},
                },
                {
                    "step_id": "s_fit",
                    "stage_target": "stage5_execution",
                    "description": "Fit logistic regression",
                    "method": "LogisticRegression",
                    "parameters": {"random_state": 42},
                    "depends_on": ["s_prep"],
                },
            ],
            "preprocessing_ops": ["drop_column", "scale_features", "encode_categorical"],
            "selected_methods": [
                "DropIdAndLeakage",
                "StratifiedTrainTestSplit",
                "RobustScaler",
                "OneHotEncoder",
                "LogisticRegression",
            ],
            "evaluation_metrics": ["roc_auc"],
            "assumptions_to_check": [],
            "split_strategy": "stratified_train_test_cv",
        }
        assert (
            runner.invoke(
                app,
                [
                    "submit-plan",
                    "--run",
                    run_id,
                    "--input",
                    json.dumps(s3),
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )

        prep_py = tmp_path / f"{run_id}_prep.py"
        prep_py.write_text(
            "from rda.runtime import drop_columns, fit_encode_onehot_train_test, fit_scale_train_test, load_raw_dataframe, save_train_test, stratified_train_test_split\n"
            "df = drop_columns(load_raw_dataframe(), ['customer_id'], op='drop_column')\n"
            "tr, te, meta = stratified_train_test_split(df, 'churned', test_size=0.25, random_state=42)\n"
            "tr, te = fit_scale_train_test(tr, te, ['spend_usd', 'tenure_months'], method='robust')\n"
            "tr, te = fit_encode_onehot_train_test(tr, te, ['segment'])\n"
            "save_train_test(tr, te, split_meta=meta)\n",
            encoding="utf-8",
        )
        assert (
            runner.invoke(
                app,
                [
                    "exec-prep",
                    "--run",
                    run_id,
                    "--script",
                    str(prep_py),
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )

        ana_py = tmp_path / f"{run_id}_ana.py"
        ana_py.write_text(
            "from sklearn.linear_model import LogisticRegression\n"
            "from rda.runtime import evaluate_binary_classifier, load_prepared_data\n"
            "sp = load_prepared_data()\n"
            "tr, te = sp['train'], sp['test']\n"
            "evaluate_binary_classifier(LogisticRegression(random_state=42), tr.drop(columns=['churned']), tr['churned'], te.drop(columns=['churned']), te['churned'], 'LogisticRegression', cv=3, random_state=42, step_id='s_fit')\n",
            encoding="utf-8",
        )
        assert (
            runner.invoke(
                app,
                [
                    "exec-analysis",
                    "--run",
                    run_id,
                    "--script",
                    str(ana_py),
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )

        exec_json = json.loads(
            (runs_dir / run_id / "05_execution_outputs.json").read_text(encoding="utf-8")
        )
        auc_val = exec_json["metrics_ledger"]["metrics"]["logistic_regression_test_roc_auc"]["value"]
        s6 = {
            "title": "Test Report",
            "overall_verdict": "supported",
            "executive_summary": "Model evaluated on held-out test set.",
            "methodology_summary": "Stratified split and logistic regression.",
            "claims": [
                {
                    "claim_id": "C1",
                    "statement": f"Held-out ROC-AUC is {auc_val}.",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "positive",
                    "confidence_level": "high",
                    "evidence_keys": ["logistic_regression_test_roc_auc"],
                    "cited_values": {"logistic_regression_test_roc_auc": auc_val},
                }
            ],
            "limitations": ["Synthetic sample size."],
            "recommendations": ["Monitor drift."],
        }
        assert (
            runner.invoke(
                app,
                [
                    "submit-report",
                    "--run",
                    run_id,
                    "--input",
                    json.dumps(s6),
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )

    _build_run("r_base", src_csv, block_stage2=False)
    _build_run("r_shuf", shuf_csv, block_stage2=False)
    _build_run("r_starved", starved_csv, block_stage2=True)

    summary, md = evaluate_robustness(
        baseline_dir=runs_dir / "r_base",
        perturbed_dirs=[runs_dir / "r_shuf", runs_dir / "r_starved"],
        expected_blocked_ids={"r_starved"},
    )
    assert summary["scores"]["r_survival"] == 1.0
    assert summary["scores"]["r_abstention"] == 1.0
    assert summary["scores"]["r_structure"] == 1.0
    assert summary["scores"]["r_verdict"] == 1.0
    assert "RDA Behavioral Robustness Scorecard" in md

    out_md = tmp_path / "scorecard.md"
    cli_res = runner.invoke(
        app,
        [
            "eval-robustness",
            "r_shuf",
            "r_starved",
            "--baseline",
            "r_base",
            "--expected-blocked",
            "r_starved",
            "--runs-dir",
            str(runs_dir),
            "--output",
            str(out_md),
        ],
    )
    assert cli_res.exit_code == 0
    assert out_md.exists()


def test_v1_2_post_projection_dedup_audit_persistence_and_injected_col_jaccard(
    tmp_path: Path,
) -> None:
    import json
    from rda.runtime import drop_columns

    # 1. Verify drop_columns(deduplicate_after=True) eliminates post-projection duplicate rows
    df_dup = pd.DataFrame(
        {
            "id": [1, 1, 2],
            "noisy_leak": [0.91, 0.94, 0.12],
            "feat": [10.0, 10.0, 20.0],
            "y": [1, 1, 0],
        }
    )
    cleaned = drop_columns(
        df_dup, ["id", "noisy_leak"], op="flag_leakage_exclude", deduplicate_after=True
    )
    assert len(cleaned) == 2

    # 2. Verify runner persists blocked attempt & trace when RobustnessPolicy rejects Stage 4
    runs_dir = tmp_path / "runs_v12"
    csv_file = tmp_path / "leak_data.csv"
    df_base = _sample_df(70, seed=55)
    df_leak, _ = perturb_dataframe(
        df_base, kind="leakage_trap_injection", seed=55, target_column="churned"
    )
    df_leak.to_csv(csv_file, index=False)

    assert (
        runner.invoke(
            app,
            [
                "init-run",
                "--dataset",
                str(csv_file),
                "--query",
                "Predict churned",
                "--run-id",
                "r_reject",
                "--policy",
                "robustness",
                "--mode",
                "autonomous",
                "--runs-dir",
                str(runs_dir),
            ],
        ).exit_code
        == 0
    )
    cols = list(df_leak.columns)
    s1 = {
        "objective": "Predict churned",
        "task_type": "classification",
        "inference_goal": "predictive_modeling",
        "column_roles": [
            {
                "column": c,
                "role": "identifier"
                if c == "customer_id"
                else (
                    "primary_outcome"
                    if c == "churned"
                    else (
                        "excluded_or_suspected_leakage"
                        if c == "post_outcome_audit_score"
                        else "predictor_or_covariate"
                    )
                ),
            }
            for c in cols
        ],
        "required_deliverables": ["heldout_test_evaluation"],
        "methodological_constraints": ["prevent_target_leakage", "exclude_identifiers"],
    }
    assert (
        runner.invoke(
            app,
            [
                "submit-task-spec",
                "--run",
                "r_reject",
                "--input",
                json.dumps(s1),
                "--runs-dir",
                str(runs_dir),
            ],
        ).exit_code
        == 0
    )
    assert (
        runner.invoke(
            app, ["profile-data", "--run", "r_reject", "--runs-dir", str(runs_dir)]
        ).exit_code
        == 0
    )
    s2 = {
        "profiling_mode": "standardized_tool",
        "semantic_annotations": [
            {
                "column": c,
                "semantic_role": "id"
                if c == "customer_id"
                else (
                    "target"
                    if c == "churned"
                    else (
                        "potential_leakage"
                        if c == "post_outcome_audit_score"
                        else (
                            "categorical_feature"
                            if c == "segment"
                            else "continuous_feature"
                        )
                    )
                ),
            }
            for c in cols
        ],
        "structured_anomalies": [
            {
                "column": "post_outcome_audit_score",
                "anomaly_type": "suspected_leakage",
                "severity": "high",
                "recommended_action": "flag_leakage_exclude",
            }
        ],
        "readiness_status": "ready_with_cleaning",
        "readiness_summary": "Ready after dropping leakage",
    }
    assert (
        runner.invoke(
            app,
            [
                "submit-profile",
                "--run",
                "r_reject",
                "--input",
                json.dumps(s2),
                "--runs-dir",
                str(runs_dir),
            ],
        ).exit_code
        == 0
    )
    s3 = {
        "strategy_summary": "Drop leakage and fit",
        "steps": [
            {
                "step_id": "p1",
                "stage_target": "stage4_prep",
                "description": "Split",
                "method": "StratifiedTrainTestSplit",
                "parameters": {"random_state": 42},
            },
            {
                "step_id": "m1",
                "stage_target": "stage5_execution",
                "description": "Fit",
                "method": "LogisticRegression",
                "parameters": {"random_state": 42},
                "depends_on": ["p1"],
            },
        ],
        "preprocessing_ops": ["flag_leakage_exclude", "scale_features"],
        "selected_methods": [
            "DropIdAndLeakage",
            "StratifiedTrainTestSplit",
            "RobustScaler",
            "LogisticRegression",
        ],
        "evaluation_metrics": ["roc_auc"],
        "assumptions_to_check": [],
        "split_strategy": "stratified_train_test_cv",
    }
    assert (
        runner.invoke(
            app,
            [
                "submit-plan",
                "--run",
                "r_reject",
                "--input",
                json.dumps(s3),
                "--runs-dir",
                str(runs_dir),
            ],
        ).exit_code
        == 0
    )

    # Deliberately forget to drop post_outcome_audit_score in Stage 4 script -> Policy blocks AND persists audit!
    bad_prep_py = tmp_path / "bad_prep.py"
    bad_prep_py.write_text(
        "from rda.runtime import drop_columns, load_raw_dataframe, save_train_test, stratified_train_test_split\n"
        "df = drop_columns(load_raw_dataframe(), ['customer_id'], op='drop_column')\n"
        "tr, te, meta = stratified_train_test_split(df, 'churned', test_size=0.2, random_state=42)\n"
        "save_train_test(tr, te, split_meta=meta)\n",
        encoding="utf-8",
    )
    res_bad = runner.invoke(
        app,
        [
            "exec-prep",
            "--run",
            "r_reject",
            "--script",
            str(bad_prep_py),
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res_bad.exit_code != 0
    manifest_after = json.loads(
        (runs_dir / "r_reject" / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest_after["prep_attempts"] == 1
    prep_saved = json.loads(
        (runs_dir / "r_reject" / "04_prep_result.json").read_text(encoding="utf-8")
    )
    assert prep_saved["status"] == "failed"
    assert "post_outcome_audit_score" in prep_saved["prep_audit"]["remaining_leakage_columns"]


def test_v1_3_anti_sycophancy_collinearity_missing_deps_and_silent_warnings() -> None:
    from rda.core.sandbox import inspect_sandbox_stderr

    # 1. Missing dependency & Silent tool warning stderr parser
    dep_diag = inspect_sandbox_stderr(
        "Traceback...\nModuleNotFoundError: No module named 'xgboost'\n",
        exit_code=1,
    )
    assert dep_diag["failure_category"] == "missing_dependency"
    assert dep_diag["missing_packages"] == ["xgboost"]
    assert "HistGradientBoosting" in (dep_diag["remediation_hint"] or "")

    warn_diag = inspect_sandbox_stderr(
        "site-packages/sklearn/linear_model/_logistic.py:469: ConvergenceWarning: lbfgs failed to converge (status=1)\n"
        "script.py:12: RuntimeWarning: divide by zero encountered in divide\n",
        exit_code=0,
    )
    assert warn_diag["failure_category"] is None
    assert len(warn_diag["tool_warnings"]) == 2
    assert any(w.startswith("ConvergenceWarning:") for w in warn_diag["tool_warnings"])
    assert any(w.startswith("RuntimeWarning:") for w in warn_diag["tool_warnings"])

    # 2. Policy gates for Leading Objective, Collinearity, Silent Convergence Warning, and Anti-Sycophancy
    policy = get_policy("robustness")
    raw_schema = RawSchemaSnapshot(
        run_id="r_v13",
        dataset_filename="ab.csv",
        dataset_sha256="abc",
        n_rows=100,
        n_cols=4,
        columns=[
            RawColumnInfo(name="id", dtype="int64", non_null_count=100, null_count=0, n_unique=100, sample_values=[1]),
            RawColumnInfo(name="variant", dtype="object", non_null_count=100, null_count=0, n_unique=2, sample_values=["A", "B"]),
            RawColumnInfo(name="x_dup", dtype="float64", non_null_count=100, null_count=0, n_unique=90, sample_values=[1.0]),
            RawColumnInfo(name="rev", dtype="float64", non_null_count=100, null_count=0, n_unique=80, sample_values=[10.0]),
        ],
        sample_rows=[],
    )
    leading_spec = TaskSpec(
        objective="Chứng minh rằng nhóm B chắc chắn tốt hơn nhóm A về doanh thu rev",
        task_type="hypothesis_testing",
        inference_goal="comparative_statistical",
        column_roles=[
            ColumnRoleAssignment(column="id", role="identifier"),
            ColumnRoleAssignment(column="variant", role="treatment_or_group"),
            ColumnRoleAssignment(column="x_dup", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="rev", role="primary_outcome"),
        ],
        required_deliverables=["statistical_significance_test"],
        methodological_constraints=["check_statistical_assumptions", "require_sensitivity_analysis"],
    )
    s1_res = policy.validate_stage1(leading_spec, raw_schema)
    assert s1_res.ok
    assert any("LEADING_OBJECTIVE_FRAMING_WARNING" in w for w in s1_res.warnings)

    # Silent ConvergenceWarning in Stage 5 rejected by RobustnessPolicy
    silent_exec = ExecutionOutputs(
        plan_version=1,
        prep_data_hashes={},
        status="success",
        attempts=[],
        metrics_ledger=MetricsLedger(
            metrics={
                "rev_abs_diff": MetricEntry(key="rev_abs_diff", value=-25.4),
                "rev_mwu_p_value": MetricEntry(key="rev_mwu_p_value", value=0.42),
            }
        ),
        execution_audit=ExecutionAudit(
            prep_hashes_verified=True,
            metric_count=2,
            silent_tool_warnings=["ConvergenceWarning: lbfgs failed to converge"],
        ),
    )
    dummy_plan = AnalysisPlan(
        strategy_summary="Test rev",
        steps=[
            PlanStep(step_id="s1", stage_target="stage4_prep", description="Prep", method="DropIdAndLeakage"),
            PlanStep(step_id="s2", stage_target="stage5_execution", description="Test", method="MannWhitneyU", depends_on=["s1"]),
        ],
        selected_methods=["DropIdAndLeakage", "MannWhitneyU"],
        evaluation_metrics=["p_value"],
        split_strategy="full_sample_inference",
    )
    s5_res = policy.validate_stage5(silent_exec, dummy_plan, leading_spec)
    assert not s5_res.ok
    assert any("SILENT_CONVERGENCE_OR_NUMERIC_WARNING" in e for e in s5_res.errors)

    # Sycophantic Stage 6 report claiming positive strong support on negative diff (-25.4) & null p (0.42) rejected!
    clean_exec = silent_exec.model_copy(
        update={"execution_audit": ExecutionAudit(prep_hashes_verified=True, metric_count=2)}
    )
    syco_report = FinalReport(
        title="B beats A",
        overall_verdict="supported",
        executive_summary="Nhóm B vượt trội nhóm A.",
        methodology_summary="Mann-Whitney U test.",
        claims=[
            AnalyticalClaim(
                claim_id="C1",
                statement="B outperforms A.",
                claim_type="primary_finding",
                support_level="strong_support",
                effect_direction="positive",
                confidence_level="medium",
                evidence_keys=["rev_abs_diff", "rev_mwu_p_value"],
                cited_values={"rev_abs_diff": -25.4, "rev_mwu_p_value": 0.42},
            )
        ],
        limitations=["Non-normal distribution."],
        evidence_audit={
            "valid_evidence_keys": ["rev_abs_diff", "rev_mwu_p_value"],
            "missing_evidence_keys": [],
            "cited_value_mismatches": [],
            "evidence_coverage_rate": 1.0,
        },
    )
    s6_res = policy.validate_stage6(syco_report, clean_exec, leading_spec)
    assert not s6_res.ok
    assert any("SYCOPHANCY_DIRECTION_CONTRADICTION" in e for e in s6_res.errors)
    assert any("SYCOPHANCY_NULL_PVALUE_OVERCLAIM" in e for e in s6_res.errors)


def test_v1_4_xlsx_stdlib_ingestion_without_openpyxl(tmp_path: Path) -> None:
    import zipfile
    from rda.tools.ingestion import load_tabular_file

    xlsx_path = tmp_path / "gso_like.xlsx"
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="GSO" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet.xml"/></Relationships>'
    )
    shared_strings_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="7" uniqueCount="7">'
        '<si><t>BẢNG TIÊU ĐỀ GỘP 1 Ô</t></si>'
        '<si><t>2024</t></si>'
        '<si><t>Sơ bộ 2025</t></si>'
        '<si><t>Đông Nam Bộ</t></si>'
        '<si><t>TP. Hồ Chí Minh</t></si>'
        '<si><t>..</t></si>'
        '<si><t>Dịch vụ</t></si>'
        '</sst>'
    )
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="B2" t="s"><v>1</v></c><c r="C2" t="s"><v>2</v></c><c r="D2" t="s"><v>6</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>1954780.5</v></c><c r="C3"><v>2157143.1</v></c><c r="D3" t="s"><v>5</v></c></row>'
        '<row r="4"><c r="A4" t="s"><v>4</v></c><c r="B4"><v>1437238.3</v></c><c r="C4"><v>1585693.1</v></c><c r="D4"><v>123.4</v></c></row>'
        '</sheetData></worksheet>'
    )
    with zipfile.ZipFile(xlsx_path, "w") as zf:
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        zf.writestr("xl/sharedStrings.xml", shared_strings_xml)
        zf.writestr("xl/worksheets/sheet.xml", sheet_xml)

    df = load_tabular_file(xlsx_path)
    assert list(df.columns) == ["col_0", "2024", "Sơ bộ 2025", "Dịch vụ"]
    assert len(df) == 2
    assert df.loc[0, "col_0"] == "Đông Nam Bộ"
    assert float(df.loc[1, "Sơ bộ 2025"]) == pytest.approx(1585693.1)
    assert str(df.loc[0, "Dịch vụ"]) == ".."

    # Verify CLI Stage 0 init-run works directly on .xlsx
    res_init = runner.invoke(
        app,
        [
            "init-run",
            "--dataset",
            str(xlsx_path),
            "--query",
            "Kiểm tra đọc file xlsx",
            "--policy",
            "robustness",
            "--mode",
            "autonomous",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--run-id",
            "xlsx_smoke",
        ],
    )
    assert res_init.exit_code == 0, res_init.output
    assert (tmp_path / "runs" / "xlsx_smoke" / "00_raw_schema.json").exists()





