"""Tests for Stage 2 deterministic profiler and isolated SandboxExecutor."""

from pathlib import Path

from rda.core.sandbox import SandboxExecutor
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
