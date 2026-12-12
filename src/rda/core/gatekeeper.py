"""Stage Gatekeeper enforcing workflow preconditions, DAG validity, and bounded replans."""

from __future__ import annotations

from collections import deque

from rda.core.state import RunManager
from rda.schemas import (
    AnalysisPlan,
    DataProfileInput,
    RawSchemaSnapshot,
    StageName,
    TaskSpec,
)


class GatekeeperError(ValueError):
    """Raised when a workflow precondition, schema reference, or DAG check fails."""


class StageGatekeeper:
    """Enforces sequential stage transitions and structural invariants."""

    @staticmethod
    def require_stages(run_mgr: RunManager, required: list[StageName]) -> None:
        missing = [s for s in required if s not in run_mgr.manifest.completed_stages]
        if missing:
            raise GatekeeperError(
                f"Stage gate blocked: missing required completed stage(s) {missing}. "
                f"Completed so far: {run_mgr.manifest.completed_stages}."
            )

    @staticmethod
    def validate_columns_exist(
        columns: list[str],
        raw_schema: RawSchemaSnapshot,
        field_label: str,
    ) -> None:
        if not columns:
            return
        valid_cols = {c.name for c in raw_schema.columns}
        unknown = [c for c in columns if c not in valid_cols]
        if unknown:
            raise GatekeeperError(
                f"Unknown column(s) in {field_label}: {unknown}. "
                f"Available columns: {sorted(valid_cols)}"
            )

    @staticmethod
    def validate_task_spec_columns(
        spec: TaskSpec, raw_schema: RawSchemaSnapshot
    ) -> None:
        if spec.target_column:
            StageGatekeeper.validate_columns_exist(
                [spec.target_column], raw_schema, "target_column"
            )
        StageGatekeeper.validate_columns_exist(
            spec.feature_columns, raw_schema, "feature_columns"
        )
        StageGatekeeper.validate_columns_exist(
            spec.group_columns, raw_schema, "group_columns"
        )
        StageGatekeeper.validate_columns_exist(
            spec.id_columns, raw_schema, "id_columns"
        )

        if not spec.column_roles:
            return

        role_cols = [r.column for r in spec.column_roles]
        StageGatekeeper.validate_columns_exist(
            role_cols, raw_schema, "column_roles"
        )

        seen: set[str] = set()
        duplicates: list[str] = []
        for col in role_cols:
            if col in seen:
                duplicates.append(col)
            seen.add(col)
        if duplicates:
            raise GatekeeperError(
                f"Duplicate column(s) in column_roles: {sorted(set(duplicates))}. "
                "Each raw column must appear exactly once."
            )

        raw_cols = {c.name for c in raw_schema.columns}
        missing = sorted(raw_cols - seen)
        if missing:
            raise GatekeeperError(
                f"Incomplete column_roles partition; unassigned raw column(s): {missing}. "
                "Assign a role from the Stage 1 catalog to every column in 00_raw_schema.json."
            )

    @staticmethod
    def validate_data_profile(
        profile_in: DataProfileInput, raw_schema: RawSchemaSnapshot
    ) -> None:
        StageGatekeeper.validate_columns_exist(
            [n.column for n in profile_in.semantic_annotations],
            raw_schema,
            "semantic_annotations",
        )
        seen_cols: set[str] = set()
        dup_cols: list[str] = []
        for note in profile_in.semantic_annotations:
            if note.column in seen_cols:
                dup_cols.append(note.column)
            seen_cols.add(note.column)
        if dup_cols:
            raise GatekeeperError(
                f"Duplicate column(s) in semantic_annotations: {dup_cols}."
            )
        anomaly_cols = [
            a.column for a in profile_in.structured_anomalies if a.column is not None
        ]
        StageGatekeeper.validate_columns_exist(
            anomaly_cols, raw_schema, "structured_anomalies"
        )

    @staticmethod
    def require_data_ready(run_mgr: RunManager) -> None:
        StageGatekeeper.require_stages(run_mgr, ["stage2_profile"])
        if not run_mgr.artifact_exists("02_data_profile.json"):
            raise GatekeeperError("Stage 2 artifact '02_data_profile.json' is missing.")
        profile = run_mgr.load_json("02_data_profile.json")
        if profile.get("readiness_status") == "blocked":
            raise GatekeeperError(
                f"Stage gate blocked: Stage 2 DataProfile marked dataset as 'blocked' "
                f"({profile.get('readiness_summary', '')}). Resolve blocking data issues "
                "or update Stage 2 profile before planning Stage 3."
            )

    @staticmethod
    def validate_plan_dag(plan: AnalysisPlan) -> None:
        step_ids = [s.step_id for s in plan.steps]
        if len(step_ids) != len(set(step_ids)):
            raise GatekeeperError("AnalysisPlan contains duplicate step_id values.")

        step_set = set(step_ids)
        stage_map = {s.step_id: s.stage_target for s in plan.steps}
        adj: dict[str, list[str]] = {sid: [] for sid in step_ids}
        indegree: dict[str, int] = {sid: 0 for sid in step_ids}

        for step in plan.steps:
            for dep in step.depends_on:
                if dep not in step_set:
                    raise GatekeeperError(
                        f"Plan step '{step.step_id}' depends on unknown step '{dep}'."
                    )
                if dep == step.step_id:
                    raise GatekeeperError(
                        f"Plan step '{step.step_id}' cannot depend on itself."
                    )
                adj[dep].append(step.step_id)
                indegree[step.step_id] += 1

        queue: deque[str] = deque(sid for sid, deg in indegree.items() if deg == 0)
        visited = 0
        while queue:
            node = queue.popleft()
            visited += 1
            for nxt in adj[node]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

        if visited != len(step_ids):
            raise GatekeeperError(
                "AnalysisPlan step dependencies contain a cycle; a valid DAG is required."
            )

        for step in plan.steps:
            if step.stage_target == "stage4_prep":
                for dep in step.depends_on:
                    if stage_map[dep] == "stage5_execution":
                        raise GatekeeperError(
                            f"Invalid cross-stage dependency: stage4_prep step '{step.step_id}' "
                            f"cannot depend on stage5_execution step '{dep}'."
                        )

    @staticmethod
    def check_replan_allowed(run_mgr: RunManager) -> None:
        StageGatekeeper.require_stages(run_mgr, ["stage3_plan"])
        if run_mgr.manifest.replan_count >= run_mgr.manifest.max_replans:
            raise GatekeeperError(
                f"Bounded replan limit reached ({run_mgr.manifest.replan_count}/"
                f"{run_mgr.manifest.max_replans}). Cannot replan further."
            )

    @staticmethod
    def require_plan_approved(run_mgr: RunManager) -> None:
        StageGatekeeper.require_stages(run_mgr, ["stage3_plan"])
        if run_mgr.manifest.execution_mode == "interactive":
            if run_mgr.manifest.approved_plan_version != run_mgr.manifest.plan_version:
                raise GatekeeperError(
                    f"Plan v{run_mgr.manifest.plan_version} has not been approved by the user yet "
                    f"(execution_mode='interactive', approved_plan_version="
                    f"v{run_mgr.manifest.approved_plan_version}). Present TaskSpec, DataProfile, "
                    f"and AnalysisPlan to the user for confirmation, then run "
                    f"'rda approve-plan --run {run_mgr.manifest.run_id}'."
                )

    @staticmethod
    def require_prep_success(run_mgr: RunManager) -> None:
        StageGatekeeper.require_plan_approved(run_mgr)
        StageGatekeeper.require_stages(run_mgr, ["stage3_plan", "stage4_prep"])
        if not run_mgr.artifact_exists("04_prep_result.json"):
            raise GatekeeperError("Stage 4 artifact '04_prep_result.json' is missing.")
        prep = run_mgr.load_json("04_prep_result.json")
        if prep.get("status") != "success":
            raise GatekeeperError(
                "Stage 4 preparation did not succeed; fix Stage 4 or replan before Stage 5."
            )
        if prep.get("plan_version") != run_mgr.manifest.plan_version:
            raise GatekeeperError(
                f"Stage 4 result is for plan v{prep.get('plan_version')}, but active plan is "
                f"v{run_mgr.manifest.plan_version}. Re-run 'rda exec-prep' first."
            )

    @staticmethod
    def require_analysis_success(run_mgr: RunManager) -> None:
        StageGatekeeper.require_stages(
            run_mgr, ["stage3_plan", "stage4_prep", "stage5_execution"]
        )
        if not run_mgr.artifact_exists("05_execution_outputs.json"):
            raise GatekeeperError(
                "Stage 5 artifact '05_execution_outputs.json' is missing."
            )
        out = run_mgr.load_json("05_execution_outputs.json")
        if out.get("status") != "success":
            raise GatekeeperError(
                "Stage 5 execution did not succeed; fix Stage 5 or replan before Stage 6."
            )
        if out.get("plan_version") != run_mgr.manifest.plan_version:
            raise GatekeeperError(
                f"Stage 5 outputs are for plan v{out.get('plan_version')}, but active plan is "
                f"v{run_mgr.manifest.plan_version}. Re-run 'rda exec-analysis' first."
            )
