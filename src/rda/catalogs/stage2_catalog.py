"""Versioned semi-open extensible catalog for Stage 2 Data Inspection & Profiling."""

from __future__ import annotations

from typing import Any, Literal

from rda.catalogs.stage1_catalog import CatalogOption

STAGE2_CATALOG_VERSION = "1.0"

SemanticRole = Literal[
    "id",
    "target",
    "continuous_feature",
    "categorical_feature",
    "ordinal_feature",
    "datetime",
    "potential_leakage",
    "drop_candidate",
    "other",
]

AnomalyType = Literal[
    "missing_values",
    "duplicate_rows",
    "constant_or_near_constant",
    "skewness",
    "outliers",
    "zero_inflation",
    "suspected_leakage",
    "high_multicollinearity",
    "scale_disparity",
    "group_imbalance_srm",
    "target_imbalance",
    "type_or_format_mismatch",
    "other",
]

RecommendedAction = Literal[
    "drop_column",
    "drop_duplicates",
    "impute",
    "log_or_power_transform",
    "winsorize_or_clip",
    "robust_or_nonparametric",
    "scale_features",
    "encode_categorical",
    "flag_leakage_exclude",
    "reconcile_srm_or_reweight",
    "stratify_or_rebalance",
    "keep_and_document",
    "block_and_escalate",
    "other",
]

ReadinessStatus = Literal[
    "ready",
    "ready_with_cleaning",
    "blocked",
]

STAGE2_DECISION_RULES: list[str] = [
    "Every column in the raw dataset should receive a semantic_role in semantic_annotations (consistent with Stage 1 column_roles or explicitly explained if shifted).",
    "Use 'other' for semantic_role, anomaly_type, or recommended_action ONLY when no fixed catalog ID fits, and always supply a non-empty justification explaining why.",
    "Assign readiness_status='blocked' when target/group identifiers are unusable, extreme SRM/leakage invalidates the planned Stage 1 objective, or data integrity cannot be repaired without user intervention.",
    "Prefer deterministic profile warnings from 'rda profile-data' as primary evidence for structured_anomalies, supplemented by 'rda exec-inspect' for complex formatting, datetime, or conditional checks.",
]

SEMANTIC_ROLES: list[CatalogOption] = [
    CatalogOption(
        id="id",
        label="Identifier",
        description="Unique or semi-unique record identifier (e.g., user_id, row_id, account_id) excluded from modeling.",
        when_to_use="Columns used only for joining, deduplication, or record lookup.",
    ),
    CatalogOption(
        id="target",
        label="Target / Primary Outcome",
        description="Primary dependent variable, label, or outcome metric evaluated in the task.",
        when_to_use="Supervised targets or primary KPI metrics in hypothesis testing.",
    ),
    CatalogOption(
        id="continuous_feature",
        label="Continuous Feature",
        description="Numeric measurement on a continuous or ratio scale suitable for arithmetic and scaling.",
        when_to_use="Ages, amounts, durations, counts, or continuous sensor/financial values.",
    ),
    CatalogOption(
        id="categorical_feature",
        label="Categorical Feature",
        description="Discrete nominal feature representing unordered groups, treatments, or categories.",
        when_to_use="Group/variant assignments, channels, regions, device types, or string categories.",
    ),
    CatalogOption(
        id="ordinal_feature",
        label="Ordinal Feature",
        description="Discrete feature with a meaningful rank ordering but not necessarily uniform intervals.",
        when_to_use="Tiers, satisfaction ratings (1-5), education levels, or ordered severity bands.",
    ),
    CatalogOption(
        id="datetime",
        label="Datetime / Timestamp",
        description="Temporal timestamp or date column used for ordering, windowing, or time-based splits.",
        when_to_use="Event timestamps, signup dates, or observation periods.",
    ),
    CatalogOption(
        id="potential_leakage",
        label="Potential Leakage Column",
        description="Post-outcome feature, proxy target, or deterministic derivative of the target that would leak future info.",
        when_to_use="Columns with suspiciously high target correlation or post-treatment timestamps.",
    ),
    CatalogOption(
        id="drop_candidate",
        label="Drop Candidate",
        description="Redundant, near-constant, excessively missing, or uninformative column recommended for removal.",
        when_to_use="Constant columns, >90% missing columns, or duplicated redundant signals.",
    ),
    CatalogOption(
        id="other",
        label="Custom Semantic Role Extension",
        description="Specialized column semantics (e.g., free text, geo-coordinate, JSON blob, survival censoring flag).",
        when_to_use="Only when none of the fixed semantic roles capture the column; requires justification.",
    ),
]

ANOMALY_TYPES: list[CatalogOption] = [
    CatalogOption(
        id="missing_values",
        label="Missing Values",
        description="Null, NaN, or empty entries present in one or more columns.",
        when_to_use="When missing_pct > 0 requires imputation, missingness flags, or column exclusion.",
    ),
    CatalogOption(
        id="duplicate_rows",
        label="Duplicate Rows",
        description="Exact duplicate records detected across the dataset.",
        when_to_use="When duplicate_rows > 0 can bias counts, splits, or standard errors.",
    ),
    CatalogOption(
        id="constant_or_near_constant",
        label="Constant or Near-Constant Column",
        description="Column containing <= 1 distinct non-null value or near-zero variance.",
        when_to_use="Columns carrying no discriminative signal across rows.",
    ),
    CatalogOption(
        id="skewness",
        label="Heavy Skewness",
        description="Numeric column with strong asymmetry (e.g., |skewness| > 2.0).",
        when_to_use="Long-tailed distributions (revenue, latency, session length) sensitive to mean-based tests.",
    ),
    CatalogOption(
        id="outliers",
        label="Extreme Outliers",
        description="Substantial fraction of observations outside 1.5*IQR fences.",
        when_to_use="Heavy outlier contamination (>5% IQR outliers) requiring winsorization or robust estimators.",
    ),
    CatalogOption(
        id="zero_inflation",
        label="Zero Inflation",
        description="High concentration of exact zeros (e.g., zero_rate >= 0.30) distorting means or variance.",
        when_to_use="Semi-continuous metrics (spend, clicks, conversions) with excess zero mass.",
    ),
    CatalogOption(
        id="suspected_leakage",
        label="Suspected Target Leakage",
        description="Feature exhibiting suspiciously extreme correlation (|r| >= 0.90) or conceptual post-outcome dependency with target.",
        when_to_use="When a predictor closely mirrors or derives from the target variable.",
    ),
    CatalogOption(
        id="high_multicollinearity",
        label="High Multicollinearity",
        description="Pair of predictors with strong linear correlation (|r| >= 0.85) inflating coefficient variance.",
        when_to_use="Linear/logistic modeling or feature attribution stability concerns.",
    ),
    CatalogOption(
        id="scale_disparity",
        label="Feature Scale Disparity",
        description="Numeric features span orders-of-magnitude different standard deviations (>= 100x ratio).",
        when_to_use="Distance-based (K-Means, KNN) or regularized linear models sensitive to feature scale.",
    ),
    CatalogOption(
        id="group_imbalance_srm",
        label="Group Imbalance / Sample Ratio Mismatch",
        description="Experiment or comparison groups deviate significantly from expected balanced allocation (chi-square p < 0.001).",
        when_to_use="A/B tests or comparative studies where group sizes show unexpected skew.",
    ),
    CatalogOption(
        id="target_imbalance",
        label="Target Class Imbalance",
        description="Dominant target class represents a high majority (e.g., >= 80%), risking accuracy traps.",
        when_to_use="Classification tasks needing stratified splits, class weights, or PR-AUC/F1 metrics.",
    ),
    CatalogOption(
        id="type_or_format_mismatch",
        label="Type or Format Mismatch",
        description="Numeric values stored as strings, mixed date formats, sentinel codes (e.g., -999), or dirty whitespace.",
        when_to_use="Identified via exec-inspect when raw dtype does not match true domain semantics.",
    ),
    CatalogOption(
        id="other",
        label="Custom Anomaly Extension",
        description="Domain-specific or structural anomaly outside the standard list.",
        when_to_use="Only when none of the fixed anomaly types fit; requires justification.",
    ),
]

RECOMMENDED_ACTIONS: list[CatalogOption] = [
    CatalogOption(
        id="drop_column",
        label="Drop Column",
        description="Remove column entirely before modeling or downstream testing.",
        when_to_use="Constant columns, unrecoverable high-missingness columns, or redundant duplicates.",
    ),
    CatalogOption(
        id="drop_duplicates",
        label="Drop Duplicate Rows",
        description="Deduplicate identical rows in Stage 4 with logged row-count reconciliation.",
        when_to_use="Exact duplicate rows skewing sample size or leaking across train/test splits.",
    ),
    CatalogOption(
        id="impute",
        label="Impute Missing Values",
        description="Fill missing entries (e.g., median/mode within CV/train fold, plus optional missingness indicator).",
        when_to_use="Informative features with moderate missingness.",
    ),
    CatalogOption(
        id="log_or_power_transform",
        label="Log or Power Transform",
        description="Apply log1p, Box-Cox, or Yeo-Johnson transformation to stabilize variance and reduce skew.",
        when_to_use="Heavily right-skewed positive metrics or linear-assumption models.",
    ),
    CatalogOption(
        id="winsorize_or_clip",
        label="Winsorize or Clip Outliers",
        description="Cap extreme values at quantile bounds (fit on training split when supervised).",
        when_to_use="Valid extreme values that unduly leverage parametric means or linear fits.",
    ),
    CatalogOption(
        id="robust_or_nonparametric",
        label="Use Robust or Non-Parametric Method",
        description="Select Mann-Whitney U, Spearman, Huber/quantile regression, or tree-based models resilient to skew/zeros.",
        when_to_use="Heavy skewness, zero inflation, or outliers where transformation is undesirable.",
    ),
    CatalogOption(
        id="scale_features",
        label="Standardize / Scale Features",
        description="Apply StandardScaler or RobustScaler fitted on training data in Stage 4.",
        when_to_use="Scale disparity across features used in K-Means, PCA, SVM, or regularized regression.",
    ),
    CatalogOption(
        id="encode_categorical",
        label="Encode Categorical / Ordinal Features",
        description="Apply one-hot, ordinal, or target encoding consistently across splits.",
        when_to_use="Nominal or ordinal features required by numeric estimators.",
    ),
    CatalogOption(
        id="flag_leakage_exclude",
        label="Flag Leakage & Exclude",
        description="Explicitly drop suspected leakage column from predictors and document sensitivity check.",
        when_to_use="Columns exhibiting suspected_leakage against the target.",
    ),
    CatalogOption(
        id="reconcile_srm_or_reweight",
        label="Reconcile SRM / Check Allocation",
        description="Audit experiment assignment pipeline, check covariates, or block causal claims until SRM is explained.",
        when_to_use="Significant group_imbalance_srm in A/B or comparative cohorts.",
    ),
    CatalogOption(
        id="stratify_or_rebalance",
        label="Stratify Splits or Rebalance Classes",
        description="Use stratified train/test splitting, class weights, and imbalance-aware metrics (PR-AUC, F1).",
        when_to_use="Notable target_imbalance in supervised classification.",
    ),
    CatalogOption(
        id="keep_and_document",
        label="Keep As-Is & Document",
        description="Retain column or distribution unchanged while recording its properties as analytical context.",
        when_to_use="Benign structural variation (e.g., expected zero inflation in conversion spend) that needs no mutation.",
    ),
    CatalogOption(
        id="block_and_escalate",
        label="Block Run & Escalate to User",
        description="Set readiness_status='blocked' and require user clarification or repaired input data before Stage 3.",
        when_to_use="Critical data corruption, missing target/group column, or severe unresolved SRM.",
    ),
    CatalogOption(
        id="other",
        label="Custom Action Extension",
        description="Specialized remediation action outside the fixed catalog.",
        when_to_use="Only when fixed recommended actions do not cover the needed step; requires justification.",
    ),
]

READINESS_STATUSES: list[CatalogOption] = [
    CatalogOption(
        id="ready",
        label="Ready for Planning",
        description="Dataset is structurally sound with no blocking issues and minimal or zero cleaning needed.",
        when_to_use="Clean schema, no critical anomalies, and validated group/target alignment.",
    ),
    CatalogOption(
        id="ready_with_cleaning",
        label="Ready with Cleaning",
        description="Dataset can proceed to Stage 3 planning provided Stage 4 addresses documented anomalies/preprocessing.",
        when_to_use="Standard missingness, duplicates, skewness, scale disparity, or drop/leakage exclusions.",
    ),
    CatalogOption(
        id="blocked",
        label="Blocked (Requires User Intervention)",
        description="Hard gate blocks progression to Stage 3/4 due to critical structural, leakage, or integrity failures.",
        when_to_use="Missing/corrupted target or group column, severe unexplained SRM, or insufficient usable rows.",
    ),
]


def get_stage2_catalog_dict() -> dict[str, Any]:
    """Return the full Stage 2 semi-open catalog as a JSON-serializable dictionary."""
    return {
        "stage": 2,
        "catalog_version": STAGE2_CATALOG_VERSION,
        "decision_rules": STAGE2_DECISION_RULES,
        "catalogs": {
            "semantic_roles": [o.model_dump() for o in SEMANTIC_ROLES],
            "anomaly_types": [o.model_dump() for o in ANOMALY_TYPES],
            "recommended_actions": [o.model_dump() for o in RECOMMENDED_ACTIONS],
            "readiness_statuses": [o.model_dump() for o in READINESS_STATUSES],
        },
    }


def format_stage2_catalog_markdown() -> str:
    """Format Stage 2 catalog options and decision rules as readable Markdown."""
    sections: list[tuple[str, list[CatalogOption]]] = [
        ("1. Semantic Column Roles (`semantic_annotations[*].semantic_role`)", SEMANTIC_ROLES),
        ("2. Structured Anomaly Types (`structured_anomalies[*].anomaly_type`)", ANOMALY_TYPES),
        ("3. Recommended Actions (`structured_anomalies[*].recommended_action`)", RECOMMENDED_ACTIONS),
        ("4. Data Readiness Statuses (`readiness_status`)", READINESS_STATUSES),
    ]
    lines: list[str] = [
        f"# Stage 2 Semi-Open Catalog (v{STAGE2_CATALOG_VERSION})",
        "",
        "## Stage 2 Decision Guidelines",
        "",
    ]
    lines.extend(STAGE2_DECISION_RULES)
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
