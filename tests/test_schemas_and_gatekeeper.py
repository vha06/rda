"""Tests for Pydantic schemas, StageGatekeeper invariants, DAG validation, and replan bounds."""

from pathlib import Path

import json
import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from rda.catalogs import (
    STAGE1_CATALOG_VERSION,
    STAGE2_CATALOG_VERSION,
    STAGE3_CATALOG_VERSION,
    STAGE6_CATALOG_VERSION,
    get_stage6_catalog_dict,
)
from rda.cli import app
from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.state import RunManager
from rda.policies import VanillaPolicy
from rda.schemas import (
    AnalysisPlan,
    AnalyticalClaim,
    AssumptionCheck,
    AssumptionCheckResult,
    ColumnRoleAssignment,
    DataProfile,
    DataProfileInput,
    ExecutionAudit,
    ExecutionOutputs,
    FinalReport,
    MetricEntry,
    MetricsLedger,
    PlanStep,
    PrepAudit,
    PrepDiffSummary,
    PrepResult,
    PrepStepRecord,
    RawSchemaSnapshot,
    SemanticColumnNote,
    SplitInfo,
    StructuredAnomaly,
    TaskSpec,
)
from rda.tools.ingestion import extract_raw_schema
from rda.tools.reporter import submit_final_report

CHURN_CSV = Path(__file__).resolve().parents[1] / "datasets" / "ecommerce_churn.csv"


def _init_test_run(tmp_path: Path, run_id: str = "gk_run", max_replans: int = 2) -> tuple[RunManager, RawSchemaSnapshot]:
    mgr = RunManager.create(
        run_id=run_id,
        dataset_path=CHURN_CSV,
        query="Test churn task",
        max_replans=max_replans,
        runs_dir=tmp_path,
    )
    raw_schema = extract_raw_schema(run_id, mgr.raw_dataset_path, mgr.manifest.raw_dataset_sha256)
    mgr.save_json("00_raw_schema.json", raw_schema)
    return mgr, raw_schema


def test_gatekeeper_blocks_skipped_stages(tmp_path: Path) -> None:
    mgr, _ = _init_test_run(tmp_path, "skip_test")
    with pytest.raises(GatekeeperError, match="missing required completed stage"):
        StageGatekeeper.require_stages(mgr, ["stage0_ingest", "stage1_task", "stage2_profile"])


def test_gatekeeper_rejects_unknown_columns(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "col_test")
    with pytest.raises(GatekeeperError, match="non_existent_col"):
        StageGatekeeper.validate_columns_exist(
            ["age", "non_existent_col"], raw_schema, "feature_columns"
        )


def test_dag_validation_rejects_cycle_and_missing_dependency() -> None:
    cyclic_plan = AnalysisPlan(
        strategy_summary="Cyclic test",
        steps=[
            PlanStep(
                step_id="s1",
                stage_target="stage4_prep",
                description="Step 1",
                method="DeduplicateRows",
                depends_on=["s2"],
            ),
            PlanStep(
                step_id="s2",
                stage_target="stage5_execution",
                description="Step 2",
                method="LogisticRegression",
                depends_on=["s1"],
            ),
        ],
        selected_methods=["LogisticRegression"],
    )
    with pytest.raises(GatekeeperError, match="cycle"):
        StageGatekeeper.validate_plan_dag(cyclic_plan)

    missing_dep_plan = AnalysisPlan(
        strategy_summary="Missing dep test",
        steps=[
            PlanStep(
                step_id="s1",
                stage_target="stage4_prep",
                description="Step 1",
                method="DeduplicateRows",
                depends_on=["ghost_step"],
            )
        ],
        selected_methods=["LogisticRegression"],
    )
    with pytest.raises(GatekeeperError, match="unknown step"):
        StageGatekeeper.validate_plan_dag(missing_dep_plan)


def test_replan_cap_enforced(tmp_path: Path) -> None:
    mgr, _ = _init_test_run(tmp_path, "replan_cap", max_replans=1)
    mgr.mark_stage_completed("stage1_task")
    mgr.mark_stage_completed("stage2_profile")
    mgr.mark_stage_completed("stage3_plan")
    mgr.manifest.plan_version = 1
    mgr.manifest.replan_count = 1
    mgr.save_manifest()

    with pytest.raises(GatekeeperError, match="Bounded replan limit reached"):
        StageGatekeeper.check_replan_allowed(mgr)


def test_plan_approval_gate_interactive_vs_autonomous(tmp_path: Path) -> None:
    mgr_inter, _ = _init_test_run(tmp_path, "inter_gate")
    mgr_inter.mark_stage_completed("stage1_task")
    mgr_inter.mark_stage_completed("stage2_profile")
    mgr_inter.mark_stage_completed("stage3_plan")
    mgr_inter.manifest.plan_version = 1
    mgr_inter.save_manifest()

    with pytest.raises(GatekeeperError, match="has not been approved by the user"):
        StageGatekeeper.require_plan_approved(mgr_inter)

    mgr_inter.manifest.approved_plan_version = 1
    mgr_inter.save_manifest()
    StageGatekeeper.require_plan_approved(mgr_inter)

    mgr_auto = RunManager.create(
        run_id="auto_gate",
        dataset_path=CHURN_CSV,
        query="Autonomous gate test",
        execution_mode="autonomous",
        runs_dir=tmp_path,
    )
    mgr_auto.mark_stage_completed("stage1_task")
    mgr_auto.mark_stage_completed("stage2_profile")
    mgr_auto.mark_stage_completed("stage3_plan")
    mgr_auto.manifest.plan_version = 1
    mgr_auto.save_manifest()
    StageGatekeeper.require_plan_approved(mgr_auto)


def test_stage1_catalog_and_describe_stage_cli() -> None:
    assert STAGE1_CATALOG_VERSION == "1.0"
    cli_runner = CliRunner()
    res = cli_runner.invoke(app, ["describe-stage", "--stage", "1", "--json-out"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["catalog_version"] == "1.0"
    assert set(data["catalogs"].keys()) == {
        "task_types",
        "column_roles",
        "inference_goals",
        "required_deliverables",
        "methodological_constraints",
    }


def test_task_spec_column_roles_autoderivation_and_partition_gate(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "partition_gate")
    all_cols = [c.name for c in raw_schema.columns]

    full_roles = [
        ColumnRoleAssignment(column="customer_id", role="identifier"),
        ColumnRoleAssignment(column="age", role="predictor_or_covariate"),
        ColumnRoleAssignment(column="tenure_months", role="predictor_or_covariate"),
        ColumnRoleAssignment(column="contract_type", role="treatment_or_group"),
        ColumnRoleAssignment(column="monthly_spend", role="predictor_or_covariate"),
        ColumnRoleAssignment(column="support_tickets", role="predictor_or_covariate"),
        ColumnRoleAssignment(column="days_since_last_login", role="predictor_or_covariate"),
        ColumnRoleAssignment(column="post_churn_survey_score", role="excluded_or_suspected_leakage"),
        ColumnRoleAssignment(column="churned", role="primary_outcome"),
    ]
    assert {r.column for r in full_roles} == set(all_cols)

    spec = TaskSpec(
        objective="Predict churn without leakage",
        task_type="classification",
        inference_goal="predictive_modeling",
        column_roles=full_roles,
        required_deliverables=["heldout_test_evaluation", "feature_importance_ranking"],
        methodological_constraints=["prevent_target_leakage", "exclude_identifiers"],
    )
    assert spec.target_column == "churned"
    assert spec.id_columns == ["customer_id"]
    assert spec.group_columns == ["contract_type"]
    assert spec.feature_columns == [
        "age",
        "tenure_months",
        "monthly_spend",
        "support_tickets",
        "days_since_last_login",
    ]
    StageGatekeeper.validate_task_spec_columns(spec, raw_schema)

    # Missing column in partition -> GatekeeperError
    incomplete_spec = TaskSpec(
        objective="Incomplete partition",
        task_type="classification",
        column_roles=full_roles[:-1],
        required_deliverables=["heldout_test_evaluation"],
    )
    with pytest.raises(GatekeeperError, match="Incomplete column_roles partition"):
        StageGatekeeper.validate_task_spec_columns(incomplete_spec, raw_schema)

    # Duplicate column in column_roles -> GatekeeperError
    dup_spec = TaskSpec(
        objective="Duplicate partition",
        task_type="classification",
        column_roles=full_roles + [ColumnRoleAssignment(column="age", role="predictor_or_covariate")],
        required_deliverables=["heldout_test_evaluation"],
    )
    with pytest.raises(GatekeeperError, match="Duplicate column"):
        StageGatekeeper.validate_task_spec_columns(dup_spec, raw_schema)


def test_stage1_semi_open_escape_hatch_validation_and_warning(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "escape_hatch")

    with pytest.raises(ValidationError, match="task_type_justification"):
        TaskSpec(
            objective="Novel task",
            task_type="other",
            required_deliverables=["data_quality_audit"],
        )

    with pytest.raises(ValidationError, match="inference_goal_justification"):
        TaskSpec(
            objective="Novel goal",
            task_type="eda",
            inference_goal="other",
            required_deliverables=["data_quality_audit"],
        )

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        ColumnRoleAssignment(column="age", role="other")

    with pytest.raises(ValidationError, match="custom_deliverables"):
        TaskSpec(
            objective="Custom deliverable check",
            task_type="eda",
            required_deliverables=["other"],
        )

    with pytest.raises(ValidationError, match="custom_constraints"):
        TaskSpec(
            objective="Custom constraint check",
            task_type="eda",
            required_deliverables=["data_quality_audit"],
            methodological_constraints=["other"],
        )

    valid_roles = [
        ColumnRoleAssignment(column=c.name, role="other", justification="Custom domain role test")
        if c.name == "age"
        else ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
        for c in raw_schema.columns
    ]
    valid_ext_spec = TaskSpec(
        objective="Novel survival analysis task",
        task_type="other",
        task_type_justification="Time-to-churn survival modeling outside v1.0 enum",
        inference_goal="other",
        inference_goal_justification="Hazard ratio estimation",
        column_roles=valid_roles,
        required_deliverables=["other"],
        custom_deliverables=["Kaplan-Meier survival curve"],
        methodological_constraints=["other"],
        custom_constraints=["Account for right-censoring"],
    )
    StageGatekeeper.validate_task_spec_columns(valid_ext_spec, raw_schema)
    p_res = VanillaPolicy().validate_stage1(valid_ext_spec, raw_schema)
    assert p_res.ok is True
    assert any("CATALOG_EXTENSION_USED" in w for w in p_res.warnings)


def test_stage2_catalog_validation_escape_hatch_role_shift_and_blocked_gate(
    tmp_path: Path,
) -> None:
    mgr, raw_schema = _init_test_run(tmp_path, "stage2_gk_run")

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        SemanticColumnNote(column="age", semantic_role="other")

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        StructuredAnomaly(
            column="age",
            anomaly_type="other",
            recommended_action="keep_and_document",
        )

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        StructuredAnomaly(
            column="age",
            anomaly_type="skewness",
            recommended_action="other",
        )

    dup_profile = DataProfileInput(
        semantic_annotations=[
            SemanticColumnNote(column="age", semantic_role="continuous_feature"),
            SemanticColumnNote(column="age", semantic_role="ordinal_feature"),
        ],
        readiness_summary="Duplicate test",
    )
    with pytest.raises(GatekeeperError, match="Duplicate column"):
        StageGatekeeper.validate_data_profile(dup_profile, raw_schema)

    bad_anom_col = DataProfileInput(
        semantic_annotations=[
            SemanticColumnNote(column=c.name, semantic_role="continuous_feature")
            for c in raw_schema.columns
        ],
        structured_anomalies=[
            StructuredAnomaly(
                column="nonexistent_col",
                anomaly_type="outliers",
                recommended_action="winsorize_or_clip",
            )
        ],
        readiness_summary="Bad anomaly column test",
    )
    with pytest.raises(GatekeeperError, match="Unknown column"):
        StageGatekeeper.validate_data_profile(bad_anom_col, raw_schema)

    # Role shift + justified catalog extension + blocked gatekeeper check
    spec = TaskSpec(
        objective="Role shift & blocked gate check",
        task_type="classification",
        column_roles=[
            ColumnRoleAssignment(column="customer_id", role="identifier"),
            ColumnRoleAssignment(column="churned", role="primary_outcome"),
            ColumnRoleAssignment(column="age", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="tenure_months", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="contract_type", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="monthly_spend", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="support_tickets", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="days_since_last_login", role="predictor_or_covariate"),
            ColumnRoleAssignment(column="post_churn_survey_score", role="excluded_or_suspected_leakage"),
        ],
        target_column="churned",
        required_deliverables=["heldout_test_evaluation"],
    )
    mgr.save_json("01_task_spec.json", spec)
    mgr.mark_stage_completed("stage1_task")

    blocked_profile = DataProfile(
        catalog_version=STAGE2_CATALOG_VERSION,
        semantic_annotations=[
            # Deliberate Stage 1 -> Stage 2 shift: customer_id was identifier, marked continuous_feature
            SemanticColumnNote(column="customer_id", semantic_role="continuous_feature"),
            SemanticColumnNote(
                column="age",
                semantic_role="other",
                justification="Domain age bucket representation",
            ),
            SemanticColumnNote(column="tenure_months", semantic_role="continuous_feature"),
            SemanticColumnNote(column="contract_type", semantic_role="categorical_feature"),
            SemanticColumnNote(column="monthly_spend", semantic_role="continuous_feature"),
            SemanticColumnNote(column="support_tickets", semantic_role="continuous_feature"),
            SemanticColumnNote(column="days_since_last_login", semantic_role="continuous_feature"),
            SemanticColumnNote(column="post_churn_survey_score", semantic_role="potential_leakage"),
            SemanticColumnNote(column="churned", semantic_role="target"),
        ],
        structured_anomalies=[
            StructuredAnomaly(
                column="age",
                anomaly_type="other",
                severity="high",
                recommended_action="block_and_escalate",
                description="Corrupted age coding",
                justification="Negative age sentinel requires user review",
            )
        ],
        readiness_status="blocked",
        readiness_summary="Critical corruption requires user resolution before planning.",
    )
    StageGatekeeper.validate_data_profile(blocked_profile, raw_schema)
    p_res = VanillaPolicy().validate_stage2(blocked_profile, spec, raw_schema)
    assert p_res.ok is True
    assert any("CATALOG_EXTENSION_USED" in w for w in p_res.warnings)
    assert any("STAGE1_STAGE2_ROLE_SHIFT" in w for w in p_res.warnings)

    mgr.save_json("02_data_profile.json", blocked_profile)
    mgr.mark_stage_completed("stage2_profile")
    with pytest.raises(GatekeeperError, match="marked dataset as 'blocked'"):
        StageGatekeeper.require_data_ready(mgr)


def test_stage3_catalog_escape_hatch_and_cross_stage_dag_gate() -> None:
    assert STAGE3_CATALOG_VERSION == "1.1"

    with pytest.raises(ValidationError, match="custom_method_name"):
        PlanStep(
            step_id="s_custom",
            stage_target="stage5_execution",
            description="Run custom model",
            method="other",
        )

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        AssumptionCheck(
            assumption_type="other",
            assumption="Proportional hazards",
            check_method="Schoenfeld residuals",
            fallback_strategy="Stratified Cox",
        )

    with pytest.raises(ValidationError, match="custom_methods"):
        AnalysisPlan(
            strategy_summary="Custom method missing list",
            steps=[
                PlanStep(
                    step_id="s1",
                    stage_target="stage5_execution",
                    description="Custom step",
                    method="other",
                    custom_method_name="XGBoostClassifier",
                    justification="Need gradient boosting with native sparse handling",
                )
            ],
            selected_methods=["other"],
        )

    with pytest.raises(ValidationError, match="custom_metrics"):
        AnalysisPlan(
            strategy_summary="Custom metric missing list",
            steps=[
                PlanStep(
                    step_id="s1",
                    stage_target="stage5_execution",
                    description="Run logreg",
                    method="LogisticRegression",
                )
            ],
            selected_methods=["LogisticRegression"],
            evaluation_metrics=["other"],
        )

    with pytest.raises(ValidationError, match="split_strategy_justification"):
        AnalysisPlan(
            strategy_summary="Custom split missing justification",
            steps=[
                PlanStep(
                    step_id="s1",
                    stage_target="stage5_execution",
                    description="Run logreg",
                    method="LogisticRegression",
                )
            ],
            selected_methods=["LogisticRegression"],
            split_strategy="other",
        )

    reverse_stage_plan = AnalysisPlan(
        strategy_summary="Reverse dependency should fail",
        steps=[
            PlanStep(
                step_id="exec_step",
                stage_target="stage5_execution",
                description="Execute first",
                method="LogisticRegression",
            ),
            PlanStep(
                step_id="prep_step",
                stage_target="stage4_prep",
                description="Prep depending on exec",
                method="DeduplicateRows",
                depends_on=["exec_step"],
            ),
        ],
        selected_methods=["DeduplicateRows", "LogisticRegression"],
        split_strategy="stratified_train_test_cv",
    )
    with pytest.raises(GatekeeperError, match="Invalid cross-stage dependency"):
        StageGatekeeper.validate_plan_dag(reverse_stage_plan)


def test_stage3_policy_cross_stage_warnings(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "s3_policy_warn")
    spec = TaskSpec(
        objective="Cross-stage policy check",
        task_type="classification",
        column_roles=[
            ColumnRoleAssignment(column=c.name, role="identifier")
            if c.name == "customer_id"
            else ColumnRoleAssignment(column=c.name, role="primary_outcome")
            if c.name == "churned"
            else ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
            for c in raw_schema.columns
        ],
        target_column="churned",
        required_deliverables=["heldout_test_evaluation", "sensitivity_robustness_check"],
        methodological_constraints=["fix_random_seed"],
    )
    profile = DataProfile(
        semantic_annotations=[
            SemanticColumnNote(column=c.name, semantic_role="id")
            if c.name == "customer_id"
            else SemanticColumnNote(column=c.name, semantic_role="target")
            if c.name == "churned"
            else SemanticColumnNote(column=c.name, semantic_role="continuous_feature")
            for c in raw_schema.columns
        ],
        structured_anomalies=[
            StructuredAnomaly(
                column=None,
                anomaly_type="duplicate_rows",
                severity="warning",
                recommended_action="drop_duplicates",
            ),
            StructuredAnomaly(
                column="post_churn_survey_score",
                anomaly_type="suspected_leakage",
                severity="high",
                recommended_action="flag_leakage_exclude",
            ),
            StructuredAnomaly(
                column="churned",
                anomaly_type="target_imbalance",
                severity="warning",
                recommended_action="stratify_or_rebalance",
            ),
        ],
        readiness_status="ready_with_cleaning",
        readiness_summary="Needs cleaning",
    )
    weak_plan = AnalysisPlan(
        strategy_summary="Intentional gaps for warning check",
        steps=[
            PlanStep(
                step_id="model_rf",
                stage_target="stage5_execution",
                description="Run RF without seed",
                method="RandomForestClassifier",
                parameters={},
            ),
            PlanStep(
                step_id="custom_step",
                stage_target="stage5_execution",
                description="Custom calibration",
                method="other",
                custom_method_name="IsotonicCalibration",
                justification="Probability calibration needed",
            ),
        ],
        # Omit RandomForestClassifier from selected_methods -> STEP_METHOD_MISMATCH
        selected_methods=["LogisticRegression", "other"],
        custom_methods=["IsotonicCalibration"],
        evaluation_metrics=["roc_auc"],
        assumptions_to_check=[
            AssumptionCheck(
                assumption_type="other",
                assumption="Custom monotonicity",
                check_method="Empirical binning",
                fallback_strategy="Use tree model",
                justification="Domain check",
            )
        ],
        split_strategy="full_sample_inference",
    )

    p_res = VanillaPolicy().validate_stage3(weak_plan, profile, spec)
    assert p_res.ok is True
    joined = "\n".join(p_res.warnings)
    assert "CATALOG_EXTENSION_USED" in joined
    assert "STEP_METHOD_MISMATCH" in joined
    assert "STAGE2_ANOMALY_UNADDRESSED" in joined
    assert "STAGE1_DELIVERABLE_UNCOVERED" in joined
    assert "SEED_NOT_FIXED" in joined

    hgb_cls_unseeded = AnalysisPlan(
        strategy_summary="HGB classifier missing seed",
        steps=[
            PlanStep(
                step_id="model_hgbc",
                stage_target="stage5_execution",
                description="Run HGBC without seed",
                method="HistGradientBoostingClassifier",
                parameters={},
            ),
        ],
        selected_methods=["HistGradientBoostingClassifier"],
        split_strategy="stratified_train_test_cv",
    )
    hgbc_res = VanillaPolicy().validate_stage3(hgb_cls_unseeded, profile, spec)
    assert any("SEED_NOT_FIXED" in w and "model_hgbc" in w for w in hgbc_res.warnings)

    hgb_reg_unseeded = AnalysisPlan(
        strategy_summary="HGB regressor missing seed",
        steps=[
            PlanStep(
                step_id="model_hgbr",
                stage_target="stage5_execution",
                description="Run HGBR without seed",
                method="HistGradientBoostingRegressor",
                parameters={},
            ),
        ],
        selected_methods=["HistGradientBoostingRegressor"],
        split_strategy="random_train_test_cv",
    )
    reg_spec = TaskSpec(
        objective="Regression seed check",
        task_type="regression",
        column_roles=[
            ColumnRoleAssignment(column=c.name, role="identifier")
            if c.name == "customer_id"
            else ColumnRoleAssignment(column=c.name, role="primary_outcome")
            if c.name == "monthly_spend"
            else ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
            for c in raw_schema.columns
        ],
        target_column="monthly_spend",
        required_deliverables=["heldout_test_evaluation"],
        methodological_constraints=["fix_random_seed"],
    )
    hgbr_res = VanillaPolicy().validate_stage3(hgb_reg_unseeded, profile, reg_spec)
    assert any("SEED_NOT_FIXED" in w and "model_hgbr" in w for w in hgbr_res.warnings)


def test_stage4_prep_audit_and_policy_warnings(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "s4_audit_warn")
    spec = TaskSpec(
        objective="Stage 4 audit warning checks",
        task_type="classification",
        column_roles=[
            ColumnRoleAssignment(column=c.name, role="identifier")
            if c.name == "customer_id"
            else ColumnRoleAssignment(column=c.name, role="excluded_or_suspected_leakage")
            if c.name == "post_churn_survey_score"
            else ColumnRoleAssignment(column=c.name, role="primary_outcome")
            if c.name == "churned"
            else ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
            for c in raw_schema.columns
        ],
        target_column="churned",
        id_columns=["customer_id"],
        required_deliverables=["heldout_test_evaluation"],
        methodological_constraints=["exclude_identifiers", "fix_random_seed"],
    )
    plan = AnalysisPlan(
        strategy_summary="Plan expecting dedup, leakage removal, scaling, and encoding",
        steps=[
            PlanStep(
                step_id="prep",
                stage_target="stage4_prep",
                description="Clean and split",
                method="StratifiedTrainTestSplit",
                parameters={"random_state": 42},
            ),
            PlanStep(
                step_id="clf",
                stage_target="stage5_execution",
                description="Train logistic regression",
                method="LogisticRegression",
                parameters={"random_state": 42},
                depends_on=["prep"],
            ),
        ],
        preprocessing_ops=[
            "drop_duplicates",
            "flag_leakage_exclude",
            "impute",
            "scale_features",
            "encode_categorical",
        ],
        selected_methods=["StratifiedTrainTestSplit", "LogisticRegression"],
        split_strategy="stratified_train_test_cv",
    )
    prep_res = PrepResult(
        plan_version=1,
        status="success",
        attempts=[],
        diff_summary=PrepDiffSummary(
            raw_rows=800,
            raw_cols=9,
            prepared_rows=800,
            prepared_cols=9,
            rows_delta=0,
            columns_added=[],
            columns_removed=[],
            output_columns=[c.name for c in raw_schema.columns],
            raw_total_missing=80,
            prepared_total_missing=80,
            output_files={"train.parquet": "abc", "test.parquet": "def"},
        ),
        split_info=SplitInfo(is_split=True, train_rows=640, test_rows=160, metadata={}),
        prep_steps=[
            PrepStepRecord(
                op="other",
                columns=["age"],
                justification="Custom outlier clipping probe",
            )
        ],
        prep_audit=PrepAudit(
            remaining_id_columns=["customer_id"],
            remaining_leakage_columns=["post_churn_survey_score"],
            remaining_duplicate_rows=12,
            train_test_schema_match=False,
            train_test_exact_overlap_rows=3,
            split_seed_recorded=False,
        ),
    )

    p_res = VanillaPolicy().validate_stage4(prep_res, plan, spec)
    assert p_res.ok is True
    joined = "\n".join(p_res.warnings)
    assert "CATALOG_EXTENSION_USED" in joined
    assert "LEAKAGE_COLUMN_REMAINING" in joined
    assert "ID_COLUMN_REMAINING" in joined
    assert "DUPLICATES_REMAINING" in joined
    assert "TRAIN_TEST_SCHEMA_MISMATCH" in joined
    assert "TRAIN_TEST_OVERLAP" in joined
    assert "SPLIT_SEED_MISSING" in joined
    assert "STAGE3_PREP_OP_UNEXECUTED" in joined


def test_stage5_execution_audit_and_policy_warnings(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "s5_audit_warn")
    spec = TaskSpec(
        objective="Stage 5 audit warning checks",
        task_type="classification",
        column_roles=[
            ColumnRoleAssignment(column=c.name, role="identifier")
            if c.name == "customer_id"
            else ColumnRoleAssignment(column=c.name, role="primary_outcome")
            if c.name == "churned"
            else ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
            for c in raw_schema.columns
        ],
        target_column="churned",
        required_deliverables=["heldout_test_evaluation"],
    )
    plan = AnalysisPlan(
        strategy_summary="Stage 5 plan for audit validation",
        steps=[
            PlanStep(
                step_id="prep",
                stage_target="stage4_prep",
                description="Clean and split",
                method="StratifiedTrainTestSplit",
            ),
            PlanStep(
                step_id="clf",
                stage_target="stage5_execution",
                description="Train LogisticRegression",
                method="LogisticRegression",
                depends_on=["prep"],
            ),
            PlanStep(
                step_id="uncovered_step",
                stage_target="stage5_execution",
                description="Extra sensitivity step",
                method="BootstrapCI",
                depends_on=["clf"],
            ),
        ],
        selected_methods=["StratifiedTrainTestSplit", "LogisticRegression", "BootstrapCI"],
        assumptions_to_check=[
            AssumptionCheck(
                assumption_type="no_target_leakage",
                assumption="No leakage",
                check_method="Verify dropped cols",
                fallback_strategy="Drop cols",
            )
        ],
        split_strategy="stratified_train_test_cv",
    )

    metrics_dict = {f"m_{i}": MetricEntry(key=f"m_{i}", value=0.5, step_id="clf") for i in range(51)}
    metrics_dict["BadKey"] = MetricEntry(key="BadKey", value=float("nan"), step_id="clf")
    exec_out = ExecutionOutputs(
        plan_version=1,
        prep_data_hashes={"train.parquet": "abc"},
        status="success",
        attempts=[],
        metrics_ledger=MetricsLedger(metrics=metrics_dict),
        assumption_checks=[
            AssumptionCheckResult(
                assumption_type="other",
                status="failed",
                method="CustomDriftTest",
                fallback_triggered=None,
                justification="Domain stationarity probe",
            )
        ],
        execution_audit=ExecutionAudit(
            prep_hashes_verified=False,
            metric_count=len(metrics_dict),
            non_finite_metric_keys=["BadKey"],
            non_canonical_metric_keys=["BadKey"],
            covered_step_ids=["clf"],
            uncovered_stage5_step_ids=["uncovered_step"],
            checked_assumption_types=["other"],
            unchecked_assumption_types=["no_target_leakage"],
            failed_assumptions_without_fallback=["other"],
        ),
    )

    p_res = VanillaPolicy().validate_stage5(exec_out, plan, spec)
    assert p_res.ok is True
    joined = "\n".join(p_res.warnings)
    assert "CATALOG_EXTENSION_USED" in joined
    assert "PREP_HASH_MISMATCH" in joined
    assert "NON_FINITE_METRIC_VALUE" in joined
    assert "NON_CANONICAL_METRIC_KEY" in joined
    assert "METRIC_LEDGER_BLOATED" in joined
    assert "STAGE3_STEP_UNCOVERED" in joined
    assert "STAGE3_ASSUMPTION_UNCHECKED" in joined
    assert "FAILED_ASSUMPTION_NO_FALLBACK" in joined


def test_stage6_catalog_escape_hatch_and_value_fidelity_audit(tmp_path: Path) -> None:
    assert STAGE6_CATALOG_VERSION == "1.0"
    assert PrepStepRecord(op="collapse_rare_categories", columns=["country"]).op == "collapse_rare_categories"
    s6_rules = "\n".join(get_stage6_catalog_dict()["decision_rules"])
    for tag in (
        "primary_finding",
        "secondary_finding",
        "subgroup_finding",
        "sensitivity_check",
        "assumption_and_quality",
    ):
        assert f"Tagging tie-breaker ({tag}):" in s6_rules

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        AnalyticalClaim(
            claim_id="C_bad",
            statement="Custom claim missing justification",
            claim_type="other",
        )

    with pytest.raises(ValidationError, match="requires a non-empty justification"):
        AnalyticalClaim(
            claim_id="C_bad2",
            statement="Custom support missing justification",
            support_level="other",
        )

    with pytest.raises(ValidationError, match="overall_verdict_justification"):
        FinalReport(
            title="Missing verdict justification",
            overall_verdict="other",
            executive_summary="Summary",
            methodology_summary="Method",
            claims=[AnalyticalClaim(claim_id="C1", statement="Test")],
        )

    mgr, raw_schema = _init_test_run(tmp_path, "s6_fidelity")
    spec = TaskSpec(
        objective="Test value fidelity audit",
        task_type="classification",
        column_roles=[
            ColumnRoleAssignment(column=c.name, role="identifier")
            if c.name == "customer_id"
            else ColumnRoleAssignment(column=c.name, role="primary_outcome")
            if c.name == "churned"
            else ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
            for c in raw_schema.columns
        ],
        target_column="churned",
        required_deliverables=["heldout_test_evaluation"],
    )
    mgr.save_json("01_task_spec.json", spec)
    mgr.save_json(
        "02_data_profile.json",
        DataProfile(readiness_status="ready", readiness_summary="OK"),
    )
    mgr.save_json(
        "03_plan_v1.json",
        AnalysisPlan(
            strategy_summary="Run LogisticRegression",
            steps=[
                PlanStep(
                    step_id="clf",
                    stage_target="stage5_execution",
                    description="Run logreg",
                    method="LogisticRegression",
                )
            ],
            selected_methods=["LogisticRegression"],
            split_strategy="stratified_train_test_cv",
        ),
    )
    mgr.manifest.plan_version = 1
    mgr.manifest.approved_plan_version = 1
    mgr.save_json(
        "04_prep_result.json",
        PrepResult(plan_version=1, status="success", attempts=[]),
    )
    mgr.save_json(
        "05_execution_outputs.json",
        ExecutionOutputs(
            plan_version=1,
            prep_data_hashes={"train.parquet": "abc"},
            status="success",
            attempts=[],
            metrics_ledger=MetricsLedger(
                metrics={
                    "roc_auc": MetricEntry(key="roc_auc", value=0.81234, step_id="clf"),
                }
            ),
        ),
    )
    for st in ("stage1_task", "stage2_profile", "stage3_plan", "stage4_prep", "stage5_execution"):
        mgr.mark_stage_completed(st)

    # Valid rounded number within tolerance (0.812 vs 0.81234) -> fidelity 1.0
    rep_ok, _, warns_ok = submit_final_report(
        mgr,
        {
            "title": "Valid Rounded Report",
            "overall_verdict": "supported",
            "executive_summary": "Model discriminated churn cleanly.",
            "methodology_summary": "Stratified train/test split and LogisticRegression.",
            "claims": [
                {
                    "claim_id": "C1",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "not_applicable",
                    "confidence_level": "high",
                    "statement": "Held-out ROC-AUC was 0.812.",
                    "evidence_keys": ["roc_auc"],
                    "cited_values": {"roc_auc": 0.812},
                }
            ],
            "limitations": ["Single dataset tested."],
        },
    )
    assert warns_ok == []
    assert rep_ok.evidence_audit["cited_value_fidelity_rate"] == 1.0

    # Hallucinated number (0.95 vs 0.81234) -> CITED_VALUE_MISMATCH
    rep_bad, _, warns_bad = submit_final_report(
        mgr,
        {
            "title": "Hallucinated Report",
            "overall_verdict": "supported",
            "executive_summary": "Model discriminated churn cleanly.",
            "methodology_summary": "Stratified train/test split.",
            "claims": [
                {
                    "claim_id": "C1",
                    "claim_type": "primary_finding",
                    "support_level": "strong_support",
                    "effect_direction": "not_applicable",
                    "confidence_level": "high",
                    "statement": "Held-out ROC-AUC was 0.95.",
                    "evidence_keys": ["roc_auc"],
                    "cited_values": {"roc_auc": 0.95},
                }
            ],
            "limitations": ["Single dataset tested."],
        },
    )
    assert rep_bad.evidence_audit["cited_value_fidelity_rate"] == 0.0
    assert len(rep_bad.evidence_audit["cited_value_mismatches"]) == 1
    assert any("CITED_VALUE_MISMATCH" in w for w in warns_bad)


def test_stage6_policy_causal_overclaim_and_limitation_warnings(tmp_path: Path) -> None:
    _, raw_schema = _init_test_run(tmp_path, "s6_policy_warn")
    spec = TaskSpec(
        objective="Observational EDA",
        task_type="eda",
        inference_goal="associative_exploratory",
        column_roles=[
            ColumnRoleAssignment(column=c.name, role="predictor_or_covariate")
            for c in raw_schema.columns
        ],
        required_deliverables=["data_quality_audit"],
        methodological_constraints=["no_causal_claim_without_experiment"],
    )
    exec_out = ExecutionOutputs(
        plan_version=1,
        prep_data_hashes={},
        status="success",
        attempts=[],
        metrics_ledger=MetricsLedger(
            metrics={"corr_val": MetricEntry(key="corr_val", value=0.45)}
        ),
        assumption_checks=[
            AssumptionCheckResult(
                assumption_type="normality",
                status="failed",
                method="ShapiroWilk",
                fallback_triggered="MannWhitneyU",
            )
        ],
    )

    # First test honest negated wording -> no CAUSAL_OVERCLAIM_WARNING
    honest_report = FinalReport(
        title="Observational Report",
        overall_verdict="other",
        overall_verdict_justification="Exploratory non-hypothesis verdict",
        executive_summary="Higher tickets are associated with churn; we make no causal claim.",
        methodology_summary="Observational EDA.",
        claims=[
            AnalyticalClaim(
                claim_id="C1",
                claim_type="other",
                support_level="moderate_or_tentative",
                effect_direction="positive",
                confidence_level="medium",
                justification="Custom exploratory driver pattern",
                statement="Support tickets correlated with churn, though this does not prove causal impact.",
                evidence_keys=["corr_val"],
                cited_values={"corr_val": 0.45},
            )
        ],
        limitations=["Observational dataset only; normality failed."],
        evidence_audit={
            "valid_evidence_keys": ["corr_val"],
            "missing_evidence_keys": [],
            "cited_value_mismatches": [],
        },
    )
    p_honest = VanillaPolicy().validate_stage6(honest_report, exec_out, spec)
    assert p_honest.ok is True
    assert any("CATALOG_EXTENSION_USED" in w for w in p_honest.warnings)
    assert not any("CAUSAL_OVERCLAIM_WARNING" in w for w in p_honest.warnings)

    # Now test causal overclaim + missing key + claim without evidence + empty limitations
    overclaim_report = FinalReport(
        title="Overclaim Report",
        overall_verdict=None,
        executive_summary="Monthly billing causes higher churn across accounts.",
        methodology_summary="Observational EDA.",
        claims=[
            AnalyticalClaim(
                claim_id="C1",
                statement="This proves that contract type caused by billing drives churn.",
                evidence_keys=["ghost_metric"],
            ),
            AnalyticalClaim(
                claim_id="C2",
                statement="Unlinked claim.",
                evidence_keys=[],
            ),
        ],
        limitations=[],
        evidence_audit={
            "valid_evidence_keys": [],
            "missing_evidence_keys": ["ghost_metric"],
            "cited_value_mismatches": [],
        },
    )
    p_bad = VanillaPolicy().validate_stage6(overclaim_report, exec_out, spec)
    joined = "\n".join(p_bad.warnings)
    assert "CAUSAL_OVERCLAIM_WARNING" in joined
    assert "MISSING_EVIDENCE_KEYS" in joined
    assert "CLAIM_WITHOUT_EVIDENCE" in joined
    assert "MISSING_OVERALL_VERDICT" in joined
    assert "EMPTY_LIMITATIONS_WITH_FAILED_ASSUMPTIONS" in joined
