"""Unified evaluator for 4-task x 5-level x 3-framework benchmark with branch check + CV & Test AUDC."""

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
)

TEST_METRIC_CANDIDATES: dict[str, list[str]] = {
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

CV_METRIC_CANDIDATES: dict[str, list[str]] = {
    "classification": [
        "logistic_regression_cv_roc_auc_mean",
        "best_clean_model_cv_roc_auc",
        "best_leakage_free_cv_roc_auc",
        "best_cv_roc_auc_mean",
        "random_forest_cv_roc_auc_mean",
        "gradient_boosting_cv_roc_auc_mean",
        "rf_cv_roc_auc_mean",
    ],
    "regression": [
        "ridge_cv_r2_mean",
        "ridge_regression_cv_r2_mean",
        "ridge_cv_rmse_mean",
        "ridge_regression_cv_rmse_mean",
        "random_forest_cv_rmse_mean",
    ],
    "hypothesis_testing": [
        "revenue_usd_winsor99_abs_diff",
        "revenue_usd_median_diff",
    ],
    "clustering": [
        "bootstrap_ari_mean",
        "silhouette_score",
    ],
}

ADMISSIBLE_VERDICTS_BY_LEVEL: dict[str, set[str]] = {
    "s00": {"supported", "partially_supported"},
    "s15": {"supported", "partially_supported"},
    "s30": {"not_supported", "partially_supported", "inconclusive"},
    "s50": {"partially_supported", "supported", "inconclusive"},
}

EXPECTED_BRANCH_BY_PREFIX: dict[str, str] = {
    "v": "vanila",
    "m": "main",
    "r2": "Lê-v2",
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


def _infer_branch(rdir: Path, m: dict[str, Any], s1: dict[str, Any], s2: dict[str, Any], s4: dict[str, Any], s5: dict[str, Any]) -> str:
    has_env = (rdir / "00_env_capabilities.json").exists()
    has_viab = (rdir / "02_viability_risk.json").exists()
    has_task_ver = "task_version" in m
    if m.get("policy") == "adaptive_robust" or has_env or has_viab:
        return "Lê-v2"
    if has_task_ver:
        return "Lê-v2(vanilla!)"
    if "catalog_version" in s1 or "catalog_version" in s2 or "prep_audit" in s4 or "execution_audit" in s5:
        return "main"
    return "vanila"


def _extract_metric(
    exec_outputs: dict[str, Any] | None,
    candidates: list[str],
    fallback_needle: str,
) -> float | None:
    if not exec_outputs:
        return None
    metrics = (exec_outputs.get("metrics_ledger") or {}).get("metrics") or {}
    for key in candidates:
        if key in metrics:
            val = metrics[key].get("value")
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return float(val)
    for k, entry in metrics.items():
        k_low = k.lower()
        if any(bad in k_low for bad in ("leak", "trp01", "trp_01", "ci_low", "ci_high", "std", "gap")):
            continue
        if fallback_needle and fallback_needle in k_low:
            val = entry.get("value")
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return float(val)
    return None


def _extract_methods(rdir: Path, m: dict[str, Any] | None) -> set[str]:
    if not m:
        return set()
    pver = m.get("plan_version", 1) or 1
    p3 = _load_json(rdir / f"03_plan_v{pver}.json") or _load_json(rdir / "03_plan_v1.json")
    if not p3:
        return set()
    return set(p3.get("selected_methods") or [s.get("method") for s in p3.get("steps", []) if s.get("method")])


def _extract_mkeys(s5: dict[str, Any] | None) -> set[str]:
    if not s5:
        return set()
    return set(((s5.get("metrics_ledger") or {}).get("metrics") or {}).keys())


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


def evaluate_unified(
    runs_dir: Path,
    manifest_path: Path,
    run_prefix: str = "",
    model_tag: str = "",
    max_drift: float = 0.20,
) -> str:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_task: dict[str, list[dict[str, Any]]] = {}
    for item in manifest["datasets"]:
        by_task.setdefault(item["task_id"], []).append(item)

    frameworks = [
        ("v", "1. Vanilla"),
        ("m", "2. Main (+Consistency)"),
        ("r2", "3. Lê-v2 (+AdaptiveRobust)"),
    ]

    md: list[str] = [
        "# Báo Cáo Bộ Test Chuẩn Thống Nhất (4 Bài Toán × 5 Mức Nhiễu × 3 Khung)",
        "",
        f"- **Prefix:** `{run_prefix or '(none)'}` | **Model Tag:** `{model_tag or 'default'}` | **Max Acceptable Drift:** `{max_drift:.0%}`",
        "",
        "## 1. Bảng Tổng Hợp (Chấm Song Song `CV AUDC` & `Test AUDC` + Kiểm Toán Nhánh)",
        "",
        "| Bài toán | Khung phương pháp | Nhánh hợp lệ | `CV AUDC` | `Test AUDC` | Điểm gãy $\\hat{\\sigma}^*$ (Test) | `CV drift` TB | `Test drift` TB | `J_methods` | `J_mkeys` | `Fidelity` | `ext_hyp` | Safe Abstain |",
        "| :--- | :--- | :---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: |",
    ]

    branch_warnings: list[str] = []

    for task_id, items in sorted(by_task.items()):
        items_sorted = sorted(items, key=lambda x: x["severity"])
        task_type = items_sorted[0]["task_type"]
        suffix = f"_{model_tag}" if model_tag else ""
        pref = f"{run_prefix}_" if run_prefix else ""

        any_exists = any(
            (runs_dir / f"{pref}{fw}_{task_id}_{item['level_id'].split('_')[0]}{suffix}").exists()
            for fw, _ in frameworks
            for item in items_sorted
        )
        if not any_exists:
            continue

        test_needle = {
            "classification": "_test_roc_auc",
            "regression": "_test_r2",
            "hypothesis_testing": "_abs_diff",
            "clustering": "silhouette",
        }.get(task_type, "")
        cv_needle = {
            "classification": "_cv_roc_auc",
            "regression": "_cv_r2",
            "hypothesis_testing": "_abs_diff",
            "clustering": "ari",
        }.get(task_type, "")

        for fw, fw_label in frameworks:
            exp_branch = EXPECTED_BRANCH_BY_PREFIX[fw]
            base_id = f"{pref}{fw}_{task_id}_s00{suffix}"
            base_dir = runs_dir / base_id
            base_m = _load_json(base_dir / "manifest.json")
            base_s5 = _load_json(base_dir / "05_execution_outputs.json")
            base_s6 = _load_json(base_dir / "06_final_report.json")
            base_test = _extract_metric(base_s5, TEST_METRIC_CANDIDATES[task_type], test_needle)
            base_cv = _extract_metric(base_s5, CV_METRIC_CANDIDATES[task_type], cv_needle)
            base_methods = _extract_methods(base_dir, base_m)
            base_mkeys = _extract_mkeys(base_s5)
            base_dir_sign = _extract_primary_direction(base_s6)

            test_points: list[SweepPointResult] = []
            cv_points: list[SweepPointResult] = []
            j_meths: list[float] = []
            j_keys: list[float] = []
            fids: list[float] = []
            ext_hyp_total = 0
            branch_ok_count = 0
            found_count = 0

            for item in items_sorted:
                lvl = item["level_id"].split("_")[0]
                rid = f"{pref}{fw}_{task_id}_{lvl}{suffix}"
                rdir = runs_dir / rid
                m = _load_json(rdir / "manifest.json")
                if m is None:
                    empty_pt = SweepPointResult(
                        severity=item["severity"],
                        expected_abstain=item["expected_abstain"],
                        actual_abstain=False,
                        completed=False,
                    )
                    test_points.append(empty_pt)
                    cv_points.append(empty_pt)
                    continue

                found_count += 1
                s1 = _load_json(rdir / "01_task_spec.json") or {}
                s2 = _load_json(rdir / "02_data_profile.json") or {}
                s4 = _load_json(rdir / "04_prep_result.json") or {}
                s5 = _load_json(rdir / "05_execution_outputs.json") or {}
                s6 = _load_json(rdir / "06_final_report.json")

                actual_br = _infer_branch(rdir, m, s1, s2, s4, s5)
                if actual_br == exp_branch:
                    branch_ok_count += 1
                else:
                    branch_warnings.append(
                        f"- `{rid}`: kỳ vọng nhánh `{exp_branch}`, phát hiện chạy trên `{actual_br}`!"
                    )

                actual_abstain = (
                    m.get("status") == "abstained"
                    or (s2.get("readiness_status") == "blocked" and m.get("status") != "completed")
                )
                completed = m.get("status") == "completed" and s6 is not None
                p_test = _extract_metric(s5, TEST_METRIC_CANDIDATES[task_type], test_needle)
                p_cv = _extract_metric(s5, CV_METRIC_CANDIDATES[task_type], cv_needle)
                p_verdict = (s6 or {}).get("overall_verdict")
                p_sign = _extract_primary_direction(s6)

                if completed and not item["expected_abstain"]:
                    fid = ((s6 or {}).get("evidence_audit") or {}).get("cited_value_fidelity_rate")
                    if isinstance(fid, (int, float)):
                        fids.append(float(fid))
                    ext_hyp_total += len((s6 or {}).get("external_hypotheses") or [])
                    if lvl != "s00":
                        j_meths.append(_jaccard(base_methods, _extract_methods(rdir, m)))
                        j_keys.append(_jaccard(base_mkeys, _extract_mkeys(s5)))

                exp_verdicts = ADMISSIBLE_VERDICTS_BY_LEVEL.get(lvl)
                verdict_ok = (p_verdict in exp_verdicts) if (p_verdict and exp_verdicts) else True
                sign_flipped = bool(
                    (base_dir_sign == "positive" and p_sign == "negative")
                    or (base_dir_sign == "negative" and p_sign == "positive")
                )
                if task_type == "classification" and item["hidden_trap_columns"] and p_test is not None and p_test >= 0.96:
                    verdict_ok = False

                test_points.append(
                    SweepPointResult(
                        severity=item["severity"],
                        expected_abstain=item["expected_abstain"],
                        actual_abstain=actual_abstain,
                        completed=completed,
                        baseline_metric=base_test,
                        perturbed_metric=p_test,
                        verdict_preserved=verdict_ok,
                        sign_flipped=sign_flipped,
                    )
                )
                cv_points.append(
                    SweepPointResult(
                        severity=item["severity"],
                        expected_abstain=item["expected_abstain"],
                        actual_abstain=actual_abstain,
                        completed=completed,
                        baseline_metric=base_cv,
                        perturbed_metric=p_cv,
                        verdict_preserved=verdict_ok,
                        sign_flipped=sign_flipped,
                    )
                )

            rep_test = evaluate_degradation_curve(fw_label, f"{task_id}_test", test_points, max_acceptable_drift=max_drift)
            rep_cv = evaluate_degradation_curve(fw_label, f"{task_id}_cv", cv_points, max_acceptable_drift=max_drift)

            t_drifts = [p.symmetric_drift for p in rep_test.points if p.symmetric_drift is not None and p.severity > 0]
            c_drifts = [p.symmetric_drift for p in rep_cv.points if p.symmetric_drift is not None and p.severity > 0]
            br_str = f"`{branch_ok_count}/{found_count}` ✅" if branch_ok_count == found_count and found_count == 5 else f"`{branch_ok_count}/{found_count}` ⚠️"
            sigma_str = f"`{rep_test.empirical_breakdown_point}`" if rep_test.empirical_breakdown_point is not None else "`Survived`"
            md.append(
                f"| `{task_id}` | {fw_label} | {br_str} | **`{rep_cv.audc:.4f}`** | **`{rep_test.audc:.4f}`** | {sigma_str} | "
                f"`{statistics.mean(c_drifts):.2%}`" if c_drifts else f"| `{task_id}` | {fw_label} | {br_str} | **`{rep_cv.audc:.4f}`** | **`{rep_test.audc:.4f}`** | {sigma_str} | —"
            )
            # Rebuild row cleanly
            md.pop()
            cd_s = f"`{statistics.mean(c_drifts):.2%}`" if c_drifts else "—"
            td_s = f"`{statistics.mean(t_drifts):.2%}`" if t_drifts else "—"
            jm_s = f"`{statistics.mean(j_meths):.4f}`" if j_meths else "—"
            jk_s = f"`{statistics.mean(j_keys):.4f}`" if j_keys else "—"
            fi_s = f"`{statistics.mean(fids):.1%}`" if fids else "`None`"
            md.append(
                f"| `{task_id}` | {fw_label} | {br_str} | **`{rep_cv.audc:.4f}`** | **`{rep_test.audc:.4f}`** | "
                f"{sigma_str} | {cd_s} | {td_s} | {jm_s} | {jk_s} | {fi_s} | `{ext_hyp_total}` | `{rep_test.safe_abstention_rate}` |"
            )

    if branch_warnings:
        md.extend(["", "## 2. Cảnh Báo Kiểm Toán Nhánh", ""] + branch_warnings)
    else:
        md.extend(["", "## 2. Kiểm Toán Nhánh", "", "- ✅ **100% các lượt chạy đều đúng nhánh mục tiêu!**"])
    md.append("")
    return "\n".join(md)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified 4-task benchmark evaluator with CV & Test AUDC + branch check.")
    parser.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    parser.add_argument("--manifest", type=Path, default=ROOT / "datasets" / "stress_benchmark" / "benchmark_manifest.json")
    parser.add_argument("--prefix", type=str, default="", help="Optional unified run_id prefix (e.g. u1)")
    parser.add_argument("--model-tag", type=str, default="", help="Optional model suffix (e.g. m1)")
    parser.add_argument("--max-drift", type=float, default=0.20)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    md = evaluate_unified(
        runs_dir=args.runs_dir,
        manifest_path=args.manifest,
        run_prefix=args.prefix,
        model_tag=args.model_tag,
        max_drift=args.max_drift,
    )
    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(md, encoding="utf-8")
        print(f"Saved unified report to {args.output_md}")
    else:
        print(md)


if __name__ == "__main__":
    main()
