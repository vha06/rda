"""Sandboxed script execution tools for Stage 2 inspection, Stage 4 prep, and Stage 5 analysis."""

from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.sandbox import SandboxExecutor, SandboxResult, inspect_sandbox_stderr
from rda.core.state import RunManager, sha256_file, utc_now_iso
from rda.policies import get_policy
from rda.schemas import (
    AnalysisPlan,
    AssumptionCheckResult,
    AttemptRecord,
    DataProfile,
    ExecutionAudit,
    ExecutionOutputs,
    MetricsLedger,
    PrepAudit,
    PrepDiffSummary,
    PrepResult,
    PrepStepRecord,
    SplitInfo,
    TaskSpec,
    TraceEvent,
)
from rda.tools.ingestion import load_tabular_file


def _build_sandbox_env(run_mgr: RunManager) -> dict[str, str]:
    return {
        "RDA_RUN_DIR": str(run_mgr.run_dir),
        "RDA_RAW_DATA_PATH": str(run_mgr.raw_dataset_path),
        "RDA_PREPARED_DIR": str(run_mgr.prepared_dir),
        "RDA_ARTIFACTS_DIR": str(run_mgr.artifacts_dir),
        "RDA_METRICS_FILE": str(run_mgr.metrics_ledger_path),
    }


def _tail(text: str, max_chars: int = 2000) -> str:
    if len(text) <= max_chars:
        return text
    return text[-max_chars:]


def _snapshot_script(script_path: Path, dest_path: Path) -> tuple[str, str]:
    if not script_path.exists() or not script_path.is_file():
        raise FileNotFoundError(f"Script file not found: {script_path}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(script_path, dest_path)
    return dest_path.name, sha256_file(dest_path)


def run_inspection_script(
    run_mgr: RunManager,
    script_path: Path,
    timeout_sec: int = 120,
) -> tuple[SandboxResult, Path]:
    """Execute an ad-hoc Stage 2 inspection script in the sandbox."""
    StageGatekeeper.require_stages(run_mgr, ["stage0_ingest", "stage1_task"])
    existing = sorted(run_mgr.workspace_dir.glob("inspect_v*.py"))
    next_idx = len(existing) + 1
    dest_path = run_mgr.workspace_dir / f"inspect_v{next_idx}.py"
    _, script_hash = _snapshot_script(script_path, dest_path)

    res = SandboxExecutor.run_script(
        script_path=dest_path,
        cwd=run_mgr.workspace_dir,
        env_extra=_build_sandbox_env(run_mgr),
        timeout_sec=timeout_sec,
    )
    run_mgr.append_trace(
        TraceEvent(
            timestamp=utc_now_iso(),
            run_id=run_mgr.manifest.run_id,
            stage="stage2_profile",
            action="exec_inspect",
            status="success" if res.exit_code == 0 else "failed",
            duration_ms=round(res.duration_sec * 1000, 2),
            artifact_path=f"workspace/{dest_path.name}",
            artifact_sha256=script_hash,
            details={"exit_code": res.exit_code, "timed_out": res.timed_out},
        )
    )
    return res, dest_path


def _clear_directory_files(directory: Path) -> None:
    if not directory.exists():
        directory.mkdir(parents=True, exist_ok=True)
        return
    for item in directory.iterdir():
        if item.is_file():
            item.unlink()
        elif item.is_dir():
            shutil.rmtree(item)


def _compute_prep_diff_and_split(
    run_mgr: RunManager,
    task_spec: TaskSpec,
    profile: DataProfile | None = None,
) -> tuple[PrepDiffSummary, SplitInfo, list[PrepStepRecord], PrepAudit]:
    raw_df = load_tabular_file(run_mgr.raw_dataset_path)
    raw_rows, raw_cols = int(raw_df.shape[0]), int(raw_df.shape[1])
    raw_col_set = set(map(str, raw_df.columns))
    raw_missing = int(raw_df.isna().sum().sum())

    output_files: dict[str, str] = {}
    frames: dict[str, pd.DataFrame] = {}
    for ext in ("*.parquet", "*.pq", "*.csv"):
        for f in sorted(run_mgr.prepared_dir.glob(ext)):
            output_files[f.name] = sha256_file(f)
            if f.stem not in frames:
                frames[f.stem] = load_tabular_file(f)

    if not frames:
        raise GatekeeperError(
            "Stage 4 script exited 0 but produced no prepared dataset in prepared_data/. "
            "Use rda.runtime.save_prepared_dataframe() or rda.runtime.save_train_test()."
        )

    split_info = SplitInfo(is_split=False)
    train_test_schema_match: bool | None = None
    train_test_exact_overlap_rows: int | None = None
    split_seed_recorded: bool | None = None

    if "train" in frames and "test" in frames:
        train_df = frames["train"]
        test_df = frames["test"]
        prep_rows = int(train_df.shape[0] + test_df.shape[0])
        prep_cols = int(train_df.shape[1])
        output_columns = [str(c) for c in train_df.columns]
        prep_col_set = set(output_columns)
        prep_missing = int(train_df.isna().sum().sum() + test_df.isna().sum().sum())
        remaining_dup_rows = int(
            train_df.duplicated().sum() + test_df.duplicated().sum()
        )
        meta_path = run_mgr.prepared_dir / "split_meta.json"
        split_meta: dict[str, Any] = {}
        if meta_path.exists():
            split_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            output_files[meta_path.name] = sha256_file(meta_path)
        split_info = SplitInfo(
            is_split=True,
            train_rows=int(train_df.shape[0]),
            test_rows=int(test_df.shape[0]),
            metadata=split_meta,
        )
        train_test_schema_match = list(map(str, train_df.columns)) == list(
            map(str, test_df.columns)
        )
        if train_test_schema_match:
            train_hashes = pd.util.hash_pandas_object(train_df, index=False)
            test_hashes = pd.util.hash_pandas_object(test_df, index=False)
            train_test_exact_overlap_rows = int(
                test_hashes.isin(set(train_hashes)).sum()
            )
        split_seed_recorded = (
            "random_state" in split_meta and split_meta["random_state"] is not None
        )
    else:
        primary_df = frames.get("prepared", next(iter(frames.values())))
        prep_rows = int(primary_df.shape[0])
        prep_cols = int(primary_df.shape[1])
        output_columns = [str(c) for c in primary_df.columns]
        prep_col_set = set(output_columns)
        prep_missing = int(primary_df.isna().sum().sum())
        remaining_dup_rows = int(primary_df.duplicated().sum())

    prep_steps: list[PrepStepRecord] = []
    steps_path = run_mgr.prepared_dir / "prep_steps.json"
    if steps_path.exists():
        raw_steps = json.loads(steps_path.read_text(encoding="utf-8"))
        prep_steps = [PrepStepRecord.model_validate(item) for item in raw_steps]

    id_cols: set[str] = set(task_spec.id_columns)
    leak_cols: set[str] = set()
    for cr in task_spec.column_roles:
        if cr.role == "identifier":
            id_cols.add(cr.column)
        elif cr.role == "excluded_or_suspected_leakage":
            leak_cols.add(cr.column)
    if profile is not None:
        for note in profile.semantic_annotations:
            if note.semantic_role == "id":
                id_cols.add(note.column)
            elif note.semantic_role == "potential_leakage":
                leak_cols.add(note.column)

    prep_audit = PrepAudit(
        remaining_id_columns=sorted(c for c in id_cols if c in prep_col_set),
        remaining_leakage_columns=sorted(c for c in leak_cols if c in prep_col_set),
        remaining_duplicate_rows=remaining_dup_rows,
        train_test_schema_match=train_test_schema_match,
        train_test_exact_overlap_rows=train_test_exact_overlap_rows,
        split_seed_recorded=split_seed_recorded,
    )

    diff = PrepDiffSummary(
        raw_rows=raw_rows,
        raw_cols=raw_cols,
        prepared_rows=prep_rows,
        prepared_cols=prep_cols,
        rows_delta=prep_rows - raw_rows,
        columns_added=sorted(prep_col_set - raw_col_set),
        columns_removed=sorted(raw_col_set - prep_col_set),
        output_columns=output_columns,
        raw_total_missing=raw_missing,
        prepared_total_missing=prep_missing,
        output_files=output_files,
    )
    return diff, split_info, prep_steps, prep_audit


def run_prep_script(
    run_mgr: RunManager,
    script_path: Path,
    timeout_sec: int = 120,
) -> tuple[PrepResult, AttemptRecord, list[str]]:
    """Execute Stage 4 data preparation script in sandbox and record diff + attempt history."""
    StageGatekeeper.require_plan_approved(run_mgr)

    run_mgr.manifest.prep_attempts += 1
    attempt_num = run_mgr.manifest.prep_attempts
    dest_path = run_mgr.workspace_dir / f"prep_v{attempt_num}.py"
    snap_name, script_hash = _snapshot_script(script_path, dest_path)

    _clear_directory_files(run_mgr.prepared_dir)

    res = SandboxExecutor.run_script(
        script_path=dest_path,
        cwd=run_mgr.workspace_dir,
        env_extra=_build_sandbox_env(run_mgr),
        timeout_sec=timeout_sec,
    )
    stderr_diag = inspect_sandbox_stderr(
        res.stderr, exit_code=res.exit_code, timed_out=res.timed_out
    )
    attempt = AttemptRecord(
        attempt=attempt_num,
        script_snapshot=f"workspace/{snap_name}",
        script_sha256=script_hash,
        exit_code=res.exit_code,
        duration_sec=res.duration_sec,
        stdout_tail=_tail(res.stdout),
        stderr_tail=_tail(res.stderr),
        timestamp=utc_now_iso(),
        failure_category=stderr_diag["failure_category"],
        missing_packages=stderr_diag["missing_packages"],
        remediation_hint=stderr_diag["remediation_hint"],
        tool_warnings=stderr_diag["tool_warnings"],
    )

    prev_attempts: list[AttemptRecord] = []
    if run_mgr.artifact_exists("04_prep_result.json"):
        old_data = run_mgr.load_json("04_prep_result.json")
        prev_attempts = [AttemptRecord.model_validate(a) for a in old_data.get("attempts", [])]
    all_attempts = prev_attempts + [attempt]

    policy_warnings: list[str] = []
    prep_step_count = 0
    if res.exit_code == 0:
        plan_file = run_mgr.latest_plan_filename()
        assert plan_file is not None
        plan = AnalysisPlan.model_validate(run_mgr.load_json(plan_file))
        task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
        profile: DataProfile | None = None
        if run_mgr.artifact_exists("02_data_profile.json"):
            profile = DataProfile.model_validate(
                run_mgr.load_json("02_data_profile.json")
            )
        diff_summary, split_info, prep_steps, prep_audit = _compute_prep_diff_and_split(
            run_mgr, task_spec=task_spec, profile=profile
        )
        prep_step_count = len(prep_steps)
        prep_result = PrepResult(
            plan_version=run_mgr.manifest.plan_version,
            status="success",
            attempts=all_attempts,
            diff_summary=diff_summary,
            split_info=split_info,
            prep_steps=prep_steps,
            prep_audit=prep_audit,
        )
        policy = get_policy(run_mgr.manifest.policy)
        p_res = policy.validate_stage4(prep_result, plan, task_spec)
        policy_warnings = p_res.warnings
        if not p_res.ok:
            rejected_prep = prep_result.model_copy(update={"status": "failed"})
            _, rej_hash = run_mgr.save_json("04_prep_result.json", rejected_prep)
            run_mgr.save_manifest()
            run_mgr.append_trace(
                TraceEvent(
                    timestamp=utc_now_iso(),
                    run_id=run_mgr.manifest.run_id,
                    stage="stage4_prep",
                    action="exec_prep",
                    status="blocked",
                    duration_ms=round(res.duration_sec * 1000, 2),
                    artifact_path="04_prep_result.json",
                    artifact_sha256=rej_hash,
                    details={
                        "attempt": attempt_num,
                        "policy_errors": p_res.errors,
                        "policy_warnings": policy_warnings,
                    },
                )
            )
            raise GatekeeperError(f"Policy rejected Stage 4 result: {p_res.errors}")
        _, out_hash = run_mgr.save_json("04_prep_result.json", prep_result)
        run_mgr.mark_stage_completed("stage4_prep")
        status_label = "success"
    else:
        prep_result = PrepResult(
            plan_version=run_mgr.manifest.plan_version,
            status="failed",
            attempts=all_attempts,
            diff_summary=None,
            split_info=None,
        )
        _, out_hash = run_mgr.save_json("04_prep_result.json", prep_result)
        run_mgr.save_manifest()
        status_label = "failed"

    run_mgr.append_trace(
        TraceEvent(
            timestamp=utc_now_iso(),
            run_id=run_mgr.manifest.run_id,
            stage="stage4_prep",
            action="exec_prep",
            status=status_label,
            duration_ms=round(res.duration_sec * 1000, 2),
            artifact_path="04_prep_result.json",
            artifact_sha256=out_hash,
            details={
                "attempt": attempt_num,
                "exit_code": res.exit_code,
                "prep_step_count": prep_step_count,
                "policy_warnings": policy_warnings,
            },
        )
    )
    return prep_result, attempt, policy_warnings


def run_analysis_script(
    run_mgr: RunManager,
    script_path: Path,
    timeout_sec: int = 120,
) -> tuple[ExecutionOutputs, AttemptRecord, list[str]]:
    """Execute Stage 5 analysis/mining script in sandbox and collect metrics + artifacts."""
    StageGatekeeper.require_prep_success(run_mgr)
    prep_data = run_mgr.load_json("04_prep_result.json")
    prep_hashes = prep_data.get("diff_summary", {}).get("output_files", {})

    run_mgr.manifest.analysis_attempts += 1
    attempt_num = run_mgr.manifest.analysis_attempts
    dest_path = run_mgr.workspace_dir / f"analysis_v{attempt_num}.py"
    snap_name, script_hash = _snapshot_script(script_path, dest_path)

    if run_mgr.metrics_ledger_path.exists():
        run_mgr.metrics_ledger_path.unlink()
    checks_path = run_mgr.workspace_dir / "assumption_checks.json"
    if checks_path.exists():
        checks_path.unlink()
    _clear_directory_files(run_mgr.artifacts_dir)

    res = SandboxExecutor.run_script(
        script_path=dest_path,
        cwd=run_mgr.workspace_dir,
        env_extra=_build_sandbox_env(run_mgr),
        timeout_sec=timeout_sec,
    )
    stderr_diag = inspect_sandbox_stderr(
        res.stderr, exit_code=res.exit_code, timed_out=res.timed_out
    )
    attempt = AttemptRecord(
        attempt=attempt_num,
        script_snapshot=f"workspace/{snap_name}",
        script_sha256=script_hash,
        exit_code=res.exit_code,
        duration_sec=res.duration_sec,
        stdout_tail=_tail(res.stdout),
        stderr_tail=_tail(res.stderr),
        timestamp=utc_now_iso(),
        failure_category=stderr_diag["failure_category"],
        missing_packages=stderr_diag["missing_packages"],
        remediation_hint=stderr_diag["remediation_hint"],
        tool_warnings=stderr_diag["tool_warnings"],
    )

    prev_attempts: list[AttemptRecord] = []
    if run_mgr.artifact_exists("05_execution_outputs.json"):
        old_data = run_mgr.load_json("05_execution_outputs.json")
        prev_attempts = [AttemptRecord.model_validate(a) for a in old_data.get("attempts", [])]
    all_attempts = prev_attempts + [attempt]

    ledger = MetricsLedger()
    if run_mgr.metrics_ledger_path.exists():
        raw_ledger = json.loads(run_mgr.metrics_ledger_path.read_text(encoding="utf-8"))
        ledger = MetricsLedger.model_validate(raw_ledger)

    assumption_checks: list[AssumptionCheckResult] = []
    if checks_path.exists():
        raw_checks = json.loads(checks_path.read_text(encoding="utf-8"))
        assumption_checks = [
            AssumptionCheckResult.model_validate(c) for c in raw_checks
        ]

    artifact_files: dict[str, str] = {}
    if run_mgr.artifacts_dir.exists():
        for f in sorted(run_mgr.artifacts_dir.rglob("*")):
            if f.is_file():
                rel = f.relative_to(run_mgr.artifacts_dir).as_posix()
                artifact_files[rel] = sha256_file(f)

    policy_warnings: list[str] = []
    prep_hashes_verified = True
    if res.exit_code == 0:
        plan_file = run_mgr.latest_plan_filename()
        assert plan_file is not None
        plan = AnalysisPlan.model_validate(run_mgr.load_json(plan_file))
        task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))

        prep_hashes_verified = bool(prep_hashes) and all(
            (run_mgr.prepared_dir / fname).exists()
            and sha256_file(run_mgr.prepared_dir / fname) == expected_hash
            for fname, expected_hash in prep_hashes.items()
        )
        non_finite_keys = sorted(
            k
            for k, entry in ledger.metrics.items()
            if isinstance(entry.value, float)
            and (math.isnan(entry.value) or math.isinf(entry.value))
        )
        canonical_re = re.compile(r"^[a-z][a-z0-9_]*$")
        non_canonical_keys = sorted(
            k for k in ledger.metrics.keys() if not canonical_re.match(k)
        )
        covered_steps = sorted(
            {entry.step_id for entry in ledger.metrics.values() if entry.step_id}
            | {chk.step_id for chk in assumption_checks if chk.step_id}
        )
        stage5_steps = [
            s.step_id for s in plan.steps if s.stage_target == "stage5_execution"
        ]
        uncovered_steps = [sid for sid in stage5_steps if sid not in set(covered_steps)]
        checked_assumptions = sorted({chk.assumption_type for chk in assumption_checks})
        planned_assumptions = [
            a.assumption_type
            for a in plan.assumptions_to_check
            if a.assumption_type is not None
        ]
        unchecked_assumptions = sorted(
            {a for a in planned_assumptions if a not in set(checked_assumptions)}
        )
        failed_no_fb = sorted(
            {
                chk.assumption_type
                for chk in assumption_checks
                if chk.status == "failed"
                and not (chk.fallback_triggered and chk.fallback_triggered.strip())
            }
        )
        exec_audit = ExecutionAudit(
            prep_hashes_verified=prep_hashes_verified,
            metric_count=len(ledger.metrics),
            non_finite_metric_keys=non_finite_keys,
            non_canonical_metric_keys=non_canonical_keys,
            covered_step_ids=covered_steps,
            uncovered_stage5_step_ids=uncovered_steps,
            checked_assumption_types=checked_assumptions,
            unchecked_assumption_types=unchecked_assumptions,
            failed_assumptions_without_fallback=failed_no_fb,
            silent_tool_warnings=stderr_diag["tool_warnings"],
        )

        outputs = ExecutionOutputs(
            plan_version=run_mgr.manifest.plan_version,
            prep_data_hashes=prep_hashes,
            status="success",
            attempts=all_attempts,
            metrics_ledger=ledger,
            assumption_checks=assumption_checks,
            execution_audit=exec_audit,
            artifact_files=artifact_files,
        )
        policy = get_policy(run_mgr.manifest.policy)
        p_res = policy.validate_stage5(outputs, plan, task_spec)
        policy_warnings = p_res.warnings
        if not p_res.ok:
            rejected_out = outputs.model_copy(update={"status": "failed"})
            _, rej_hash = run_mgr.save_json("05_execution_outputs.json", rejected_out)
            run_mgr.save_manifest()
            run_mgr.append_trace(
                TraceEvent(
                    timestamp=utc_now_iso(),
                    run_id=run_mgr.manifest.run_id,
                    stage="stage5_execution",
                    action="exec_analysis",
                    status="blocked",
                    duration_ms=round(res.duration_sec * 1000, 2),
                    artifact_path="05_execution_outputs.json",
                    artifact_sha256=rej_hash,
                    details={
                        "attempt": attempt_num,
                        "policy_errors": p_res.errors,
                        "policy_warnings": policy_warnings,
                    },
                )
            )
            raise GatekeeperError(f"Policy rejected Stage 5 outputs: {p_res.errors}")
        _, out_hash = run_mgr.save_json("05_execution_outputs.json", outputs)
        run_mgr.mark_stage_completed("stage5_execution")
        status_label = "success"
    else:
        outputs = ExecutionOutputs(
            plan_version=run_mgr.manifest.plan_version,
            prep_data_hashes=prep_hashes,
            status="failed",
            attempts=all_attempts,
            metrics_ledger=ledger,
            assumption_checks=assumption_checks,
            artifact_files=artifact_files,
        )
        _, out_hash = run_mgr.save_json("05_execution_outputs.json", outputs)
        run_mgr.save_manifest()
        status_label = "failed"

    run_mgr.append_trace(
        TraceEvent(
            timestamp=utc_now_iso(),
            run_id=run_mgr.manifest.run_id,
            stage="stage5_execution",
            action="exec_analysis",
            status=status_label,
            duration_ms=round(res.duration_sec * 1000, 2),
            artifact_path="05_execution_outputs.json",
            artifact_sha256=out_hash,
            details={
                "attempt": attempt_num,
                "exit_code": res.exit_code,
                "metric_count": len(ledger.metrics),
                "assumption_check_count": len(assumption_checks),
                "prep_hashes_verified": prep_hashes_verified,
                "policy_warnings": policy_warnings,
            },
        )
    )
    return outputs, attempt, policy_warnings
