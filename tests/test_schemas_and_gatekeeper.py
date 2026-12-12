"""Tests for Pydantic schemas, StageGatekeeper invariants, DAG validation, and replan bounds."""

from pathlib import Path

import pytest

from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.state import RunManager
from rda.schemas import AnalysisPlan, PlanStep, RawSchemaSnapshot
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
