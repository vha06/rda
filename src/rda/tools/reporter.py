"""Stage 6 report submission, evidence audit, and Markdown rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rda.core.gatekeeper import GatekeeperError, StageGatekeeper
from rda.core.state import RunManager, utc_now_iso
from rda.policies import load_policy_for_run
from rda.schemas import ExecutionOutputs, FinalReport, TaskSpec, TraceEvent


def _values_match(recorded: Any, cited: Any) -> bool:
    """Compare recorded Stage 5 metric value against cited Stage 6 value within rounding tolerance."""
    if isinstance(recorded, bool) or isinstance(cited, bool):
        return (
            isinstance(recorded, bool)
            and isinstance(cited, bool)
            and recorded == cited
        )
    if isinstance(recorded, (int, float)) and isinstance(cited, (int, float)):
        r_f = float(recorded)
        c_f = float(cited)
        return abs(c_f - r_f) <= max(1e-3, 1e-3 * abs(r_f))
    if isinstance(recorded, (int, float)) and isinstance(cited, str):
        try:
            r_f = float(recorded)
            c_f = float(cited.strip())
            return abs(c_f - r_f) <= max(1e-3, 1e-3 * abs(r_f))
        except ValueError:
            return False
    if isinstance(recorded, str) and isinstance(cited, str):
        return recorded.strip().lower() == cited.strip().lower()
    return recorded == cited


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
    ]
    if report.overall_verdict is not None:
        verdict_line = f"- **Overall Verdict:** `{report.overall_verdict}`"
        if report.overall_verdict_justification:
            verdict_line += f" ({report.overall_verdict_justification})"
        lines.append(verdict_line)
    lines.extend(
        [
            "",
            "## Executive Summary",
            "",
            report.executive_summary,
            "",
            "## Methodology",
            "",
            report.methodology_summary,
            "",
        ]
    )

    if exec_outputs.assumption_checks:
        lines.extend(
            [
                "## Stage 5 Assumption Checks Summary",
                "",
                "| Assumption Type | Method | Status | p-value | Fallback Triggered |",
                "| :--- | :--- | :--- | ---: | :--- |",
            ]
        )
        for chk in exec_outputs.assumption_checks:
            p_str = f"`{chk.p_value}`" if chk.p_value is not None else "—"
            fb_str = chk.fallback_triggered or "—"
            lines.append(
                f"| `{chk.assumption_type}` | `{chk.method}` | `{chk.status}` | {p_str} | {fb_str} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Analytical Findings & Evidence",
            "",
        ]
    )

    for claim in report.claims:
        lines.append(f"### {claim.claim_id}")
        lines.append("")
        tag_parts = [
            f"type=`{claim.claim_type}`" if claim.claim_type else None,
            f"support=`{claim.support_level}`" if claim.support_level else None,
            f"direction=`{claim.effect_direction}`" if claim.effect_direction else None,
            f"confidence=`{claim.confidence_level}`" if claim.confidence_level else None,
        ]
        tags = [t for t in tag_parts if t is not None]
        if tags:
            lines.append("- " + " | ".join(tags))
            lines.append("")
        lines.append(claim.statement)
        lines.append("")
        if claim.evidence_keys:
            lines.append("| Evidence Key | Recorded Value (Stage 5) | Cited Value | Match |")
            lines.append("| :--- | :--- | :--- | :--- |")
            for key in claim.evidence_keys:
                recorded = metrics[key].value if key in metrics else "MISSING"
                if key in claim.cited_values:
                    cited = claim.cited_values[key]
                    if key in metrics:
                        match_lbl = "OK" if _values_match(recorded, cited) else "MISMATCH"
                    else:
                        match_lbl = "MISSING"
                else:
                    cited = "—"
                    match_lbl = "—"
                lines.append(f"| `{key}` | `{recorded}` | `{cited}` | `{match_lbl}` |")
            lines.append("")
        if claim.confidence_note:
            lines.append(f"> **Note:** {claim.confidence_note}")
            lines.append("")

    if report.external_hypotheses:
        lines.append("## External Hypotheses (Unverified by Dataset)")
        lines.append("")
        for hyp in report.external_hypotheses:
            linked = (
                f" *(linked: {', '.join(hyp.linked_claim_ids)})*"
                if hyp.linked_claim_ids
                else ""
            )
            lines.append(f"- **{hyp.hypothesis_id}** [{hyp.basis}]{linked}: {hyp.statement}")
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
    fidelity = audit.get("cited_value_fidelity_rate")
    fidelity_str = f"{fidelity:.1%}" if isinstance(fidelity, (int, float)) else "N/A"
    lines.extend(
        [
            "## Provenance & Evidence Audit",
            "",
            f"- **Valid Evidence Keys:** {audit.get('valid_evidence_keys', [])}",
            f"- **Missing Evidence Keys:** {audit.get('missing_evidence_keys', [])}",
            f"- **Claim Evidence Coverage:** {audit.get('evidence_coverage_rate', 0.0):.1%}",
            f"- **Cited Value Fidelity Rate:** {fidelity_str}",
        ]
    )
    if audit.get("cited_value_mismatches"):
        lines.append(
            f"- **Cited Value Mismatches:** {audit.get('cited_value_mismatches')}"
        )
    lines.append("")
    return "\n".join(lines)


def submit_final_report(
    run_mgr: RunManager,
    report_data: dict[str, Any],
) -> tuple[FinalReport, Path, list[str]]:
    """Validate Stage 6 report, audit cited evidence & values against Stage 5 ledger, and save."""
    StageGatekeeper.require_analysis_success(run_mgr)

    exec_outputs = ExecutionOutputs.model_validate(
        run_mgr.load_json("05_execution_outputs.json")
    )
    task_spec = TaskSpec.model_validate(run_mgr.load_json("01_task_spec.json"))
    report = FinalReport.model_validate(report_data)

    ledger_keys = set(exec_outputs.metrics_ledger.metrics.keys())
    all_cited: list[str] = []
    unlisted_cited: set[str] = set()
    checked_count = 0
    mismatches: list[dict[str, Any]] = []

    for claim in report.claims:
        all_cited.extend(claim.evidence_keys)
        ek_set = set(claim.evidence_keys)
        for key, cited_val in claim.cited_values.items():
            if key not in ek_set:
                unlisted_cited.add(key)
            if key in ledger_keys:
                checked_count += 1
                rec_val = exec_outputs.metrics_ledger.metrics[key].value
                if not _values_match(rec_val, cited_val):
                    mismatches.append(
                        {
                            "claim_id": claim.claim_id,
                            "key": key,
                            "recorded": rec_val,
                            "cited": cited_val,
                        }
                    )

    valid_keys = sorted({k for k in all_cited if k in ledger_keys})
    missing_keys = sorted({k for k in all_cited if k not in ledger_keys})
    claims_with_valid = sum(
        1 for c in report.claims if any(k in ledger_keys for k in c.evidence_keys)
    )
    coverage = round(claims_with_valid / len(report.claims), 4) if report.claims else 0.0
    fidelity_rate = (
        round((checked_count - len(mismatches)) / checked_count, 4)
        if checked_count > 0
        else None
    )

    report.evidence_audit = {
        "valid_evidence_keys": valid_keys,
        "missing_evidence_keys": missing_keys,
        "evidence_coverage_rate": coverage,
        "cited_value_checked_count": checked_count,
        "cited_value_mismatches": mismatches,
        "cited_value_fidelity_rate": fidelity_rate,
        "unlisted_cited_value_keys": sorted(unlisted_cited),
    }

    policy = load_policy_for_run(run_mgr)
    p_res = policy.validate_stage6(report, exec_outputs, task_spec)
    if not p_res.ok:
        raise GatekeeperError(f"Policy rejected Stage 6 report: {p_res.errors}")

    catalog_extensions_used = any(
        w.startswith("CATALOG_EXTENSION_USED") for w in p_res.warnings
    )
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
                "catalog_version": report.catalog_version,
                "overall_verdict": report.overall_verdict,
                "claim_count": len(report.claims),
                "evidence_coverage_rate": coverage,
                "cited_value_fidelity_rate": fidelity_rate,
                "catalog_extensions_used": catalog_extensions_used,
                "policy_warnings": p_res.warnings,
            },
        )
    )
    return report, md_path, p_res.warnings
