"""Milestone 3 tests: Layer 3 DependencyGraph, Typed Backtracking, NegativeConstraintMemory & Canonical Split."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from rda.core.state import RunManager
from rda.robustness.recovery import (
    BacktrackingController,
    DependencyGraph,
    NegativeConstraintMemory,
    RecoveryBudget,
)
from rda.runtime import (
    coerce_dirty_numeric_columns,
    deduplicate_rows,
    drop_columns,
    stratified_train_test_split,
)

DATASETS_DIR = Path(__file__).resolve().parents[1] / "datasets"


def test_dependency_graph_four_backtracking_routes_and_run_manager_invalidation(
    tmp_path: Path,
) -> None:
    # Create a RunManager with all stages S0..S6 completed
    run_mgr = RunManager.create(
        run_id="bt_test_01",
        dataset_path=DATASETS_DIR / "ecommerce_churn.csv",
        query="Predict customer churn",
        policy="adaptive_robust",
        execution_mode="autonomous",
        runs_dir=tmp_path,
    )
    for st in (
        "stage1_task",
        "stage2_profile",
        "stage3_plan",
        "stage4_prep",
        "stage5_execution",
        "stage6_report",
    ):
        run_mgr.mark_stage_completed(st)  # type: ignore[arg-type]

    ctrl = BacktrackingController(
        budget=RecoveryBudget(max_local_retries=3, max_replans=2, max_task_backtracks=1)
    )

    # Route 1: Presentation/fidelity error at Stage 6 -> LOCAL_FIX_S6 (keeps S0-S5!)
    d1 = ctrl.handle_fault(
        fault_code="EVIDENCE_FIDELITY_VIOLATION",
        detected_at_stage="stage6_report",
        violated_invariant="INV_S6_EVIDENCE_FIDELITY",
        attempted_signature="report_v1_mismatch",
        message="Cited value disagrees with Stage 5 ledger.",
    )
    assert d1.action == "LOCAL_FIX_S6"
    assert d1.target_stage == "stage6_report"
    assert d1.invalidate_stages == ["stage6_report"]
    assert "stage5_execution" in d1.preserved_stages

    # Route 2: Runtime silent warning at Stage 5 -> LOCAL_RETRY at S5 (keeps S0-S4)
    d2 = ctrl.handle_fault(
        fault_code="SILENT_CONVERGENCE_OR_NUMERIC_WARNING",
        detected_at_stage="stage5_execution",
        violated_invariant="INV_S5_ZERO_CRITICAL_WARNINGS",
        attempted_signature="logreg_max_iter_10_unscaled",
        message="ConvergenceWarning captured via process hook.",
    )
    assert d2.action == "LOCAL_RETRY"
    assert d2.target_stage == "stage5_execution"
    assert d2.invalidate_stages == ["stage5_execution", "stage6_report"]
    assert "stage4_prep" in d2.preserved_stages

    # Route 3: Sign-flip / missing sensitivity detected at Stage 6 -> REPLAN_STAGE3 (invalidates S4-S6, keeps S0-S2)
    d3 = ctrl.handle_fault(
        fault_code="UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP",
        detected_at_stage="stage6_report",
        violated_invariant="INV_S6_INSTABILITY_DISCLOSURE",
        attempted_signature="plan_v1_no_winsorize",
        message="Sign flip under outlier sensitivity; replan Stage 3.",
    )
    assert d3.action == "REPLAN_STAGE3"
    assert d3.target_stage == "stage3_plan"
    assert d3.invalidate_stages == ["stage4_prep", "stage5_execution", "stage6_report"]
    assert d3.preserved_stages == ["stage0_ingest", "stage1_task", "stage2_profile", "stage3_plan"]

    ctrl.apply_to_run_manager(run_mgr, d3)
    assert run_mgr.manifest.current_stage == "stage3_plan"
    assert run_mgr.manifest.replan_count == 1
    assert "stage4_prep" not in run_mgr.manifest.completed_stages
    assert "stage2_profile" in run_mgr.manifest.completed_stages

    # Route 4: Wrong target / objective misformulation detected at Stage 6 -> TASK_BACKTRACK_STAGE1 (invalidates S2-S6, keeps ONLY S0 & S1 target)
    d4 = ctrl.handle_fault(
        fault_code="TASK_OBJECTIVE_MISMATCH",
        detected_at_stage="stage6_report",
        violated_invariant="INV_S1_OBJECTIVE_GROUNDING",
        attempted_signature="task_v1_wrong_target",
        message="Stage 6 discovered wrong target column selected in Stage 1.",
    )
    assert d4.action == "TASK_BACKTRACK_STAGE1"
    assert d4.target_stage == "stage1_task"
    assert d4.invalidate_stages == [
        "stage2_profile",
        "stage3_plan",
        "stage4_prep",
        "stage5_execution",
        "stage6_report",
    ]
    assert d4.preserved_stages == ["stage0_ingest", "stage1_task"]

    ctrl.apply_to_run_manager(run_mgr, d4)
    assert run_mgr.manifest.current_stage == "stage1_task"
    assert run_mgr.manifest.task_version == 2
    assert run_mgr.manifest.task_backtrack_count == 1
    assert run_mgr.manifest.completed_stages == ["stage0_ingest", "stage1_task"]
    assert (run_mgr.run_dir / "negative_constraints.json").exists()
    assert (run_mgr.run_dir / "recovery_budget.json").exists()


def test_termination_guarantee_monotonic_pruning_and_budget_escalation() -> None:
    # 1. NegativeConstraintMemory prevents repeating the exact same failed signature
    ctrl = BacktrackingController(
        budget=RecoveryBudget(max_local_retries=2, max_replans=1, max_task_backtracks=1)
    )
    first = ctrl.handle_fault(
        fault_code="SILENT_CONVERGENCE_OR_NUMERIC_WARNING",
        detected_at_stage="stage5_execution",
        violated_invariant="INV_S5_ZERO_CRITICAL_WARNINGS",
        attempted_signature="same_bad_config_v1",
        message="First failure",
    )
    assert first.action == "LOCAL_RETRY"

    repeat = ctrl.handle_fault(
        fault_code="SILENT_CONVERGENCE_OR_NUMERIC_WARNING",
        detected_at_stage="stage5_execution",
        violated_invariant="INV_S5_ZERO_CRITICAL_WARNINGS",
        attempted_signature="same_bad_config_v1",
        message="Repeated identical failure",
    )
    assert repeat.action == "SAFE_ABSTENTION"
    assert repeat.terminated_reason == "REPEAT_PRUNED_ACTION"

    # 2. Local retry exhaustion escalates to REPLAN_STAGE3, then terminates at SAFE_ABSTENTION
    ctrl2 = BacktrackingController(
        budget=RecoveryBudget(max_local_retries=2, max_replans=1, max_task_backtracks=1)
    )
    r1 = ctrl2.handle_fault("RUNTIME_ERR", "stage5_execution", "INV", "sig_1", "err 1")
    r2 = ctrl2.handle_fault("RUNTIME_ERR", "stage5_execution", "INV", "sig_2", "err 2")
    r3 = ctrl2.handle_fault("RUNTIME_ERR", "stage5_execution", "INV", "sig_3", "err 3")  # escalates to S3!
    r4 = ctrl2.handle_fault("RUNTIME_ERR", "stage5_execution", "INV", "sig_4", "err 4")  # budget exhausted!

    assert r1.action == "LOCAL_RETRY"
    assert r2.action == "LOCAL_RETRY"
    assert r3.action == "REPLAN_STAGE3"
    assert r4.action == "SAFE_ABSTENTION"
    assert r4.terminated_reason == "LOCAL_RETRY_BUDGET_EXHAUSTED"

    # 3. Task backtrack budget capped at 1 -> second attempt terminates cleanly
    t1 = ctrl2.handle_fault("WRONG_TARGET_COLUMN", "stage6_report", "INV_S1", "task_a", "wrong target")
    t2 = ctrl2.handle_fault("WRONG_TARGET_COLUMN", "stage6_report", "INV_S1", "task_b", "wrong target again")
    assert t1.action == "TASK_BACKTRACK_STAGE1"
    assert t2.action == "SAFE_ABSTENTION"
    assert t2.terminated_reason == "TASK_BACKTRACK_BUDGET_EXHAUSTED"


def test_canonical_row_order_split_is_invariant_to_row_and_column_shuffle_on_real_churn() -> None:
    """Fixes the 9.2% Test ROC-AUC env_dirty split drift directly on real ecommerce_churn.csv."""
    df_orig = pd.read_csv(DATASETS_DIR / "ecommerce_churn.csv")
    df_orig = deduplicate_rows(df_orig)
    df_orig = drop_columns(df_orig, ["post_churn_survey_score"], op="flag_leakage_exclude")

    # Create a heavily row-shuffled + column-shuffled copy
    rng = np.random.default_rng(999)
    row_perm = rng.permutation(len(df_orig))
    col_perm = list(rng.permutation(list(df_orig.columns)))
    df_shuf = df_orig.iloc[row_perm][col_perm].reset_index(drop=True)

    tr_orig, te_orig, _ = stratified_train_test_split(
        df_orig, target_col="churned", test_size=0.2, random_state=42, canonical_sort=True
    )
    tr_shuf, te_shuf, _ = stratified_train_test_split(
        df_shuf, target_col="churned", test_size=0.2, random_state=42, canonical_sort=True
    )

    # Exact same customer_ids in train and test despite full row + column permutation!
    assert set(tr_orig["customer_id"]) == set(tr_shuf["customer_id"])
    assert set(te_orig["customer_id"]) == set(te_shuf["customer_id"])
    assert list(te_orig["customer_id"]) == list(te_shuf["customer_id"])


def test_coerce_dirty_numeric_columns_preserves_non_standard_missing_as_nan() -> None:
    df = pd.DataFrame(
        {
            "spend": [" $1,250.50 ", "..", "45.2%", "-", "99.0"],
            "other": [1, 2, 3, 4, 5],
        }
    )
    cleaned = coerce_dirty_numeric_columns(df, columns=["spend"])
    assert cleaned["spend"].iloc[0] == 1250.5
    assert pd.isna(cleaned["spend"].iloc[1])  # '..' -> NaN (never silently 0!)
    assert cleaned["spend"].iloc[2] == 45.2
    assert pd.isna(cleaned["spend"].iloc[3])  # '-' -> NaN
    assert cleaned["spend"].iloc[4] == 99.0


def test_negative_constraint_memory_persistence(tmp_path: Path) -> None:
    mem = NegativeConstraintMemory()
    mem.record_failure(
        stage="stage3_plan",
        attempted_signature="LogisticRegression",
        fault_code="UNHANDLED_MULTICOLLINEARITY_FOR_SENSITIVE_MODEL",
        violated_invariant="INV_S3_COLLINEARITY_PROPERTY",
        pruned_actions=["LogisticRegression_without_collinearity_mitigation"],
    )
    out_file = tmp_path / "negative_constraints.json"
    mem.save(out_file)
    reloaded = NegativeConstraintMemory.load(out_file)
    assert reloaded.is_pruned("stage3_plan", "LogisticRegression") is True
    assert "LogisticRegression" in reloaded.pruned_signatures_for("stage3_plan")
    assert DependencyGraph.upstream_stages("stage3_plan") == [
        "stage0_ingest",
        "stage1_task",
        "stage2_profile",
    ]


def test_live_cli_adaptive_robust_sensors_shield_and_backtrack(tmp_path: Path) -> None:
    """Verifies Layer 1-2-3 live inside real `rda` CLI commands (init-run, profile-data, submit-plan, backtrack)."""
    import json
    from typer.testing import CliRunner
    from rda.cli import app

    runner = CliRunner()
    run_id = "cli_robust_live_01"

    # 1. Stage 0: init-run with --policy adaptive_robust auto-creates 00_env_capabilities.json
    r0 = runner.invoke(
        app,
        [
            "init-run",
            "--dataset",
            str(DATASETS_DIR / "ecommerce_churn.csv"),
            "--query",
            "Predict customer churn",
            "--run-id",
            run_id,
            "--policy",
            "adaptive_robust",
            "--mode",
            "autonomous",
            "--runs-dir",
            str(tmp_path),
        ],
    )
    assert r0.exit_code == 0, r0.output
    run_dir = tmp_path / run_id
    assert (run_dir / "00_env_capabilities.json").exists()

    # 2. Stage 1: submit-task-spec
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
    ts_payload = {
        "task_type": "classification",
        "inference_goal": "predictive_modeling",
        "objective": "Predict customer churn without leakage.",
        "target_column": "churned",
        "id_columns": ["customer_id"],
        "column_roles": [{"column": c, "role": r1} for c, r1, _ in cls_cols],
        "required_deliverables": ["heldout_test_evaluation"],
        "methodological_constraints": ["exclude_identifiers"],
    }
    r1 = runner.invoke(
        app,
        [
            "submit-task-spec",
            "--run",
            run_id,
            "--input",
            json.dumps(ts_payload),
            "--runs-dir",
            str(tmp_path),
        ],
    )
    assert r1.exit_code == 0, r1.output

    # 3. Stage 2: profile-data auto-runs DataViabilitySensor + RiskTierClassifier
    r2_prof = runner.invoke(
        app, ["profile-data", "--run", run_id, "--runs-dir", str(tmp_path)]
    )
    assert r2_prof.exit_code == 0, r2_prof.output
    assert (run_dir / "02_viability_risk.json").exists()
    assert (run_dir / "02_viability_report.json").exists()
    risk_json = json.loads((run_dir / "02_viability_risk.json").read_text(encoding="utf-8"))
    assert risk_json["tier"] == "DEGRADED_ADAPTIVE"
    assert "struct" in risk_json["elevated_axes"]

    prof_payload = {
        "semantic_annotations": [{"column": c, "semantic_role": r2} for c, _, r2 in cls_cols],
        "structured_anomalies": [
            {
                "column": "post_churn_survey_score",
                "anomaly_type": "suspected_leakage",
                "severity": "high",
                "recommended_action": "flag_leakage_exclude",
            }
        ],
        "readiness_status": "ready_with_cleaning",
        "readiness_summary": "Exclude post_churn_survey_score.",
    }
    r2_sub = runner.invoke(
        app,
        [
            "submit-profile",
            "--run",
            run_id,
            "--input",
            json.dumps(prof_payload),
            "--runs-dir",
            str(tmp_path),
        ],
    )
    assert r2_sub.exit_code == 0, r2_sub.output

    # 4. Stage 3: submit-plan persists 03_admissibility_contract.json
    plan_payload = {
        "strategy_summary": "Leak-free split + RobustScaler + LogisticRegression.",
        "steps": [
            {
                "step_id": "s1",
                "stage_target": "stage4_prep",
                "description": "Clean & split",
                "method": "StratifiedTrainTestSplit",
            },
            {
                "step_id": "s2",
                "stage_target": "stage5_execution",
                "description": "Fit LogReg",
                "method": "LogisticRegression",
                "depends_on": ["s1"],
            },
        ],
        "selected_methods": ["DropIdAndLeakage", "RobustScaler", "LogisticRegression"],
        "preprocessing_ops": ["flag_leakage_exclude", "scale_features"],
        "split_strategy": "stratified_train_test_cv",
        "evaluation_metrics": ["roc_auc"],
    }
    r3 = runner.invoke(
        app,
        [
            "submit-plan",
            "--run",
            run_id,
            "--input",
            json.dumps(plan_payload),
            "--runs-dir",
            str(tmp_path),
        ],
    )
    assert r3.exit_code == 0, r3.output
    assert (run_dir / "03_admissibility_contract.json").exists()

    # 5. Live CLI `rda backtrack` (S6 -> S3) records pruned signature in negative_constraints.json
    pruned_sig = "DropIdAndLeakage|LogisticRegression|RobustScaler"
    r_bt1 = runner.invoke(
        app,
        [
            "backtrack",
            "--run",
            run_id,
            "--fault-code",
            "UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP",
            "--from-stage",
            "stage6_report",
            "--signature",
            pruned_sig,
            "--message",
            "Sign flip detected; prune previous method set.",
            "--runs-dir",
            str(tmp_path),
            "--json-out",
        ],
    )
    assert r_bt1.exit_code == 0, r_bt1.output
    bt1_data = json.loads(r_bt1.stdout)
    assert bt1_data["action"] == "REPLAN_STAGE3"
    assert (run_dir / "negative_constraints.json").exists()

    # 6. Trying to replan with the EXACT pruned method combination is rejected by ActionSpaceShield!
    trig_payload = {
        "source_stage": "stage6_report",
        "reason_category": "assumption_violation",
        "evidence_summary": "Testing monotonic pruning rejection after Stage 6 backtrack.",
    }
    r_replan_bad = runner.invoke(
        app,
        [
            "replan",
            "--run",
            run_id,
            "--trigger",
            json.dumps(trig_payload),
            "--input",
            json.dumps(plan_payload),
            "--runs-dir",
            str(tmp_path),
        ],
    )
    assert r_replan_bad.exit_code != 0
    assert "REPEAT_PRUNED_ACTION" in r_replan_bad.output

    # 7. Live CLI `rda backtrack` (S6 -> S1) invalidates S2-S6 and increments task_version
    r_bt2 = runner.invoke(
        app,
        [
            "backtrack",
            "--run",
            run_id,
            "--fault-code",
            "TASK_OBJECTIVE_MISMATCH",
            "--from-stage",
            "stage6_report",
            "--signature",
            "task_v1_wrong_goal",
            "--message",
            "Re-formulate task at Stage 1.",
            "--runs-dir",
            str(tmp_path),
            "--json-out",
        ],
    )
    assert r_bt2.exit_code == 0, r_bt2.output
    bt2_data = json.loads(r_bt2.stdout)
    assert bt2_data["action"] == "TASK_BACKTRACK_STAGE1"
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["task_version"] == 2
    assert manifest["task_backtrack_count"] == 1
    assert manifest["completed_stages"] == ["stage0_ingest", "stage1_task"]
