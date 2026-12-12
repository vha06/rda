"""Tests for Pydantic schemas, StageGatekeeper invariants, DAG validation, and replan bounds."""

from pathlib import Path

import json
import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from rda.catalogs import STAGE1_CATALOG_VERSION
from rda.cli import app
from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.state import RunManager
from rda.policies import VanillaPolicy
from rda.schemas import (
    AnalysisPlan,
    ColumnRoleAssignment,
    PlanStep,
    RawSchemaSnapshot,
    TaskSpec,
)
from rda.tools.ingestion import extract_raw_schema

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
                method="clean",
                depends_on=["s2"],
            ),
            PlanStep(
                step_id="s2",
                stage_target="stage5_execution",
                description="Step 2",
                method="model",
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
                method="clean",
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
