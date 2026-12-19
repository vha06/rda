"""Versioned semi-open extensible catalog for Stage 1 Task Formulation."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

STAGE1_CATALOG_VERSION = "1.0"

TaskType = Literal[
    "classification",
    "regression",
    "hypothesis_testing",
    "clustering",
    "eda",
    "mixed",
    "other",
]

ColumnRole = Literal[
    "primary_outcome",
    "secondary_outcome",
    "treatment_or_group",
    "predictor_or_covariate",
    "identifier",
    "time_index",
    "excluded_or_suspected_leakage",
    "other",
]

InferenceGoal = Literal[
    "descriptive",
    "associative_exploratory",
    "comparative_statistical",
    "predictive_modeling",
    "segmentation_discovery",
    "other",
]

DeliverableTag = Literal[
    "data_quality_audit",
    "assumption_verification",
    "randomization_srm_check",
    "primary_effect_estimation",
    "statistical_significance_test",
    "sensitivity_robustness_check",
    "heldout_test_evaluation",
    "feature_importance_ranking",
    "cluster_stability_validation",
    "subgroup_analysis",
    "other",
]

ConstraintTag = Literal[
    "prevent_target_leakage",
    "exclude_identifiers",
    "check_statistical_assumptions",
    "handle_class_imbalance",
    "require_sensitivity_analysis",
    "fix_random_seed",
    "no_causal_claim_without_experiment",
    "other",
]


class CatalogOption(BaseModel):
    """Single standardized option inside an RDA stage catalog."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    description: str
    when_to_use: str


TASK_TYPES: list[CatalogOption] = [
    CatalogOption(
        id="classification",
        label="Supervised Classification",
        description="Predict a discrete categorical or binary target variable from predictors and evaluate generalization on held-out data.",
        when_to_use="Query asks to predict/classify an outcome (e.g. churn, conversion, fraud) and optionally rank predictive drivers.",
    ),
    CatalogOption(
        id="regression",
        label="Supervised Regression",
        description="Predict a continuous numeric target variable and evaluate error/fit on held-out data.",
        when_to_use="Query asks to predict or estimate a continuous quantity (e.g. price, spend, duration).",
    ),
    CatalogOption(
        id="hypothesis_testing",
        label="Hypothesis Testing & Experiment Analysis",
        description="Compare groups or experimental arms (e.g. A/B test) using statistical inference, effect size, and assumption checks.",
        when_to_use="Query asks whether a treatment/variant/group differs significantly or improves outcomes compared to control.",
    ),
    CatalogOption(
        id="clustering",
        label="Unsupervised Clustering / Segmentation",
        description="Discover latent segments or groupings across observations without a supervised target label.",
        when_to_use="Query asks to segment customers/records, determine optimal k, or profile cluster characteristics.",
    ),
    CatalogOption(
        id="eda",
        label="Exploratory Data Analysis",
        description="Profile distributions, missingness, anomalies, correlations, and bivariate associations without fitting a predictive model.",
        when_to_use="Query focuses strictly on understanding data quality, patterns, and key associations.",
    ),
    CatalogOption(
        id="mixed",
        label="Mixed Multi-Objective Analysis",
        description="Composite workflow spanning equally weighted primary tasks that cannot be subordinated into primary + secondary_tasks.",
        when_to_use="Only use when two primary analytical paradigms carry equal weight and neither is clearly primary.",
    ),
    CatalogOption(
        id="other",
        label="Other (Justified Extension)",
        description="Analytical paradigm outside the standard v1.0 catalog (e.g., survival analysis, time-series forecasting, anomaly detection).",
        when_to_use="Only when none of the above fit; requires non-empty task_type_justification.",
    ),
]

TASK_TYPE_TIE_BREAKERS: list[str] = [
    "1. Prefer selecting ONE primary `task_type` plus `secondary_tasks` rather than `mixed` whenever a main deliverable dominates.",
    "2. If the query asks to predict a label AND also explore data/drivers (e.g., churn prediction + key drivers), set `task_type='classification'` and put `'eda'` in `secondary_tasks`.",
    "3. If the query compares control vs. treatment arms in an experiment on one or more outcomes, set `task_type='hypothesis_testing'` (never `classification`) and capture secondary outcomes via `column_roles` (`secondary_outcome`).",
    "4. Only use `other` if the core problem genuinely falls outside tabular EDA, hypothesis testing, clustering, classification, and regression, and provide `task_type_justification`.",
    "5. Put ONLY strict post-outcome leakage columns (e.g., reservation_status, reservation_status_date, post_churn_survey_score) into `excluded_or_suspected_leakage`; keep borderline lifecycle/operational columns (e.g., assigned_room_type, booking_changes) in `predictor_or_covariate` for the canonical Stage 4 baseline and evaluate excluding them via Stage 5 sensitivity ablation.",
]

COLUMN_ROLES: list[CatalogOption] = [
    CatalogOption(
        id="primary_outcome",
        label="Primary Outcome / Target",
        description="Main dependent variable being predicted or tested.",
        when_to_use="Target column for supervised learning or primary metric in an A/B or comparative test.",
    ),
    CatalogOption(
        id="secondary_outcome",
        label="Secondary Outcome",
        description="Additional outcome evaluated alongside the primary outcome (must NOT be placed into predictor_or_covariate).",
        when_to_use="Secondary KPI in experiments (e.g. revenue_usd alongside converted).",
    ),
    CatalogOption(
        id="treatment_or_group",
        label="Treatment / Grouping Variable",
        description="Experimental assignment arm or primary comparison cohort.",
        when_to_use="A/B variant column or grouping factor in hypothesis testing / stratified comparisons.",
    ),
    CatalogOption(
        id="predictor_or_covariate",
        label="Predictor / Covariate Feature",
        description="Valid pre-outcome input feature or baseline covariate.",
        when_to_use="Legitimate explanatory variables, features for clustering/modeling, or randomization balance covariates.",
    ),
    CatalogOption(
        id="identifier",
        label="Entity / Record Identifier",
        description="Unique row or entity key carrying no generalizable signal.",
        when_to_use="Columns like customer_id, user_id, account_id (must be excluded from modeling/scaling).",
    ),
    CatalogOption(
        id="time_index",
        label="Timestamp / Time Index",
        description="Temporal ordering or event timestamp column.",
        when_to_use="Date/time columns used for temporal ordering, split, or trend slicing.",
    ),
    CatalogOption(
        id="excluded_or_suspected_leakage",
        label="Excluded / Suspected Leakage",
        description="Post-outcome variable, redundant constant, or column excluded at formulation time.",
        when_to_use="Known post-event leakage variables or explicit exclusions.",
    ),
    CatalogOption(
        id="other",
        label="Other Column Role (Justified Extension)",
        description="Specialized column role outside the standard v1.0 roles (e.g., survey sample_weight, geo_coordinate).",
        when_to_use="Only when no standard role applies; requires non-empty justification on ColumnRoleAssignment.",
    ),
]

INFERENCE_GOALS: list[CatalogOption] = [
    CatalogOption(
        id="descriptive",
        label="Descriptive Summary",
        description="Summarize distributions, counts, missingness, and summary tables.",
        when_to_use="Pure data quality audits or baseline reporting.",
    ),
    CatalogOption(
        id="associative_exploratory",
        label="Associative / Exploratory",
        description="Identify correlations and subgroup differences without making causal claims.",
        when_to_use="Observational EDA or driver exploration.",
    ),
    CatalogOption(
        id="comparative_statistical",
        label="Comparative Statistical Inference",
        description="Quantify group differences, confidence intervals, and hypothesis test p-values with assumption verification.",
        when_to_use="A/B testing or formal group comparisons.",
    ),
    CatalogOption(
        id="predictive_modeling",
        label="Predictive Generalization",
        description="Train and evaluate predictive models on held-out splits with strict leakage prevention.",
        when_to_use="Classification or regression tasks.",
    ),
    CatalogOption(
        id="segmentation_discovery",
        label="Latent Segmentation Discovery",
        description="Partition entities into coherent clusters and validate cluster separation/stability.",
        when_to_use="Unsupervised clustering tasks.",
    ),
    CatalogOption(
        id="other",
        label="Other Inference Goal (Justified Extension)",
        description="Specialized inference objective outside the v1.0 options.",
        when_to_use="Requires non-empty inference_goal_justification.",
    ),
]

DELIVERABLES: list[CatalogOption] = [
    CatalogOption(
        id="data_quality_audit",
        label="Data Quality & Readiness Audit",
        description="Inventory missingness, duplicates, outliers, dirty categories, and schema risks.",
        when_to_use="Recommended for all tasks.",
    ),
    CatalogOption(
        id="assumption_verification",
        label="Statistical / Modeling Assumption Verification",
        description="Explicitly test normality, variance homogeneity, collinearity, or leakage assumptions.",
        when_to_use="Hypothesis testing, linear/parametric models, clustering.",
    ),
    CatalogOption(
        id="randomization_srm_check",
        label="Randomization & SRM Check",
        description="Verify sample ratio mismatch (SRM) and baseline covariate balance across arms.",
        when_to_use="A/B experiments and randomized trials.",
    ),
    CatalogOption(
        id="primary_effect_estimation",
        label="Primary Effect & Uncertainty Estimation",
        description="Report absolute/relative lifts and confidence intervals.",
        when_to_use="Hypothesis testing and comparative analyses.",
    ),
    CatalogOption(
        id="statistical_significance_test",
        label="Statistical Significance Testing",
        description="Run appropriate parametric and/or non-parametric tests with multiplicity control if needed.",
        when_to_use="Hypothesis testing tasks.",
    ),
    CatalogOption(
        id="sensitivity_robustness_check",
        label="Sensitivity & Robustness Analysis",
        description="Evaluate stability under outlier removal, winsorization, alternative methods, or seed changes.",
        when_to_use="Skewed/outlier-prone datasets, A/B tests, or clustering.",
    ),
    CatalogOption(
        id="heldout_test_evaluation",
        label="Held-Out Test Evaluation",
        description="Report generalization metrics on an untouched held-out test split (plus CV on train).",
        when_to_use="Supervised classification and regression.",
    ),
    CatalogOption(
        id="feature_importance_ranking",
        label="Feature Importance / Driver Ranking",
        description="Quantify and rank predictor contributions via coefficients or permutation importance.",
        when_to_use="When query asks for key drivers alongside modeling or EDA.",
    ),
    CatalogOption(
        id="cluster_stability_validation",
        label="Cluster Selection & Stability Validation",
        description="Select k via internal validity indices and test cluster stability across resamples/seeds.",
        when_to_use="Clustering tasks.",
    ),
    CatalogOption(
        id="subgroup_analysis",
        label="Subgroup / Stratified Analysis",
        description="Check effect or performance heterogeneity across key strata (e.g., device_type, contract_type).",
        when_to_use="When subgroup covariates exist and heterogeneity check is informative.",
    ),
    CatalogOption(
        id="other",
        label="Custom Deliverable Extension",
        description="Include custom deliverables listed in custom_deliverables.",
        when_to_use="Only when domain-specific deliverables outside the list are required.",
    ),
]

METHODOLOGICAL_CONSTRAINTS: list[CatalogOption] = [
    CatalogOption(
        id="prevent_target_leakage",
        label="Prevent Target Leakage",
        description="Exclude post-outcome variables and fit all imputers/scalers/encoders strictly on train.",
        when_to_use="Supervised modeling and predictive pipelines.",
    ),
    CatalogOption(
        id="exclude_identifiers",
        label="Exclude Identifiers",
        description="Never pass identifier columns into scaling, clustering, correlation, or modeling.",
        when_to_use="All tasks when identifier columns are present.",
    ),
    CatalogOption(
        id="check_statistical_assumptions",
        label="Check Statistical Assumptions",
        description="Verify normality, equal variance, or sample size expectations before trusting parametric tests.",
        when_to_use="Hypothesis testing and parametric inference.",
    ),
    CatalogOption(
        id="handle_class_imbalance",
        label="Handle Class Imbalance",
        description="Use stratified splits, class weighting, and imbalance-aware metrics (PR-AUC, F1, Recall).",
        when_to_use="Classification with skewed target classes.",
    ),
    CatalogOption(
        id="require_sensitivity_analysis",
        label="Require Sensitivity Analysis",
        description="Cross-check conclusions under winsorization, outlier exclusion, or non-parametric alternatives.",
        when_to_use="Heavy-tailed distributions, outliers, or unstable clustering.",
    ),
    CatalogOption(
        id="fix_random_seed",
        label="Fix Random Seed",
        description="Set deterministic random_state (e.g. 42) for splits, resampling, bootstrap, and models.",
        when_to_use="All tasks involving stochastic steps.",
    ),
    CatalogOption(
        id="no_causal_claim_without_experiment",
        label="No Causal Claims from Observational Data",
        description="Restrict observational findings to associative language unless randomization is verified.",
        when_to_use="Observational EDA, classification, and clustering.",
    ),
    CatalogOption(
        id="other",
        label="Custom Constraint Extension",
        description="Include domain constraints listed in custom_constraints.",
        when_to_use="Only when a specialized constraint outside the list is required.",
    ),
]


def get_stage1_catalog_dict() -> dict[str, Any]:
    """Return the full Stage 1 semi-open catalog as a JSON-serializable dictionary."""
    return {
        "stage": 1,
        "catalog_version": STAGE1_CATALOG_VERSION,
        "tie_breakers": TASK_TYPE_TIE_BREAKERS,
        "catalogs": {
            "task_types": [o.model_dump() for o in TASK_TYPES],
            "column_roles": [o.model_dump() for o in COLUMN_ROLES],
            "inference_goals": [o.model_dump() for o in INFERENCE_GOALS],
            "required_deliverables": [o.model_dump() for o in DELIVERABLES],
            "methodological_constraints": [
                o.model_dump() for o in METHODOLOGICAL_CONSTRAINTS
            ],
        },
    }


def format_stage1_catalog_markdown() -> str:
    """Format Stage 1 catalog options and tie-breakers as readable Markdown."""
    sections: list[tuple[str, list[CatalogOption]]] = [
        ("1. Task Types (`task_type` / `secondary_tasks`)", TASK_TYPES),
        ("2. Column Roles (`column_roles` — must partition all raw columns)", COLUMN_ROLES),
        ("3. Inference Goals (`inference_goal`)", INFERENCE_GOALS),
        ("4. Required Deliverables (`required_deliverables`)", DELIVERABLES),
        ("5. Methodological Constraints (`methodological_constraints`)", METHODOLOGICAL_CONSTRAINTS),
    ]
    lines: list[str] = [
        f"# Stage 1 Semi-Open Catalog (v{STAGE1_CATALOG_VERSION})",
        "",
        "## Task Type Tie-Breaker Rules",
        "",
    ]
    lines.extend(TASK_TYPE_TIE_BREAKERS)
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
