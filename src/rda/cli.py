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
from rda.policies import get_policy, load_policy_for_run
from rda.policies.adaptive_robust import AdaptiveRobustPolicy
from rda.robustness.engine import RiskTierClassifier
from rda.robustness.recovery import (
    BacktrackingController,
    NegativeConstraintMemory,
    RecoveryBudget,
)
from rda.robustness.sensors import (
    DataViabilitySensor,
    EnvCapabilityManifest,
    EnvCapabilitySensor,
    RuntimeWarningSensor,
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
    dataset: Path = typer.Option(..., "--dataset", help="Path to CSV or Parquet dataset"),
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
        env_manifest_dict: dict[str, Any] | None = None
        if policy == "adaptive_robust":
            env_manifest = EnvCapabilitySensor.probe()
            run_mgr.save_json("00_env_capabilities.json", env_manifest)
            env_manifest_dict = env_manifest.to_summary_dict()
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
                    "env_capabilities_probed": env_manifest_dict is not None,
                },
            )
        )
        payload: dict[str, Any] = {
            "run_id": run_id,
            "run_dir": str(run_mgr.run_dir),
            "policy": policy,
            "execution_mode": mode,
            "raw_schema": raw_schema.model_dump(),
        }
        summary_lines = [
            f"[Stage 0] Initialized run '{run_id}' at {run_mgr.run_dir} (mode={mode}, policy={policy})",
            f"Dataset: {raw_schema.dataset_filename} ({raw_schema.n_rows} rows x {raw_schema.n_cols} cols)",
            f"Columns: {[c.name for c in raw_schema.columns]}",
            "Saved: 00_raw_schema.json",
        ]
        if env_manifest_dict is not None:
            payload["env_capabilities"] = env_manifest_dict
            summary_lines.append(
                f"Saved: 00_env_capabilities.json (unavailable={env_manifest_dict['unavailable_packages']})"
            )
        _emit(payload, json_out, summary_lines)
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
        lines = [
            f"Run ID: {m.run_id} | Status: {m.status} | Policy: {m.policy} | Mode: {m.execution_mode}",
            f"Current stage: {m.current_stage}",
            f"Completed stages: {m.completed_stages}",
            f"Task version: v{m.task_version} (backtracks={m.task_backtrack_count}) | Plan version: v{m.plan_version} (approved: v{m.approved_plan_version}) | Replans: {m.replan_count}/{m.max_replans}",
            f"Attempts: prep={m.prep_attempts}, analysis={m.analysis_attempts}",
        ]
        if run_mgr.artifact_exists("02_viability_risk.json"):
            risk_data = run_mgr.load_json("02_viability_risk.json")
            payload["viability_risk"] = risk_data
            lines.append(
                f"Risk Tier: {risk_data.get('tier')} | Elevated axes: {risk_data.get('elevated_axes')} | Hard breakdowns: {risk_data.get('hard_breakdown_codes')}"
            )
        _emit(payload, json_out, lines)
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

        policy = load_policy_for_run(run_mgr)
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
        viability_payload: dict[str, Any] | None = None
        risk_payload: dict[str, Any] | None = None
        if run_mgr.manifest.policy == "adaptive_robust":
            env_m = (
                EnvCapabilityManifest.model_validate(
                    run_mgr.load_json("00_env_capabilities.json")
                )
                if run_mgr.artifact_exists("00_env_capabilities.json")
                else EnvCapabilitySensor.probe()
            )
            id_cols = list(spec.id_columns) + [
                cr.column for cr in spec.column_roles if cr.role == "identifier"
            ]
            grp_cols = list(spec.group_columns) + [
                cr.column for cr in spec.column_roles if cr.role == "treatment_or_group"
            ]
            viability = DataViabilitySensor.assess(
                df=df,
                task_type=spec.task_type,
                target_column=spec.target_column,
                group_columns=list(dict.fromkeys(grp_cols)),
                id_columns=list(dict.fromkeys(id_cols)),
                query=run_mgr.manifest.query,
                env_manifest=env_m,
            )
            risk_profile = RiskTierClassifier.classify(viability, env_manifest=env_m)
            run_mgr.save_json("02_viability_report.json", viability)
            run_mgr.save_json("02_viability_risk.json", risk_profile)
            viability_payload = viability.model_dump()
            risk_payload = risk_profile.model_dump()

        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage2_profile",
                action="profile_data",
                status="success",
                artifact_path="02_deterministic_profile.json",
                artifact_sha256=det_hash,
                details={
                    "warning_count": len(det_profile.warnings),
                    "risk_tier": risk_payload["tier"] if risk_payload else None,
                    "hard_breakdowns": (
                        risk_payload["hard_breakdown_codes"] if risk_payload else []
                    ),
                },
            )
        )
        payload = det_profile.model_dump()
        lines = [
            "[Stage 2] Deterministic profile saved to 02_deterministic_profile.json",
            f"Shape: {det_profile.n_rows} rows x {det_profile.n_cols} cols | Duplicates: {det_profile.duplicate_row_count}",
            f"Warnings ({len(det_profile.warnings)}):",
        ]
        for w in det_profile.warnings:
            lines.append(f"  - [{w.severity.upper()}] {w.code} ({w.column or 'dataset'}): {w.message}")
        if risk_payload is not None and viability_payload is not None:
            payload["viability_risk"] = risk_payload
            payload["viability_report"] = viability_payload
            rv = risk_payload["risk_vector"]
            lines.append(
                f"[Layer 1 Sensor] Risk Tier: {risk_payload['tier']} | "
                f"Vector(clean={rv['r_clean']}, dist={rv['r_dist']}, struct={rv['r_struct']}, env={rv['r_env']}) | "
                f"Elevated: {risk_payload['elevated_axes']}"
            )
            if risk_payload["hard_breakdown_codes"]:
                lines.append(
                    f"  [CLASS A HARD BREAKDOWN] {risk_payload['hard_breakdown_codes']} -> Safe Abstention (readiness_status='blocked') required."
                )
            for sig in viability_payload.get("signals", []):
                lines.append(
                    f"  - [Sensor/{sig['axis'].upper()}] {sig['code']} ({sig['column'] or 'dataset'}): {sig['message']}"
                )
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
        policy = load_policy_for_run(run_mgr)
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
        if (
            run_mgr.manifest.plan_version >= 1
            and "stage3_plan" in run_mgr.manifest.completed_stages
        ):
            raise GatekeeperError(
                "Plan v1 already exists. Use 'rda replan' for bounded plan revisions."
            )

        task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
        profile = DataProfile.model_validate(run_mgr.load_json("02_data_profile.json"))
        next_ver = run_mgr.manifest.plan_version + 1
        raw_plan = _load_json_arg(input_data)
        raw_plan["version"] = next_ver
        plan = AnalysisPlan.model_validate(raw_plan)
        StageGatekeeper.validate_plan_dag(plan)

        policy = load_policy_for_run(run_mgr)
        p_res = policy.validate_stage3(plan, profile, task_spec)
        if isinstance(policy, AdaptiveRobustPolicy) and policy.last_contract is not None:
            run_mgr.save_json("03_admissibility_contract.json", policy.last_contract)
        if not p_res.ok:
            raise GatekeeperError(f"Policy rejected Stage 3 AnalysisPlan: {p_res.errors}")

        catalog_extensions_used = any(
            w.startswith("CATALOG_EXTENSION_USED") for w in p_res.warnings
        )
        run_mgr.manifest.plan_version = next_ver
        plan_filename = f"03_plan_v{next_ver}.json"
        _, plan_hash = run_mgr.save_json(plan_filename, plan)
        run_mgr.mark_stage_completed("stage3_plan")
        run_mgr.append_trace(
            TraceEvent(
                timestamp=utc_now_iso(),
                run_id=run,
                stage="stage3_plan",
                action="submit_plan",
                status="success",
                artifact_path=plan_filename,
                artifact_sha256=plan_hash,
                details={
                    "catalog_version": plan.catalog_version,
                    "version": next_ver,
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
            f"[Stage 3] Saved {plan_filename} (catalog=v{plan.catalog_version}, {len(plan.steps)} DAG steps, methods={plan.selected_methods})",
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
        policy = load_policy_for_run(run_mgr)
        p_res = policy.validate_stage3(plan, profile, task_spec)
        if isinstance(policy, AdaptiveRobustPolicy) and policy.last_contract is not None:
            run_mgr.save_json("03_admissibility_contract.json", policy.last_contract)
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
            _emit(
                payload,
                json_out,
                [
                    f"[Stage 4] Preparation attempt #{attempt.attempt} FAILED (exit={attempt.exit_code})",
                    attempt.stderr_tail or attempt.stdout_tail,
                ],
            )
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
                attempt.stderr_tail or attempt.stdout_tail,
            ]
            if attempt.missing_packages and run_mgr.artifact_exists("00_env_capabilities.json"):
                env_m = EnvCapabilityManifest.model_validate(
                    run_mgr.load_json("00_env_capabilities.json")
                )
                alts = {
                    pkg: env_m.available_alternatives(pkg)
                    for pkg in attempt.missing_packages
                }
                fail_lines.append(f"  [Admissible Installed Backends] {alts}")
            _emit(payload, json_out, fail_lines)
            raise typer.Exit(code=1)

        summary_lines = [
            f"[Stage 5] Analysis attempt #{attempt.attempt} SUCCEEDED in {attempt.duration_sec}s",
            f"Recorded metrics ({len(outputs.metrics_ledger.metrics)}): {list(outputs.metrics_ledger.metrics.keys())}",
            f"Assumption checks: {len(outputs.assumption_checks)} | Prep hashes verified: {outputs.execution_audit.prep_hashes_verified if outputs.execution_audit else None}",
            f"Artifacts: {list(outputs.artifact_files.keys())}",
        ]
        if run_mgr.manifest.policy == "adaptive_robust" and run_mgr.artifact_exists("01_task_spec.json"):
            ts = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
            raw_m = {k: e.value for k, e in outputs.metrics_ledger.metrics.items()}
            collapse = RuntimeWarningSensor.detect_information_collapse(raw_m, ts.task_type)
            if collapse.collapsed:
                payload["information_collapse"] = collapse.model_dump()
                summary_lines.append(
                    f"  [Warning/InformationCollapse] {'; '.join(collapse.reasons)}"
                )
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


@app.command("backtrack")
def backtrack_cmd(
    run: str = typer.Option(..., "--run", help="Run ID"),
    fault_code: str = typer.Option(..., "--fault-code", help="Structured fault code (e.g. TASK_OBJECTIVE_MISMATCH, UNJUSTIFIED_HIGH_CONFIDENCE_UNDER_SIGN_FLIP)"),
    from_stage: str = typer.Option(..., "--from-stage", help="Stage where fault was detected (e.g. stage5_execution, stage6_report)"),
    signature: str = typer.Option(..., "--signature", help="Attempted signature to prune in NegativeConstraintMemory"),
    message: str = typer.Option(..., "--message", help="Human-readable fault description"),
    invariant: str = typer.Option("DECLARATIVE_INVARIANT", "--invariant", help="Violated invariant ID"),
    root_stage: str | None = typer.Option(None, "--root-stage", help="Optional explicit root-cause stage override"),
    runs_dir: Path = typer.Option(DEFAULT_RUNS_DIR, "--runs-dir", help="Base runs directory"),
    json_out: bool = typer.Option(False, "--json-out", help="Emit structured JSON output"),
) -> None:
    """Layer 3: Execute typed Dependency-Directed Backtracking with NegativeConstraintMemory & bounded budgets."""
    try:
        run_mgr = RunManager.load(run_id=run, runs_dir=runs_dir)
        mem = NegativeConstraintMemory.load(run_mgr.run_dir / "negative_constraints.json")
        if run_mgr.artifact_exists("recovery_budget.json"):
            budget = RecoveryBudget.model_validate(run_mgr.load_json("recovery_budget.json"))
        else:
            budget = RecoveryBudget(max_replans=run_mgr.manifest.max_replans)

        ctrl = BacktrackingController(budget=budget, memory=mem)
        decision = ctrl.handle_fault(
            fault_code=fault_code,
            detected_at_stage=from_stage,  # type: ignore[arg-type]
            violated_invariant=invariant,
            attempted_signature=signature,
            message=message,
            explicit_root_stage=root_stage,  # type: ignore[arg-type]
        )
        ctrl.apply_to_run_manager(run_mgr, decision)

        payload = decision.model_dump()
        lines = [
            f"[Layer 3 Backtrack] Action: {decision.action} | Target stage: {decision.target_stage}",
            f"Invalidated stages: {decision.invalidate_stages}",
            f"Preserved stages: {decision.preserved_stages}",
            f"Budget used: local={decision.budget_after.used_local_retries}/{decision.budget_after.max_local_retries}, "
            f"replans={decision.budget_after.used_replans}/{decision.budget_after.max_replans}, "
            f"task_backtracks={decision.budget_after.used_task_backtracks}/{decision.budget_after.max_task_backtracks}",
        ]
        if decision.terminated_reason:
            lines.append(f"[Terminated Safely] {decision.terminated_reason}")
        _emit(payload, json_out, lines)
    except Exception as exc:
        _fail("Layer 3 backtrack failed", exc)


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


if __name__ == "__main__":
    app()
