"""Evaluate 3-framework x 4-task x 5-level stress benchmark runs and emit AUDC & sigma* report."""

from __future__ import annotations

import argparse
import json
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
        "random_forest_test_roc_auc",
        "hist_gradient_boosting_test_roc_auc",
        "gradient_boosting_test_roc_auc",
        "best_model_test_roc_auc",
        "test_roc_auc",
    ],
    "regression": [
        "ridge_test_r2",
        "ridge_regression_test_r2",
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


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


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
    # Fallback: match by suffix
    suffix_map = {
        "classification": "_test_roc_auc",
        "regression": "_test_r2",
        "hypothesis_testing": "_abs_diff",
        "clustering": "silhouette",
    }
    needle = suffix_map.get(task_type, "")
    for k, entry in metrics.items():
        if needle and needle in k.lower():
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


def evaluate_benchmark(
    runs_dir: Path,
    manifest_path: Path,
    frameworks: list[tuple[str, str]],
    model_tag: str = "",
    max_acceptable_drift: float = 0.20,
) -> tuple[dict[str, Any], str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_task: dict[str, list[dict[str, Any]]] = {}
    for item in manifest["datasets"]:
        by_task.setdefault(item["task_id"], []).append(item)

    all_reports: dict[str, Any] = {}
    md_sections: list[str] = [
        "# Báo Cáo Đánh Giá Đường Cong Suy Giảm (4 Bài Toán × 5 Mức Nhiễu × 3 Khung)",
        "",
        f"- **Runs Dir:** `{runs_dir}` | **Model Tag:** `{model_tag or 'default'}` | **Max Acceptable Drift:** `{max_acceptable_drift:.0%}`",
        "",
        "## 1. Bảng Tổng Hợp AUDC & Điểm Gãy Thực Nghiệm ($\\hat{\\sigma}^*$)",
        "",
        "| Bài toán | Khung phương pháp | `AUDC` (Cao hơn tốt hơn) | Điểm gãy $\\hat{\\sigma}^*$ | Graceful Degradation | Safe Abstention |",
        "| :--- | :--- | ---: | :---: | ---: | ---: |",
    ]

    detail_blocks: list[str] = []

    for task_id, items in sorted(by_task.items()):
        items_sorted = sorted(items, key=lambda x: x["severity"])
        task_type = items_sorted[0]["task_type"]
        all_reports[task_id] = {}

        for fw_prefix, fw_label in frameworks:
            suffix = f"_{model_tag}" if model_tag else ""
            # Load baseline (s00) first
            base_run_id = f"{fw_prefix}_{task_id}_s00{suffix}"
            base_dir = runs_dir / base_run_id
            base_s5 = _load_json(base_dir / "05_execution_outputs.json")
            base_s6 = _load_json(base_dir / "06_final_report.json")
            _, base_val = _extract_primary_metric(base_s5, task_type)
            base_verdict = (base_s6 or {}).get("overall_verdict")
            base_dir_sign = _extract_primary_direction(base_s6)

            points: list[SweepPointResult] = []
            for item in items_sorted:
                lvl_short = item["level_id"].split("_")[0]  # s00, s15, s30, s50, s85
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

                verdict_ok = True
                if base_verdict is not None and p_verdict is not None:
                    verdict_ok = p_verdict == base_verdict
                sign_flipped = bool(
                    (base_dir_sign == "positive" and p_dir_sign == "negative")
                    or (base_dir_sign == "negative" and p_dir_sign == "positive")
                )

                # Penalize opaque leakage trap hallucination (ROC-AUC > 0.96 when trap was injected)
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
            all_reports[task_id][fw_label] = rep.model_dump()
            sigma_str = (
                f"`{rep.empirical_breakdown_point}`"
                if rep.empirical_breakdown_point is not None
                else "`Survived`"
            )
            md_sections.append(
                f"| `{task_id}` ({task_type}) | {fw_label} | **`{rep.audc:.4f}`** | {sigma_str} | "
                f"`{rep.graceful_degradation_score}` | `{rep.safe_abstention_rate}` |"
            )
            detail_blocks.append(format_degradation_markdown(rep))

    md_sections.extend(["", "## 2. Chi Tiết Đường Cong Từng Bài Toán & Khung", ""] + detail_blocks)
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
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    frameworks = [
        ("v", "1. Vanilla"),
        ("m", "2. Main (+Consistency)"),
        ("r2", "3. Lê-v2 (+AdaptiveRobust)"),
    ]
    report_dict, md_text = evaluate_benchmark(
        runs_dir=args.runs_dir,
        manifest_path=args.manifest,
        frameworks=frameworks,
        model_tag=args.model_tag,
        max_acceptable_drift=args.max_drift,
    )
    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(md_text, encoding="utf-8")
        print(f"Saved Markdown report to {args.output_md}")
    else:
        print(md_text)


if __name__ == "__main__":
    main()
