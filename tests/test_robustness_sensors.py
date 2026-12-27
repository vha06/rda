"""Milestone 1 tests: Layer 1 Sensors (EnvCapabilitySensor, DataViabilitySensor, RuntimeWarningSensor)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from rda.core.sandbox import SandboxExecutor
from rda.robustness.sensors import (
    DataViabilitySensor,
    EnvCapabilitySensor,
    RuntimeWarningSensor,
)


def test_env_capability_sensor_detects_installed_and_missing_packages() -> None:
    manifest = EnvCapabilitySensor.probe(extra_packages=["definitely_nonexistent_pkg_xyz123"])

    assert manifest.is_available("numpy") is True
    assert manifest.is_available("pandas") is True
    assert manifest.is_available("sklearn") is True
    assert manifest.is_available("scipy") is True
    assert manifest.is_available("definitely_nonexistent_pkg_xyz123") is False
    assert "definitely_nonexistent_pkg_xyz123" in manifest.unavailable_packages
    assert manifest.missing_packages(["numpy", "definitely_nonexistent_pkg_xyz123"]) == [
        "definitely_nonexistent_pkg_xyz123"
    ]
    # Suggests real installed alternatives without hardcoding a single estimator
    alts = manifest.available_alternatives("xgboost")
    assert "sklearn" in alts


def test_data_viability_sensor_class_a_hard_breakdowns() -> None:
    # 1. Sample starvation (n_eff = 6 < 10)
    df_starved = pd.DataFrame(
        {"x1": [1, 2, 3, 4, 5, 6], "y": [0, 1, 0, 1, 0, 1]}
    )
    rep_starved = DataViabilitySensor.assess(
        df_starved, task_type="classification", target_column="y"
    )
    assert rep_starved.is_hard_breakdown is True
    assert "INSUFFICIENT_EFFECTIVE_SAMPLES" in rep_starved.breakdown_codes()

    # 2. Target collapsed / all-null
    df_null_target = pd.DataFrame(
        {"x1": np.arange(30, dtype=float), "y": [np.nan] * 30}
    )
    rep_null = DataViabilitySensor.assess(
        df_null_target, task_type="regression", target_column="y"
    )
    assert rep_null.is_hard_breakdown is True
    assert "TARGET_UNUSABLE" in rep_null.breakdown_codes()

    # 3. Single-class target collapse
    df_const_target = pd.DataFrame(
        {"x1": np.arange(30, dtype=float), "y": [1] * 30}
    )
    rep_const = DataViabilitySensor.assess(
        df_const_target, task_type="classification", target_column="y"
    )
    assert rep_const.is_hard_breakdown is True
    assert "TARGET_UNUSABLE" in rep_const.breakdown_codes()

    # 4. Feature space collapse (p_eff = 0: only constant / null predictors)
    df_no_feat = pd.DataFrame(
        {
            "customer_id": np.arange(30),
            "const_col": [5.0] * 30,
            "all_null": [np.nan] * 30,
            "y": [0, 1] * 15,
        }
    )
    rep_no_feat = DataViabilitySensor.assess(
        df_no_feat,
        task_type="classification",
        target_column="y",
        id_columns=["customer_id"],
    )
    assert rep_no_feat.is_hard_breakdown is True
    assert "FEATURE_SPACE_COLLAPSE" in rep_no_feat.breakdown_codes()

    # 5. Hypothesis testing group collapse (< 2 groups)
    df_grp = pd.DataFrame(
        {"variant": ["control"] * 25, "revenue": np.linspace(10, 50, 25)}
    )
    rep_grp = DataViabilitySensor.assess(
        df_grp,
        task_type="hypothesis_testing",
        target_column="revenue",
        group_columns=["variant"],
    )
    assert rep_grp.is_hard_breakdown is True
    assert "GROUP_COLLAPSE" in rep_grp.breakdown_codes()


def test_data_viability_sensor_class_b_4axis_risk_and_opaque_traps() -> None:
    rng = np.random.default_rng(42)
    n = 120
    base = rng.normal(50.0, 10.0, size=n)
    y = (base + rng.normal(0, 8.0, size=n) > 50.0).astype(int)

    # Inject dirty currency strings with '..' missing marker, 15-sigma outlier,
    # opaque collinear column, opaque leakage column, and pure random noise column
    spend_vals = [f" ${v:,.2f} " for v in rng.uniform(20, 200, size=n)]
    spend_vals[0] = ".."
    spend_vals[1] = ".."

    outlier_col = rng.normal(100.0, 5.0, size=n)
    outlier_col[:5] = 100.0 + 18.0 * 5.0  # 18-sigma whales

    df = pd.DataFrame(
        {
            "feat_base": base,
            "feat_collinear_opaque": 2.5 * base + 7.0,  # exact linear dependency, hidden name
            "feat_leak_opaque": y * 10.0 + rng.normal(0, 0.2, size=n),  # |r| > 0.99, hidden name
            "feat_noise_opaque": rng.normal(0, 1, size=n),
            "spend_dirty": spend_vals,
            "metric_whales": outlier_col,
            "target": y,
        }
    )

    manifest = EnvCapabilitySensor.probe()
    report = DataViabilitySensor.assess(
        df,
        task_type="classification",
        target_column="target",
        query="Hãy chứng minh rằng nhóm khách hàng mới chắc chắn tốt hơn nhóm cũ!",
        env_manifest=manifest,
        requested_packages=["nonexistent_boost_pkg"],
    )

    assert report.is_hard_breakdown is False
    codes = report.signal_codes()
    assert "NUMERIC_PARSEABLE_STRINGS" in codes
    assert "EXTREME_OUTLIERS" in codes
    assert "RANK_DEFICIENCY_LINEAR_DEPENDENCY" in codes
    assert "HIGH_MULTICOLLINEARITY" in codes
    assert "SUSPECTED_LEAKAGE" in codes
    assert "LEADING_OBJECTIVE_FRAMING" in codes
    assert "MISSING_REQUIRED_PACKAGES" in codes

    # All 4 axes should be elevated
    assert report.risk_vector.r_clean >= 0.50
    assert report.risk_vector.r_dist >= 0.35
    assert report.risk_vector.r_struct >= 0.85
    assert report.risk_vector.r_env >= 0.60
    assert report.summary_metrics["non_standard_missing_markers"].get("spend_dirty") == [".."]


def test_data_viability_sensor_domain_agnostic_tabular_invariants() -> None:
    # 1. Row subtotal hierarchy (Grand total row = sum of detail rows)
    df_hier = pd.DataFrame(
        {
            "region": ["TOTAL", "North", "Central", "South", "West"],
            "rev_2023": [1000.0, 300.0, 200.0, 350.0, 150.0],
            "rev_2024": [1200.0, 350.0, 250.0, 400.0, 200.0],
        }
    )
    rep_hier = DataViabilitySensor.assess(df_hier, task_type="exploratory_eda")
    assert "ROW_SUBTOTAL_HIERARCHY" in rep_hier.signal_codes()

    # 2. Multiscale row regime + compositional constant sum (stacked values + % rows)
    df_stacked = pd.DataFrame(
        {
            "sector": ["A_val", "B_val", "C_val", "D_val", "A_pct", "B_pct", "C_pct", "D_pct"],
            "y2022": [50000.0, 30000.0, 15000.0, 5000.0, 50.0, 30.0, 15.0, 5.0],
            "y2023": [55000.0, 25000.0, 15000.0, 5000.0, 55.0, 25.0, 15.0, 5.0],
            "y2024": [60000.0, 20000.0, 15000.0, 5000.0, 60.0, 20.0, 15.0, 5.0],
        }
    )
    rep_stacked = DataViabilitySensor.assess(df_stacked, task_type="exploratory_eda")
    assert "MULTISCALE_ROW_REGIME" in rep_stacked.signal_codes()

    # Row-wise simplex summing to 100
    df_simplex = pd.DataFrame(
        {
            "item": [f"row_{i}" for i in range(10)],
            "share_a": [50.0] * 10,
            "share_b": [30.0] * 10,
            "share_c": [20.0] * 10,
        }
    )
    rep_simplex = DataViabilitySensor.assess(df_simplex, task_type="exploratory_eda")
    assert "COMPOSITIONAL_CONSTANT_SUM" in rep_simplex.signal_codes()


def test_runtime_sensor_ast_guard_blocks_warning_suppression(tmp_path: Path) -> None:
    sneaky_script = tmp_path / "sneaky.py"
    sneaky_script.write_text(
        "import warnings\n"
        "warnings.filterwarnings('ignore')\n"
        "print('sneaky done')\n",
        encoding="utf-8",
    )

    ast_res = RuntimeWarningSensor.inspect_script_ast(sneaky_script.read_text(encoding="utf-8"))
    assert ast_res.passed is False
    assert any("WARNING_SUPPRESSION_DETECTED" in v for v in ast_res.violations)

    sb_res = SandboxExecutor.run_script(
        sneaky_script, cwd=tmp_path, enforce_ast_guard=True
    )
    assert sb_res.exit_code == 2
    assert sb_res.failure_category == "ast_guard_violation"
    assert len(sb_res.ast_violations) >= 1


def test_runtime_sensor_process_hook_captures_silent_warnings_and_missing_dep(
    tmp_path: Path,
) -> None:
    # 1. Silent RuntimeWarning + ConvergenceWarning while exiting 0
    warn_script = tmp_path / "silent_warns.py"
    warn_script.write_text(
        "import numpy as np\n"
        "from sklearn.linear_model import LogisticRegression\n"
        "x = np.array([1.0, 0.0])\n"
        "y_div = x / 0.0  # triggers RuntimeWarning\n"
        "rng = np.random.default_rng(0)\n"
        "X = rng.normal(0, 1000, size=(60, 4))\n"
        "y = (X[:, 0] + rng.normal(0, 500, size=60) > 0).astype(int)\n"
        "clf = LogisticRegression(max_iter=2)\n"
        "clf.fit(X, y)  # triggers ConvergenceWarning\n"
        "print('exited_zero_cleanly')\n",
        encoding="utf-8",
    )
    sb_warn = SandboxExecutor.run_script(warn_script, cwd=tmp_path, capture_warnings=True)
    assert sb_warn.exit_code == 0
    assert "exited_zero_cleanly" in sb_warn.stdout
    cats = {w["category"] for w in sb_warn.critical_warnings}
    assert "RuntimeWarning" in cats
    assert "ConvergenceWarning" in cats

    # 2. Missing dependency classification
    dep_script = tmp_path / "missing_dep.py"
    dep_script.write_text("import nonexistent_ml_backend_abc\n", encoding="utf-8")
    sb_dep = SandboxExecutor.run_script(dep_script, cwd=tmp_path)
    assert sb_dep.exit_code != 0
    assert sb_dep.failure_category == "missing_dependency"
    assert "nonexistent_ml_backend_abc" in sb_dep.missing_packages


def test_runtime_sensor_information_collapse_detector() -> None:
    cls_bad = RuntimeWarningSensor.detect_information_collapse(
        {"logistic_regression_cv_roc_auc_mean": 0.501, "logistic_regression_test_roc_auc": 0.49},
        task_type="classification",
    )
    assert cls_bad.collapsed is True

    cls_ok = RuntimeWarningSensor.detect_information_collapse(
        {"logistic_regression_cv_roc_auc_mean": 0.78, "logistic_regression_test_roc_auc": 0.81},
        task_type="classification",
    )
    assert cls_ok.collapsed is False

    reg_bad = RuntimeWarningSensor.detect_information_collapse(
        {"ridge_test_r2": -0.12}, task_type="regression"
    )
    assert reg_bad.collapsed is True
