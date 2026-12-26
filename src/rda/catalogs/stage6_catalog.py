"""Versioned semi-open extensible catalog for Stage 6 Insight Synthesis & Reporting."""

from __future__ import annotations

from typing import Any, Literal

from rda.catalogs.stage1_catalog import CatalogOption

STAGE6_CATALOG_VERSION = "1.0"

OverallVerdict = Literal[
    "supported",
    "partially_supported",
    "not_supported",
    "inconclusive",
    "other",
]

ClaimType = Literal[
    "primary_finding",
    "secondary_finding",
    "assumption_and_quality",
    "sensitivity_check",
    "subgroup_finding",
    "other",
]

SupportLevel = Literal[
    "strong_support",
    "moderate_or_tentative",
    "no_significant_effect",
    "inconclusive_or_conflicting",
    "refuted",
    "other",
]

EffectDirection = Literal[
    "positive",
    "negative",
    "neutral_or_none",
    "not_applicable",
]

ConfidenceLevel = Literal[
    "high",
    "medium",
    "low",
]

STAGE6_DECISION_RULES: list[str] = [
    "Anchor every claim in claims[] to valid keys from Stage 5 metrics_ledger.json (evidence_keys) and exact values (cited_values) matching recorded outputs.",
    "Assign overall_verdict on FinalReport and structured conclusion tags (claim_type, support_level, effect_direction, confidence_level) on each AnalyticalClaim.",
    "When Stage 1 sets no_causal_claim_without_experiment or observational inference_goal, use associative phrasing only and avoid causal overclaims ('causes', 'proves that').",
    "Explicitly document failed Stage 5 assumption checks, sample ratio mismatches, or dataset caveats inside limitations[].",
    "Use 'other' ONLY when no fixed Stage 6 option applies, and always provide a non-empty justification.",
    "Tagging tie-breaker (primary_finding): Use claim_type='primary_finding' for overall best-model discrimination/fit, optimal clustering k, or primary A/B hypothesis outcome; set effect_direction='not_applicable' for non-directional metrics (ROC-AUC, PR-AUC, F1, RMSE, R^2, Silhouette) and 'positive'/'negative'/'neutral_or_none' only for signed directional effects.",
    "Tagging tie-breaker (secondary_finding): Use claim_type='secondary_finding' for feature-importance rankings (effect_direction='not_applicable' for unsigned permutation importance; 'positive'/'negative' only for signed correlation/log-odds) and secondary outcomes.",
    "Tagging tie-breaker (subgroup_finding): Use claim_type='subgroup_finding' for subgroup rate/risk comparisons (e.g., loan_grade A vs G, hotel type, customer segments), setting effect_direction='positive' when the focal subgroup has higher risk/outcome or 'negative' when lower.",
    "Tagging tie-breaker (sensitivity_check): Use claim_type='sensitivity_check' with effect_direction='not_applicable' for outlier-exclusion, winsorization, borderline-feature ablation, or alternative-scaler stability checks.",
    "Tagging tie-breaker (assumption_and_quality): Use claim_type='assumption_and_quality' with effect_direction='not_applicable' for VIF multicollinearity, SRM randomization balance, target-leakage verification, normality, or scale-uniformity checks.",
]

OVERALL_VERDICTS: list[CatalogOption] = [
    CatalogOption(
        id="supported",
        label="Hypothesis / Objective Supported",
        description="Primary empirical findings consistently support the analytical hypothesis or predictive objective.",
        when_to_use="Primary outcome checks pass assumption/sensitivity thresholds or modeling meets held-out criteria cleanly.",
    ),
    CatalogOption(
        id="partially_supported",
        label="Partially Supported",
        description="Some outcomes or sub-hypotheses show reliable evidence while others remain null, mixed, or caveat-bound.",
        when_to_use="Primary metric succeeds but secondary metric is null, or sensitivity checks attenuate certainty.",
    ),
    CatalogOption(
        id="not_supported",
        label="Not Supported",
        description="Observed evidence shows no meaningful effect or contradicts the hypothesized direction.",
        when_to_use="Statistical tests show null/negative results or model generalization fails to beat baseline.",
    ),
    CatalogOption(
        id="inconclusive",
        label="Inconclusive",
        description="Sample size, severe assumption violations, SRM, or instability prevent a reliable conclusion.",
        when_to_use="Underpowered runs, unresolved SRM, unstable clustering, or conflicting primary/sensitivity tests.",
    ),
    CatalogOption(
        id="other",
        label="Custom Verdict Extension",
        description="Specialized verdict framing outside the standard options; requires overall_verdict_justification.",
        when_to_use="Only when none of the fixed overall_verdict values reflect the report outcome.",
    ),
]

CLAIM_TYPES: list[CatalogOption] = [
    CatalogOption(
        id="primary_finding",
        label="Primary Finding",
        description="Core analytical result answering the primary outcome, model performance, or cluster structure.",
        when_to_use="Main claim directly addressing the Stage 1 objective.",
    ),
    CatalogOption(
        id="secondary_finding",
        label="Secondary Finding",
        description="Supporting result on secondary outcomes, auxiliary predictors, or feature importance.",
        when_to_use="Claims about secondary KPIs (e.g., revenue_usd alongside conversion) or feature rankings.",
    ),
    CatalogOption(
        id="assumption_and_quality",
        label="Assumption & Data Quality Finding",
        description="Evidence from SRM, covariate balance, normality, variance, or data readiness checks.",
        when_to_use="Reporting whether key randomization, leakage, or distributional assumptions held.",
    ),
    CatalogOption(
        id="sensitivity_check",
        label="Sensitivity & Robustness Check",
        description="Stability comparison under winsorization, outlier exclusion, non-parametric tests, or resampling.",
        when_to_use="Demonstrating whether primary conclusions survive robustness checks.",
    ),
    CatalogOption(
        id="subgroup_finding",
        label="Subgroup / Stratified Finding",
        description="Heterogeneity or segment-level breakdown across strata such as device_type or contract_type.",
        when_to_use="Claims specific to an entity subgroup or cluster segment.",
    ),
    CatalogOption(
        id="other",
        label="Custom Claim Type Extension",
        description="Specialized claim role outside the standard categories; requires justification.",
        when_to_use="Only when none of the fixed claim_type tags fit.",
    ),
]

SUPPORT_LEVELS: list[CatalogOption] = [
    CatalogOption(
        id="strong_support",
        label="Strong Support",
        description="Clear, consistent quantitative evidence corroborated across primary and sensitivity analyses.",
        when_to_use="Low p-values/strong held-out performance consistent across robustness checks.",
    ),
    CatalogOption(
        id="moderate_or_tentative",
        label="Moderate or Tentative Support",
        description="Directional or borderline signal tempered by noise, assumption caveats, or small effect magnitude.",
        when_to_use="Suggestive effect where sensitivity checks or assumption caveats warrant caution.",
    ),
    CatalogOption(
        id="no_significant_effect",
        label="No Significant Effect",
        description="Confidence intervals span zero or p-values remain well above significance thresholds.",
        when_to_use="Null results where data supports no detectable difference.",
    ),
    CatalogOption(
        id="inconclusive_or_conflicting",
        label="Inconclusive or Conflicting",
        description="Parametric vs non-parametric tests disagree, or data limitations prevent firm inference.",
        when_to_use="Outlier-driven disagreement or violated test assumptions.",
    ),
    CatalogOption(
        id="refuted",
        label="Refuted / Opposite Evidence held",
        description="Empirical evidence reliably contradicts the initial claim or hypothesis.",
        when_to_use="Significant result in opposite direction or assumption check decisively failed.",
    ),
    CatalogOption(
        id="other",
        label="Custom Support Level Extension",
        description="Specialized evidentiary stance outside fixed options; requires justification.",
        when_to_use="Only when none of the standard support_level options apply.",
    ),
]

EFFECT_DIRECTIONS: list[CatalogOption] = [
    CatalogOption(
        id="positive",
        label="Positive / Increase / Lift",
        description="Treatment lift, positive association, above-baseline metric, or improved outcome.",
        when_to_use="Estimated delta or directional relationship is positive.",
    ),
    CatalogOption(
        id="negative",
        label="Negative / Decrease / Drop",
        description="Negative treatment delta, inverse association, or outcome reduction.",
        when_to_use="Estimated delta or directional relationship is negative.",
    ),
    CatalogOption(
        id="neutral_or_none",
        label="Neutral / No Meaningful Difference",
        description="Observed delta is negligible or statistically indistinguishable from zero.",
        when_to_use="Null or near-zero effect findings.",
    ),
    CatalogOption(
        id="not_applicable",
        label="Not Applicable (Non-Directional)",
        description="Non-directional metrics such as overall model ROC-AUC, cluster silhouette score, or SRM p-value.",
        when_to_use="Model discrimination, clustering validity, or goodness-of-fit diagnostics.",
    ),
]

CONFIDENCE_LEVELS: list[CatalogOption] = [
    CatalogOption(
        id="high",
        label="High Confidence",
        description="Well-powered, assumption-verified, and invariant across sensitivity analyses.",
        when_to_use="Strong agreement between primary and sensitivity evidence with verified data integrity.",
    ),
    CatalogOption(
        id="medium",
        label="Medium Confidence",
        description="Supported by primary evidence with minor caveats (e.g., moderate skew or limited sample strata).",
        when_to_use="Reasonable findings with documented secondary limitations.",
    ),
    CatalogOption(
        id="low",
        label="Low Confidence",
        description="Exploratory, assumption-violated, high-variance, or preliminary signal only.",
        when_to_use="Fragile findings requiring follow-up data or replication.",
    ),
]


def get_stage6_catalog_dict() -> dict[str, Any]:
    """Return the full Stage 6 semi-open catalog as a JSON-serializable dictionary."""
    return {
        "stage": 6,
        "catalog_version": STAGE6_CATALOG_VERSION,
        "decision_rules": STAGE6_DECISION_RULES,
        "catalogs": {
            "overall_verdicts": [o.model_dump() for o in OVERALL_VERDICTS],
            "claim_types": [o.model_dump() for o in CLAIM_TYPES],
            "support_levels": [o.model_dump() for o in SUPPORT_LEVELS],
            "effect_directions": [o.model_dump() for o in EFFECT_DIRECTIONS],
            "confidence_levels": [o.model_dump() for o in CONFIDENCE_LEVELS],
        },
    }


def format_stage6_catalog_markdown() -> str:
    """Format Stage 6 catalog options and decision rules as readable Markdown."""
    sections: list[tuple[str, list[CatalogOption]]] = [
        ("1. Overall Verdicts (`overall_verdict`)", OVERALL_VERDICTS),
        ("2. Claim Types (`claims[*].claim_type`)", CLAIM_TYPES),
        ("3. Support Levels (`claims[*].support_level`)", SUPPORT_LEVELS),
        ("4. Effect Directions (`claims[*].effect_direction`)", EFFECT_DIRECTIONS),
        ("5. Confidence Levels (`claims[*].confidence_level`)", CONFIDENCE_LEVELS),
    ]
    lines: list[str] = [
        f"# Stage 6 Semi-Open Catalog (v{STAGE6_CATALOG_VERSION})",
        "",
        "## Stage 6 Synthesis & Evidence Audit Rules",
        "",
    ]
    lines.extend(STAGE6_DECISION_RULES)
    lines.append("")

    for heading, opts in sections:
        lines.extend(
            [
                f"## {heading}",
                "",
                "| ID | Label | When to Use | Description |",
                "| :--- | :--- | :--- | :--- |",
            ]
        )
        for o in opts:
            lines.append(
                f"| `{o.id}` | {o.label} | {o.when_to_use} | {o.description} |"
            )
        lines.append("")

    return "\n".join(lines)
