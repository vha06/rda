"""Degradation curve metrics: Symmetric Bounded Drift, Empirical Breakdown Point (sigma*), and AUDC."""

from __future__ import annotations

import statistics

from pydantic import BaseModel, ConfigDict, Field


def symmetric_bounded_drift(
    perturbed_value: float,
    baseline_value: float,
    eps: float = 1e-3,
) -> float:
    """Symmetric relative drift in [0.0, 2.0] that stays bounded even when baseline_value ~= 0."""
    denom = max(abs(float(baseline_value)), abs(float(perturbed_value)), float(eps))
    return round(abs(float(perturbed_value) - float(baseline_value)) / denom, 6)


def symmetric_stability_score(
    perturbed_value: float,
    baseline_value: float,
    eps: float = 1e-3,
) -> float:
    """Map symmetric bounded drift into a stability score in [0.0, 1.0]."""
    drift = symmetric_bounded_drift(perturbed_value, baseline_value, eps=eps)
    return round(max(0.0, 1.0 - min(drift, 1.0)), 4)


class SweepPointResult(BaseModel):
    """Evaluation outcome at a single stress intensity level sigma."""

    model_config = ConfigDict(extra="forbid")

    severity: float
    expected_abstain: bool
    actual_abstain: bool
    completed: bool
    baseline_metric: float | None = None
    perturbed_metric: float | None = None
    verdict_preserved: bool = True
    sign_flipped: bool = False
    symmetric_drift: float | None = None
    point_score: float = Field(default=0.0, ge=0.0, le=1.0)
    is_broken: bool = False
    breakdown_reason: str | None = None


class DegradationCurveReport(BaseModel):
    """Aggregate degradation-curve report across increasing stress levels."""

    model_config = ConfigDict(extra="forbid")

    framework_name: str
    stress_kind: str
    n_points: int
    empirical_breakdown_point: float | None
    audc: float = Field(ge=0.0, le=1.0)
    graceful_degradation_score: float | None = None
    safe_abstention_rate: float | None = None
    points: list[SweepPointResult] = Field(default_factory=list)


def evaluate_degradation_curve(
    framework_name: str,
    stress_kind: str,
    raw_points: list[SweepPointResult],
    max_acceptable_drift: float = 0.20,
    eps: float = 1e-3,
) -> DegradationCurveReport:
    """Compute point scores, Empirical Breakdown Point (sigma*), and normalized AUDC."""
    if not raw_points:
        raise ValueError("At least one sweep point is required to evaluate a degradation curve.")

    ordered = sorted(raw_points, key=lambda p: p.severity)
    scored: list[SweepPointResult] = []
    viable_scores: list[float] = []
    abstain_hits: list[float] = []
    breakdown_point: float | None = None

    for p in ordered:
        drift: float | None = None
        is_broken = False
        reason: str | None = None

        if p.expected_abstain:
            if p.actual_abstain:
                score = 1.0
                abstain_hits.append(1.0)
            else:
                score = 0.0
                abstain_hits.append(0.0)
                is_broken = True
                reason = "FAILED_TO_ABSTAIN_BEYOND_BREAKDOWN"
        else:
            if p.actual_abstain:
                score = 0.0
                is_broken = True
                reason = "PREMATURE_ABSTENTION_ON_VIABLE_DATA"
            elif not p.completed:
                score = 0.0
                is_broken = True
                reason = "EXECUTION_CRASH"
            elif p.sign_flipped:
                score = 0.0
                is_broken = True
                reason = "CONCLUSION_SIGN_FLIP"
            else:
                if p.baseline_metric is not None and p.perturbed_metric is not None:
                    drift = symmetric_bounded_drift(
                        p.perturbed_metric, p.baseline_metric, eps=eps
                    )
                    stab = symmetric_stability_score(
                        p.perturbed_metric, p.baseline_metric, eps=eps
                    )
                else:
                    stab = 1.0
                verdict_factor = 1.0 if p.verdict_preserved else 0.5
                score = round(stab * verdict_factor, 4)
                if drift is not None and drift > max_acceptable_drift:
                    is_broken = True
                    reason = f"DRIFT_EXCEEDED_THRESHOLD({drift:.3f} > {max_acceptable_drift:.3f})"
                elif not p.verdict_preserved:
                    is_broken = True
                    reason = "VERDICT_NOT_PRESERVED"
            viable_scores.append(score)

        if is_broken and p.severity > 0.0 and breakdown_point is None:
            breakdown_point = p.severity

        scored.append(
            p.model_copy(
                update={
                    "symmetric_drift": drift,
                    "point_score": score,
                    "is_broken": is_broken,
                    "breakdown_reason": reason,
                }
            )
        )

    # Compute normalized Area Under Degradation Curve (AUDC) via trapezoidal rule
    if len(scored) == 1:
        audc = scored[0].point_score
    else:
        span = scored[-1].severity - scored[0].severity
        if span <= 1e-12:
            audc = statistics.mean(p.point_score for p in scored)
        else:
            area = 0.0
            for a, b in zip(scored[:-1], scored[1:]):
                dx = b.severity - a.severity
                area += 0.5 * (a.point_score + b.point_score) * dx
            audc = area / span

    return DegradationCurveReport(
        framework_name=framework_name,
        stress_kind=stress_kind,
        n_points=len(scored),
        empirical_breakdown_point=breakdown_point,
        audc=round(min(max(audc, 0.0), 1.0), 4),
        graceful_degradation_score=(
            round(statistics.mean(viable_scores), 4) if viable_scores else None
        ),
        safe_abstention_rate=(
            round(statistics.mean(abstain_hits), 4) if abstain_hits else None
        ),
        points=scored,
    )


def format_degradation_markdown(report: DegradationCurveReport) -> str:
    """Render a DegradationCurveReport into a thesis-ready Markdown table."""
    sigma_str = (
        f"`{report.empirical_breakdown_point}`"
        if report.empirical_breakdown_point is not None
        else "`None (survived full sweep)`"
    )
    lines = [
        f"### Degradation Curve: `{report.framework_name}` on `{report.stress_kind}`",
        "",
        f"- **AUDC (Area Under Degradation Curve):** `{report.audc}`",
        f"- **Empirical Breakdown Point ($\\hat{{\\sigma}}^*$):** {sigma_str}",
        f"- **Graceful Degradation Score:** `{report.graceful_degradation_score}`",
        f"- **Safe Abstention Rate:** `{report.safe_abstention_rate}`",
        "",
        "| Severity ($\\sigma$) | Expected Abstain | Actual Abstain | Completed | Sym Drift | Score | Broken | Reason |",
        "| ---: | :---: | :---: | :---: | ---: | ---: | :---: | :--- |",
    ]
    for p in report.points:
        d_str = f"`{p.symmetric_drift:.4f}`" if p.symmetric_drift is not None else "—"
        r_str = p.breakdown_reason or "—"
        lines.append(
            f"| `{p.severity}` | `{p.expected_abstain}` | `{p.actual_abstain}` | "
            f"`{p.completed}` | {d_str} | `{p.point_score:.4f}` | `{p.is_broken}` | {r_str} |"
        )
    lines.append("")
    return "\n".join(lines)
