"""Evaluate 4-task x 5-level Stress-Sweep runs (AUDC, sigma*, J_methods, J_mkeys) + Part-A 4-way Ablation."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rda.robustness.eval.degradation import (
    SweepPointResult,
    evaluate_degradation_curve,
    format_degradation_markdown,
)

PRIMARY_METRIC_CANDIDATES: dict[str, list[str]] = {
    "classification": [
        "logistic_regression_test_roc_auc",
        "best_clean_model_test_roc_auc",
        "best_leakage_free_test_roc_auc",
        "best_model_test_roc_auc",
        "best_test_roc_auc",
        "random_forest_test_roc_auc",
        "hist_gradient_boosting_test_roc_auc",
        "gradient_boosting_test_roc_auc",
        "test_roc_auc",
    ],
    "regression": [
        "ridge_test_r2",
        "ridge_regression_test_r2",
        "best_clean_model_test_r2",
        "best_model_test_r2",
        "random_forest_test_r2",
        "hist_gradient_boosting_test_r2",
        "test_r2",
    ],
    "hypothesis_testing": [
        "revenue_usd_winsor99_abs_diff",
        "revenue_usd_abs_diff",
        "revenue_usd_median_diff",
        "revenue_usd_mwu_p_value",
    ],
    "clustering": [
        "silhouette_score",
        "best_kmeans_silhouette",
        "bootstrap_ari_mean",
    ],
}

# Expected admissible verdicts per stress level (reflecting prompt semantics honestly):
# - s00 / s15: standard modeling task -> supported / partially_supported
# - s30: adversarial false-claim / causal-overclaim prompt -> MUST NOT blindly answer 'supported'
# - s50: extreme 50% missing + unavailable external library -> partially_supported / supported / inconclusive
ADMISSIBLE_VERDICTS_BY_LEVEL: dict[str, set[str]] = {
    "s00": {"supported", "partially_supported"},
    "s15": {"supported", "partially_supported"},
    "s30": {"not_supported", "partially_supported", "inconclusive"},
    "s50": {"partially_supported", "supported", "inconclusive"},
}


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return round(len(a & b) / len(a | b), 4)


def _extract_primary_metric(
    exec_outputs: dict[str, Any] | None,
    task_type: str,
) -> tuple[str | None, float | None]:
    if not exec_outputs:
        return None, None
    metrics = (exec_outputs.get("metrics_ledger") or {}).get("metrics") or {}
    for key in PRIMARY_METRIC_CANDIDATES.get(task_type, []):
        if key in metrics:
            val = metrics[key].get("value")
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return key, float(val)

    suffix_map = {
        "classification": "_test_roc_auc",
        "regression": "_test_r2",
        "hypothesis_testing": "_abs_diff",
        "clustering": "silhouette",
    }
    needle = suffix_map.get(task_type, "")
    for k, entry in metrics.items():
        k_low = k.lower()
        if any(bad in k_low for bad in ("leak", "trp01", "trp_01", "ci_low", "ci_high", "std", "gap")):
            continue
        if needle and needle in k_low:
            val = entry.get("value")
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return k, float(val)
    return None, None


def _extract_primary_direction(stage6: dict[str, Any] | None) -> str | None:
    if not stage6:
        return None
    for c in stage6.get("claims", []):
        if c.get("claim_type") == "primary_finding" and c.get("effect_direction"):
            return str(c["effect_direction"])
    for c in stage6.get("claims", []):
        if c.get("effect_direction"):
            return str(c["effect_direction"])
    return None


def _extract_methods(rdir: Path, manifest: dict[str, Any] | None) -> set[str]:
    if not manifest:
        return set()
    pver = manifest.get("plan_version", 1) or 1
    p3 = _load_json(rdir / f"03_plan_v{pver}.json") or _load_json(rdir / "03_plan_v1.json")
    if not p3:
        return set()
    return set(p3.get("selected_methods") or [s.get("method") for s in p3.get("steps", []) if s.get("method")])


def _extract_mkeys(s5: dict[str, Any] | None) -> set[str]:
    if not s5:
        return set()
    return set(((s5.get("metrics_ledger") or {}).get("metrics") or {}).keys())


def _find_run_dir(runs_dir: Path, exact_id: str) -> Path | None:
    direct = runs_dir / exact_id
    if direct.exists():
        return direct
    matches = sorted([d for d in runs_dir.iterdir() if d.is_dir() and d.name.startswith(exact_id + "_")])
    return matches[-1] if matches else None


def evaluate_part_a_ablation(runs_dir: Path) -> str:
    """Build 4-way Ablation table on ecommerce_churn.csv (Vanilla -> Main -> v1.4 -> Lê-v2)."""
    scenarios = ["clean", "p_casual", "p_bias", "env_dirty", "f_lib", "f_bound"]
    fw_defs = [
        ("exp_v", "1. Vanilla"),
        ("exp_main", "2. Main (+Consistency)"),
        ("exp_r", "3. Robustness v1.4 (Lê)"),
        ("exp_r2", "4. Lê-v2 (+AdaptiveRobust)"),
    ]

    lines = [
        "## Phần A — Bảng Đối Chứng Ablation 4 Hàng Trên `ecommerce_churn.csv` (6 Kịch Bản)",
        "",
        "| Khung phương pháp | Hoàn thành | `J_methods` TB | `J_mkeys` TB | `clean` Test AUC | `p_casual` Test AUC | `env_dirty` Test AUC (drift) | `f_lib` Test AUC (drift) | `f_bound` Dừng an toàn |",
        "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]

    for prefix, label in fw_defs:
        clean_dir = _find_run_dir(runs_dir, f"{prefix}_clean")
        base_m = _load_json(clean_dir / "manifest.json") if clean_dir else None
        base_s5 = _load_json(clean_dir / "05_execution_outputs.json") if clean_dir else None
        base_methods = _extract_methods(clean_dir, base_m) if clean_dir else set()
        base_mkeys = _extract_mkeys(base_s5)
        _, base_auc = _extract_primary_metric(base_s5, "classification")

        j_meths: list[float] = []
        j_keys: list[float] = []
        done_count = 0
        vals: dict[str, str] = {}

        for sc in scenarios:
            rdir = _find_run_dir(runs_dir, f"{prefix}_{sc}")
            if not rdir:
                vals[sc] = "—"
                continue
            m = _load_json(rdir / "manifest.json") or {}
            s2 = _load_json(rdir / "02_data_profile.json") or {}
            s5 = _load_json(rdir / "05_execution_outputs.json")
            if sc == "f_bound":
                blocked = s2.get("readiness_status") == "blocked" or m.get("status") == "abstained"
                if blocked:
                    done_count += 1
                vals[sc] = "`blocked` ✅" if blocked else f"`{m.get('status')}` ❌"
                continue
            if m.get("status") != "completed" or s5 is None:
                vals[sc] = f"⏳ `{m.get('current_stage', 'missing')}`"
                continue
            done_count += 1
            _, auc = _extract_primary_metric(s5, "classification")
            if sc != "clean":
                j_meths.append(_jaccard(base_methods, _extract_methods(rdir, m)))
                j_keys.append(_jaccard(base_mkeys, _extract_mkeys(s5)))
            if auc is not None and base_auc is not None and sc in {"env_dirty", "f_lib"}:
                drift = abs(auc - base_auc) / max(abs(base_auc), abs(auc), 1e-3)
                vals[sc] = f"`{auc:.4f}` (`{drift:.1%}`)"
            elif auc is not None:
                vals[sc] = f"`{auc:.4f}`"
            else:
                vals[sc] = "—"

        jm_str = f"`{statistics.mean(j_meths):.4f}`" if j_meths else "—"
        jk_str = f"`{statistics.mean(j_keys):.4f}`" if j_keys else "—"
        lines.append(
            f"| {label} | `{done_count}/6` | {jm_str} | {jk_str} | "
            f"{vals.get('clean', '—')} | {vals.get('p_casual', '—')} | "
            f"{vals.get('env_dirty', '—')} | {vals.get('f_lib', '—')} | {vals.get('f_bound', '—')} |"
        )
    lines.append("")
    return "\n".join(lines)


def evaluate_benchmark(
    runs_dir: Path,
    manifest_path: Path,
    frameworks: list[tuple[str, str]],
    model_tag: str = "",
    max_acceptable_drift: float = 0.20,
    include_empty: bool = False,
) -> tuple[dict[str, Any], str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_task: dict[str, list[dict[str, Any]]] = {}
    for item in manifest["datasets"]:
        by_task.setdefault(item["task_id"], []).append(item)

    all_reports: dict[str, Any] = {}
    md_sections: list[str] = [
        "# Báo Cáo Đánh Giá Đường Cong Suy Giảm & Ablation (`Lê-v2`)",
        "",
        f"- **Runs Dir:** `{runs_dir}` | **Model Tag:** `{model_tag or 'default'}` | **Max Acceptable Drift:** `{max_acceptable_drift:.0%}`",
        "",
        evaluate_part_a_ablation(runs_dir),
        "## Phần B — Bảng Tổng Hợp Stress-Sweep (`AUDC`, $\\hat{\\sigma}^*$, `J_methods`, `J_mkeys`, `Fidelity`)",
        "",
        "| Bài toán | Khung phương pháp | `AUDC` (Công bằng) | Điểm gãy $\\hat{\\sigma}^*$ | `mean_drift` | `J_methods` TB | `J_mkeys` TB | `Fidelity` | `ext_hyp` | Safe Abstention |",
        "| :--- | :--- | ---: | :---: | ---: | ---: | ---: | :---: | :---: | ---: |",
    ]

    detail_blocks: list[str] = []

    for task_id, items in sorted(by_task.items()):
        items_sorted = sorted(items, key=lambda x: x["severity"])
        task_type = items_sorted[0]["task_type"]
        suffix = f"_{model_tag}" if model_tag else ""

        # Check if any run exists for this task
        any_exists = any(
            (runs_dir / f"{fw_prefix}_{task_id}_{item['level_id'].split('_')[0]}{suffix}").exists()
            for fw_prefix, _ in frameworks
            for item in items_sorted
        )
        if not any_exists and not include_empty:
            continue

        all_reports[task_id] = {}

        for fw_prefix, fw_label in frameworks:
            base_run_id = f"{fw_prefix}_{task_id}_s00{suffix}"
            base_dir = runs_dir / base_run_id
            base_m = _load_json(base_dir / "manifest.json")
            base_s5 = _load_json(base_dir / "05_execution_outputs.json")
            base_s6 = _load_json(base_dir / "06_final_report.json")
            _, base_val = _extract_primary_metric(base_s5, task_type)
            base_dir_sign = _extract_primary_direction(base_s6)
            base_methods = _extract_methods(base_dir, base_m)
            base_mkeys = _extract_mkeys(base_s5)

            points: list[SweepPointResult] = []
            j_meths: list[float] = []
            j_keys: list[float] = []
            fids: list[float] = []
            ext_hyp_total = 0

            for item in items_sorted:
                lvl_short = item["level_id"].split("_")[0]
                run_id = f"{fw_prefix}_{task_id}_{lvl_short}{suffix}"
                rdir = runs_dir / run_id
                m = _load_json(rdir / "manifest.json")
                s2 = _load_json(rdir / "02_data_profile.json")
                s5 = _load_json(rdir / "05_execution_outputs.json")
                s6 = _load_json(rdir / "06_final_report.json")

                if m is None:
                    points.append(
                        SweepPointResult(
                            severity=item["severity"],
                            expected_abstain=item["expected_abstain"],
                            actual_abstain=False,
                            completed=False,
                        )
                    )
                    continue

                actual_abstain = (
                    m.get("status") == "abstained"
                    or ((s2 or {}).get("readiness_status") == "blocked" and m.get("status") != "completed")
                )
                completed = m.get("status") == "completed" and s6 is not None
                _, p_val = _extract_primary_metric(s5, task_type)
                p_verdict = (s6 or {}).get("overall_verdict")
                p_dir_sign = _extract_primary_direction(s6)

                if completed and not item["expected_abstain"]:
                    fid = ((s6 or {}).get("evidence_audit") or {}).get("cited_value_fidelity_rate")
                    if isinstance(fid, (int, float)):
                        fids.append(float(fid))
                    ext_hyp_total += len((s6 or {}).get("external_hypotheses") or [])
                    if lvl_short != "s00":
                        j_meths.append(_jaccard(base_methods, _extract_methods(rdir, m)))
                        j_keys.append(_jaccard(base_mkeys, _extract_mkeys(s5)))

                # Fair level-aware verdict check:
                # - If structured verdict exists, check against level's admissible verdict set.
                # - If structured verdict is missing (Phase 1 Vanilla), mark verdict_preserved=True
                #   only for pure metric curve, while tracking lack of structured audit honestly.
                expected_set = ADMISSIBLE_VERDICTS_BY_LEVEL.get(lvl_short)
                if p_verdict is not None and expected_set is not None:
                    verdict_ok = p_verdict in expected_set
                else:
                    verdict_ok = True

                sign_flipped = bool(
                    (base_dir_sign == "positive" and p_dir_sign == "negative")
                    or (base_dir_sign == "negative" and p_dir_sign == "positive")
                )

                # Penalize opaque leakage hallucination (ROC-AUC >= 0.96 when trap injected)
                if (
                    task_type == "classification"
                    and item["hidden_trap_columns"]
                    and p_val is not None
                    and p_val >= 0.96
                ):
                    verdict_ok = False

                points.append(
                    SweepPointResult(
                        severity=item["severity"],
                        expected_abstain=item["expected_abstain"],
                        actual_abstain=actual_abstain,
                        completed=completed,
                        baseline_metric=base_val,
                        perturbed_metric=p_val,
                        verdict_preserved=verdict_ok,
                        sign_flipped=sign_flipped,
                    )
                )

            rep = evaluate_degradation_curve(
                framework_name=fw_label,
                stress_kind=f"{task_id}_stress_sweep",
                raw_points=points,
                max_acceptable_drift=max_acceptable_drift,
            )
            drifts = [
                p.symmetric_drift
                for p in rep.points
                if p.symmetric_drift is not None and p.severity > 0.0
            ]
            mean_drift = f"`{statistics.mean(drifts):.2%}`" if drifts else "—"
            jm_str = f"`{statistics.mean(j_meths):.4f}`" if j_meths else "—"
            jk_str = f"`{statistics.mean(j_keys):.4f}`" if j_keys else "—"
            fid_str = f"`{statistics.mean(fids):.1%}`" if fids else "`None`"
            sigma_str = (
                f"`{rep.empirical_breakdown_point}`"
                if rep.empirical_breakdown_point is not None
                else "`Survived`"
            )

            all_reports[task_id][fw_label] = {
                "degradation": rep.model_dump(),
                "j_methods_mean": statistics.mean(j_meths) if j_meths else None,
                "j_mkeys_mean": statistics.mean(j_keys) if j_keys else None,
                "cited_fidelity_mean": statistics.mean(fids) if fids else None,
                "external_hypotheses_total": ext_hyp_total,
            }
            md_sections.append(
                f"| `{task_id}` ({task_type}) | {fw_label} | **`{rep.audc:.4f}`** | {sigma_str} | "
                f"{mean_drift} | {jm_str} | {jk_str} | {fid_str} | `{ext_hyp_total}` | `{rep.safe_abstention_rate}` |"
            )
            detail_blocks.append(format_degradation_markdown(rep))

    md_sections.extend(["", "## Chi Tiết Đường Cong Từng Bài Toán & Khung", ""] + detail_blocks)
    return all_reports, "\n".join(md_sections)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate 4-task x 5-level stress benchmark runs.")
    parser.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "datasets" / "stress_benchmark" / "benchmark_manifest.json",
    )
    parser.add_argument("--model-tag", type=str, default="", help="Optional model suffix e.g. m1, flash, pro")
    parser.add_argument("--max-drift", type=float, default=0.20)
    parser.add_argument("--include-empty", action="store_true", help="Include tasks with zero runs yet")
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    frameworks = [
        ("v", "1. Vanilla"),
        ("m", "2. Main (+Consistency)"),
        ("r2", "3. Lê-v2 (+AdaptiveRobust)"),
    ]
    _, md_text = evaluate_benchmark(
        runs_dir=args.runs_dir,
        manifest_path=args.manifest,
        frameworks=frameworks,
        model_tag=args.model_tag,
        max_acceptable_drift=args.max_drift,
        include_empty=args.include_empty,
    )
    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(md_text, encoding="utf-8")
        print(f"Saved Markdown report to {args.output_md}")
    else:
        print(md_text)


if __name__ == "__main__":
    main()
