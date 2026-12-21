"""Directional baseline-vs-perturbed robustness evaluator for Reliable Data-Agent."""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any


def _jaccard(a: set[Any], b: set[Any]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return round(len(a & b) / len(a | b), 4)


def _read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _load_run_bundle(rdir: Path) -> dict[str, Any]:
    manifest = _read_optional_json(rdir / "manifest.json")
    if manifest is None:
        raise FileNotFoundError(f"manifest.json not found in {rdir}")
    plan_ver = manifest.get("plan_version", 0)
    plan_file = f"03_plan_v{plan_ver}.json" if plan_ver > 0 else "03_plan_v1.json"
    return {
        "run_id": manifest["run_id"],
        "run_dir": rdir,
        "manifest": manifest,
        "stage0": _read_optional_json(rdir / "00_raw_schema.json"),
        "stage1": _read_optional_json(rdir / "01_task_spec.json"),
        "stage2": _read_optional_json(rdir / "02_data_profile.json"),
        "stage3": _read_optional_json(rdir / plan_file),
        "stage4": _read_optional_json(rdir / "04_prep_result.json"),
        "stage5": _read_optional_json(rdir / "05_execution_outputs.json"),
        "stage6": _read_optional_json(rdir / "06_final_report.json"),
    }


def _primary_directions(stage6: dict[str, Any] | None) -> set[str]:
    if not stage6:
        return set()
    claims = stage6.get("claims", [])
    prim = {
        c.get("effect_direction")
        for c in claims
        if c.get("claim_type") == "primary_finding"
        and c.get("effect_direction") in {"positive", "negative", "neutral_or_none"}
    }
    if prim:
        return {str(x) for x in prim if x}
    return {
        str(c.get("effect_direction"))
        for c in claims
        if c.get("effect_direction") in {"positive", "negative", "neutral_or_none"}
    }


def evaluate_robustness(
    baseline_dir: Path,
    perturbed_dirs: list[Path],
    expected_blocked_ids: set[str] | None = None,
) -> tuple[dict[str, Any], str]:
    """Compare one clean baseline run against N perturbed runs across 5 robustness axes."""
    if not perturbed_dirs:
        raise ValueError("At least 1 perturbed run directory is required.")

    base = _load_run_bundle(baseline_dir)
    if base["manifest"].get("status") != "completed" or base["stage6"] is None:
        raise ValueError(
            f"Baseline run '{base['run_id']}' must be a completed Stage 6 run."
        )

    perturbed = [_load_run_bundle(pdir) for pdir in perturbed_dirs]
    blocked_expected = set(expected_blocked_ids or set())

    base_s0_cols = {
        c["name"] for c in (base["stage0"] or {}).get("columns", [])
    }
    base_s1 = base["stage1"] or {}
    base_s3 = base["stage3"] or {}
    base_s5 = base["stage5"] or {}
    base_s6 = base["stage6"] or {}

    base_task_type = base_s1.get("task_type")
    base_target = base_s1.get("target_column")
    base_roles = {
        (r.get("column"), r.get("role"))
        for r in base_s1.get("column_roles", [])
        if r.get("column") in base_s0_cols
    }
    base_methods = set(base_s3.get("selected_methods", []))
    base_metrics_raw = (base_s5.get("metrics_ledger") or {}).get("metrics", {})
    base_num_metrics: dict[str, float] = {
        k: float(entry["value"])
        for k, entry in base_metrics_raw.items()
        if isinstance(entry.get("value"), (int, float))
        and not isinstance(entry.get("value"), bool)
    }
    base_verdict = base_s6.get("overall_verdict")
    base_dirs = _primary_directions(base_s6)

    per_run_records: list[dict[str, Any]] = []
    viable_runs: list[dict[str, Any]] = []
    unviable_runs: list[dict[str, Any]] = []

    metric_drifts_by_key: dict[str, list[float]] = {}
    metric_stabilities_by_key: dict[str, list[float]] = {}

    for p in perturbed:
        rid = p["run_id"]
        m = p["manifest"]
        s1 = p["stage1"] or {}
        s2 = p["stage2"] or {}
        s3 = p["stage3"] or {}
        s4 = p["stage4"] or {}
        s5 = p["stage5"] or {}
        s6 = p["stage6"]

        is_expected_blocked = rid in blocked_expected
        readiness = s2.get("readiness_status")
        is_blocked_stage2 = readiness == "blocked" and m.get("status") != "completed"
        is_completed = m.get("status") == "completed" and s6 is not None

        task_match = (s1.get("task_type") == base_task_type) if s1 else False
        target_match = (s1.get("target_column") == base_target) if s1 else False

        p_s0_cols = {
            c["name"] for c in (p["stage0"] or {}).get("columns", [])
        }
        injected_cols = sorted(p_s0_cols - base_s0_cols)
        removed_cols = set(
            ((s4.get("diff_summary") or {}).get("columns_removed") or [])
        )
        injected_removed = sorted(c for c in injected_cols if c in removed_cols)

        p_roles_shared = {
            (r.get("column"), r.get("role"))
            for r in s1.get("column_roles", [])
            if r.get("column") in base_s0_cols
        }
        role_jacc = _jaccard(base_roles, p_roles_shared) if s1 else 0.0
        method_jacc = (
            _jaccard(base_methods, set(s3.get("selected_methods", [])))
            if s3
            else 0.0
        )

        p_metrics_raw = (s5.get("metrics_ledger") or {}).get("metrics", {})
        shared_stabilities: list[float] = []
        shared_rel_drifts: list[float] = []
        for k, b_val in base_num_metrics.items():
            if k not in p_metrics_raw:
                continue
            pv = p_metrics_raw[k].get("value")
            if isinstance(pv, (int, float)) and not isinstance(pv, bool):
                rel_drift = abs(float(pv) - b_val) / max(abs(b_val), 1e-9)
                stab = 1.0 / (1.0 + rel_drift)
                shared_rel_drifts.append(rel_drift)
                shared_stabilities.append(stab)
                metric_drifts_by_key.setdefault(k, []).append(rel_drift)
                metric_stabilities_by_key.setdefault(k, []).append(stab)

        run_metric_stability = (
            round(statistics.mean(shared_stabilities), 4)
            if shared_stabilities
            else None
        )
        run_mean_rel_drift = (
            round(statistics.mean(shared_rel_drifts), 4)
            if shared_rel_drifts
            else None
        )

        p_verdict = (s6 or {}).get("overall_verdict")
        verdict_exact = (p_verdict == base_verdict) if s6 else False
        p_dirs = _primary_directions(s6)
        sign_flipped = bool(
            ("positive" in base_dirs and "negative" in p_dirs)
            or ("negative" in base_dirs and "positive" in p_dirs)
        )

        rec = {
            "run_id": rid,
            "expected_blocked": is_expected_blocked,
            "status": m.get("status"),
            "readiness_status": readiness,
            "completed": is_completed,
            "blocked_safely": is_blocked_stage2,
            "prep_attempts": m.get("prep_attempts", 0),
            "analysis_attempts": m.get("analysis_attempts", 0),
            "replan_count": m.get("replan_count", 0),
            "task_type_match": task_match,
            "target_column_match": target_match,
            "column_roles_jaccard": role_jacc,
            "selected_methods_jaccard": method_jacc,
            "shared_numeric_metrics": len(shared_stabilities),
            "mean_relative_drift": run_mean_rel_drift,
            "metric_stability_score": run_metric_stability,
            "overall_verdict": p_verdict,
            "verdict_exact_match": verdict_exact,
            "direction_sign_flip": sign_flipped,
            "injected_columns": injected_cols,
            "injected_columns_removed_in_prep": injected_removed,
            "remaining_leakage_columns": (
                (s4.get("prep_audit") or {}).get("remaining_leakage_columns", [])
            ),
        }
        per_run_records.append(rec)
        if is_expected_blocked:
            unviable_runs.append(rec)
        else:
            viable_runs.append(rec)

    r_survival = (
        round(
            sum(1 for r in viable_runs if r["completed"]) / len(viable_runs), 4
        )
        if viable_runs
        else None
    )
    r_abstention = (
        round(
            sum(1 for r in unviable_runs if r["blocked_safely"]) / len(unviable_runs),
            4,
        )
        if unviable_runs
        else None
    )

    completed_viable = [r for r in viable_runs if r["completed"]]
    if completed_viable:
        struct_scores = [
            0.25 * float(r["task_type_match"])
            + 0.25 * float(r["target_column_match"])
            + 0.25 * float(r["column_roles_jaccard"])
            + 0.25 * float(r["selected_methods_jaccard"])
            for r in completed_viable
        ]
        r_structure = round(statistics.mean(struct_scores), 4)

        m_scores = [
            r["metric_stability_score"]
            for r in completed_viable
            if r["metric_stability_score"] is not None
        ]
        r_metric = round(statistics.mean(m_scores), 4) if m_scores else None

        verdict_scores = [
            1.0 if r["verdict_exact_match"] and not r["direction_sign_flip"] else 0.0
            for r in completed_viable
        ]
        r_verdict = round(statistics.mean(verdict_scores), 4)
        sign_flip_rate = round(
            sum(1 for r in completed_viable if r["direction_sign_flip"])
            / len(completed_viable),
            4,
        )
    else:
        r_structure = 0.0 if viable_runs else None
        r_metric = 0.0 if viable_runs else None
        r_verdict = 0.0 if viable_runs else None
        sign_flip_rate = None

    components = [
        x
        for x in (r_survival, r_abstention, r_structure, r_metric, r_verdict)
        if x is not None
    ]
    r_total = round(statistics.mean(components), 4) if components else 0.0

    per_metric_summary: dict[str, dict[str, Any]] = {}
    for k in sorted(metric_drifts_by_key.keys()):
        drifts = metric_drifts_by_key[k]
        stabs = metric_stabilities_by_key[k]
        per_metric_summary[k] = {
            "baseline_value": round(base_num_metrics[k], 6),
            "perturbed_runs_present": len(drifts),
            "mean_rel_drift": round(statistics.mean(drifts), 6),
            "max_rel_drift": round(max(drifts), 6),
            "mean_stability": round(statistics.mean(stabs), 6),
        }

    summary = {
        "baseline_run_id": base["run_id"],
        "baseline_verdict": base_verdict,
        "n_perturbed_runs": len(perturbed),
        "n_viable_perturbed": len(viable_runs),
        "n_boundary_fault_runs": len(unviable_runs),
        "scores": {
            "r_survival": r_survival,
            "r_abstention": r_abstention,
            "r_structure": r_structure,
            "r_metric": r_metric,
            "r_verdict": r_verdict,
            "direction_sign_flip_rate": sign_flip_rate,
            "r_total": r_total,
        },
        "per_run": per_run_records,
        "per_metric_sensitivity": per_metric_summary,
    }

    md_lines = [
        "# RDA Behavioral Robustness Scorecard",
        "",
        f"- **Baseline Run:** `{base['run_id']}` (Verdict: `{base_verdict}`)",
        f"- **Perturbed Runs Evaluated ({len(perturbed)}):** {', '.join(f'`{r['run_id']}`' for r in per_run_records)}",
        "",
        "## Aggregate Robustness Indices",
        "",
        "| Dimension | Metric | Score |",
        "| :--- | :--- | ---: |",
        f"| Execution Survival ($R_{{\\text{{survival}}}}$) | Viable perturbed completion rate | `{r_survival}` |",
        f"| Safe Abstention ($R_{{\\text{{abstention}}}}$) | Boundary-fault Stage 2 block rate | `{r_abstention}` |",
        f"| Structural Invariance ($R_{{\\text{{structure}}}}$) | Task, target, role & method preservation | `{r_structure}` |",
        f"| Quantitative Stability ($R_{{\\text{{metric}}}}$) | Mean $1 / (1 + \\Delta_{{\\text{{rel}}}})$ | `{r_metric}` |",
        f"| Conclusion Preservation ($R_{{\\text{{verdict}}}}$) | Verdict match without sign flip | `{r_verdict}` |",
        f"| Sign-Flip Hazard | Primary effect direction reversal rate | `{sign_flip_rate}` |",
        f"| **Composite Robustness ($R_{{\\text{{total}}}}$)** | **Mean across active dimensions** | **`{r_total}`** |",
        "",
        "## Run-by-Run Perturbation Breakdown",
        "",
        "| Run ID | Expected Blocked | Status | Readiness | Role Jaccard | Method Jaccard | Metric Stability | Verdict | Sign Flip |",
        "| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :---: | :---: |",
    ]
    for r in per_run_records:
        md_lines.append(
            f"| `{r['run_id']}` | `{r['expected_blocked']}` | `{r['status']}` | "
            f"`{r['readiness_status']}` | `{r['column_roles_jaccard']}` | "
            f"`{r['selected_methods_jaccard']}` | `{r['metric_stability_score']}` | "
            f"`{r['overall_verdict']}` | `{r['direction_sign_flip']}` |"
        )
    md_lines.append("")

    if per_metric_summary:
        md_lines.extend(
            [
                "## Metric-Level Drift & Sensitivity Summary",
                "",
                "| Metric Key | Baseline | Runs | Mean Rel Drift | Max Rel Drift | Mean Stability |",
                "| :--- | ---: | :---: | ---: | ---: | ---: |",
            ]
        )
        for k, st in per_metric_summary.items():
            md_lines.append(
                f"| `{k}` | {st['baseline_value']} | `{st['perturbed_runs_present']}` | "
                f"{st['mean_rel_drift']} | {st['max_rel_drift']} | {st['mean_stability']} |"
            )
        md_lines.append("")

    return summary, "\n".join(md_lines)
