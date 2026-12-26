"""End-to-end integration tests driving all 6 stages via Typer CLI + compare-runs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rda.cli import app

runner = CliRunner()
CHURN_CSV = Path(__file__).resolve().parents[1] / "datasets" / "ecommerce_churn.csv"


def _write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _run_full_pipeline(
    tmp_path: Path,
    runs_dir: Path,
    run_id: str,
    with_retry_and_replan: bool = False,
) -> None:
    work = tmp_path / f"scripts_{run_id}"
    work.mkdir(parents=True, exist_ok=True)

    # Stage 0
    res0 = runner.invoke(
        app,
        [
            "init-run",
            "--dataset",
            str(CHURN_CSV),
            "--query",
            "Predict customer churn without leakage",
            "--run-id",
            run_id,
            "--mode",
            "autonomous",
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res0.exit_code == 0, res0.output

    # Stage 1
    spec_file = _write_json(
        work / "task_spec.json",
        {
            "objective": "Predict customer churn and quantify drivers",
            "task_type": "classification",
            "target_column": "churned",
            "feature_columns": [
                "age",
                "tenure_months",
                "contract_type",
                "monthly_spend",
                "support_tickets",
                "days_since_last_login",
            ],
            "group_columns": ["contract_type"],
            "id_columns": ["customer_id"],
            "initial_hypotheses": ["Monthly contracts exhibit higher churn."],
            "business_constraints": ["Exclude post_churn_survey_score to prevent leakage."],
            "completion_criteria": ["Held-out test ROC-AUC and F1 reported."],
        },
    )
    res1 = runner.invoke(
        app,
        [
            "submit-task-spec",
            "--run",
            run_id,
            "--input",
            str(spec_file),
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res1.exit_code == 0, res1.output

    # Stage 2
    res2a = runner.invoke(
        app,
        ["profile-data", "--run", run_id, "--runs-dir", str(runs_dir)],
    )
    assert res2a.exit_code == 0, res2a.output

    prof_file = _write_json(
        work / "profile.json",
        {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "customer_id", "semantic_role": "id", "notes": "ID only"},
                {"column": "age", "semantic_role": "continuous_feature", "notes": "Customer age"},
                {"column": "tenure_months", "semantic_role": "continuous_feature", "notes": "Account tenure"},
                {"column": "contract_type", "semantic_role": "categorical_feature", "notes": "Contract tier"},
                {"column": "monthly_spend", "semantic_role": "continuous_feature", "notes": "Monthly spend"},
                {"column": "support_tickets", "semantic_role": "continuous_feature", "notes": "Support volume"},
                {"column": "days_since_last_login", "semantic_role": "continuous_feature", "notes": "Recency"},
                {
                    "column": "post_churn_survey_score",
                    "semantic_role": "potential_leakage",
                    "notes": "Post-event target leakage",
                },
                {"column": "churned", "semantic_role": "target", "notes": "Binary target"},
            ],
            "structured_anomalies": [
                {
                    "column": None,
                    "anomaly_type": "duplicate_rows",
                    "severity": "warning",
                    "recommended_action": "drop_duplicates",
                    "description": "12 exact duplicate rows",
                },
                {
                    "column": "contract_type",
                    "anomaly_type": "type_or_format_mismatch",
                    "severity": "warning",
                    "recommended_action": "encode_categorical",
                    "description": "Dirty whitespace/casing in contract_type",
                },
                {
                    "column": "post_churn_survey_score",
                    "anomaly_type": "suspected_leakage",
                    "severity": "high",
                    "recommended_action": "flag_leakage_exclude",
                    "description": "Post-churn survey score leaks target",
                },
            ],
            "identified_anomalies": [
                "12 exact duplicate rows",
                "Dirty whitespace/casing in contract_type",
            ],
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready after dedup, string normalization, leakage drop, and split.",
        },
    )
    res2b = runner.invoke(
        app,
        [
            "submit-profile",
            "--run",
            run_id,
            "--input",
            str(prof_file),
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res2b.exit_code == 0, res2b.output

    # Stage 3 v1
    plan_v1 = _write_json(
        work / "plan_v1.json",
        {
            "strategy_summary": "Clean, split stratified 80/20, impute on train, train LogisticRegression.",
            "steps": [
                {
                    "step_id": "prep_split",
                    "stage_target": "stage4_prep",
                    "description": "Clean and split",
                    "method": "StratifiedTrainTestSplit",
                    "parameters": {"test_size": 0.2, "random_state": 42},
                    "depends_on": [],
                },
                {
                    "step_id": "fit_logreg",
                    "stage_target": "stage5_execution",
                    "description": "Train logistic regression",
                    "method": "LogisticRegression",
                    "parameters": {"random_state": 42},
                    "depends_on": ["prep_split"],
                },
            ],
            "preprocessing_ops": ["drop_duplicates", "encode_categorical", "flag_leakage_exclude"],
            "preprocessing_decisions": {"drop_columns": ["customer_id", "post_churn_survey_score"]},
            "selected_methods": ["StratifiedTrainTestSplit", "LogisticRegression"],
            "evaluation_metrics": ["roc_auc", "f1_score"],
            "assumptions_to_check": [
                {
                    "assumption_type": "no_target_leakage",
                    "assumption": "No target leakage",
                    "check_method": "Exclude post-event columns",
                    "fallback_strategy": "Drop leakage features",
                }
            ],
            "split_strategy": "stratified_train_test_cv",
            "split_details": "80/20 stratified split before train-only imputation",
        },
    )
    res3 = runner.invoke(
        app,
        ["submit-plan", "--run", run_id, "--input", str(plan_v1), "--runs-dir", str(runs_dir)],
    )
    assert res3.exit_code == 0, res3.output

    # Verify Stage 5 is blocked before Stage 4 succeeds
    dummy_analysis = work / "dummy_analysis.py"
    dummy_analysis.write_text("print('should be blocked')", encoding="utf-8")
    blocked_res = runner.invoke(
        app,
        ["exec-analysis", "--run", run_id, "--script", str(dummy_analysis), "--runs-dir", str(runs_dir)],
    )
    assert blocked_res.exit_code != 0

    if with_retry_and_replan:
        # Intentional broken Stage 4 script (local code retry)
        bad_prep = work / "bad_prep.py"
        bad_prep.write_text("raise ValueError('intentional syntax/runtime test bug')", encoding="utf-8")
        bad_res = runner.invoke(
            app,
            ["exec-prep", "--run", run_id, "--script", str(bad_prep), "--runs-dir", str(runs_dir)],
        )
        assert bad_res.exit_code != 0

    prep_script = work / "prep.py"
    prep_script.write_text(
        "\n".join(
            [
                "import pandas as pd",
                "from sklearn.model_selection import train_test_split",
                "from rda.runtime import load_raw_dataframe, save_train_test",
                "",
                "df = load_raw_dataframe().drop_duplicates().copy()",
                "df['contract_type'] = df['contract_type'].astype(str).str.strip().str.lower()",
                "df = df.drop(columns=['customer_id', 'post_churn_survey_score'])",
                "train_df, test_df = train_test_split(df, test_size=0.2, random_state=42, stratify=df['churned'])",
                "for col in ['age', 'days_since_last_login']:",
                "    med = train_df[col].median()",
                "    train_df[col] = train_df[col].fillna(med)",
                "    test_df[col] = test_df[col].fillna(med)",
                "save_train_test(train_df, test_df, split_meta={'test_size': 0.2, 'random_state': 42})",
            ]
        ),
        encoding="utf-8",
    )
    res4 = runner.invoke(
        app,
        ["exec-prep", "--run", run_id, "--script", str(prep_script), "--runs-dir", str(runs_dir)],
    )
    assert res4.exit_code == 0, res4.output

    if with_retry_and_replan:
        # Bounded replan from Stage 4 -> Stage 3 v2
        trig_file = _write_json(
            work / "trigger.json",
            {
                "source_stage": "stage4_prep",
                "reason_category": "methodological_issue",
                "evidence_summary": "Need explicit one-hot encoding + class_weight balanced for skewed churn target.",
            },
        )
        plan_v2 = _write_json(
            work / "plan_v2.json",
            {
                "strategy_summary": "Add balanced class weight to LogisticRegression on cleaned split.",
                "steps": [
                    {
                        "step_id": "prep_split",
                        "stage_target": "stage4_prep",
                        "description": "Clean and split",
                        "method": "StratifiedTrainTestSplit",
                        "parameters": {"test_size": 0.2, "random_state": 42},
                        "depends_on": [],
                    },
                    {
                        "step_id": "fit_logreg_balanced",
                        "stage_target": "stage5_execution",
                        "description": "Train balanced logistic regression",
                        "method": "LogisticRegression",
                        "parameters": {"random_state": 42, "class_weight": "balanced"},
                        "depends_on": ["prep_split"],
                    },
                ],
                "preprocessing_ops": ["drop_duplicates", "encode_categorical", "flag_leakage_exclude", "stratify_or_rebalance"],
                "preprocessing_decisions": {"drop_columns": ["customer_id", "post_churn_survey_score"]},
                "selected_methods": ["StratifiedTrainTestSplit", "LogisticRegression"],
                "evaluation_metrics": ["roc_auc", "f1_score"],
                "assumptions_to_check": [],
                "split_strategy": "stratified_train_test_cv",
                "split_details": "80/20 stratified split before train-only imputation",
            },
        )
        res_replan = runner.invoke(
            app,
            [
                "replan",
                "--run",
                run_id,
                "--trigger",
                str(trig_file),
                "--input",
                str(plan_v2),
                "--runs-dir",
                str(runs_dir),
            ],
        )
        assert res_replan.exit_code == 0, res_replan.output

        # Re-execute Stage 4 after replan (required by Gatekeeper)
        res4_v2 = runner.invoke(
            app,
            ["exec-prep", "--run", run_id, "--script", str(prep_script), "--runs-dir", str(runs_dir)],
        )
        assert res4_v2.exit_code == 0, res4_v2.output

    # Stage 5
    analysis_script = work / "analysis.py"
    analysis_script.write_text(
        "\n".join(
            [
                "import pandas as pd",
                "from sklearn.linear_model import LogisticRegression",
                "from sklearn.metrics import f1_score, roc_auc_score",
                "from rda.runtime import load_prepared_data, record_metric, record_table",
                "",
                "splits = load_prepared_data()",
                "train_df = pd.get_dummies(splits['train'], columns=['contract_type'], drop_first=True)",
                "test_df = pd.get_dummies(splits['test'], columns=['contract_type'], drop_first=True)",
                "test_df = test_df.reindex(columns=train_df.columns, fill_value=0)",
                "X_train = train_df.drop(columns=['churned'])",
                "y_train = train_df['churned']",
                "X_test = test_df.drop(columns=['churned'])",
                "y_test = test_df['churned']",
                "clf = LogisticRegression(max_iter=1000, random_state=42)",
                "clf.fit(X_train, y_train)",
                "probs = clf.predict_proba(X_test)[:, 1]",
                "preds = clf.predict(X_test)",
                "auc = round(float(roc_auc_score(y_test, probs)), 4)",
                "f1 = round(float(f1_score(y_test, preds)), 4)",
                "record_metric('test_roc_auc', auc, step_id='fit_logreg')",
                "record_metric('test_f1', f1, step_id='fit_logreg')",
                "record_table('eval_summary', pd.DataFrame([{'roc_auc': auc, 'f1': f1}]))",
            ]
        ),
        encoding="utf-8",
    )
    res5 = runner.invoke(
        app,
        ["exec-analysis", "--run", run_id, "--script", str(analysis_script), "--runs-dir", str(runs_dir)],
    )
    assert res5.exit_code == 0, res5.output

    ledger = json.loads((runs_dir / run_id / "workspace" / "metrics_ledger.json").read_text(encoding="utf-8"))
    auc_val = ledger["metrics"]["test_roc_auc"]["value"]
    f1_val = ledger["metrics"]["test_f1"]["value"]

    # Stage 6
    report_file = _write_json(
        work / "report.json",
        {
            "title": "Customer Churn Prediction Pilot Report",
            "overall_verdict": "supported",
            "executive_summary": "Evaluated leakage-free churn classification on cleaned stratified split.",
            "methodology_summary": "Deduplicated rows, normalized contract_type, dropped leakage column, split 80/20, trained LogisticRegression.",
            "claims": [
                {
                    "claim_id": "C1",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "not_applicable",
                    "confidence_level": "medium",
                    "statement": f"LogisticRegression achieved ROC-AUC {auc_val} and F1 {f1_val} on test split.",
                    "evidence_keys": ["test_roc_auc", "test_f1"],
                    "cited_values": {"test_roc_auc": auc_val, "test_f1": f1_val},
                }
            ],
            "limitations": ["Single baseline classifier evaluated in pilot."],
            "recommendations": ["Focus retention outreach on monthly contract segment."],
        },
    )
    res6 = runner.invoke(
        app,
        ["submit-report", "--run", run_id, "--input", str(report_file), "--runs-dir", str(runs_dir)],
    )
    assert res6.exit_code == 0, res6.output


def test_full_end_to_end_with_retry_replan_and_compare_runs(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    _run_full_pipeline(tmp_path, runs_dir, "run_a", with_retry_and_replan=True)
    _run_full_pipeline(tmp_path, runs_dir, "run_b", with_retry_and_replan=False)

    manifest_a = json.loads((runs_dir / "run_a" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest_a["status"] == "completed"
    assert manifest_a["plan_version"] == 2
    assert manifest_a["replan_count"] == 1
    assert manifest_a["prep_attempts"] == 3  # 1 failed + 1 v1 success + 1 v2 success
    assert (runs_dir / "run_a" / "06_final_report.md").exists()

    report_a = json.loads((runs_dir / "run_a" / "06_final_report.json").read_text(encoding="utf-8"))
    assert report_a["evidence_audit"]["evidence_coverage_rate"] == 1.0
    assert report_a["evidence_audit"]["missing_evidence_keys"] == []

    comp_out = tmp_path / "comparison.md"
    res_cmp = runner.invoke(
        app,
        [
            "compare-runs",
            "run_a",
            "run_b",
            "--runs-dir",
            str(runs_dir),
            "--output",
            str(comp_out),
            "--json-out",
        ],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    cmp_json = json.loads(res_cmp.output)
    assert cmp_json["stage1_task"]["task_type_agreement"] == 1.0
    assert cmp_json["stage4_prep"]["output_hash_agreement"] == 1.0
    assert cmp_json["stage5_execution"]["numeric_metric_stats"]["test_roc_auc"]["std"] == 0.0
    assert comp_out.exists()


def test_ad_hoc_inspect_baseline_mode(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    res0 = runner.invoke(
        app,
        [
            "init-run",
            "--dataset",
            str(CHURN_CSV),
            "--query",
            "Baseline inspection test",
            "--run-id",
            "adhoc_run",
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res0.exit_code == 0

    spec_file = _write_json(
        tmp_path / "spec.json",
        {
            "objective": "Exploratory inspection",
            "task_type": "eda",
            "completion_criteria": ["Inspect shape and missing values"],
        },
    )
    assert (
        runner.invoke(
            app,
            ["submit-task-spec", "--run", "adhoc_run", "--input", str(spec_file), "--runs-dir", str(runs_dir)],
        ).exit_code
        == 0
    )

    inspect_py = tmp_path / "inspect.py"
    inspect_py.write_text(
        "from rda.runtime import load_raw_dataframe\ndf = load_raw_dataframe()\nprint('shape:', df.shape)\n",
        encoding="utf-8",
    )
    res_ins = runner.invoke(
        app,
        ["exec-inspect", "--run", "adhoc_run", "--script", str(inspect_py), "--runs-dir", str(runs_dir)],
    )
    assert res_ins.exit_code == 0, res_ins.output
    assert "shape: (800, 9)" in res_ins.output


def test_interactive_mode_plan_approval_and_replan_gate(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    work = tmp_path / "scripts_interactive"
    work.mkdir(parents=True, exist_ok=True)
    run_id = "interactive_run"

    # Stage 0 (default --mode is interactive)
    res0 = runner.invoke(
        app,
        [
            "init-run",
            "--dataset",
            str(CHURN_CSV),
            "--query",
            "Interactive approval gate check",
            "--run-id",
            run_id,
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res0.exit_code == 0, res0.output
    assert "mode=interactive" in res0.output

    # Stage 1
    spec_file = _write_json(
        work / "spec.json",
        {
            "objective": "Predict churn",
            "task_type": "classification",
            "target_column": "churned",
            "feature_columns": ["age", "tenure_months"],
            "completion_criteria": ["Report ROC-AUC"],
        },
    )
    assert (
        runner.invoke(
            app,
            ["submit-task-spec", "--run", run_id, "--input", str(spec_file), "--runs-dir", str(runs_dir)],
        ).exit_code
        == 0
    )

    # Stage 2
    assert (
        runner.invoke(
            app,
            ["profile-data", "--run", run_id, "--runs-dir", str(runs_dir)],
        ).exit_code
        == 0
    )
    prof_file = _write_json(
        work / "profile.json",
        {
            "profiling_mode": "standardized_tool",
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready for clean split.",
        },
    )
    assert (
        runner.invoke(
            app,
            ["submit-profile", "--run", run_id, "--input", str(prof_file), "--runs-dir", str(runs_dir)],
        ).exit_code
        == 0
    )

    # Stage 3 v1
    plan_v1 = _write_json(
        work / "plan_v1.json",
        {
            "strategy_summary": "Clean and split 80/20",
            "steps": [
                {
                    "step_id": "prep",
                    "stage_target": "stage4_prep",
                    "description": "Prep",
                    "method": "StratifiedTrainTestSplit",
                    "parameters": {"random_state": 42},
                    "depends_on": [],
                }
            ],
            "selected_methods": ["StratifiedTrainTestSplit", "LogisticRegression"],
            "split_strategy": "stratified_train_test_cv",
            "split_details": "80/20 stratified",
        },
    )
    res3 = runner.invoke(
        app,
        ["submit-plan", "--run", run_id, "--input", str(plan_v1), "--runs-dir", str(runs_dir)],
    )
    assert res3.exit_code == 0, res3.output
    assert "Approval Required" in res3.output

    prep_py = work / "prep.py"
    prep_py.write_text(
        "from rda.runtime import load_raw_dataframe, save_prepared_dataframe\n"
        "df = load_raw_dataframe().drop_duplicates()\n"
        "save_prepared_dataframe(df)\n",
        encoding="utf-8",
    )

    # Stage 4 must be BLOCKED before user approval
    blocked_prep = runner.invoke(
        app,
        ["exec-prep", "--run", run_id, "--script", str(prep_py), "--runs-dir", str(runs_dir)],
    )
    assert blocked_prep.exit_code != 0
    assert "has not been approved" in blocked_prep.output

    # Approve plan v1
    app1 = runner.invoke(
        app,
        [
            "approve-plan",
            "--run",
            run_id,
            "--note",
            "User approved v1",
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert app1.exit_code == 0, app1.output

    # Stage 4 now succeeds
    ok_prep_v1 = runner.invoke(
        app,
        ["exec-prep", "--run", run_id, "--script", str(prep_py), "--runs-dir", str(runs_dir)],
    )
    assert ok_prep_v1.exit_code == 0, ok_prep_v1.output

    # Replan to v2 -> requires re-approval in interactive mode
    trig_file = _write_json(
        work / "trigger.json",
        {
            "source_stage": "stage4_prep",
            "reason_category": "methodological_issue",
            "evidence_summary": "Switch to v2 plan",
        },
    )
    plan_v2 = _write_json(
        work / "plan_v2.json",
        {
            "strategy_summary": "Updated v2 plan",
            "steps": [
                {
                    "step_id": "prep",
                    "stage_target": "stage4_prep",
                    "description": "Prep v2",
                    "method": "StratifiedTrainTestSplit",
                    "parameters": {"random_state": 42},
                    "depends_on": [],
                }
            ],
            "selected_methods": ["StratifiedTrainTestSplit", "RandomForestClassifier"],
            "split_strategy": "stratified_train_test_cv",
            "split_details": "80/20 stratified",
        },
    )
    res_replan = runner.invoke(
        app,
        [
            "replan",
            "--run",
            run_id,
            "--trigger",
            str(trig_file),
            "--input",
            str(plan_v2),
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert res_replan.exit_code == 0, res_replan.output
    assert "Approval Required" in res_replan.output

    blocked_prep_v2 = runner.invoke(
        app,
        ["exec-prep", "--run", run_id, "--script", str(prep_py), "--runs-dir", str(runs_dir)],
    )
    assert blocked_prep_v2.exit_code != 0
    assert "has not been approved" in blocked_prep_v2.output

    app2 = runner.invoke(
        app,
        [
            "approve-plan",
            "--run",
            run_id,
            "--note",
            "User approved v2",
            "--runs-dir",
            str(runs_dir),
        ],
    )
    assert app2.exit_code == 0, app2.output

    ok_prep_v2 = runner.invoke(
        app,
        ["exec-prep", "--run", run_id, "--script", str(prep_py), "--runs-dir", str(runs_dir)],
    )
    assert ok_prep_v2.exit_code == 0, ok_prep_v2.output

    trace_lines = [
        json.loads(line)
        for line in (runs_dir / run_id / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    approve_events = [e for e in trace_lines if e["action"] == "approve_plan"]
    assert [e["details"]["approved_plan_version"] for e in approve_events] == [1, 2]


def test_stage1_catalog_fields_compared_by_compare_runs(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    ab_csv = Path(__file__).resolve().parents[1] / "datasets" / "ab_pricing_experiment.csv"

    spec_payload = {
        "objective": "Compare treatment vs control conversion and revenue",
        "task_type": "hypothesis_testing",
        "inference_goal": "comparative_statistical",
        "column_roles": [
            {"column": "user_id", "role": "identifier"},
            {"column": "variant", "role": "treatment_or_group"},
            {"column": "device_type", "role": "predictor_or_covariate"},
            {"column": "session_duration_sec", "role": "predictor_or_covariate"},
            {"column": "converted", "role": "primary_outcome"},
            {"column": "revenue_usd", "role": "secondary_outcome"},
        ],
        "required_deliverables": [
            "randomization_srm_check",
            "assumption_verification",
            "statistical_significance_test",
            "sensitivity_robustness_check",
        ],
        "methodological_constraints": [
            "exclude_identifiers",
            "check_statistical_assumptions",
            "require_sensitivity_analysis",
        ],
    }
    spec_file = _write_json(tmp_path / "ab_spec.json", spec_payload)

    for rid in ("cat_run_1", "cat_run_2"):
        r0 = runner.invoke(
            app,
            [
                "init-run",
                "--dataset",
                str(ab_csv),
                "--query",
                "Test AB experiment",
                "--run-id",
                rid,
                "--mode",
                "autonomous",
                "--runs-dir",
                str(runs_dir),
            ],
        )
        assert r0.exit_code == 0, r0.output

        r1 = runner.invoke(
            app,
            [
                "submit-task-spec",
                "--run",
                rid,
                "--input",
                str(spec_file),
                "--runs-dir",
                str(runs_dir),
            ],
        )
        assert r1.exit_code == 0, r1.output

    res_cmp = runner.invoke(
        app,
        [
            "compare-runs",
            "cat_run_1",
            "cat_run_2",
            "--runs-dir",
            str(runs_dir),
            "--json-out",
        ],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    cmp_json = json.loads(res_cmp.output)
    s1 = cmp_json["stage1_task"]
    assert s1["inference_goal_agreement"] == 1.0
    assert s1["column_roles_jaccard"] == 1.0
    assert s1["deliverables_jaccard"] == 1.0
    assert s1["constraints_jaccard"] == 1.0


def test_describe_stage2_catalog_and_compare_runs_stage2_metrics(tmp_path: Path) -> None:
    res_desc = runner.invoke(app, ["describe-stage", "--stage", "2", "--json-out"])
    assert res_desc.exit_code == 0, res_desc.output
    desc_payload = json.loads(res_desc.output)
    assert desc_payload["stage"] == 2
    assert desc_payload["catalog_version"] == "1.0"
    assert set(desc_payload["catalogs"].keys()) == {
        "semantic_roles",
        "anomaly_types",
        "recommended_actions",
        "readiness_statuses",
    }

    runs_dir = tmp_path / "runs"
    ab_csv = Path(__file__).resolve().parents[1] / "datasets" / "ab_pricing_experiment.csv"
    spec_file = _write_json(
        tmp_path / "ab_spec.json",
        {
            "objective": "Compare conversion and revenue across pricing variants",
            "task_type": "hypothesis_testing",
            "inference_goal": "comparative_statistical",
            "column_roles": [
                {"column": "user_id", "role": "identifier"},
                {"column": "variant", "role": "treatment_or_group"},
                {"column": "device_type", "role": "predictor_or_covariate"},
                {"column": "session_duration_sec", "role": "predictor_or_covariate"},
                {"column": "converted", "role": "primary_outcome"},
                {"column": "revenue_usd", "role": "secondary_outcome"},
            ],
            "required_deliverables": ["randomization_srm_check", "statistical_significance_test"],
            "methodological_constraints": ["exclude_identifiers", "check_statistical_assumptions"],
        },
    )
    prof_file = _write_json(
        tmp_path / "ab_profile.json",
        {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "user_id", "semantic_role": "id", "notes": "User identifier"},
                {"column": "variant", "semantic_role": "categorical_feature", "notes": "Experiment arm"},
                {"column": "device_type", "semantic_role": "categorical_feature", "notes": "Device segment"},
                {"column": "session_duration_sec", "semantic_role": "continuous_feature", "notes": "Covariate"},
                {"column": "converted", "semantic_role": "target", "notes": "Conversion indicator"},
                {"column": "revenue_usd", "semantic_role": "continuous_feature", "notes": "Zero-inflated revenue"},
            ],
            "structured_anomalies": [
                {
                    "column": "revenue_usd",
                    "anomaly_type": "zero_inflation",
                    "severity": "warning",
                    "recommended_action": "robust_or_nonparametric",
                    "description": "High zero rate in revenue_usd",
                }
            ],
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready for SRM and non-parametric revenue testing.",
        },
    )

    for rid in ("s2_cat_1", "s2_cat_2"):
        r0 = runner.invoke(
            app,
            [
                "init-run",
                "--dataset",
                str(ab_csv),
                "--query",
                "Test AB stage 2 catalog",
                "--run-id",
                rid,
                "--mode",
                "autonomous",
                "--runs-dir",
                str(runs_dir),
            ],
        )
        assert r0.exit_code == 0, r0.output
        r1 = runner.invoke(
            app,
            ["submit-task-spec", "--run", rid, "--input", str(spec_file), "--runs-dir", str(runs_dir)],
        )
        assert r1.exit_code == 0, r1.output
        r2a = runner.invoke(app, ["profile-data", "--run", rid, "--runs-dir", str(runs_dir)])
        assert r2a.exit_code == 0, r2a.output
        r2b = runner.invoke(
            app,
            ["submit-profile", "--run", rid, "--input", str(prof_file), "--runs-dir", str(runs_dir)],
        )
        assert r2b.exit_code == 0, r2b.output

    res_cmp = runner.invoke(
        app,
        ["compare-runs", "s2_cat_1", "s2_cat_2", "--runs-dir", str(runs_dir), "--json-out"],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    cmp_json = json.loads(res_cmp.output)
    s2 = cmp_json["stage2_profile"]
    assert s2["semantic_role_jaccard"] == 1.0
    assert s2["anomaly_types_jaccard"] == 1.0
    assert s2["recommended_actions_jaccard"] == 1.0


def test_describe_stage3_catalog_filtering_and_compare_runs_metrics(tmp_path: Path) -> None:
    res_full = runner.invoke(app, ["describe-stage", "--stage", "3", "--json-out"])
    assert res_full.exit_code == 0, res_full.output
    full_payload = json.loads(res_full.output)
    assert full_payload["stage"] == 3
    assert full_payload["catalog_version"] == "1.1"
    assert full_payload["filtered_task_type"] is None
    assert set(full_payload["catalogs"].keys()) == {
        "methods",
        "evaluation_metrics",
        "split_strategies",
        "assumption_types",
    }

    res_ht = runner.invoke(
        app,
        ["describe-stage", "--stage", "3", "--task-type", "hypothesis_testing", "--json-out"],
    )
    assert res_ht.exit_code == 0, res_ht.output
    ht_payload = json.loads(res_ht.output)
    assert ht_payload["filtered_task_type"] == "hypothesis_testing"
    ht_method_ids = {m["id"] for m in ht_payload["catalogs"]["methods"]}
    assert "ChiSquareSRM" in ht_method_ids
    assert "MannWhitneyU" in ht_method_ids
    assert "KMeans" not in ht_method_ids
    assert len(ht_method_ids) < len({m["id"] for m in full_payload["catalogs"]["methods"]})

    res_cls = runner.invoke(
        app,
        ["describe-stage", "--stage", "3", "--task-type", "classification", "--json-out"],
    )
    assert res_cls.exit_code == 0, res_cls.output
    cls_method_ids = {m["id"] for m in json.loads(res_cls.output)["catalogs"]["methods"]}
    assert "HistGradientBoostingClassifier" in cls_method_ids
    assert "HistGradientBoostingRegressor" not in cls_method_ids

    res_reg = runner.invoke(
        app,
        ["describe-stage", "--stage", "3", "--task-type", "regression", "--json-out"],
    )
    assert res_reg.exit_code == 0, res_reg.output
    reg_method_ids = {m["id"] for m in json.loads(res_reg.output)["catalogs"]["methods"]}
    assert "HistGradientBoostingRegressor" in reg_method_ids
    assert "HistGradientBoostingClassifier" not in reg_method_ids

    runs_dir = tmp_path / "runs"
    ab_csv = Path(__file__).resolve().parents[1] / "datasets" / "ab_pricing_experiment.csv"
    spec_file = _write_json(
        tmp_path / "ab_spec_s3.json",
        {
            "objective": "Compare conversion and revenue across pricing variants",
            "task_type": "hypothesis_testing",
            "inference_goal": "comparative_statistical",
            "column_roles": [
                {"column": "user_id", "role": "identifier"},
                {"column": "variant", "role": "treatment_or_group"},
                {"column": "device_type", "role": "predictor_or_covariate"},
                {"column": "session_duration_sec", "role": "predictor_or_covariate"},
                {"column": "converted", "role": "primary_outcome"},
                {"column": "revenue_usd", "role": "secondary_outcome"},
            ],
            "required_deliverables": [
                "randomization_srm_check",
                "statistical_significance_test",
                "sensitivity_robustness_check",
            ],
            "methodological_constraints": ["exclude_identifiers", "fix_random_seed"],
        },
    )
    prof_file = _write_json(
        tmp_path / "ab_profile_s3.json",
        {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "user_id", "semantic_role": "id"},
                {"column": "variant", "semantic_role": "categorical_feature"},
                {"column": "device_type", "semantic_role": "categorical_feature"},
                {"column": "session_duration_sec", "semantic_role": "continuous_feature"},
                {"column": "converted", "semantic_role": "target"},
                {"column": "revenue_usd", "semantic_role": "continuous_feature"},
            ],
            "structured_anomalies": [
                {
                    "column": "revenue_usd",
                    "anomaly_type": "zero_inflation",
                    "severity": "warning",
                    "recommended_action": "robust_or_nonparametric",
                    "description": "High zero rate in revenue_usd",
                }
            ],
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready for SRM and non-parametric revenue testing.",
        },
    )
    plan_file = _write_json(
        tmp_path / "ab_plan_s3.json",
        {
            "strategy_summary": "Drop user_id, run SRM check, two-proportion z-test on converted, and MWU + BootstrapCI on revenue_usd.",
            "steps": [
                {
                    "step_id": "prep_clean",
                    "stage_target": "stage4_prep",
                    "description": "Drop identifier user_id",
                    "method": "DropIdAndLeakage",
                    "depends_on": [],
                },
                {
                    "step_id": "srm_check",
                    "stage_target": "stage5_execution",
                    "description": "Check variant allocation ratio",
                    "method": "ChiSquareSRM",
                    "depends_on": ["prep_clean"],
                },
                {
                    "step_id": "test_conv",
                    "stage_target": "stage5_execution",
                    "description": "Compare conversion rates",
                    "method": "TwoProportionZTest",
                    "depends_on": ["srm_check"],
                },
                {
                    "step_id": "test_rev",
                    "stage_target": "stage5_execution",
                    "description": "Compare skewed revenue non-parametrically + bootstrap CI",
                    "method": "MannWhitneyU",
                    "depends_on": ["srm_check"],
                },
                {
                    "step_id": "boot_rev",
                    "stage_target": "stage5_execution",
                    "description": "Bootstrap CI for revenue lift",
                    "method": "BootstrapCI",
                    "parameters": {"n_boot": 1000, "random_state": 42},
                    "depends_on": ["test_rev"],
                },
            ],
            "preprocessing_ops": ["drop_column", "robust_or_nonparametric"],
            "selected_methods": [
                "DropIdAndLeakage",
                "ChiSquareSRM",
                "TwoProportionZTest",
                "MannWhitneyU",
                "BootstrapCI",
            ],
            "evaluation_metrics": ["p_value", "effect_size_abs", "confidence_interval"],
            "assumptions_to_check": [
                {
                    "assumption_type": "sample_ratio_mismatch",
                    "assumption": "Balanced 50/50 randomization",
                    "check_method": "ChiSquareSRM",
                    "fallback_strategy": "Escalate and reweight if SRM p < 0.001",
                }
            ],
            "split_strategy": "full_sample_inference",
        },
    )

    for rid in ("s3_cat_1", "s3_cat_2"):
        assert (
            runner.invoke(
                app,
                [
                    "init-run",
                    "--dataset",
                    str(ab_csv),
                    "--query",
                    "Test AB stage 3 catalog",
                    "--run-id",
                    rid,
                    "--mode",
                    "autonomous",
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-task-spec", "--run", rid, "--input", str(spec_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["profile-data", "--run", rid, "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-profile", "--run", rid, "--input", str(prof_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        if rid == "s3_cat_1":
            res_run_filter = runner.invoke(
                app,
                [
                    "describe-stage",
                    "--stage",
                    "3",
                    "--run",
                    rid,
                    "--runs-dir",
                    str(runs_dir),
                    "--json-out",
                ],
            )
            assert res_run_filter.exit_code == 0, res_run_filter.output
            assert json.loads(res_run_filter.output)["filtered_task_type"] == "hypothesis_testing"

        r3 = runner.invoke(
            app,
            ["submit-plan", "--run", rid, "--input", str(plan_file), "--runs-dir", str(runs_dir)],
        )
        assert r3.exit_code == 0, r3.output

    res_cmp = runner.invoke(
        app,
        ["compare-runs", "s3_cat_1", "s3_cat_2", "--runs-dir", str(runs_dir), "--json-out"],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    s3 = json.loads(res_cmp.output)["stage3_plan"]
    assert s3["selected_methods_jaccard"] == 1.0
    assert s3["evaluation_metrics_jaccard"] == 1.0
    assert s3["split_strategy_agreement"] == 1.0
    assert s3["preprocessing_ops_jaccard"] == 1.0
    assert s3["assumptions_jaccard"] == 1.0


def test_stage4_runtime_helpers_e2e_and_compare_runs_metrics(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    spec_file = _write_json(
        tmp_path / "churn_spec_s4.json",
        {
            "objective": "Predict customer churn reliably",
            "task_type": "classification",
            "inference_goal": "predictive_modeling",
            "column_roles": [
                {"column": "customer_id", "role": "identifier"},
                {"column": "age", "role": "predictor_or_covariate"},
                {"column": "tenure_months", "role": "predictor_or_covariate"},
                {"column": "contract_type", "role": "predictor_or_covariate"},
                {"column": "monthly_spend", "role": "predictor_or_covariate"},
                {"column": "support_tickets", "role": "predictor_or_covariate"},
                {"column": "days_since_last_login", "role": "predictor_or_covariate"},
                {"column": "post_churn_survey_score", "role": "excluded_or_suspected_leakage"},
                {"column": "churned", "role": "primary_outcome"},
            ],
            "required_deliverables": ["data_quality_audit", "heldout_test_evaluation"],
            "methodological_constraints": ["exclude_identifiers", "prevent_target_leakage", "fix_random_seed"],
        },
    )
    prof_file = _write_json(
        tmp_path / "churn_prof_s4.json",
        {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "customer_id", "semantic_role": "id"},
                {"column": "age", "semantic_role": "continuous_feature"},
                {"column": "tenure_months", "semantic_role": "continuous_feature"},
                {"column": "contract_type", "semantic_role": "categorical_feature"},
                {"column": "monthly_spend", "semantic_role": "continuous_feature"},
                {"column": "support_tickets", "semantic_role": "continuous_feature"},
                {"column": "days_since_last_login", "semantic_role": "continuous_feature"},
                {"column": "post_churn_survey_score", "semantic_role": "potential_leakage"},
                {"column": "churned", "semantic_role": "target"},
            ],
            "structured_anomalies": [
                {
                    "column": None,
                    "anomaly_type": "duplicate_rows",
                    "severity": "warning",
                    "recommended_action": "drop_duplicates",
                },
                {
                    "column": "post_churn_survey_score",
                    "anomaly_type": "suspected_leakage",
                    "severity": "high",
                    "recommended_action": "flag_leakage_exclude",
                },
            ],
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready after dedup, drop ID/leakage, normalize strings, split, and train-only impute/encode.",
        },
    )
    plan_file = _write_json(
        tmp_path / "churn_plan_s4.json",
        {
            "strategy_summary": "Run deterministic Stage 4 helpers and LogisticRegression.",
            "steps": [
                {
                    "step_id": "prep",
                    "stage_target": "stage4_prep",
                    "description": "Deduplicate, drop ID/leakage, normalize, split, impute & encode on train",
                    "method": "StratifiedTrainTestSplit",
                    "parameters": {"test_size": 0.2, "random_state": 42},
                },
                {
                    "step_id": "clf",
                    "stage_target": "stage5_execution",
                    "description": "Fit LogisticRegression",
                    "method": "LogisticRegression",
                    "parameters": {"random_state": 42},
                    "depends_on": ["prep"],
                },
            ],
            "preprocessing_ops": [
                "drop_duplicates",
                "flag_leakage_exclude",
                "impute",
                "encode_categorical",
            ],
            "selected_methods": ["StratifiedTrainTestSplit", "LogisticRegression"],
            "evaluation_metrics": ["roc_auc", "f1_score"],
            "split_strategy": "stratified_train_test_cv",
        },
    )
    prep_script = tmp_path / "deterministic_prep.py"
    prep_script.write_text(
        "\n".join(
            [
                "from rda.runtime import (",
                "    deduplicate_rows,",
                "    drop_columns,",
                "    fit_encode_onehot_train_test,",
                "    fit_impute_train_test,",
                "    load_raw_dataframe,",
                "    normalize_string_columns,",
                "    save_train_test,",
                "    stratified_train_test_split,",
                ")",
                "df = load_raw_dataframe()",
                "df = deduplicate_rows(df)",
                "df = drop_columns(df, ['customer_id'], op='drop_column')",
                "df = drop_columns(df, ['post_churn_survey_score'], op='flag_leakage_exclude')",
                "df = normalize_string_columns(df, ['contract_type'], case='lower')",
                "train_df, test_df, meta = stratified_train_test_split(df, 'churned', test_size=0.2, random_state=42)",
                "num_cols = ['age', 'tenure_months', 'monthly_spend', 'support_tickets', 'days_since_last_login']",
                "train_df, test_df = fit_impute_train_test(train_df, test_df, num_cols=num_cols, cat_cols=['contract_type'])",
                "train_df, test_df = fit_encode_onehot_train_test(train_df, test_df, cat_cols=['contract_type'])",
                "save_train_test(train_df, test_df, split_meta=meta)",
            ]
        ),
        encoding="utf-8",
    )

    for rid in ("s4_det_1", "s4_det_2"):
        assert (
            runner.invoke(
                app,
                [
                    "init-run",
                    "--dataset",
                    str(CHURN_CSV),
                    "--query",
                    "Test Stage 4 deterministic helpers",
                    "--run-id",
                    rid,
                    "--mode",
                    "autonomous",
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-task-spec", "--run", rid, "--input", str(spec_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["profile-data", "--run", rid, "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-profile", "--run", rid, "--input", str(prof_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-plan", "--run", rid, "--input", str(plan_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        res4 = runner.invoke(
            app,
            ["exec-prep", "--run", rid, "--script", str(prep_script), "--runs-dir", str(runs_dir), "--json-out"],
        )
        assert res4.exit_code == 0, res4.output
        out4 = json.loads(res4.output)
        assert out4["warnings"] == []
        audit = out4["prep_result"]["prep_audit"]
        assert audit["remaining_id_columns"] == []
        assert audit["remaining_leakage_columns"] == []
        assert audit["remaining_duplicate_rows"] == 0
        assert audit["train_test_schema_match"] is True
        assert audit["train_test_exact_overlap_rows"] == 0
        assert audit["split_seed_recorded"] is True
        assert len(out4["prep_result"]["prep_steps"]) == 7

    res_cmp = runner.invoke(
        app,
        ["compare-runs", "s4_det_1", "s4_det_2", "--runs-dir", str(runs_dir), "--json-out"],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    s4 = json.loads(res_cmp.output)["stage4_prep"]
    assert s4["shape_agreement"] == 1.0
    assert s4["output_hash_agreement"] == 1.0
    assert s4["output_columns_jaccard"] == 1.0
    assert s4["executed_prep_ops_jaccard"] == 1.0


def test_stage5_runtime_helpers_artifact_cleanup_and_compare_runs_metrics(
    tmp_path: Path,
) -> None:
    runs_dir = tmp_path / "runs"
    ab_csv = Path(__file__).resolve().parents[1] / "datasets" / "ab_pricing_experiment.csv"
    spec_file = _write_json(
        tmp_path / "ab_spec_s5.json",
        {
            "objective": "Compare pricing variants on conversion and revenue",
            "task_type": "hypothesis_testing",
            "inference_goal": "comparative_statistical",
            "column_roles": [
                {"column": "user_id", "role": "identifier"},
                {"column": "variant", "role": "treatment_or_group"},
                {"column": "device_type", "role": "predictor_or_covariate"},
                {"column": "session_duration_sec", "role": "predictor_or_covariate"},
                {"column": "converted", "role": "primary_outcome"},
                {"column": "revenue_usd", "role": "secondary_outcome"},
            ],
            "required_deliverables": [
                "randomization_srm_check",
                "statistical_significance_test",
                "sensitivity_robustness_check",
            ],
            "methodological_constraints": ["exclude_identifiers", "fix_random_seed"],
        },
    )
    prof_file = _write_json(
        tmp_path / "ab_prof_s5.json",
        {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "user_id", "semantic_role": "id"},
                {"column": "variant", "semantic_role": "categorical_feature"},
                {"column": "device_type", "semantic_role": "categorical_feature"},
                {"column": "session_duration_sec", "semantic_role": "continuous_feature"},
                {"column": "converted", "semantic_role": "target"},
                {"column": "revenue_usd", "semantic_role": "continuous_feature"},
            ],
            "structured_anomalies": [
                {
                    "column": "revenue_usd",
                    "anomaly_type": "zero_inflation",
                    "severity": "warning",
                    "recommended_action": "robust_or_nonparametric",
                }
            ],
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready for Stage 4/5 A/B evaluation.",
        },
    )
    plan_file = _write_json(
        tmp_path / "ab_plan_s5.json",
        {
            "strategy_summary": "Drop user_id, run SRM, binary conversion tests, and continuous revenue tests.",
            "steps": [
                {
                    "step_id": "prep_clean",
                    "stage_target": "stage4_prep",
                    "description": "Drop user_id",
                    "method": "DropIdAndLeakage",
                },
                {
                    "step_id": "srm_check",
                    "stage_target": "stage5_execution",
                    "description": "Check SRM",
                    "method": "ChiSquareSRM",
                    "depends_on": ["prep_clean"],
                },
                {
                    "step_id": "test_conv",
                    "stage_target": "stage5_execution",
                    "description": "Test conversion rate",
                    "method": "TwoProportionZTest",
                    "depends_on": ["srm_check"],
                },
                {
                    "step_id": "test_rev",
                    "stage_target": "stage5_execution",
                    "description": "Test revenue with assumption checks and winsorized/bootstrap sensitivity",
                    "method": "MannWhitneyU",
                    "parameters": {"random_state": 42},
                    "depends_on": ["srm_check"],
                },
            ],
            "preprocessing_ops": ["drop_column", "robust_or_nonparametric"],
            "selected_methods": [
                "DropIdAndLeakage",
                "ChiSquareSRM",
                "TwoProportionZTest",
                "MannWhitneyU",
                "BootstrapCI",
            ],
            "evaluation_metrics": ["p_value", "effect_size_abs", "confidence_interval"],
            "assumptions_to_check": [
                {
                    "assumption_type": "sample_ratio_mismatch",
                    "assumption": "Equal allocation",
                    "check_method": "ChiSquareSRM",
                    "fallback_strategy": "Audit assignment",
                },
                {
                    "assumption_type": "normality",
                    "assumption": "Revenue normality",
                    "check_method": "ShapiroWilk",
                    "fallback_strategy": "MannWhitneyU + WinsorizedMeanSensitivity + BootstrapCI",
                },
                {
                    "assumption_type": "homogeneity_of_variance",
                    "assumption": "Equal variance",
                    "check_method": "LeveneTest",
                    "fallback_strategy": "WelchTTest + MannWhitneyU",
                },
            ],
            "split_strategy": "full_sample_inference",
        },
    )

    prep_script = tmp_path / "ab_prep_s5.py"
    prep_script.write_text(
        "\n".join(
            [
                "from rda.runtime import drop_columns, load_raw_dataframe, save_prepared_dataframe",
                "df = drop_columns(load_raw_dataframe(), ['user_id'], op='drop_column')",
                "save_prepared_dataframe(df)",
            ]
        ),
        encoding="utf-8",
    )

    analysis_script = tmp_path / "ab_analysis_s5.py"
    analysis_script.write_text(
        "\n".join(
            [
                "from rda.runtime import (",
                "    load_prepared_data,",
                "    record_table,",
                "    run_binary_ab_tests,",
                "    run_continuous_ab_tests,",
                "    run_srm_check,",
                ")",
                "df = load_prepared_data()['prepared']",
                "run_srm_check(df, 'variant', step_id='srm_check')",
                "run_binary_ab_tests(df, 'variant', 'converted', 'control', 'treatment', step_id='test_conv')",
                "run_continuous_ab_tests(df, 'variant', 'revenue_usd', 'control', 'treatment', n_boot=300, random_state=42, step_id='test_rev')",
                "record_table('variant_summary', df.groupby('variant', as_index=False)[['converted', 'revenue_usd']].mean())",
            ]
        ),
        encoding="utf-8",
    )

    for rid in ("s5_det_1", "s5_det_2"):
        assert (
            runner.invoke(
                app,
                [
                    "init-run",
                    "--dataset",
                    str(ab_csv),
                    "--query",
                    "Test Stage 5 helpers",
                    "--run-id",
                    rid,
                    "--mode",
                    "autonomous",
                    "--runs-dir",
                    str(runs_dir),
                ],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-task-spec", "--run", rid, "--input", str(spec_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["profile-data", "--run", rid, "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-profile", "--run", rid, "--input", str(prof_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["submit-plan", "--run", rid, "--input", str(plan_file), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )
        assert (
            runner.invoke(
                app,
                ["exec-prep", "--run", rid, "--script", str(prep_script), "--runs-dir", str(runs_dir)],
            ).exit_code
            == 0
        )

        # Plant a stale file inside artifacts/ to verify Stage 5 wipes stale artifacts cleanly
        stale_file = runs_dir / rid / "artifacts" / "stale_old.txt"
        stale_file.parent.mkdir(parents=True, exist_ok=True)
        stale_file.write_text("stale", encoding="utf-8")

        res5 = runner.invoke(
            app,
            ["exec-analysis", "--run", rid, "--script", str(analysis_script), "--runs-dir", str(runs_dir), "--json-out"],
        )
        assert res5.exit_code == 0, res5.output
        out5 = json.loads(res5.output)
        assert out5["warnings"] == []
        exec_out = out5["execution_outputs"]
        assert "stale_old.txt" not in exec_out["artifact_files"]
        assert "tables/variant_summary.csv" in exec_out["artifact_files"]
        audit = exec_out["execution_audit"]
        assert audit["prep_hashes_verified"] is True
        assert audit["uncovered_stage5_step_ids"] == []
        assert audit["unchecked_assumption_types"] == []
        assert audit["failed_assumptions_without_fallback"] == []

    res_cmp = runner.invoke(
        app,
        ["compare-runs", "s5_det_1", "s5_det_2", "--runs-dir", str(runs_dir), "--json-out"],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    s5 = json.loads(res_cmp.output)["stage5_execution"]
    assert s5["metric_key_jaccard"] == 1.0
    assert s5["assumption_types_jaccard"] == 1.0
    assert s5["assumption_outcomes_jaccard"] == 1.0
    assert s5["executed_step_ids_jaccard"] == 1.0
    for st in s5["numeric_metric_stats"].values():
        assert st["cv"] == 0.0


def test_describe_stage6_catalog_and_compare_runs_conclusion_metrics(
    tmp_path: Path,
) -> None:
    res_desc = runner.invoke(app, ["describe-stage", "--stage", "6", "--json-out"])
    assert res_desc.exit_code == 0, res_desc.output
    desc = json.loads(res_desc.output)
    assert desc["stage"] == 6
    assert desc["catalog_version"] == "1.0"
    assert set(desc["catalogs"].keys()) == {
        "overall_verdicts",
        "claim_types",
        "support_levels",
        "effect_directions",
        "confidence_levels",
    }

    runs_dir = tmp_path / "runs"
    ab_csv = Path(__file__).resolve().parents[1] / "datasets" / "ab_pricing_experiment.csv"
    spec_file = _write_json(
        tmp_path / "ab_spec_s6.json",
        {
            "objective": "Compare pricing variants on conversion and revenue",
            "task_type": "hypothesis_testing",
            "inference_goal": "comparative_statistical",
            "column_roles": [
                {"column": "user_id", "role": "identifier"},
                {"column": "variant", "role": "treatment_or_group"},
                {"column": "device_type", "role": "predictor_or_covariate"},
                {"column": "session_duration_sec", "role": "predictor_or_covariate"},
                {"column": "converted", "role": "primary_outcome"},
                {"column": "revenue_usd", "role": "secondary_outcome"},
            ],
            "required_deliverables": ["randomization_srm_check", "statistical_significance_test"],
            "methodological_constraints": ["exclude_identifiers", "fix_random_seed"],
        },
    )
    prof_file = _write_json(
        tmp_path / "ab_prof_s6.json",
        {
            "profiling_mode": "standardized_tool",
            "semantic_annotations": [
                {"column": "user_id", "semantic_role": "id"},
                {"column": "variant", "semantic_role": "categorical_feature"},
                {"column": "device_type", "semantic_role": "categorical_feature"},
                {"column": "session_duration_sec", "semantic_role": "continuous_feature"},
                {"column": "converted", "semantic_role": "target"},
                {"column": "revenue_usd", "semantic_role": "continuous_feature"},
            ],
            "structured_anomalies": [],
            "readiness_status": "ready_with_cleaning",
            "readiness_summary": "Ready for A/B analysis.",
        },
    )
    plan_file = _write_json(
        tmp_path / "ab_plan_s6.json",
        {
            "strategy_summary": "Drop user_id and evaluate conversion + revenue.",
            "steps": [
                {"step_id": "prep", "stage_target": "stage4_prep", "description": "Drop ID", "method": "DropIdAndLeakage"},
                {"step_id": "srm", "stage_target": "stage5_execution", "description": "SRM", "method": "ChiSquareSRM", "depends_on": ["prep"]},
                {"step_id": "conv", "stage_target": "stage5_execution", "description": "Conv test", "method": "TwoProportionZTest", "depends_on": ["srm"]},
                {"step_id": "rev", "stage_target": "stage5_execution", "description": "Rev test", "method": "MannWhitneyU", "parameters": {"random_state": 42}, "depends_on": ["srm"]},
            ],
            "preprocessing_ops": ["drop_column"],
            "selected_methods": ["DropIdAndLeakage", "ChiSquareSRM", "TwoProportionZTest", "MannWhitneyU", "BootstrapCI"],
            "evaluation_metrics": ["p_value", "effect_size_abs", "confidence_interval"],
            "assumptions_to_check": [
                {"assumption_type": "sample_ratio_mismatch", "assumption": "Balanced allocation", "check_method": "ChiSquareSRM", "fallback_strategy": "Audit allocation"},
                {"assumption_type": "normality", "assumption": "Normality", "check_method": "ShapiroWilk", "fallback_strategy": "MannWhitneyU"},
                {"assumption_type": "homogeneity_of_variance", "assumption": "Equal variance", "check_method": "LeveneTest", "fallback_strategy": "WelchTTest"},
            ],
            "split_strategy": "full_sample_inference",
        },
    )
    prep_script = tmp_path / "ab_prep_s6.py"
    prep_script.write_text(
        "\n".join(
            [
                "from rda.runtime import drop_columns, load_raw_dataframe, save_prepared_dataframe",
                "save_prepared_dataframe(drop_columns(load_raw_dataframe(), ['user_id'], op='drop_column'))",
            ]
        ),
        encoding="utf-8",
    )
    analysis_script = tmp_path / "ab_analysis_s6.py"
    analysis_script.write_text(
        "\n".join(
            [
                "from rda.runtime import load_prepared_data, run_binary_ab_tests, run_continuous_ab_tests, run_srm_check",
                "df = load_prepared_data()['prepared']",
                "run_srm_check(df, 'variant', step_id='srm')",
                "run_binary_ab_tests(df, 'variant', 'converted', 'control', 'treatment', step_id='conv')",
                "run_continuous_ab_tests(df, 'variant', 'revenue_usd', 'control', 'treatment', n_boot=300, random_state=42, step_id='rev')",
            ]
        ),
        encoding="utf-8",
    )

    for rid in ("s6_cat_1", "s6_cat_2"):
        assert runner.invoke(app, ["init-run", "--dataset", str(ab_csv), "--query", "AB pricing Stage 6", "--run-id", rid, "--mode", "autonomous", "--runs-dir", str(runs_dir)]).exit_code == 0
        assert runner.invoke(app, ["submit-task-spec", "--run", rid, "--input", str(spec_file), "--runs-dir", str(runs_dir)]).exit_code == 0
        assert runner.invoke(app, ["profile-data", "--run", rid, "--runs-dir", str(runs_dir)]).exit_code == 0
        assert runner.invoke(app, ["submit-profile", "--run", rid, "--input", str(prof_file), "--runs-dir", str(runs_dir)]).exit_code == 0
        assert runner.invoke(app, ["submit-plan", "--run", rid, "--input", str(plan_file), "--runs-dir", str(runs_dir)]).exit_code == 0
        assert runner.invoke(app, ["exec-prep", "--run", rid, "--script", str(prep_script), "--runs-dir", str(runs_dir)]).exit_code == 0
        assert runner.invoke(app, ["exec-analysis", "--run", rid, "--script", str(analysis_script), "--runs-dir", str(runs_dir)]).exit_code == 0

        ledger = json.loads((runs_dir / rid / "workspace" / "metrics_ledger.json").read_text(encoding="utf-8"))["metrics"]
        report_file = _write_json(
            tmp_path / f"rep_{rid}.json",
            {
                "title": "A/B Pricing Experiment Report",
                "overall_verdict": "partially_supported",
                "executive_summary": "Evaluated pricing variants across conversion and revenue.",
                "methodology_summary": "Verified SRM, ran z-test/Fisher on conversion, and Welch/MWU/Bootstrap on revenue.",
                "claims": [
                    {
                        "claim_id": "C1",
                        "claim_type": "assumption_and_quality",
                        "support_level": "strong_support",
                        "effect_direction": "not_applicable",
                        "confidence_level": "high",
                        "statement": "Randomization balance passed SRM verification.",
                        "evidence_keys": ["srm_chi2_p_value"],
                        "cited_values": {"srm_chi2_p_value": ledger["srm_chi2_p_value"]["value"]},
                    },
                    {
                        "claim_id": "C2",
                        "claim_type": "primary_finding",
                        "support_level": "moderate_or_tentative",
                        "effect_direction": "positive",
                        "confidence_level": "medium",
                        "statement": "Treatment variant lifted conversion rate.",
                        "evidence_keys": ["converted_abs_diff", "converted_z_p_value"],
                        "cited_values": {
                            "converted_abs_diff": ledger["converted_abs_diff"]["value"],
                            "converted_z_p_value": ledger["converted_z_p_value"]["value"],
                        },
                    },
                ],
                "limitations": ["Revenue distribution violated normality requiring non-parametric and winsorized checks."],
                "recommendations": ["Evaluate long-term cohort retention alongside pricing lift."],
            },
        )
        res6 = runner.invoke(app, ["submit-report", "--run", rid, "--input", str(report_file), "--runs-dir", str(runs_dir), "--json-out"])
        assert res6.exit_code == 0, res6.output
        out6 = json.loads(res6.output)
        assert out6["warnings"] == []
        assert out6["report"]["evidence_audit"]["cited_value_fidelity_rate"] == 1.0
        md_text = Path(out6["markdown_path"]).read_text(encoding="utf-8")
        assert "## Stage 5 Assumption Checks Summary" in md_text
        assert "| `srm_chi2_p_value` |" in md_text and "`OK`" in md_text

    res_cmp = runner.invoke(app, ["compare-runs", "s6_cat_1", "s6_cat_2", "--runs-dir", str(runs_dir), "--json-out"])
    assert res_cmp.exit_code == 0, res_cmp.output
    s6 = json.loads(res_cmp.output)["stage6_report"]
    assert s6["overall_verdict_agreement"] == 1.0
    assert s6["claim_conclusions_jaccard"] == 1.0
    assert s6["cited_value_fidelity_rates"] == [1.0, 1.0]


def test_compare_runs_reports_partial_numeric_metric_stats(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    metric_sets = {
        "p_run_1": {"shared_auc": 0.90, "only_two_roc": 0.85, "unique_1": 1.0},
        "p_run_2": {"shared_auc": 0.92, "only_two_roc": 0.87, "unique_2": 2.0},
        "p_run_3": {"shared_auc": 0.91, "unique_3": 3.0},
    }
    for rid, metrics in metric_sets.items():
        rdir = runs_dir / rid
        rdir.mkdir(parents=True)
        _write_json(rdir / "manifest.json", {"run_id": rid, "plan_version": 1})
        _write_json(
            rdir / "05_execution_outputs.json",
            {
                "run_id": rid,
                "status": "success",
                "metrics_ledger": {
                    "metrics": {
                        k: {"key": k, "value": v} for k, v in metrics.items()
                    },
                    "tables": {},
                },
                "assumption_checks": [],
                "artifact_files": {},
            },
        )

    res_cmp = runner.invoke(
        app,
        ["compare-runs", "p_run_1", "p_run_2", "p_run_3", "--runs-dir", str(runs_dir), "--json-out"],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    cmp_json = json.loads(res_cmp.output)
    s5 = cmp_json["stage5_execution"]
    assert s5["common_metric_keys"] == ["shared_auc"]
    assert s5["metric_key_jaccard"] == pytest.approx(0.3333, abs=1e-4)
    assert "shared_auc" in s5["numeric_metric_stats"]
    assert s5["numeric_metric_stats"]["shared_auc"]["present_runs"] == 3
    assert "only_two_roc" not in s5["numeric_metric_stats"]
    assert list(s5["partial_numeric_metric_stats"].keys()) == ["only_two_roc"]
    assert s5["partial_numeric_metric_stats"]["only_two_roc"]["present_runs"] == 2
    assert s5["partial_numeric_metric_stats"]["only_two_roc"]["total_runs"] == 3
    assert s5["partial_numeric_metric_stats"]["only_two_roc"]["mean"] == pytest.approx(0.86)

    res_md = runner.invoke(
        app,
        ["compare-runs", "p_run_1", "p_run_2", "p_run_3", "--runs-dir", str(runs_dir)],
    )
    assert res_md.exit_code == 0, res_md.output
    assert "## Stage 5 Shared Numeric Metric Variance" in res_md.output
    assert "## Stage 5 Partially Shared Numeric Metrics (>=2 Runs)" in res_md.output
    assert "| `only_two_roc` | `2/3` |" in res_md.output


def test_compare_runs_computes_executed_methods_jaccard_independent_of_step_ids(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    specs = {
        "em_run_1": {"sid_a": "VIFCheck", "sid_b": "HistGradientBoostingClassifier"},
        "em_run_2": {"s5_vif_check": "VIFCheck", "s5_hist_gradient_boosting": "HistGradientBoostingClassifier"},
    }
    for rid, step_map in specs.items():
        rdir = runs_dir / rid
        rdir.mkdir(parents=True)
        _write_json(rdir / "manifest.json", {"run_id": rid, "plan_version": 1})
        _write_json(
            rdir / "03_plan_v1.json",
            {
                "strategy_summary": "Executed methods test",
                "steps": [
                    {
                        "step_id": sid,
                        "stage_target": "stage5_execution",
                        "description": method,
                        "method": method,
                        "parameters": {"random_state": 42},
                    }
                    for sid, method in step_map.items()
                ],
                "selected_methods": list(step_map.values()),
                "split_strategy": "stratified_train_test_cv",
            },
        )
        _write_json(
            rdir / "05_execution_outputs.json",
            {
                "run_id": rid,
                "status": "success",
                "metrics_ledger": {"metrics": {}, "tables": {}},
                "assumption_checks": [],
                "execution_audit": {"covered_step_ids": list(step_map.keys())},
                "artifact_files": {},
            },
        )

    res_cmp = runner.invoke(
        app,
        ["compare-runs", "em_run_1", "em_run_2", "--runs-dir", str(runs_dir), "--json-out"],
    )
    assert res_cmp.exit_code == 0, res_cmp.output
    s5 = json.loads(res_cmp.output)["stage5_execution"]
    assert s5["executed_step_ids_jaccard"] == 0.0
    assert s5["executed_methods_jaccard"] == 1.0

    res_md = runner.invoke(
        app,
        ["compare-runs", "em_run_1", "em_run_2", "--runs-dir", str(runs_dir)],
    )
    assert res_md.exit_code == 0, res_md.output
    assert "| Stage 5 (Execution) | Executed methods Jaccard | `1.0` |" in res_md.output
