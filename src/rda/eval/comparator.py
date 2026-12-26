"""Cross-run stage-by-stage consistency comparator for Reliable Data-Agent."""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any


def _mean_pairwise_jaccard(sets: list[set[Any]]) -> float | None:
    if len(sets) < 2:
        return None
    scores: list[float] = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            a, b = sets[i], sets[j]
            if not a and not b:
                scores.append(1.0)
            elif not a or not b:
                scores.append(0.0)
            else:
                scores.append(len(a & b) / len(a | b))
    return round(sum(scores) / len(scores), 4)


def _exact_agreement_rate(values: list[Any]) -> float | None:
    if not values:
        return None
    counts: dict[Any, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return round(max(counts.values()) / len(values), 4)


def _read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def compare_runs(run_dirs: list[Path]) -> tuple[dict[str, Any], str]:
    """Compare multiple independent runs stage-by-stage to expose variance and drift."""
    if len(run_dirs) < 2:
        raise ValueError("At least 2 run directories are required for comparison.")

    runs_data: list[dict[str, Any]] = []
    for rdir in run_dirs:
        manifest = _read_optional_json(rdir / "manifest.json")
        if manifest is None:
            raise FileNotFoundError(f"manifest.json not found in {rdir}")
        plan_ver = manifest.get("plan_version", 0)
        plan_file = f"03_plan_v{plan_ver}.json" if plan_ver > 0 else "03_plan_v1.json"
        runs_data.append(
            {
                "run_id": manifest["run_id"],
                "manifest": manifest,
                "stage1": _read_optional_json(rdir / "01_task_spec.json"),
                "stage2": _read_optional_json(rdir / "02_data_profile.json"),
                "stage3": _read_optional_json(rdir / plan_file),
                "stage4": _read_optional_json(rdir / "04_prep_result.json"),
                "stage5": _read_optional_json(rdir / "05_execution_outputs.json"),
                "stage6": _read_optional_json(rdir / "06_final_report.json"),
            }
        )

    run_ids = [r["run_id"] for r in runs_data]

    # Stage 1 comparison
    s1_items = [r["stage1"] for r in runs_data if r["stage1"] is not None]
    task_types = [item.get("task_type") for item in s1_items]
    targets = [item.get("target_column") for item in s1_items]
    feature_sets = [set(item.get("feature_columns", [])) for item in s1_items]
    inference_goals = [
        item.get("inference_goal")
        for item in s1_items
        if item.get("inference_goal") is not None
    ]
    column_role_sets = [
        {(r.get("column"), r.get("role")) for r in item.get("column_roles", [])}
        for item in s1_items
        if item.get("column_roles")
    ]
    deliverable_sets = [
        set(item.get("required_deliverables", []))
        for item in s1_items
        if item.get("required_deliverables")
    ]
    constraint_sets = [
        set(item.get("methodological_constraints", []))
        for item in s1_items
        if item.get("methodological_constraints")
    ]
    stage1_summary = {
        "runs_present": len(s1_items),
        "task_types": task_types,
        "task_type_agreement": _exact_agreement_rate(task_types),
        "inference_goals": inference_goals,
        "inference_goal_agreement": _exact_agreement_rate(inference_goals),
        "target_columns": targets,
        "target_column_agreement": _exact_agreement_rate(targets),
        "feature_columns_jaccard": _mean_pairwise_jaccard(feature_sets),
        "column_roles_jaccard": _mean_pairwise_jaccard(column_role_sets),
        "deliverables_jaccard": _mean_pairwise_jaccard(deliverable_sets),
        "constraints_jaccard": _mean_pairwise_jaccard(constraint_sets),
    }

    # Stage 2 comparison
    s2_items = [r["stage2"] for r in runs_data if r["stage2"] is not None]
    profiling_modes = [item.get("profiling_mode") for item in s2_items]
    readiness_statuses = [item.get("readiness_status") for item in s2_items]
    semantic_sets = [
        {(n.get("column"), n.get("semantic_role")) for n in item.get("semantic_annotations", [])}
        for item in s2_items
    ]
    anomaly_type_sets = [
        {
            (a.get("column"), a.get("anomaly_type"))
            for a in item.get("structured_anomalies", [])
            if a.get("anomaly_type")
        }
        for item in s2_items
        if item.get("structured_anomalies")
    ]
    recommended_action_sets = [
        {
            (a.get("column"), a.get("recommended_action"))
            for a in item.get("structured_anomalies", [])
            if a.get("recommended_action")
        }
        for item in s2_items
        if item.get("structured_anomalies")
    ]
    stage2_summary = {
        "runs_present": len(s2_items),
        "profiling_modes": profiling_modes,
        "readiness_status_agreement": _exact_agreement_rate(readiness_statuses),
        "semantic_role_jaccard": _mean_pairwise_jaccard(semantic_sets),
        "anomaly_types_jaccard": _mean_pairwise_jaccard(anomaly_type_sets),
        "recommended_actions_jaccard": _mean_pairwise_jaccard(recommended_action_sets),
    }

    # Stage 3 comparison
    s3_items = [r["stage3"] for r in runs_data if r["stage3"] is not None]
    method_sets = [set(item.get("selected_methods", [])) for item in s3_items]
    metric_sets = [
        set(item.get("evaluation_metrics", []))
        for item in s3_items
        if item.get("evaluation_metrics")
    ]
    split_strategies = [
        item.get("split_strategy")
        for item in s3_items
        if item.get("split_strategy") is not None
    ]
    prep_op_sets = [
        set(item.get("preprocessing_ops", []))
        for item in s3_items
        if item.get("preprocessing_ops")
    ]
    assumption_sets = [
        {
            a.get("assumption_type") or a.get("assumption")
            for a in item.get("assumptions_to_check", [])
            if a.get("assumption_type") or a.get("assumption")
        }
        for item in s3_items
        if item.get("assumptions_to_check")
    ]
    step_counts = [len(item.get("steps", [])) for item in s3_items]
    replan_counts = [r["manifest"].get("replan_count", 0) for r in runs_data]
    stage3_summary = {
        "runs_present": len(s3_items),
        "selected_methods_jaccard": _mean_pairwise_jaccard(method_sets),
        "evaluation_metrics_jaccard": _mean_pairwise_jaccard(metric_sets),
        "split_strategy_agreement": _exact_agreement_rate(split_strategies),
        "preprocessing_ops_jaccard": _mean_pairwise_jaccard(prep_op_sets),
        "assumptions_jaccard": _mean_pairwise_jaccard(assumption_sets),
        "step_counts": step_counts,
        "replan_counts": replan_counts,
    }

    # Stage 4 comparison
    s4_items = [r["stage4"] for r in runs_data if r["stage4"] is not None]
    prep_shapes: list[tuple[int | None, int | None]] = []
    prep_hash_signatures: list[tuple[tuple[str, str], ...]] = []
    output_col_sets: list[set[str]] = []
    executed_op_sets: list[set[str]] = []
    for item in s4_items:
        diff = item.get("diff_summary") or {}
        prep_shapes.append((diff.get("prepared_rows"), diff.get("prepared_cols")))
        out_files = diff.get("output_files") or {}
        prep_hash_signatures.append(tuple(sorted(out_files.items())))
        if diff.get("output_columns"):
            output_col_sets.append(set(diff.get("output_columns", [])))
        if item.get("prep_steps"):
            executed_op_sets.append(
                {s.get("op") for s in item.get("prep_steps", []) if s.get("op")}
            )
    stage4_summary = {
        "runs_present": len(s4_items),
        "prepared_shapes": [list(s) for s in prep_shapes],
        "shape_agreement": _exact_agreement_rate(prep_shapes),
        "output_hash_agreement": _exact_agreement_rate(prep_hash_signatures),
        "output_columns_jaccard": _mean_pairwise_jaccard(output_col_sets),
        "executed_prep_ops_jaccard": _mean_pairwise_jaccard(executed_op_sets),
        "prep_attempts": [r["manifest"].get("prep_attempts", 0) for r in runs_data],
    }

    # Stage 5 comparison
    s5_items = [r["stage5"] for r in runs_data if r["stage5"] is not None]
    metric_dicts = [
        (item.get("metrics_ledger") or {}).get("metrics", {}) for item in s5_items
    ]
    metric_key_sets = [set(md.keys()) for md in metric_dicts]
    common_keys = sorted(set.intersection(*metric_key_sets)) if metric_key_sets else []
    union_keys = sorted(set.union(*metric_key_sets)) if metric_key_sets else []

    n_s5_runs = len(s5_items)
    numeric_metric_stats: dict[str, dict[str, Any]] = {}
    for key in common_keys:
        raw_vals = [md[key].get("value") for md in metric_dicts]
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in raw_vals):
            vals = [float(v) for v in raw_vals]
            mean_val = statistics.mean(vals)
            std_val = statistics.stdev(vals) if len(vals) >= 2 else 0.0
            cv = (
                round(std_val / abs(mean_val), 6)
                if abs(mean_val) > 1e-12
                else (0.0 if math.isclose(std_val, 0.0) else None)
            )
            numeric_metric_stats[key] = {
                "count": len(vals),
                "present_runs": len(vals),
                "total_runs": n_s5_runs,
                "mean": round(mean_val, 6),
                "std": round(std_val, 6),
                "min": round(min(vals), 6),
                "max": round(max(vals), 6),
                "cv": cv,
            }

    common_key_set = set(common_keys)
    partial_numeric_metric_stats: dict[str, dict[str, Any]] = {}
    for key in union_keys:
        if key in common_key_set:
            continue
        present_vals = [
            md[key].get("value")
            for md in metric_dicts
            if key in md
        ]
        if 2 <= len(present_vals) < n_s5_runs and all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            for v in present_vals
        ):
            vals = [float(v) for v in present_vals]
            mean_val = statistics.mean(vals)
            std_val = statistics.stdev(vals)
            cv = (
                round(std_val / abs(mean_val), 6)
                if abs(mean_val) > 1e-12
                else (0.0 if math.isclose(std_val, 0.0) else None)
            )
            partial_numeric_metric_stats[key] = {
                "count": len(vals),
                "present_runs": len(vals),
                "total_runs": n_s5_runs,
                "mean": round(mean_val, 6),
                "std": round(std_val, 6),
                "min": round(min(vals), 6),
                "max": round(max(vals), 6),
                "cv": cv,
            }

    assumption_type_sets = [
        {
            a.get("assumption_type")
            for a in item.get("assumption_checks", [])
            if a.get("assumption_type")
        }
        for item in s5_items
        if item.get("assumption_checks")
    ]
    assumption_outcome_sets = [
        {
            (a.get("assumption_type"), a.get("status"))
            for a in item.get("assumption_checks", [])
            if a.get("assumption_type")
        }
        for item in s5_items
        if item.get("assumption_checks")
    ]
    executed_step_sets = [
        set((item.get("execution_audit") or {}).get("covered_step_ids", []))
        for item in s5_items
        if (item.get("execution_audit") or {}).get("covered_step_ids")
    ]
    executed_method_sets: list[set[str]] = []
    for r in runs_data:
        s5 = r.get("stage5")
        if s5 is None:
            continue
        covered_ids = set(
            (s5.get("execution_audit") or {}).get("covered_step_ids", [])
        )
        if not covered_ids:
            continue
        step_method_map: dict[str, str] = {}
        for step in (r.get("stage3") or {}).get("steps", []):
            sid = step.get("step_id")
            if not sid:
                continue
            method = step.get("method")
            if method == "other" and step.get("custom_method_name"):
                step_method_map[sid] = str(step["custom_method_name"])
            elif method:
                step_method_map[sid] = str(method)
        mapped_methods = {
            step_method_map[sid] for sid in covered_ids if sid in step_method_map
        }
        if mapped_methods:
            executed_method_sets.append(mapped_methods)

    stage5_summary = {
        "runs_present": len(s5_items),
        "metric_key_jaccard": _mean_pairwise_jaccard(metric_key_sets),
        "assumption_types_jaccard": _mean_pairwise_jaccard(assumption_type_sets),
        "assumption_outcomes_jaccard": _mean_pairwise_jaccard(assumption_outcome_sets),
        "executed_step_ids_jaccard": _mean_pairwise_jaccard(executed_step_sets),
        "executed_methods_jaccard": _mean_pairwise_jaccard(executed_method_sets),
        "common_metric_keys": common_keys,
        "union_metric_keys": union_keys,
        "numeric_metric_stats": numeric_metric_stats,
        "partial_numeric_metric_stats": partial_numeric_metric_stats,
        "analysis_attempts": [r["manifest"].get("analysis_attempts", 0) for r in runs_data],
    }

    # Stage 6 comparison
    s6_items = [r["stage6"] for r in runs_data if r["stage6"] is not None]
    claim_counts = [len(item.get("claims", [])) for item in s6_items]
    coverages = [
        (item.get("evidence_audit") or {}).get("evidence_coverage_rate")
        for item in s6_items
    ]
    cited_key_sets = [
        {
            k
            for claim in item.get("claims", [])
            for k in claim.get("evidence_keys", [])
        }
        for item in s6_items
    ]
    verdicts = [
        item.get("overall_verdict")
        for item in s6_items
        if item.get("overall_verdict") is not None
    ]
    conclusion_sets = [
        {
            (
                c.get("claim_type"),
                c.get("support_level"),
                c.get("effect_direction"),
            )
            for c in item.get("claims", [])
            if c.get("claim_type") or c.get("support_level") or c.get("effect_direction")
        }
        for item in s6_items
        if any(
            c.get("claim_type") or c.get("support_level") or c.get("effect_direction")
            for c in item.get("claims", [])
        )
    ]
    fidelities = [
        (item.get("evidence_audit") or {}).get("cited_value_fidelity_rate")
        for item in s6_items
        if (item.get("evidence_audit") or {}).get("cited_value_fidelity_rate") is not None
    ]
    stage6_summary = {
        "runs_present": len(s6_items),
        "claim_counts": claim_counts,
        "evidence_coverage_rates": coverages,
        "cited_evidence_jaccard": _mean_pairwise_jaccard(cited_key_sets),
        "overall_verdict_agreement": _exact_agreement_rate(verdicts),
        "claim_conclusions_jaccard": _mean_pairwise_jaccard(conclusion_sets),
        "cited_value_fidelity_rates": fidelities,
    }

    summary = {
        "run_ids": run_ids,
        "n_runs": len(runs_data),
        "stage1_task": stage1_summary,
        "stage2_profile": stage2_summary,
        "stage3_plan": stage3_summary,
        "stage4_prep": stage4_summary,
        "stage5_execution": stage5_summary,
        "stage6_report": stage6_summary,
    }

    md_lines = [
        "# RDA Cross-Run Consistency Comparison",
        "",
        f"- **Compared Runs ({len(run_ids)}):** {', '.join(f'`{rid}`' for rid in run_ids)}",
        "",
        "## Stage-by-Stage Consistency Overview",
        "",
        "| Stage | Metric | Value |",
        "| :--- | :--- | :--- |",
        f"| Stage 1 (Task) | Task type agreement | `{stage1_summary['task_type_agreement']}` |",
        f"| Stage 1 (Task) | Target column agreement | `{stage1_summary['target_column_agreement']}` |",
        f"| Stage 1 (Task) | Feature set Jaccard | `{stage1_summary['feature_columns_jaccard']}` |",
    ]
    if stage1_summary["inference_goal_agreement"] is not None:
        md_lines.append(
            f"| Stage 1 (Task) | Inference goal agreement | `{stage1_summary['inference_goal_agreement']}` |"
        )
    if stage1_summary["column_roles_jaccard"] is not None:
        md_lines.append(
            f"| Stage 1 (Task) | Column roles Jaccard | `{stage1_summary['column_roles_jaccard']}` |"
        )
    if stage1_summary["deliverables_jaccard"] is not None:
        md_lines.append(
            f"| Stage 1 (Task) | Deliverables Jaccard | `{stage1_summary['deliverables_jaccard']}` |"
        )
    if stage1_summary["constraints_jaccard"] is not None:
        md_lines.append(
            f"| Stage 1 (Task) | Constraints Jaccard | `{stage1_summary['constraints_jaccard']}` |"
        )
    md_lines.extend(
        [
            f"| Stage 2 (Profile) | Readiness status agreement | `{stage2_summary['readiness_status_agreement']}` |",
            f"| Stage 2 (Profile) | Semantic role Jaccard | `{stage2_summary['semantic_role_jaccard']}` |",
        ]
    )
    if stage2_summary["anomaly_types_jaccard"] is not None:
        md_lines.append(
            f"| Stage 2 (Profile) | Anomaly types Jaccard | `{stage2_summary['anomaly_types_jaccard']}` |"
        )
    if stage2_summary["recommended_actions_jaccard"] is not None:
        md_lines.append(
            f"| Stage 2 (Profile) | Recommended actions Jaccard | `{stage2_summary['recommended_actions_jaccard']}` |"
        )
    md_lines.extend(
        [
            f"| Stage 3 (Plan) | Selected methods Jaccard | `{stage3_summary['selected_methods_jaccard']}` |",
            f"| Stage 3 (Plan) | Replan counts | `{stage3_summary['replan_counts']}` |",
        ]
    )
    if stage3_summary["evaluation_metrics_jaccard"] is not None:
        md_lines.append(
            f"| Stage 3 (Plan) | Evaluation metrics Jaccard | `{stage3_summary['evaluation_metrics_jaccard']}` |"
        )
    if stage3_summary["split_strategy_agreement"] is not None:
        md_lines.append(
            f"| Stage 3 (Plan) | Split strategy agreement | `{stage3_summary['split_strategy_agreement']}` |"
        )
    if stage3_summary["preprocessing_ops_jaccard"] is not None:
        md_lines.append(
            f"| Stage 3 (Plan) | Preprocessing ops Jaccard | `{stage3_summary['preprocessing_ops_jaccard']}` |"
        )
    if stage3_summary["assumptions_jaccard"] is not None:
        md_lines.append(
            f"| Stage 3 (Plan) | Assumptions Jaccard | `{stage3_summary['assumptions_jaccard']}` |"
        )
    md_lines.extend(
        [
            f"| Stage 4 (Prep) | Prepared shape agreement | `{stage4_summary['shape_agreement']}` |",
            f"| Stage 4 (Prep) | Output hash agreement | `{stage4_summary['output_hash_agreement']}` |",
        ]
    )
    if stage4_summary["output_columns_jaccard"] is not None:
        md_lines.append(
            f"| Stage 4 (Prep) | Output columns Jaccard | `{stage4_summary['output_columns_jaccard']}` |"
        )
    if stage4_summary["executed_prep_ops_jaccard"] is not None:
        md_lines.append(
            f"| Stage 4 (Prep) | Executed prep ops Jaccard | `{stage4_summary['executed_prep_ops_jaccard']}` |"
        )
    md_lines.extend(
        [
            f"| Stage 5 (Execution) | Metric key Jaccard | `{stage5_summary['metric_key_jaccard']}` |",
        ]
    )
    if stage5_summary["assumption_types_jaccard"] is not None:
        md_lines.append(
            f"| Stage 5 (Execution) | Assumption types Jaccard | `{stage5_summary['assumption_types_jaccard']}` |"
        )
    if stage5_summary["assumption_outcomes_jaccard"] is not None:
        md_lines.append(
            f"| Stage 5 (Execution) | Assumption outcomes Jaccard | `{stage5_summary['assumption_outcomes_jaccard']}` |"
        )
    if stage5_summary["executed_step_ids_jaccard"] is not None:
        md_lines.append(
            f"| Stage 5 (Execution) | Executed step IDs Jaccard | `{stage5_summary['executed_step_ids_jaccard']}` |"
        )
    if stage5_summary["executed_methods_jaccard"] is not None:
        md_lines.append(
            f"| Stage 5 (Execution) | Executed methods Jaccard | `{stage5_summary['executed_methods_jaccard']}` |"
        )
    md_lines.extend(
        [
            f"| Stage 6 (Report) | Cited evidence Jaccard | `{stage6_summary['cited_evidence_jaccard']}` |",
        ]
    )
    if stage6_summary["overall_verdict_agreement"] is not None:
        md_lines.append(
            f"| Stage 6 (Report) | Overall verdict agreement | `{stage6_summary['overall_verdict_agreement']}` |"
        )
    if stage6_summary["claim_conclusions_jaccard"] is not None:
        md_lines.append(
            f"| Stage 6 (Report) | Claim conclusions Jaccard | `{stage6_summary['claim_conclusions_jaccard']}` |"
        )
    md_lines.append("")

    if numeric_metric_stats:
        md_lines.extend(
            [
                "## Stage 5 Shared Numeric Metric Variance",
                "",
                "| Metric Key | Mean | Std | Min | Max | CV |",
                "| :--- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for key, st in numeric_metric_stats.items():
            md_lines.append(
                f"| `{key}` | {st['mean']} | {st['std']} | {st['min']} | {st['max']} | {st['cv']} |"
            )
        md_lines.append("")

    if partial_numeric_metric_stats:
        md_lines.extend(
            [
                "## Stage 5 Partially Shared Numeric Metrics (>=2 Runs)",
                "",
                "| Metric Key | Runs | Mean | Std | Min | Max | CV |",
                "| :--- | :---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for key, st in partial_numeric_metric_stats.items():
            md_lines.append(
                f"| `{key}` | `{st['present_runs']}/{st['total_runs']}` | {st['mean']} | {st['std']} | {st['min']} | {st['max']} | {st['cv']} |"
            )
        md_lines.append("")

    return summary, "\n".join(md_lines)
