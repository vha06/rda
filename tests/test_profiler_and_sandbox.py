"""Tests for Stage 2 deterministic profiler and isolated SandboxExecutor."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from rda.core.sandbox import SandboxExecutor
from rda.runtime import (
    build_baseline_estimator,
    canonicalize_model_name,
    deduplicate_rows,
    drop_columns,
    evaluate_binary_classifier,
    evaluate_kmeans_clustering,
    evaluate_regressor,
    fit_collapse_rare_categories_train_test,
    fit_encode_onehot_train_test,
    fit_impute_train_test,
    fit_scale_train_test,
    normalize_string_columns,
    random_train_test_split,
    run_binary_ab_tests,
    run_continuous_ab_tests,
    run_permutation_importance,
    run_srm_check,
    run_vif_check,
    stratified_train_test_split,
)
from rda.schemas import (
    AssumptionCheckResult,
    ColumnRoleAssignment,
    PrepStepRecord,
    TaskSpec,
)
from rda.tools.ingestion import load_tabular_file
from rda.tools.profiler import compute_deterministic_profile

CHURN_CSV = Path(__file__).resolve().parents[1] / "datasets" / "ecommerce_churn.csv"


def test_profiler_detects_planted_traps_in_ecommerce_churn() -> None:
    df = load_tabular_file(CHURN_CSV)
    profile = compute_deterministic_profile(df, target_column="churned")

    assert profile.n_rows == 800
    assert profile.n_cols == 9
    assert profile.duplicate_row_count == 12

    warning_codes = {(w.code, w.column) for w in profile.warnings}
    assert ("DUPLICATE_ROWS", None) in warning_codes
    assert ("POSSIBLE_ID_COLUMN", "customer_id") in warning_codes
    assert ("HIGH_MISSINGNESS", "age") in warning_codes
    assert ("HIGH_MISSINGNESS", "days_since_last_login") in warning_codes
    assert ("EXTREME_OUTLIERS", "age") in warning_codes
    assert ("EXTREME_OUTLIERS", "monthly_spend") in warning_codes
    assert ("STRING_WHITESPACE_OR_CASING", "contract_type") in warning_codes
    assert ("CLASS_IMBALANCE", "churned") in warning_codes


def test_sandbox_executor_handles_success_failure_timeout_and_utf8(tmp_path: Path) -> None:
    ok_script = tmp_path / "ok.py"
    ok_script.write_text('print("Xin chào RDA — độ tin cậy")', encoding="utf-8")
    ok_res = SandboxExecutor.run_script(ok_script, cwd=tmp_path, timeout_sec=10)
    assert ok_res.exit_code == 0
    assert not ok_res.timed_out
    assert "Xin chào RDA" in ok_res.stdout

    fail_script = tmp_path / "fail.py"
    fail_script.write_text('raise RuntimeError("boom")', encoding="utf-8")
    fail_res = SandboxExecutor.run_script(fail_script, cwd=tmp_path, timeout_sec=10)
    assert fail_res.exit_code != 0
    assert not fail_res.timed_out
    assert "boom" in fail_res.stderr

    slow_script = tmp_path / "slow.py"
    slow_script.write_text("import time; time.sleep(3)", encoding="utf-8")
    slow_res = SandboxExecutor.run_script(slow_script, cwd=tmp_path, timeout_sec=1)
    assert slow_res.timed_out
    assert slow_res.exit_code == 124


def test_task_aware_profiler_detects_leakage_srm_zero_inflation_and_scale_disparity() -> None:
    rng = np.random.default_rng(42)
    n = 120
    # Extreme SRM: 95 control vs 25 treatment
    groups = ["control"] * 95 + ["treatment"] * 25
    target = rng.normal(loc=50.0, scale=10.0, size=n)
    # Suspected leakage: |r| > 0.95 with target
    leak_feat = target * 2.0 + rng.normal(0.0, 0.2, size=n)
    # Collinear predictors + large scale disparity (small_feat std ~ 0.01 vs big_feat std ~ 500)
    small_feat = rng.normal(loc=0.5, scale=0.01, size=n)
    collinear_a = rng.normal(loc=10.0, scale=500.0, size=n)
    collinear_b = collinear_a * 3.0 + rng.normal(0.0, 1.0, size=n)
    # Zero-inflated continuous metric (>60% zeros, >2 unique values)
    zero_inflated = np.concatenate([np.zeros(80), rng.uniform(5.0, 50.0, size=40)])

    df = pd.DataFrame(
        {
            "row_id": np.arange(1, n + 1),
            "variant": groups,
            "target_val": target,
            "leak_proxy": leak_feat,
            "small_ratio": small_feat,
            "big_amount_a": collinear_a,
            "big_amount_b": collinear_b,
            "zero_spend": zero_inflated,
        }
    )
    spec = TaskSpec(
        objective="Test task-aware profiler checks",
        task_type="regression",
        column_roles=[
            ColumnRoleAssignment(column="row_id", role="identifier"),
            ColumnRoleAssignment(column="variant", role="treatment_or_group"),
            ColumnRoleAssignment(column="target_val", role="primary_outcome"),
            ColumnRoleAssignment(column="leak_proxy", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="small_ratio", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="big_amount_a", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="big_amount_b", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="zero_spend", role="predictor_or_covariate"),
        ],
        target_column="target_val",
        group_columns=["variant"],
        id_columns=["row_id"],
        required_deliverables=["data_quality_audit"],
    )

    profile = compute_deterministic_profile(df, target_column="target_val", task_spec=spec)
    col_map = {c.name: c for c in profile.columns}
    assert col_map["zero_spend"].zero_rate is not None and col_map["zero_spend"].zero_rate >= 0.65
    assert profile.group_balance is not None
    assert profile.group_balance["is_srm_flagged"] is True

    warning_codes = {(w.code, w.column) for w in profile.warnings}
    assert ("ZERO_INFLATION", "zero_spend") in warning_codes
    assert ("SUSPECTED_LEAKAGE_CORRELATION", "leak_proxy") in warning_codes
    assert ("HIGH_MULTICOLLINEARITY", "big_amount_a") in warning_codes
    assert ("SCALE_DISPARITY", None) in warning_codes
    assert ("GROUP_IMBALANCE_SRM", "variant") in warning_codes
    # Declared ID should not trigger POSSIBLE_ID_COLUMN false warning
    assert ("POSSIBLE_ID_COLUMN", "row_id") not in warning_codes


def test_stage4_runtime_helpers_are_deterministic_and_leak_free() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        PrepStepRecord(op="other", columns=["x"])

    df = pd.DataFrame(
        {
            "id": [1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10],
            "leak": [0, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1],
            "cat": ["  Alpha ", "beta", "beta", "ALPHA", None, "gamma", "alpha ", "beta", "alpha", "gamma", "beta"],
            "num": [10.0, 20.0, 20.0, None, 40.0, 50.0, 10.0, 20.0, 30.0, 40.0, 50.0],
            "target": [0, 1, 1, 0, 1, 0, 0, 1, 0, 1, 1],
        }
    )

    def _run_once() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
        d = deduplicate_rows(df)
        d = drop_columns(d, ["id", "leak"], op="flag_leakage_exclude")
        d = normalize_string_columns(d, ["cat"], case="lower")
        tr, te, meta = stratified_train_test_split(d, "target", test_size=0.3, random_state=42)
        tr, te = fit_impute_train_test(tr, te, num_cols=["num"], cat_cols=["cat"])
        tr, te = fit_scale_train_test(tr, te, num_cols=["num"], method="standard")
        tr, te = fit_encode_onehot_train_test(tr, te, cat_cols=["cat"])
        return tr, te, meta

    tr1, te1, meta1 = _run_once()
    tr2, te2, meta2 = _run_once()

    assert len(tr1) + len(te1) == 10  # 1 exact duplicate removed
    assert "id" not in tr1.columns and "leak" not in tr1.columns
    assert list(tr1.columns) == list(te1.columns)
    assert tr1.isna().sum().sum() == 0 and te1.isna().sum().sum() == 0
    pd.testing.assert_frame_equal(tr1, tr2)
    pd.testing.assert_frame_equal(te1, te2)
    assert meta1 == meta2
    assert meta1["random_state"] == 42

    # Explicitly verify train-only fit: extreme test values must NOT shift train imputation/scaling
    train_a = pd.DataFrame({"x": [1.0, 2.0, 3.0, None]})
    test_b = pd.DataFrame({"x": [1000.0, 2000.0, None]})
    tr_imp, te_imp = fit_impute_train_test(train_a, test_b, num_cols=["x"], numeric_strategy="median")
    assert tr_imp["x"].iloc[-1] == pytest.approx(2.0)
    assert te_imp["x"].iloc[-1] == pytest.approx(2.0)

    tr_rand, te_rand, rand_meta = random_train_test_split(deduplicate_rows(df), test_size=0.2, random_state=42)
    assert len(tr_rand) + len(te_rand) == 10
    assert rand_meta["random_state"] == 42


def test_stage5_runtime_analysis_helpers_are_deterministic() -> None:
    import re
    from pydantic import ValidationError
    from sklearn.linear_model import LogisticRegression, Ridge

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        AssumptionCheckResult(
            assumption_type="other",
            status="passed",
            method="CustomCheck",
        )

    rng = np.random.default_rng(42)
    canonical_re = re.compile(r"^[a-z][a-z0-9_]*$")

    # A/B test helpers
    n = 120
    ab_df = pd.DataFrame(
        {
            "variant": ["control"] * 60 + ["treatment"] * 60,
            "converted": np.concatenate([rng.binomial(1, 0.2, 60), rng.binomial(1, 0.4, 60)]),
            "revenue_usd": np.concatenate([rng.exponential(10.0, 60), rng.exponential(20.0, 60)]),
        }
    )
    srm1 = run_srm_check(ab_df, "variant")
    srm2 = run_srm_check(ab_df, "variant")
    assert srm1 == srm2
    assert srm1["n_total"] == 120 and srm1["srm_chi2_p_value"] == 1.0

    bin1 = run_binary_ab_tests(ab_df, "variant", "converted", "control", "treatment")
    bin2 = run_binary_ab_tests(ab_df, "variant", "converted", "control", "treatment")
    assert bin1 == bin2
    assert all(canonical_re.match(k) for k in bin1)

    cont1 = run_continuous_ab_tests(
        ab_df, "variant", "revenue_usd", "control", "treatment", n_boot=300, random_state=42
    )
    cont2 = run_continuous_ab_tests(
        ab_df, "variant", "revenue_usd", "control", "treatment", n_boot=300, random_state=42
    )
    assert cont1 == cont2
    assert "revenue_usd_winsor99_welch_p_value" in cont1
    assert all(canonical_re.match(k) for k in cont1)

    # Classification & Regression helpers
    X = pd.DataFrame({"f1": rng.normal(size=100), "f2": rng.normal(size=100)})
    y_bin = (X["f1"] + rng.normal(0, 0.3, 100) > 0).astype(int)
    y_reg = 2.0 * X["f1"] - X["f2"] + rng.normal(0, 0.2, 100)
    clf_m1 = evaluate_binary_classifier(
        LogisticRegression(random_state=42), X.iloc[:70], y_bin[:70], X.iloc[70:], y_bin[70:], "logreg", cv=3, random_state=42
    )
    clf_m2 = evaluate_binary_classifier(
        LogisticRegression(random_state=42), X.iloc[:70], y_bin[:70], X.iloc[70:], y_bin[70:], "logreg", cv=3, random_state=42
    )
    assert clf_m1 == clf_m2
    assert all(canonical_re.match(k) for k in clf_m1)

    reg_m1 = evaluate_regressor(
        Ridge(), X.iloc[:70], y_reg[:70], X.iloc[70:], y_reg[70:], "ridge", cv=3, random_state=42
    )
    reg_m2 = evaluate_regressor(
        Ridge(), X.iloc[:70], y_reg[:70], X.iloc[70:], y_reg[70:], "ridge", cv=3, random_state=42
    )
    assert reg_m1 == reg_m2
    assert all(canonical_re.match(k) for k in reg_m1)

    # Clustering helper
    X_clu = pd.DataFrame(
        {
            "x": np.concatenate([rng.normal(0, 0.3, 40), rng.normal(5, 0.3, 40)]),
            "y": np.concatenate([rng.normal(0, 0.3, 40), rng.normal(5, 0.3, 40)]),
        }
    )
    clu1 = evaluate_kmeans_clustering(X_clu, k_range=(2, 3, 4), n_bootstrap=5, random_state=42)
    clu2 = evaluate_kmeans_clustering(X_clu, k_range=(2, 3, 4), n_bootstrap=5, random_state=42)
    assert clu1 == clu2
    assert clu1["optimal_k"] == 2
    assert all(canonical_re.match(k) for k in clu1)


def test_stage5_canonicalize_model_names_and_diagnostics() -> None:
    from sklearn.linear_model import LogisticRegression, Ridge

    assert canonicalize_model_name("logreg") == "logistic_regression"
    assert canonicalize_model_name("LogisticRegression") == "logistic_regression"
    assert canonicalize_model_name("logreg_balanced") == "logistic_regression_balanced"
    assert canonicalize_model_name("RF") == "random_forest"
    assert canonicalize_model_name("gb") == "gradient_boosting"
    assert canonicalize_model_name("HistGradientBoostingClassifier") == "hist_gradient_boosting"
    assert canonicalize_model_name("RidgeRegression") == "ridge"
    assert canonicalize_model_name("custom_mlp_v2") == "custom_mlp_v2"

    rng = np.random.default_rng(42)
    X = pd.DataFrame(
        {
            "signal": rng.normal(size=120),
            "noise": rng.normal(size=120),
        }
    )
    X["collinear"] = X["signal"] * 2.0 + rng.normal(0, 0.05, size=120)
    y_bin = (X["signal"] + rng.normal(0, 0.25, size=120) > 0).astype(int)
    y_reg = 3.0 * X["signal"] + rng.normal(0, 0.2, size=120)

    m_alias = evaluate_binary_classifier(
        LogisticRegression(random_state=42),
        X.iloc[:80],
        y_bin[:80],
        X.iloc[80:],
        y_bin[80:],
        "logreg",
        cv=3,
        random_state=42,
    )
    m_camel = evaluate_binary_classifier(
        LogisticRegression(random_state=42),
        X.iloc[:80],
        y_bin[:80],
        X.iloc[80:],
        y_bin[80:],
        "LogisticRegression",
        cv=3,
        random_state=42,
    )
    m_canon = evaluate_binary_classifier(
        LogisticRegression(random_state=42),
        X.iloc[:80],
        y_bin[:80],
        X.iloc[80:],
        y_bin[80:],
        "logistic_regression",
        cv=3,
        random_state=42,
    )
    assert m_alias == m_camel == m_canon
    assert "logistic_regression_test_roc_auc" in m_alias

    r_camel = evaluate_regressor(
        Ridge(), X.iloc[:80], y_reg[:80], X.iloc[80:], y_reg[80:], "RidgeRegression", cv=3, random_state=42
    )
    r_canon = evaluate_regressor(
        Ridge(), X.iloc[:80], y_reg[:80], X.iloc[80:], y_reg[80:], "ridge", cv=3, random_state=42
    )
    assert r_camel == r_canon
    assert "ridge_test_rmse" in r_camel

    vif_fail = run_vif_check(X, threshold=10.0)
    vif_fail_2 = run_vif_check(X, threshold=10.0)
    assert vif_fail == vif_fail_2
    assert vif_fail["max_vif"] > 10.0
    assert set(vif_fail["exceeds_threshold"]) == {"signal", "collinear"}

    vif_pass = run_vif_check(X[["signal", "noise"]], threshold=10.0)
    assert vif_pass["max_vif"] < 2.0
    assert vif_pass["exceeds_threshold"] == []

    clf = LogisticRegression(random_state=42).fit(X[["signal", "noise"]].iloc[:80], y_bin[:80])
    pi1 = run_permutation_importance(
        clf, X[["signal", "noise"]].iloc[80:], y_bin[80:], scoring="roc_auc", n_repeats=5, top_k=2, random_state=42
    )
    pi2 = run_permutation_importance(
        clf, X[["signal", "noise"]].iloc[80:], y_bin[80:], scoring="roc_auc", n_repeats=5, top_k=2, random_state=42
    )
    assert pi1 == pi2
    assert pi1["top1_feature_name"] == "signal"
    assert "top1_perm_importance" in pi1 and "top2_perm_importance" in pi1


def test_collapse_rare_categories_and_baseline_estimators() -> None:
    # Deterministic train-only rare category collapsing with alphabetical tie-breaking and NaN preservation
    tr = pd.DataFrame({"c": ["b", "b", "a", "a", "z", "y", None]})
    te = pd.DataFrame({"c": ["a", "z", "unseen_only_in_test", "unseen_only_in_test", "unseen_only_in_test", None]})
    tr_out, te_out = fit_collapse_rare_categories_train_test(tr, te, ["c"], top_k=2, other_label="other")
    # 'a' and 'b' tie at count=2; 'y' and 'z' have count=1 -> keep 'a','b'
    assert tr_out["c"].iloc[:4].tolist() == ["b", "b", "a", "a"]
    assert tr_out["c"].iloc[4:6].tolist() == ["other", "other"]
    assert pd.isna(tr_out["c"].iloc[6])
    # Test label frequent ONLY in test must still map to 'other' (train-only fit)
    assert te_out["c"].iloc[0] == "a"
    assert te_out["c"].iloc[1:5].tolist() == ["other", "other", "other", "other"]
    assert pd.isna(te_out["c"].iloc[5])

    # All 7 Stage 3 v1.1 supervised baseline models + alias normalization + determinism
    rng = np.random.default_rng(42)
    X = pd.DataFrame({"x1": rng.normal(size=80), "x2": rng.normal(size=80)})
    y_cls = (X["x1"] - 0.5 * X["x2"] > 0).astype(int)
    y_reg = 2.0 * X["x1"] + X["x2"] + rng.normal(0, 0.2, size=80)

    for method_id in (
        "LogisticRegression",
        "RandomForestClassifier",
        "GradientBoostingClassifier",
        "HistGradientBoostingClassifier",
    ):
        e1 = build_baseline_estimator(method_id, task="classification", random_state=42)
        e2 = build_baseline_estimator(method_id, task="classification", random_state=42)
        e1.fit(X.iloc[:60], y_cls[:60])
        e2.fit(X.iloc[:60], y_cls[:60])
        np.testing.assert_array_equal(e1.predict(X.iloc[60:]), e2.predict(X.iloc[60:]))

    for method_id in (
        "RidgeRegression",
        "RandomForestRegressor",
        "HistGradientBoostingRegressor",
    ):
        e1 = build_baseline_estimator(method_id, task="regression", random_state=42)
        e2 = build_baseline_estimator(method_id, task="regression", random_state=42)
        e1.fit(X.iloc[:60], y_reg[:60])
        e2.fit(X.iloc[:60], y_reg[:60])
        np.testing.assert_allclose(e1.predict(X.iloc[60:]), e2.predict(X.iloc[60:]))

    assert build_baseline_estimator("logreg", class_weight="balanced").class_weight == "balanced"
    with pytest.raises(ValueError, match="Unsupported baseline estimator"):
        build_baseline_estimator("unknown_magic_model")
