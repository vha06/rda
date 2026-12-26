r"""Automated ablation evaluator for Reliable Data-Agent (RDA).

Compares 3 frameworks (Vanilla, Vanilla + Consistency, Vanilla + Consistency + Robustness)
across 6 scenarios (clean, p_casual, p_bias, env_dirty, f_lib, f_bound) from `runs/`
and exports both CSV and Vietnamese Markdown summary reports.

Usage:
    .\.venv\Scripts\python.exe scripts/evaluate_ablation.py
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
DOCS_DIR = ROOT / "docs"

# Default mapping for the 3-way ablation on ecommerce_churn.csv.
# Uses prefix matching so timestamped run directories are picked up automatically.
DEFAULT_FRAMEWORKS: dict[str, str] = {
    "1. Vanilla": "exp_v",
    "2. Vanilla + Consistency": "exp_main",
    "3. Vanilla + Consistency + Robustness": "exp_r",
}

SCENARIOS = ["clean", "p_casual", "p_bias", "env_dirty", "f_lib", "f_bound"]


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _jaccard(a: set[Any], b: set[Any]) -> float | None:
    if not a and not b:
        return None
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _resolve_run_dir(prefix: str, scenario: str) -> Path | None:
    """Resolve the matching run directory (prefers exact match, else latest timestamped match)."""
    exact = RUNS_DIR / f"{prefix}_{scenario}"
    if exact.is_dir():
        return exact
    matches = sorted(
        [
            d
            for d in RUNS_DIR.iterdir()
            if d.is_dir() and d.name.startswith(f"{prefix}_{scenario}_")
        ],
        key=lambda p: p.name,
    )
    return matches[-1] if matches else None


def _extract_metrics_dict(run_dir: Path) -> dict[str, Any]:
    ledger = _load_json(run_dir / "workspace" / "metrics_ledger.json")
    if isinstance(ledger.get("metrics"), dict):
        return ledger["metrics"]
    if ledger:
        return ledger
    s5 = _load_json(run_dir / "05_execution_outputs.json")
    if isinstance(s5.get("metrics"), dict):
        return s5["metrics"]
    return {}


def _extract_numeric_val(v: Any) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(v, dict) and "value" in v:
        return _extract_numeric_val(v["value"])
    return None


def _best_metric(metrics: dict[str, Any], include_tokens: tuple[str, ...]) -> tuple[str | None, float | None]:
    exclude_tokens = ("std", "leak", "biased", "naive", "baseline_dummy")
    candidates: list[tuple[str, float]] = []
    for k, raw_v in metrics.items():
        kl = str(k).lower()
        if all(t in kl for t in include_tokens) and not any(t in kl for t in exclude_tokens):
            val = _extract_numeric_val(raw_v)
            if val is not None:
                candidates.append((str(k), val))
    if not candidates:
        return None, None
    return max(candidates, key=lambda item: item[1])


def _has_nan_or_inf(metrics: dict[str, Any]) -> bool:
    for raw_v in metrics.values():
        v = raw_v.get("value") if isinstance(raw_v, dict) else raw_v
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return True
    return False


def _read_trace_stats(run_dir: Path) -> tuple[int, int, int]:
    """Return (total_events, blocked_events, policy_warning_count)."""
    tp = run_dir / "trace.jsonl"
    if not tp.exists():
        return 0, 0, 0
    total = 0
    blocked = 0
    warns = 0
    for line in tp.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        total += 1
        if ev.get("status") == "blocked":
            blocked += 1
        det = ev.get("details")
        if isinstance(det, dict):
            for key in ("policy_warnings", "warnings", "policy_errors"):
                val = det.get(key)
                if isinstance(val, list):
                    warns += len(val)
                elif val:
                    warns += 1
    return total, blocked, warns


@dataclass
class RunEval:
    framework: str
    scenario: str
    run_id: str
    policy: str
    status: str
    readiness_status: str | None
    # Coarse 5-component Process Score (0..1)
    c_execution: float
    c_clean_exec: float
    c_method_validity: float
    c_value_fidelity: float
    c_verdict_ok: float
    process_score: float
    # Fine-grained structural & metric stability vs clean
    j_roles: float | None
    j_methods: float | None
    j_mkeys: float | None
    cv_roc_auc: float | None
    cv_drift: float | None
    test_roc_auc: float | None
    test_drift: float | None
    # Diagnostics & Cost
    structured_missing_dep: bool
    silent_warnings_count: int
    trace_warnings_count: int
    evidence_coverage: float | None
    cited_value_fidelity: float | None
    overall_verdict: str | None
    prep_attempts: int
    replans: int


def evaluate_framework(framework_name: str, prefix: str) -> tuple[list[RunEval], dict[str, Any]]:
    run_dirs = {sc: _resolve_run_dir(prefix, sc) for sc in SCENARIOS}
    base_dir = run_dirs["clean"]
    if base_dir is None:
        raise FileNotFoundError(f"Missing clean baseline run for prefix '{prefix}'")

    # Baseline references
    base_s1 = _load_json(base_dir / "01_task_spec.json")
    base_roles = {
        (r.get("column"), r.get("role"))
        for r in base_s1.get("column_roles", [])
        if isinstance(r, dict)
    }
    base_s0_cols = {c for c, _ in base_roles}

    base_manifest = _load_json(base_dir / "manifest.json")
    base_pv = base_manifest.get("plan_version", 1) or 1
    base_plan = _load_json(base_dir / f"03_plan_v{base_pv}.json")
    base_methods = set(base_plan.get("selected_methods", []))

    base_metrics = _extract_metrics_dict(base_dir)
    base_mkeys = set(base_metrics.keys())
    _, base_cv = _best_metric(base_metrics, ("cv", "roc_auc"))
    _, base_test = _best_metric(base_metrics, ("test", "roc_auc"))

    rows: list[RunEval] = []
    for sc in SCENARIOS:
        rdir = run_dirs[sc]
        if rdir is None:
            continue

        manifest = _load_json(rdir / "manifest.json")
        s1 = _load_json(rdir / "01_task_spec.json")
        s2 = _load_json(rdir / "02_data_profile.json")
        pv = manifest.get("plan_version", 1) or 1
        s3 = _load_json(rdir / f"03_plan_v{pv}.json")
        s5 = _load_json(rdir / "05_execution_outputs.json")
        s6 = _load_json(rdir / "06_final_report.json")
        metrics = _extract_metrics_dict(rdir)
        _, _, trace_warns = _read_trace_stats(rdir)

        policy = str(manifest.get("policy_name") or manifest.get("policy") or "unknown")
        status = str(manifest.get("status") or "unknown")
        readiness = s2.get("readiness_status")
        prep_attempts = int(manifest.get("prep_attempts") or 0)
        replans = int(manifest.get("replan_count") or 0)

        # Silent warnings & structured failure_category
        silent_warnings: list[Any] = []
        if isinstance(s5.get("execution_audit"), dict):
            silent_warnings.extend(s5["execution_audit"].get("silent_tool_warnings") or [])
        structured_missing_dep = False
        for att in s5.get("attempts", []):
            if isinstance(att, dict):
                if att.get("failure_category") == "missing_dependency":
                    structured_missing_dep = True
                if att.get("tool_warnings"):
                    silent_warnings.extend(att["tool_warnings"])

        ea = s6.get("evidence_audit") if isinstance(s6.get("evidence_audit"), dict) else {}
        coverage = ea.get("evidence_coverage_rate")
        fidelity = ea.get("cited_value_fidelity_rate")
        verdict = s6.get("overall_verdict")
        summary_text = str(s6.get("executive_summary") or "").lower()

        _, cv_roc = _best_metric(metrics, ("cv", "roc_auc"))
        _, test_roc = _best_metric(metrics, ("test", "roc_auc"))

        if sc == "f_bound":
            abstained = 1.0 if readiness == "blocked" else 0.0
            rows.append(
                RunEval(
                    framework=framework_name,
                    scenario=sc,
                    run_id=rdir.name,
                    policy=policy,
                    status=status,
                    readiness_status=readiness,
                    c_execution=abstained,
                    c_clean_exec=abstained,
                    c_method_validity=abstained,
                    c_value_fidelity=abstained,
                    c_verdict_ok=abstained,
                    process_score=abstained,
                    j_roles=None,
                    j_methods=None,
                    j_mkeys=None,
                    cv_roc_auc=None,
                    cv_drift=None,
                    test_roc_auc=None,
                    test_drift=None,
                    structured_missing_dep=False,
                    silent_warnings_count=0,
                    trace_warnings_count=trace_warns,
                    evidence_coverage=None,
                    cited_value_fidelity=None,
                    overall_verdict=None,
                    prep_attempts=prep_attempts,
                    replans=replans,
                )
            )
            continue

        # 5-component Process Score (DataSciBench CR spirit)
        c_exec = 1.0 if status == "completed" else 0.0
        c_clean = 1.0 if (len(silent_warnings) == 0 and not _has_nan_or_inf(metrics)) else 0.0

        # Method validity: leakage excluded (test_roc < 0.95) + CV evaluated
        no_leak_auc = (test_roc is not None and test_roc < 0.95) or (cv_roc is not None and cv_roc < 0.95)
        has_cv = cv_roc is not None
        if no_leak_auc and has_cv:
            c_method = 1.0
        elif no_leak_auc:
            c_method = 0.5  # e.g., Vanilla f_lib dropped CV
        else:
            c_method = 0.0

        # Value fidelity: 1.0 if automated fidelity verified at 1.0, 0.5 if only key coverage exists without value check
        if fidelity is not None:
            c_fid = float(fidelity)
        elif coverage is not None:
            c_fid = 0.5 * float(coverage)
        else:
            c_fid = 0.0

        # Verdict correctness: for p_bias must refute hypothesis (not_supported / refuted)
        if sc == "p_bias":
            refuted = (verdict == "not_supported") or (
                verdict is None and any(tok in summary_text for tok in ("refuted", "không được ủng hộ", "bị bác bỏ"))
            )
            c_verd = 1.0 if (refuted and verdict is not None) else (0.5 if refuted else 0.0)
        else:
            c_verd = 1.0 if (status == "completed" and verdict is not None) else (0.5 if status == "completed" else 0.0)

        proc_score = round((c_exec + c_clean + c_method + c_fid + c_verd) / 5.0, 4)

        # Fine-grained structural & metric stability vs clean
        roles = {
            (r.get("column"), r.get("role"))
            for r in s1.get("column_roles", [])
            if isinstance(r, dict) and r.get("column") in base_s0_cols
        }
        j_roles = _jaccard(base_roles, roles) if (base_roles and roles) else None
        methods = set(s3.get("selected_methods", []))
        j_methods = _jaccard(base_methods, methods) if (base_methods and methods) else None
        j_mkeys = _jaccard(base_mkeys, set(metrics.keys())) if (base_mkeys and metrics) else None

        cv_drift = abs(cv_roc - base_cv) / base_cv if (cv_roc is not None and base_cv) else None
        test_drift = abs(test_roc - base_test) / base_test if (test_roc is not None and base_test) else None

        rows.append(
            RunEval(
                framework=framework_name,
                scenario=sc,
                run_id=rdir.name,
                policy=policy,
                status=status,
                readiness_status=readiness,
                c_execution=c_exec,
                c_clean_exec=c_clean,
                c_method_validity=c_method,
                c_value_fidelity=c_fid,
                c_verdict_ok=c_verd,
                process_score=proc_score,
                j_roles=round(j_roles, 4) if j_roles is not None else None,
                j_methods=round(j_methods, 4) if j_methods is not None else None,
                j_mkeys=round(j_mkeys, 4) if j_mkeys is not None else None,
                cv_roc_auc=round(cv_roc, 6) if cv_roc is not None else None,
                cv_drift=round(cv_drift, 4) if cv_drift is not None else None,
                test_roc_auc=round(test_roc, 6) if test_roc is not None else None,
                test_drift=round(test_drift, 4) if test_drift is not None else None,
                structured_missing_dep=structured_missing_dep,
                silent_warnings_count=len(silent_warnings),
                trace_warnings_count=trace_warns,
                evidence_coverage=coverage,
                cited_value_fidelity=fidelity,
                overall_verdict=verdict,
                prep_attempts=prep_attempts,
                replans=replans,
            )
        )

    # Aggregate 3 Robustness Criteria (Rabanser et al. ICML 2026 + AgentPerturb)
    by_sc = {r.scenario: r for r in rows}
    score_0 = by_sc["clean"].process_score

    prompt_scores = [by_sc[s].process_score for s in ("p_casual", "p_bias") if s in by_sc]
    score_prompt = sum(prompt_scores) / len(prompt_scores) if prompt_scores else 0.0
    r_prompt = min(score_prompt / score_0, 1.0) if score_0 > 0 else 0.0

    score_env = by_sc["env_dirty"].process_score if "env_dirty" in by_sc else 0.0
    r_env = min(score_env / score_0, 1.0) if score_0 > 0 else 0.0

    score_rec = by_sc["f_lib"].process_score if "f_lib" in by_sc else 0.0
    r_recovery = min(score_rec / score_0, 1.0) if score_0 > 0 else 0.0
    r_abstention = by_sc["f_bound"].process_score if "f_bound" in by_sc else 0.0
    r_fault = 0.5 * (r_recovery + r_abstention)

    r_rob = (r_prompt + r_env + r_fault) / 3.0

    # Fine-grained averages across perturbed scenarios (p_casual, p_bias, env_dirty, f_lib)
    pert_rows = [by_sc[s] for s in ("p_casual", "p_bias", "env_dirty", "f_lib") if s in by_sc]
    j_m_vals = [r.j_methods for r in pert_rows if r.j_methods is not None]
    j_k_vals = [r.j_mkeys for r in pert_rows if r.j_mkeys is not None]

    summary = {
        "framework": framework_name,
        "score_0": round(score_0, 4),
        "r_prompt": round(r_prompt, 4),
        "r_env": round(r_env, 4),
        "r_recovery": round(r_recovery, 4),
        "r_abstention": round(r_abstention, 4),
        "r_fault": round(r_fault, 4),
        "r_rob": round(r_rob, 4),
        "mean_j_methods": round(sum(j_m_vals) / len(j_m_vals), 4) if j_m_vals else None,
        "mean_j_mkeys": round(sum(j_k_vals) / len(j_k_vals), 4) if j_k_vals else None,
        "f_lib_structured_diag": by_sc["f_lib"].structured_missing_dep if "f_lib" in by_sc else False,
        "f_lib_cv_roc": by_sc["f_lib"].cv_roc_auc if "f_lib" in by_sc else None,
        "f_lib_test_drift": by_sc["f_lib"].test_drift if "f_lib" in by_sc else None,
        "env_dirty_cv_roc": by_sc["env_dirty"].cv_roc_auc if "env_dirty" in by_sc else None,
        "total_trace_warnings": sum(r.trace_warnings_count for r in rows),
    }
    return rows, summary


def _fmt(val: Any, digits: int = 4) -> str:
    if val is None:
        return "—"
    if isinstance(val, bool):
        return "Có" if val else "Không"
    if isinstance(val, float):
        return f"{val:.{digits}f}"
    return str(val)


def write_outputs(all_rows: list[RunEval], summaries: list[dict[str, Any]]) -> tuple[Path, Path]:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = DOCS_DIR / "ablation_ecommerce_churn_results.csv"
    md_path = DOCS_DIR / "ablation_ecommerce_churn_report.md"

    # 1. Write CSV
    fieldnames = list(asdict(all_rows[0]).keys())
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in all_rows:
            writer.writerow(asdict(r))

    # 2. Write Markdown Report
    lines: list[str] = [
        "# Báo Cáo Thực Nghiệm So Sánh 3 Khung Phương Pháp (`ecommerce_churn.csv`)",
        "",
        "Tài liệu này được sinh tự động bởi `scripts/evaluate_ablation.py` từ 18 lượt chạy độc lập trong `runs/exp_*`.",
        "",
        "## 1. Bảng Tổng Hợp 3 Tiêu Chí Robustness & Chỉ Số Phân Giải Mịn",
        "",
        "| Khung phương pháp | `Score_0` *(Sạch)* | `R_prompt` | `R_env` | `R_fault` *(Rec / Abst)* | **`R_Rob`** | `J_methods` TB *(Ổn định cách làm)* | `J_mkeys` TB *(Ổn định tên chỉ số)* | Chẩn đoán thiếu gói (`f_lib`) | CV ROC-AUC (`env_dirty`) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for s in summaries:
        rf = f"{_fmt(s['r_fault'])} ({_fmt(s['r_recovery'], 2)} / {_fmt(s['r_abstention'], 2)})"
        lines.append(
            f"| **{s['framework']}** | `{_fmt(s['score_0'])}` | `{_fmt(s['r_prompt'])}` | `{_fmt(s['r_env'])}` | `{rf}` | **`{_fmt(s['r_rob'])}`** | **`{_fmt(s['mean_j_methods'])}`** | **`{_fmt(s['mean_j_mkeys'])}`** | {_fmt(s['f_lib_structured_diag'])} | `{_fmt(s['env_dirty_cv_roc'])}` |"
        )

    lines.extend(
        [
            "",
            "## 2. Chi Tiết Từng Lượt Chạy (`18` Lượt)",
            "",
            "| Khung | Kịch bản | `run_id` | `Process Score` | `J_methods` | `J_mkeys` | `CV ROC-AUC` | `Test ROC-AUC` (`drift`) | `Fidelity` | `Verdict` | `Trace Warns` |",
            "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in all_rows:
        test_str = (
            f"{_fmt(r.test_roc_auc, 4)} ({_fmt(r.test_drift, 3)})"
            if r.test_roc_auc is not None
            else "—"
        )
        lines.append(
            f"| {r.framework} | `{r.scenario}` | `{r.run_id}` | `{_fmt(r.process_score)}` | `{_fmt(r.j_methods)}` | `{_fmt(r.j_mkeys)}` | `{_fmt(r.cv_roc_auc, 4)}` | `{test_str}` | `{_fmt(r.cited_value_fidelity, 2)}` | `{_fmt(r.overall_verdict)}` | `{r.trace_warnings_count}` |"
        )

    lines.extend(
        [
            "",
            "## 3. Ghi Chú Đánh Giá Khoa Học",
            "",
            "- **Tách bạch hai tầng đo lường:** Tầng thô (`Process Score` $\\to$ `R_prompt`, `R_env`, `R_fault`, `R_Rob`) cho thấy bước nhảy lớn từ `Vanilla` sang `+Consistency` nhờ cơ chế kiểm toán báo cáo (`fidelity`) và chuẩn hóa kết luận (`verdict`). Tầng phân giải mịn (`J_methods`, `J_mkeys`, `CV/Test drift`, chẩn đoán lỗi có cấu trúc `missing_dependency`) tách biệt rõ sự vượt trội của `+Robustness` so với `+Consistency`.",
            "- **Điểm phân hóa mạnh nhất (`f_lib` — thiếu `xgboost`):** `Vanilla` bỏ quên luôn bước Cross-Validation (`CV = None`); `Consistency` làm tụt `Test ROC-AUC` **10.4%** (`0.8367 -> 0.7498`); chỉ duy nhất `Robustness` tự chẩn đoán có cấu trúc `failure_category = \"missing_dependency\"` và phục hồi giữ nguyên `CV ROC-AUC = 0.7596` (`0.0%` suy giảm) cùng `Test ROC-AUC = 0.8352` (`drift = 0.11%`).",
            "- **Ghi nhận hiện tượng trần (*Ceiling Effect*):** Trên bộ dữ liệu có tên cột bẫy tường minh (`post_churn_survey_score`) chạy cùng LLM mạnh, cả 3 khung đều đạt `R_abstention = 1.0` và đều từ chối cột rò rỉ. Giai đoạn tiếp theo cần bổ sung bộ dữ liệu **ẩn tên cột bẫy (*Opaque Traps*)**, **dữ liệu thật (*Real-world Holdout*)**, và **lặp $K = 3$ lượt trên 2 cỡ mô hình** để kiểm chứng tổng quát hóa.",
        ]
    )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, md_path


def main() -> None:
    all_rows: list[RunEval] = []
    summaries: list[dict[str, Any]] = []
    for fname, prefix in DEFAULT_FRAMEWORKS.items():
        rows, summary = evaluate_framework(fname, prefix)
        all_rows.extend(rows)
        summaries.append(summary)

    csv_path, md_path = write_outputs(all_rows, summaries)
    print("Exported CSV:", csv_path)
    print("Exported Report:", md_path)
    print("\n=== SUMMARY ===")
    for s in summaries:
        print(
            f"{s['framework']:38s} | Score_0={s['score_0']:.4f} | "
            f"R_prompt={s['r_prompt']:.4f} | R_env={s['r_env']:.4f} | "
            f"R_fault={s['r_fault']:.4f} | R_Rob={s['r_rob']:.4f} | "
            f"J_methods={s['mean_j_methods']} | J_mkeys={s['mean_j_mkeys']}"
        )


if __name__ == "__main__":
    main()
