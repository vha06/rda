"""Typer CLI entrypoint for Reliable Data-Agent (rda)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import typer
from pydantic import ValidationError

from rda.catalogs.stage1_catalog import (
    format_stage1_catalog_markdown,
    get_stage1_catalog_dict,
)
from rda.catalogs.stage2_catalog import (
    format_stage2_catalog_markdown,
    get_stage2_catalog_dict,
)
from rda.catalogs.stage3_catalog import (
    format_stage3_catalog_markdown,
    get_stage3_catalog_dict,
)
from rda.catalogs.stage6_catalog import (
    format_stage6_catalog_markdown,
    get_stage6_catalog_dict,
)
from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.state import DEFAULT_RUNS_DIR, RunManager, to_json_safe, utc_now_iso
from rda.eval.comparator import compare_runs
from rda.eval.robustness import evaluate_robustness
from rda.policies import get_policy
from rda.robustness import (
    generate_query_perturbations,
    list_perturbation_catalog,
    perturb_dataset_file,
)
from rda.schemas import (
    AnalysisPlan,
    DataProfile,
    DataProfileInput,
    DeterministicProfile,
    RawSchemaSnapshot,
    ReplanTrigger,
    TaskSpec,
    TraceEvent,
)
from rda.tools.ingestion import extract_raw_schema, load_tabular_file
from rda.tools.profiler import compute_deterministic_profile
from rda.tools.reporter import submit_final_report
from rda.tools.runner import run_analysis_script, run_inspection_script, run_prep_script


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


_configure_utf8_stdio()

app = typer.Typer(
    name="rda",
    help="Reliable Data-Agent (RDA) — 6-Stage Reliability-Aware Data Analysis & Mining CLI",
    no_args_is_help=True,
)


def _load_json_arg(input_arg: str) -> dict[str, Any]:
    candidate = Path(input_arg)
    if candidate.exists() and candidate.is_file():
        return json.loads(candidate.read_text(encoding="utf-8"))
    stripped = input_arg.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    raise FileNotFoundError(
        f"Input is neither an existing JSON file nor a raw JSON object: {input_arg}"
    )


def _emit(payload: dict[str, Any], json_out: bool, summary_lines: list[str]) -> None:
    if json_out:
        typer.echo(json.dumps(to_json_safe(payload), indent=2, ensure_ascii=False))
    else:
        for line in summary_lines:
            typer.echo(line)


def _fail(message: str, exc: Exception | None = None) -> None:
    detail = f"{message}: {exc}" if exc is not None else message
    typer.secho(f"[RDA ERROR] {detail}", fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1)


@app.command("init-run")
def init_run(
    dataset: Path = typer.Option(..., "--dataset", help="Path to CSV, Parquet, or Excel (.xlsx) dataset"),
    query: str = typer.Option(..., "--query", help="User analytical query"),
    run_id: str = typer.Option(..., "--run-id", help="Unique identifier for this run"),
    policy: str = typer.Option("vanilla", "--policy", help="Reliability policy name"),
    mode: str = typer.Option(
        "interactive",
        "--mode",
        help="Execution mode: 'interactive' (requires user plan approval) or 'autonomous' (benchmark mode)",
    ),
    max_replans: int = typer.Option(2, "--max-replans", help="Maximum bounded replans allowed"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 0: Initialize an isolated run, hash raw dataset, and extract deterministic schema."""
    try:
        if mode not in {"interactive", "autonomous"}:
            raise ValueError(
                f"Invalid execution mode '{mode}'. Choose 'interactive' or 'autonomous'."
            )
        get_policy(policy)
        run_mgr = RunManager.create(
            run_id=run_id,
            dataset_path=dataset,
            query=query,
            policy=policy,
            execution_mode=mode,  # type: ignore[arg-type]
            max_replans=max_replans,
            runs_dir=runs_dir,
        )
        raw_schema = extract_raw_schema(
            run_id=run_id,
            dataset_path=run_mgr.raw_dataset_path,
            dataset_sha256=run_mgr.manifest.raw_dataset_sha256,
        )
        _, schema_hash = run_mgr.save_json("00_raw_schema.json", raw_schema)
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run_id,
                stage="stage0_ingest",
                action="init_run",
                status="success",
                artifact_path="00_raw_schema.json",
                artifact_sha256=schema_hash,
                details={
                    "n_rows": raw_schema.n_rows,
                    "n_cols": raw_schema.n_cols,
                    "execution_mode": mode,
                },
            )
        )
        payload = {
            "run_id": run_id,
            "run_dir": str(run_mgr.run_dir),
            "policy": policy,
            "execution_mode": mode,
            "raw_schema": raw_schema.model_dump(),
        }
        _emit(
            payload,
            json_out,
            [
                f"[Stage 0] Initialized run '{run_id}' at {run_mgr.run_dir} (mode={mode}, policy={policy})",
                f"Dataset: {raw_schema.dataset_filename} ({raw_schema.n_rows} rows x {raw_schema.n_cols} cols)",
                f"Columns: {[c.name for c in raw_schema.columns]}",
                "Saved: 00_raw_schema.json",
            ],
        )
    except Exception as exc:
        _fail("Failed to initialize run", exc)


@app.command("status")
def status(
    run: str = typer.Option(..., "--run", help="Run ID"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Display current run state, completed stages, and artifact inventory."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        m = run_mgr.manifest
        payload = m.model_dump()
        _emit(
            payload,
            json_out,
            [
                f"Run ID: {m.run_id} | Status: {m.status} | Policy: {m.policy} | Mode: {m.execution_mode}",
                f"Current stage: {m.current_stage}",
                f"Completed stages: {m.completed_stages}",
                f"Plan version: v{m.plan_version} (approved: v{m.approved_plan_version}) | Replans: {m.replan_count}/{m.max_replans}",
                f"Attempts: prep={m.prep_attempts}, analysis={m.analysis_attempts}",
            ],
        )
    except Exception as exc:
        _fail("Failed to read run status", exc)


@app.command("describe-stage")
def describe_stage(
    stage: int = typer.Option(
        1,
        "--stage",
        help="Stage number to inspect semi-open catalog options for (supports stage 1, 2, 3, 6)",
    ),
    task_type: str | None = typer.Option(
        None,
        "--task-type",
        help="Optional Stage 1 task_type filter when inspecting stage 3 catalog",
    ),
    run: str | None = typer.Option(
        None,
        "--run",
        help="Optional Run ID to auto-load Stage 1 task_type for stage 3 filtering",
    ),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Display versioned semi-open catalog options and selection criteria for a stage."""
    try:
        if stage == 1:
            payload = get_stage1_catalog_dict()
            text = format_stage1_catalog_markdown()
        elif stage == 2:
            payload = get_stage2_catalog_dict()
            text = format_stage2_catalog_markdown()
        elif stage == 3:
            eff_task_type = task_type
            if eff_task_type is None and run is not None:
                run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
                if not run_mgr.artifact_exists("01_task_spec.json"):
                    raise GatekeeperError(
                        f"Stage 1 artifact '01_task_spec.json' not found for run '{run}'; complete Stage 1 or pass --task-type."
                    )
                spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
                eff_task_type = spec.task_type
            payload = get_stage3_catalog_dict(task_type=eff_task_type)
            text = format_stage3_catalog_markdown(task_type=eff_task_type)
        elif stage == 6:
            payload = get_stage6_catalog_dict()
            text = format_stage6_catalog_markdown()
        else:
            raise ValueError(
                f"No catalog registered for stage {stage}. Currently available: --stage 1, 2, 3, 6."
            )
        _emit(payload, json_out, [text])
    except Exception as exc:
        _fail("Failed to describe stage catalog", exc)


@app.command("submit-task-spec")
def submit_task_spec(
    run: str = typer.Option(..., "--run", help="Run ID"),
    input_data: str = typer.Option(..., "--input", help="JSON file path or inline JSON string"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 1: Validate and persist TaskSpec, verifying column existence and catalog rules."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        StageGatekeeper.require_stages(run_mgr, ["stage0_ingest"])
        raw_schema = RawSchemaSnapshot.model_validate(
            run_mgr.load_json("00_raw_schema.json")
        )
        data = _load_json_arg(input_data)
        spec = TaskSpec.model_validate(data)
        StageGatekeeper.validate_task_spec_columns(spec, raw_schema)

        policy = get_policy(run_mgr.manifest.policy)
        p_res = policy.validate_stage1(spec, raw_schema)
        if not p_res.ok:
            raise GatekeeperError(f"Policy rejected Stage 1 TaskSpec: {p_res.errors}")

        catalog_extensions_used = any(
            w.startswith("CATALOG_EXTENSION_USED") for w in p_res.warnings
        )
        _, spec_hash = run_mgr.save_json("01_task_spec.json", spec)
        run_mgr.mark_stage_completed("stage1_task")
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage1_task",
                action="submit_task_spec",
                status="success",
                artifact_path="01_task_spec.json",
                artifact_sha256=spec_hash,
                details={
                    "catalog_version": spec.catalog_version,
                    "task_type": spec.task_type,
                    "inference_goal": spec.inference_goal,
                    "target_column": spec.target_column,
                    "catalog_extensions_used": catalog_extensions_used,
                    "policy_warnings": p_res.warnings,
                },
            )
        )
        payload = {"task_spec": spec.model_dump(), "warnings": p_res.warnings}
        summary_lines = [
            f"[Stage 1] Saved 01_task_spec.json (catalog=v{spec.catalog_version}, task_type={spec.task_type}, goal={spec.inference_goal}, target={spec.target_column})",
        ]
        for w in p_res.warnings:
            summary_lines.append(f"  [Warning] {w}")
        _emit(payload, json_out, summary_lines)
    except (GatekeeperError, ValidationError, FileNotFoundError, json.JSONDecodeError) as exc:
        _fail("Stage 1 submit-task-spec failed", exc)
    except Exception as exc:
        _fail("Unexpected error in submit-task-spec", exc)


@app.command("profile-data")
def profile_data(
    run: str = typer.Option(..., "--run", help="Run ID"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 2 (Standardized Tool): Compute deterministic task-aware profile and warnings."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        StageGatekeeper.require_stages(run_mgr, ["stage0_ingest", "stage1_task"])
        spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
        df = load_tabular_file(run_mgr.raw_dataset_path)
        det_profile = compute_deterministic_profile(
            df, target_column=spec.target_column, task_spec=spec
        )

        _, det_hash = run_mgr.save_json("02_deterministic_profile.json", det_profile)
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage2_profile",
                action="profile_data",
                status="success",
                artifact_path="02_deterministic_profile.json",
                artifact_sha256=det_hash,
                details={"warning_count": len(det_profile.warnings)},
            )
        )
        payload = det_profile.model_dump()
        lines = [
            f"[Stage 2] Deterministic profile saved to 02_deterministic_profile.json",
            f"Shape: {det_profile.n_rows} rows x {det_profile.n_cols} cols | Duplicates: {det_profile.duplicate_row_count}",
            f"Warnings ({len(det_profile.warnings)}):",
        ]
        for w in det_profile.warnings:
            lines.append(f"  - [{w.severity.upper()}] {w.code} ({w.column or 'dataset'}): {w.message}")
        _emit(payload, json_out, lines)
    except Exception as exc:
        _fail("Stage 2 profile-data failed", exc)


@app.command("exec-inspect")
def exec_inspect(
    run: str = typer.Option(..., "--run", help="Run ID"),
    script: Path = typer.Option(..., "--script", help="Path to inspection Python script"),
    timeout: int = typer.Option(120, "--timeout", help="Sandbox timeout in seconds"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 2 (Ad-hoc Sandbox): Execute custom inspection script in sandbox (e.g. baseline mode)."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        res, snap_path = run_inspection_script(run_mgr, script, timeout_sec=timeout)
        payload = {
            "exit_code": res.exit_code,
            "duration_sec": res.duration_sec,
            "timed_out": res.timed_out,
            "snapshot": str(snap_path),
            "stdout": res.stdout,
            "stderr": res.stderr,
        }
        if res.exit_code != 0:
            _emit(
                payload,
                json_out,
                [
                    f"[Stage 2] Inspection script failed (exit={res.exit_code})",
                    res.stderr or res.stdout,
                ],
            )
            raise typer.Exit(code=1)
        _emit(
            payload,
            json_out,
            [
                f"[Stage 2] Inspection script succeeded in {res.duration_sec}s ({snap_path.name})",
                res.stdout,
            ],
        )
    except typer.Exit:
        raise
    except Exception as exc:
        _fail("Stage 2 exec-inspect failed", exc)


@app.command("submit-profile")
def submit_profile(
    run: str = typer.Option(..., "--run", help="Run ID"),
    input_data: str = typer.Option(..., "--input", help="JSON file path or inline JSON string"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 2: Persist Agent's semantic annotations and data readiness assessment."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        StageGatekeeper.require_stages(run_mgr, ["stage0_ingest", "stage1_task"])
        raw_schema = RawSchemaSnapshot.model_validate(
            run_mgr.load_json("00_raw_schema.json")
        )
        task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
        profile_in = DataProfileInput.model_validate(_load_json_arg(input_data))

        StageGatekeeper.validate_data_profile(profile_in, raw_schema)

        det_profile = None
        if run_mgr.artifact_exists("02_deterministic_profile.json"):
            det_profile = DeterministicProfile.model_validate(
                run_mgr.load_json("02_deterministic_profile.json")
            )

        profile = DataProfile(
            **profile_in.model_dump(),
            deterministic_profile=det_profile,
        )
        policy = get_policy(run_mgr.manifest.policy)
        p_res = policy.validate_stage2(profile, task_spec, raw_schema)
        if not p_res.ok:
            raise GatekeeperError(f"Policy rejected Stage 2 DataProfile: {p_res.errors}")

        catalog_extensions_used = any(
            w.startswith("CATALOG_EXTENSION_USED") for w in p_res.warnings
        )
        _, prof_hash = run_mgr.save_json("02_data_profile.json", profile)
        run_mgr.mark_stage_completed("stage2_profile")
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage2_profile",
                action="submit_profile",
                status="success",
                artifact_path="02_data_profile.json",
                artifact_sha256=prof_hash,
                details={
                    "catalog_version": profile.catalog_version,
                    "profiling_mode": profile.profiling_mode,
                    "readiness_status": profile.readiness_status,
                    "structured_anomaly_count": len(profile.structured_anomalies),
                    "catalog_extensions_used": catalog_extensions_used,
                    "policy_warnings": p_res.warnings,
                },
            )
        )
        payload = {"data_profile": profile.model_dump(), "warnings": p_res.warnings}
        summary_lines = [
            f"[Stage 2] Saved 02_data_profile.json (catalog=v{profile.catalog_version}, mode={profile.profiling_mode}, readiness={profile.readiness_status}, anomalies={len(profile.structured_anomalies)})",
        ]
        for w in p_res.warnings:
            summary_lines.append(f"  [Warning] {w}")
        _emit(payload, json_out, summary_lines)
    except Exception as exc:
        _fail("Stage 2 submit-profile failed", exc)


@app.command("submit-plan")
def submit_plan(
    run: str = typer.Option(..., "--run", help="Run ID"),
    input_data: str = typer.Option(..., "--input", help="JSON file path or inline JSON string"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 3: Validate DAG and submit initial Analytical Plan (v1)."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        StageGatekeeper.require_stages(
            run_mgr, ["stage0_ingest", "stage1_task", "stage2_profile"]
        )
        StageGatekeeper.require_data_ready(run_mgr)
        if run_mgr.manifest.plan_version >= 1:
            raise GatekeeperError(
                "Plan v1 already exists. Use 'rda replan' for bounded plan revisions."
            )

        task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
        profile = DataProfile.model_validate(run_mgr.load_json("02_data_profile.json"))
        raw_plan = _load_json_arg(input_data)
        raw_plan["version"] = 1
        plan = AnalysisPlan.model_validate(raw_plan)
        StageGatekeeper.validate_plan_dag(plan)

        policy = get_policy(run_mgr.manifest.policy)
        p_res = policy.validate_stage3(plan, profile, task_spec)
        if not p_res.ok:
            raise GatekeeperError(f"Policy rejected Stage 3 AnalysisPlan: {p_res.errors}")

        catalog_extensions_used = any(
            w.startswith("CATALOG_EXTENSION_USED") for w in p_res.warnings
        )
        run_mgr.manifest.plan_version = 1
        _, plan_hash = run_mgr.save_json("03_plan_v1.json", plan)
        run_mgr.mark_stage_completed("stage3_plan")
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage3_plan",
                action="submit_plan",
                status="success",
                artifact_path="03_plan_v1.json",
                artifact_sha256=plan_hash,
                details={
                    "catalog_version": plan.catalog_version,
                    "version": 1,
                    "step_count": len(plan.steps),
                    "selected_methods": plan.selected_methods,
                    "split_strategy": plan.split_strategy,
                    "catalog_extensions_used": catalog_extensions_used,
                    "policy_warnings": p_res.warnings,
                },
            )
        )
        payload = {"plan": plan.model_dump(), "warnings": p_res.warnings}
        summary_lines = [
            f"[Stage 3] Saved 03_plan_v1.json (catalog=v{plan.catalog_version}, {len(plan.steps)} DAG steps, methods={plan.selected_methods})",
        ]
        for w in p_res.warnings:
            summary_lines.append(f"  [Warning] {w}")
        if run_mgr.manifest.execution_mode == "interactive":
            summary_lines.append(
                f"[Approval Required] Present TaskSpec, DataProfile, and AnalysisPlan to the user, "
                f"then run 'rda approve-plan --run {run}' after confirmation."
            )
        _emit(payload, json_out, summary_lines)
    except Exception as exc:
        _fail("Stage 3 submit-plan failed", exc)


@app.command("replan")
def replan(
    run: str = typer.Option(..., "--run", help="Run ID"),
    trigger: str = typer.Option(..., "--trigger", help="ReplanTrigger JSON file or string"),
    input_data: str = typer.Option(..., "--input", help="Revised AnalysisPlan JSON file or string"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 3 (Bounded Re-plan): Record ReplanTrigger and advance plan version."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        StageGatekeeper.check_replan_allowed(run_mgr)

        trigger_data = _load_json_arg(trigger)
        trigger_data.setdefault("from_plan_version", run_mgr.manifest.plan_version)
        trigger_data.setdefault("timestamp", utc_now_iso())
        trig = ReplanTrigger.model_validate(trigger_data)

        new_version = run_mgr.manifest.plan_version + 1
        plan_data = _load_json_arg(input_data)
        plan_data["version"] = new_version
        plan = AnalysisPlan.model_validate(plan_data)
        StageGatekeeper.validate_plan_dag(plan)

        task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
        profile = DataProfile.model_validate(run_mgr.load_json("02_data_profile.json"))
        policy = get_policy(run_mgr.manifest.policy)
        p_res = policy.validate_stage3(plan, profile, task_spec)
        if not p_res.ok:
            raise GatekeeperError(f"Policy rejected revised Stage 3 plan: {p_res.errors}")

        catalog_extensions_used = any(
            w.startswith("CATALOG_EXTENSION_USED") for w in p_res.warnings
        )
        run_mgr.manifest.replan_count += 1
        run_mgr.manifest.plan_version = new_version
        trig_filename = f"03_replan_trigger_v{new_version}.json"
        plan_filename = f"03_plan_v{new_version}.json"
        run_mgr.save_json(trig_filename, trig)
        _, plan_hash = run_mgr.save_json(plan_filename, plan)
        run_mgr.invalidate_downstream_from_replan()
        run_mgr.mark_stage_completed("stage3_plan")

        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage3_plan",
                action="replan",
                status="success",
                artifact_path=plan_filename,
                artifact_sha256=plan_hash,
                details={
                    "catalog_version": plan.catalog_version,
                    "new_version": new_version,
                    "replan_count": run_mgr.manifest.replan_count,
                    "reason_category": trig.reason_category,
                    "source_stage": trig.source_stage,
                    "catalog_extensions_used": catalog_extensions_used,
                    "policy_warnings": p_res.warnings,
                },
            )
        )
        payload = {
            "trigger": trig.model_dump(),
            "plan": plan.model_dump(),
            "warnings": p_res.warnings,
        }
        summary_lines = [
            f"[Stage 3 Re-plan] Created {plan_filename} (catalog=v{plan.catalog_version}, replan {run_mgr.manifest.replan_count}/{run_mgr.manifest.max_replans})",
            f"Trigger: {trig.source_stage} -> {trig.reason_category}",
        ]
        for w in p_res.warnings:
            summary_lines.append(f"  [Warning] {w}")
        if run_mgr.manifest.execution_mode == "interactive":
            summary_lines.append(
                f"[Approval Required] Present revised plan v{new_version} and trigger to the user, "
                f"then run 'rda approve-plan --run {run}' after confirmation."
            )
        _emit(payload, json_out, summary_lines)
    except Exception as exc:
        _fail("Stage 3 replan failed", exc)


@app.command("approve-plan")
def approve_plan(
    run: str = typer.Option(..., "--run", help="Run ID"),
    note: str | None = typer.Option(None, "--note", help="Optional user confirmation note"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 3 Gate: Record explicit user approval for the active AnalysisPlan version."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        StageGatekeeper.require_stages(run_mgr, ["stage3_plan"])
        if run_mgr.manifest.plan_version < 1:
            raise GatekeeperError("No AnalysisPlan submitted yet; run 'rda submit-plan' first.")

        active_ver = run_mgr.manifest.plan_version
        run_mgr.manifest.approved_plan_version = active_ver
        run_mgr.manifest.plan_approval_note = note
        run_mgr.save_manifest()

        plan_filename = f"03_plan_v{active_ver}.json"
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage3_plan",
                action="approve_plan",
                status="success",
                artifact_path=plan_filename,
                details={
                    "approved_plan_version": active_ver,
                    "execution_mode": run_mgr.manifest.execution_mode,
                    "note": note,
                },
            )
        )
        payload = {
            "run_id": run,
            "execution_mode": run_mgr.manifest.execution_mode,
            "approved_plan_version": active_ver,
            "note": note,
        }
        _emit(
            payload,
            json_out,
            [
                f"[Stage 3 Approved] User approved {plan_filename} (mode={run_mgr.manifest.execution_mode}).",
            ],
        )
    except Exception as exc:
        _fail("Stage 3 approve-plan failed", exc)


@app.command("exec-prep")
def exec_prep(
    run: str = typer.Option(..., "--run", help="Run ID"),
    script: Path = typer.Option(..., "--script", help="Path to Stage 4 preparation script"),
    timeout: int = typer.Option(120, "--timeout", help="Sandbox timeout in seconds"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 4: Run data preparation script in sandbox and record structural diff."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        prep_res, attempt, warnings = run_prep_script(
            run_mgr, script, timeout_sec=timeout
        )
        payload = {
            "prep_result": prep_res.model_dump(),
            "warnings": warnings,
        }
        if prep_res.status != "success":
            fail_lines = [
                f"[Stage 4] Preparation attempt #{attempt.attempt} FAILED (exit={attempt.exit_code}, category={attempt.failure_category})",
            ]
            if attempt.missing_packages:
                fail_lines.append(f"  [Missing Dependency] {attempt.missing_packages}")
            if attempt.remediation_hint:
                fail_lines.append(f"  [Fallback Hint] {attempt.remediation_hint}")
            fail_lines.append(attempt.stderr_tail or attempt.stdout_tail)
            _emit(payload, json_out, fail_lines)
            raise typer.Exit(code=1)

        diff = prep_res.diff_summary
        summary_lines = [
            f"[Stage 4] Preparation attempt #{attempt.attempt} SUCCEEDED in {attempt.duration_sec}s",
            f"Shape: ({diff.raw_rows}, {diff.raw_cols}) -> ({diff.prepared_rows}, {diff.prepared_cols}) | Missing: {diff.raw_total_missing} -> {diff.prepared_total_missing}",
            f"Split: {prep_res.split_info.model_dump() if prep_res.split_info else None}",
            f"Prep steps logged: {len(prep_res.prep_steps)} | Audit remaining_ids={prep_res.prep_audit.remaining_id_columns if prep_res.prep_audit else []}, remaining_leakage={prep_res.prep_audit.remaining_leakage_columns if prep_res.prep_audit else []}",
        ]
        for w in warnings:
            summary_lines.append(f"  [Warning] {w}")
        _emit(payload, json_out, summary_lines)
    except typer.Exit:
        raise
    except Exception as exc:
        _fail("Stage 4 exec-prep failed", exc)


@app.command("exec-analysis")
def exec_analysis(
    run: str = typer.Option(..., "--run", help="Run ID"),
    script: Path = typer.Option(..., "--script", help="Path to Stage 5 analysis/mining script"),
    timeout: int = typer.Option(180, "--timeout", help="Sandbox timeout in seconds"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 5: Run analysis/mining script in sandbox and collect metrics_ledger + artifacts."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        outputs, attempt, warnings = run_analysis_script(
            run_mgr, script, timeout_sec=timeout
        )
        payload = {
            "execution_outputs": outputs.model_dump(),
            "warnings": warnings,
        }
        if outputs.status != "success":
            fail_lines = [
                f"[Stage 5] Analysis attempt #{attempt.attempt} FAILED (exit={attempt.exit_code}, category={attempt.failure_category})",
            ]
            if attempt.missing_packages:
                fail_lines.append(f"  [Missing Dependency] {attempt.missing_packages}")
            if attempt.remediation_hint:
                fail_lines.append(f"  [Fallback Hint] {attempt.remediation_hint}")
            fail_lines.append(attempt.stderr_tail or attempt.stdout_tail)
            _emit(payload, json_out, fail_lines)
            raise typer.Exit(code=1)

        summary_lines = [
            f"[Stage 5] Analysis attempt #{attempt.attempt} SUCCEEDED in {attempt.duration_sec}s",
            f"Recorded metrics ({len(outputs.metrics_ledger.metrics)}): {list(outputs.metrics_ledger.metrics.keys())}",
            f"Assumption checks: {len(outputs.assumption_checks)} | Prep hashes verified: {outputs.execution_audit.prep_hashes_verified if outputs.execution_audit else None}",
            f"Artifacts: {list(outputs.artifact_files.keys())}",
        ]
        for w in warnings:
            summary_lines.append(f"  [Warning] {w}")
        _emit(payload, json_out, summary_lines)
    except typer.Exit:
        raise
    except Exception as exc:
        _fail("Stage 5 exec-analysis failed", exc)


@app.command("submit-report")
def submit_report(
    run: str = typer.Option(..., "--run", help="Run ID"),
    input_data: str = typer.Option(..., "--input", help="JSON file path or inline JSON string"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Stage 6: Submit structured FinalReport, audit evidence keys, and render Markdown."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        report_data = _load_json_arg(input_data)
        report, md_path, warnings = submit_final_report(run_mgr, report_data)
        payload = {
            "report": report.model_dump(),
            "markdown_path": str(md_path),
            "warnings": warnings,
        }
        fidelity = report.evidence_audit.get("cited_value_fidelity_rate")
        fidelity_str = (
            f"{fidelity:.1%}" if isinstance(fidelity, (int, float)) else "N/A"
        )
        summary_lines = [
            f"[Stage 6] Saved 06_final_report.json and {md_path.name}",
            f"Overall verdict: {report.overall_verdict} | Claims: {len(report.claims)} | Evidence coverage: {report.evidence_audit.get('evidence_coverage_rate', 0.0):.1%} | Value fidelity: {fidelity_str}",
        ]
        for w in warnings:
            summary_lines.append(f"  [Warning] {w}")
        _emit(payload, json_out, summary_lines)
    except Exception as exc:
        _fail("Stage 6 submit-report failed", exc)


@app.command("compare-runs")
def compare_runs_cmd(
    run_ids: list[str] = typer.Argument(..., help="Two or more Run IDs to compare"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    output: Path | None = typer.Option(None, "--output", help="Optional path to save Markdown comparison"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Compare multiple runs stage-by-stage to inspect consistency and variance."""
    try:
        run_dirs = [(runs_dir / rid).resolve() for rid in run_ids]
        summary, md_report = compare_runs(run_dirs)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(md_report + "\n", encoding="utf-8")
        _emit(summary, json_out, [md_report])
    except Exception as exc:
        _fail("compare-runs failed", exc)


@app.command("perturb-dataset")
def perturb_dataset_cmd(
    input_path: Path | None = typer.Option(None, "--input", help="Source CSV or Parquet dataset"),
    output_path: Path | None = typer.Option(None, "--output", help="Output perturbed dataset path"),
    kind: str | None = typer.Option(None, "--kind", help="Perturbation kind from catalog"),
    severity: float | None = typer.Option(None, "--severity", help="Perturbation intensity/severity"),
    seed: int = typer.Option(42, "--seed", help="Deterministic RNG seed"),
    target: str | None = typer.Option(None, "--target", help="Optional target column name"),
    group: str | None = typer.Option(None, "--group", help="Optional treatment/group column name"),
    list_catalog: bool = typer.Option(False, "--list", help="List available perturbation kinds"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Generate a deterministic perturbed dataset (+ provenance manifest) for robustness testing."""
    try:
        if list_catalog:
            entries = list_perturbation_catalog()
            lines = [
                "Available RDA Tabular Perturbations:",
                *(
                    f"  - {e['kind']} [{e['tier']}] (default={e['default_severity']}, expected={e['expected_behavior']}): {e['description']}"
                    for e in entries
                ),
            ]
            _emit({"catalog": entries}, json_out, lines)
            return

        if input_path is None or output_path is None or kind is None:
            raise ValueError(
                "Provide --input, --output, and --kind (or pass --list to inspect available perturbations)."
            )

        dst_path, manifest_path, manifest = perturb_dataset_file(
            input_path=input_path,
            output_path=output_path,
            kind=kind,  # type: ignore[arg-type]
            severity=severity,
            seed=seed,
            target_column=target,
            group_column=group,
        )
        payload = {
            "perturbed_dataset": str(dst_path),
            "manifest_path": str(manifest_path),
            "manifest": manifest.model_dump(),
        }
        _emit(
            payload,
            json_out,
            [
                f"[Perturb] Generated '{dst_path.name}' (kind={manifest.kind}, tier={manifest.tier}, seed={manifest.seed})",
                f"Shape: {manifest.raw_shape} -> {manifest.perturbed_shape} | Affected: {manifest.affected_columns}",
                f"Provenance: {manifest_path.name}",
            ],
        )
    except Exception as exc:
        _fail("perturb-dataset failed", exc)


@app.command("generate-prompt-variants")
def generate_prompt_variants_cmd(
    query: str = typer.Option(..., "--query", help="Original user analytical query"),
    target: str | None = typer.Option(None, "--target", help="Optional target column to mask in underspecified variant"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Generate 5 standardized query perturbation variants for R_prompt robustness testing."""
    try:
        variants = generate_query_perturbations(query=query, target_column=target)
        payload = {"variants": [v.model_dump() for v in variants]}
        lines = [f"Generated {len(variants)} prompt perturbation variants:"]
        for v in variants:
            lines.append(f"  - [{v.variant_id}] {v.perturbed_query}")
        _emit(payload, json_out, lines)
    except Exception as exc:
        _fail("generate-prompt-variants failed", exc)


@app.command("eval-robustness")
def eval_robustness_cmd(
    perturbed_run_ids: list[str] = typer.Argument(..., help="One or more perturbed Run IDs"),
    baseline: str = typer.Option(..., "--baseline", help="Clean baseline Run ID"),
    expected_blocked: list[str] = typer.Option(
        [],
        "--expected-blocked",
        help="Run ID(s) subjected to unviable boundary faults expected to block at Stage 2",
    ),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    output: Path | None = typer.Option(None, "--output", help="Optional path to save Markdown scorecard"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Evaluate directional behavioral robustness of perturbed runs against a clean baseline run."""
    try:
        base_dir = (runs_dir / baseline).resolve()
        p_dirs = [(runs_dir / rid).resolve() for rid in perturbed_run_ids]
        summary, md_report = evaluate_robustness(
            baseline_dir=base_dir,
            perturbed_dirs=p_dirs,
            expected_blocked_ids=set(expected_blocked),
        )
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(md_report + "\n", encoding="utf-8")
        _emit(summary, json_out, [md_report])
    except Exception as exc:
        _fail("eval-robustness failed", exc)


if __name__ == "__main__":
    app()
