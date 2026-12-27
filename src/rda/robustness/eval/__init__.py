"""Layer 4: Stress-Sweep Perturbation Engine & Degradation Curve / Breakdown Evaluation."""

from rda.robustness.eval.degradation import (
    DegradationCurveReport,
    SweepPointResult,
    evaluate_degradation_curve,
    format_degradation_markdown,
    symmetric_bounded_drift,
    symmetric_stability_score,
)
from rda.robustness.eval.stress_sweep import (
    StressKind,
    StressSpec,
    apply_stress_level,
    build_stress_sweep,
    generate_regression_dataset,
)

__all__ = [
    "DegradationCurveReport",
    "StressKind",
    "StressSpec",
    "SweepPointResult",
    "apply_stress_level",
    "build_stress_sweep",
    "evaluate_degradation_curve",
    "format_degradation_markdown",
    "generate_regression_dataset",
    "symmetric_bounded_drift",
    "symmetric_stability_score",
]
