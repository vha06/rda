"""Tests for Stage 2 deterministic profiler and isolated SandboxExecutor."""

from pathlib import Path

import numpy as np
import pandas as pd

from rda.core.sandbox import SandboxExecutor
from rda.schemas import ColumnRoleAssignment, TaskSpec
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
