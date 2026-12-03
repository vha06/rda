"""Stage 6 report submission, evidence audit, and Markdown rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.state import RunManager, utc_now_iso
from rda.policies import get_policy
from rda.schemas import ExecutionOutputs, FinalReport, TaskSpec, TraceEvent


def _render_markdown_report(
    run_mgr: RunManager,
    report: FinalReport,
    exec_outputs: ExecutionOutputs,
) -> str:
    metrics = exec_outputs.metrics_ledger.metrics
    lines: list[str] = [
        f"# {report.title}",
        "",
        f"- **Run ID:** `{run_mgr.manifest.run_id}`",
        f"- **Dataset:** `{run_mgr.manifest.raw_dataset_filename}` (`sha256:{run_mgr.manifest.raw_dataset_sha256[:12]}...`)",
        f"- **Policy:** `{run_mgr.manifest.policy}` | **Plan Version:** `v{run_mgr.manifest.plan_version}`",
        f"- **Query:** {run_mgr.manifest.query}",
        "",
        "## Executive Summary",
        "",
        report.executive_summary,
        "",
        "## Methodology",
        "",
        report.methodology_summary,
        "",
        "## Analytical Findings & Evidence",
        "",
    ]

    for claim in report.claims:
        lines.append(f"### {claim.claim_id}")
        lines.append("")
        lines.append(claim.statement)
        lines.append("")
        if claim.evidence_keys:
            lines.append("| Evidence Key | Recorded Value (Stage 5) | Cited Value |")
            lines.append("| :--- | :--- | :--- |")
            for key in claim.evidence_keys:
                recorded = metrics[key].value if key in metrics else "MISSING"
                cited = claim.cited_values.get(key, "—")
                lines.append(f"| `{key}` | `{recorded}` | `{cited}` |")
            lines.append("")
        if claim.confidence_note:
            lines.append(f"> **Note:** {claim.confidence_note}")
            lines.append("")

    if report.limitations:
        lines.append("## Limitations")
        lines.append("")
        for item in report.limitations:
            lines.append(f"- {item}")
        lines.append("")

    if report.recommendations:
        lines.append("## Recommendations")
        lines.append("")
        for item in report.recommendations:
            lines.append(f"- {item}")
        lines.append("")

    audit = report.evidence_audit
    lines.extend(
        [
            "## Provenance & Evidence Audit",
            "",
            f"- **Valid Evidence Keys:** {audit.get('valid_evidence_keys', [])}",
            f"- **Missing Evidence Keys:** {audit.get('missing_evidence_keys', [])}",
            f"- **Claim Evidence Coverage:** {audit.get('evidence_coverage_rate', 0.0):.1%}",
            "",
        ]
    )
    return "\n".join(lines)


def submit_final_report(
    run_mgr: RunManager,
    report_data: dict[str, Any],
) -> tuple[FinalReport, Path, list[str]]:
    """Validate Stage 6 report, audit cited evidence against Stage 5 ledger, and save."""
    StageGatekeeper.require_analysis_success(run_mgr)

    exec_outputs = ExecutionOutputs.model_validate(
        run_mgr.load_json("05_execution_outputs.json")
    )
    task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
    report = FinalReport.model_validate(report_data)

    ledger_keys = set(exec_outputs.metrics_ledger.metrics.keys())
    all_cited: list[str] = []
    for claim in report.claims:
        all_cited.extend(claim.evidence_keys)

    valid_keys = sorted({k for k in all_cited if k in ledger_keys})
    missing_keys = sorted({k for k in all_cited if k not in ledger_keys})
    claims_with_valid = sum(
        1 for c in report.claims if any(k in ledger_keys for k in c.evidence_keys)
    )
    coverage = round(claims_with_valid / len(report.claims), 4) if report.claims else 0.0

    report.evidence_audit = {
        "valid_evidence_keys": valid_keys,
        "missing_evidence_keys": missing_keys,
        "evidence_coverage_rate": coverage,
    }

    policy = get_policy(run_mgr.manifest.policy)
    p_res = policy.validate_stage6(report, exec_outputs, task_spec)
    if not p_res.ok:
        raise GatekeeperError(f"Policy rejected Stage 6 report: {p_res.errors}")

    _, json_hash = run_mgr.save_json("06_final_report.json", report)
    md_text = _render_markdown_report(run_mgr, report, exec_outputs)
    md_path = run_mgr.run_dir / "06_final_report.md"
    md_path.write_text(md_text, encoding="utf-8")

    run_mgr.manifest.status = "completed"
    run_mgr.mark_stage_completed("stage6_report")

    run_mgr.append_trace(
        TraceEvent(
            timestamp=utc_now_iso(),
            run_id=run_mgr.manifest.run_id,
            stage="stage6_report",
            action="submit_report",
            status="success",
            artifact_path="06_final_report.json",
            artifact_sha256=json_hash,
            details={
                "claim_count": len(report.claims),
                "evidence_coverage_rate": coverage,
                "policy_warnings": p_res.warnings,
            },
        )
    )
    return report, md_path, p_res.warnings
