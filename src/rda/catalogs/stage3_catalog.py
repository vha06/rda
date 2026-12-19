"""Versioned semi-open extensible catalog for Stage 3 Analytical Planning."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from rda.catalogs.stage1_catalog import CatalogOption

STAGE3_CATALOG_VERSION = "1.1"

MethodId = Literal[
    # Prep & Split (10)
    "DeduplicateRows",
    "DropIdAndLeakage",
    "NormalizeCategories",
    "SimpleImputer",
    "StandardScaler",
    "RobustScaler",
    "OneHotEncoder",
    "StratifiedTrainTestSplit",
    "RandomTrainTestSplit",
    "TimeBasedSplit",
    # Assumptions & Balance (5)
    "ChiSquareSRM",
    "CovariateBalanceCheck",
    "ShapiroWilk",
    "LeveneTest",
    "VIFCheck",
    # Hypothesis Testing & Sensitivity (11)
    "TwoProportionZTest",
    "ChiSquareTest",
    "FisherExactTest",
    "WelchTTest",
    "MannWhitneyU",
    "BootstrapCI",
    "PermutationTest",
    "WinsorizedMeanSensitivity",
    "OutlierExclusionSensitivity",
    "LogTransformSensitivity",
    "HolmBonferroni",
    # Supervised Modeling (8)
    "LogisticRegression",
    "RandomForestClassifier",
    "GradientBoostingClassifier",
    "HistGradientBoostingClassifier",
    "RidgeRegression",
    "RandomForestRegressor",
    "HistGradientBoostingRegressor",
    "PermutationImportance",
    # Clustering & EDA (5)
    "DescriptiveSummaryStats",
    "KMeans",
    "HierarchicalClustering",
    "SilhouetteAnalysis",
    "PCA",
    # Extension (1)
    "other",
]

EvaluationMetricId = Literal[
    # Classification
    "roc_auc",
    "pr_auc",
    "f1_score",
    "precision",
    "recall",
    "accuracy",
    # Regression
    "rmse",
    "mae",
    "r2",
    # Hypothesis Testing & EDA
    "p_value",
    "effect_size_abs",
    "effect_size_rel",
    "confidence_interval",
    # Clustering
    "silhouette_score",
    "davies_bouldin",
    "calinski_harabasz",
    "bootstrap_ari",
    # Extension
    "other",
]

SplitStrategyId = Literal[
    "stratified_train_test_cv",
    "random_train_test_cv",
    "time_based_split",
    "group_kfold",
    "full_sample_inference",
    "full_sample_with_bootstrap",
    "other",
]

AssumptionTypeId = Literal[
    "sample_ratio_mismatch",
    "covariate_balance",
    "normality",
    "homogeneity_of_variance",
    "no_target_leakage",
    "multicollinearity",
    "class_imbalance",
    "feature_scale_uniformity",
    "cluster_stability",
    "other",
]


class Stage3CatalogOption(CatalogOption):
    """Catalog option enriched with category grouping and applicable Stage 1 task types."""

    category: str = "general"
    applicable_tasks: list[str] = Field(default_factory=lambda: ["all"])


STAGE3_DECISION_PLAYBOOK: list[str] = [
    "Always address blocking or high-severity Stage 2 structured_anomalies in Stage 4 prep steps (DeduplicateRows, DropIdAndLeakage, NormalizeCategories, SimpleImputer, StandardScaler/RobustScaler) before fitting models or tests.",
    "Maintain the Stage 4 vs Stage 5 boundary: perform canonical cleaning and train/test splitting in Stage 4, and keep experimental sensitivity transforms (WinsorizedMeanSensitivity, OutlierExclusionSensitivity, LogTransformSensitivity) in Stage 5.",
    "For hypothesis_testing with treatment_or_group: pair ChiSquareSRM + CovariateBalanceCheck first; use TwoProportionZTest/FisherExactTest for binary outcomes and ShapiroWilk + LeveneTest -> WelchTTest + MannWhitneyU + BootstrapCI for skewed or zero-inflated continuous outcomes.",
    "For classification: use stratified_train_test_cv (StratifiedTrainTestSplit) before fitting encoders/imputers/scalers; include pr_auc alongside roc_auc and f1_score when Stage 2 reports target_imbalance. For boosted trees, default to GradientBoostingClassifier when n_rows < 10,000 and HistGradientBoostingClassifier when n_rows >= 10,000 (matching scikit-learn's official threshold), while keeping canonical train-only SimpleImputer (0 missing) in Stage 4 so all compared models share one reproducible split.",
    "For regression: use random_train_test_cv or time_based_split; check VIFCheck when Stage 2 reports high_multicollinearity, pair RidgeRegression / RandomForestRegressor / HistGradientBoostingRegressor, and evaluate with rmse, mae, and r2.",
    "For clustering: apply StandardScaler or RobustScaler in Stage 4 whenever scale_disparity exists; select k via SilhouetteAnalysis and validate stability with full_sample_with_bootstrap (bootstrap_ari).",
    "For high-cardinality categorical columns (>15 unique labels, e.g., country or agent IDs), apply fit_collapse_rare_categories_train_test(..., top_k=15) before fit_encode_onehot_train_test(); keep Stage 4 canonical on original cleaned predictors without unrequested ad-hoc engineered columns, and test borderline lifecycle exclusions via Stage 5 sensitivity ablation.",
    "Use 'other' ONLY when no fixed Stage 3 ID fits; always supply non-empty justification (and custom_method_name / custom_methods / custom_metrics / split_strategy_justification) and fix random_state=42 on stochastic steps.",
]

METHODS: list[Stage3CatalogOption] = [
    # Prep & Split (10)
    Stage3CatalogOption(
        id="DeduplicateRows",
        label="Deduplicate Exact Rows",
        category="prep_and_split",
        applicable_tasks=["all"],
        when_to_use="Stage 2 reports duplicate_rows > 0.",
        description="Drop exact duplicate records in Stage 4 with row-count diff tracking.",
    ),
    Stage3CatalogOption(
        id="DropIdAndLeakage",
        label="Drop Identifier & Leakage Columns",
        category="prep_and_split",
        applicable_tasks=["all"],
        when_to_use="Dataset contains identifier, drop_candidate, or potential_leakage columns.",
        description="Remove non-predictive IDs and post-outcome leakage features before splitting/modeling.",
    ),
    Stage3CatalogOption(
        id="NormalizeCategories",
        label="Normalize Dirty Category Strings",
        category="prep_and_split",
        applicable_tasks=["all"],
        when_to_use="Stage 2 detects STRING_WHITESPACE_OR_CASING or type_or_format_mismatch.",
        description="Trim whitespace, unify casing, and normalize canonical category spellings.",
    ),
    Stage3CatalogOption(
        id="SimpleImputer",
        label="Median / Mode Simple Imputation",
        category="prep_and_split",
        applicable_tasks=["classification", "regression", "clustering", "eda"],
        when_to_use="Features have missing_values requiring imputation (fit strictly on train split if supervised).",
        description="Impute numeric features with median and categorical features with most frequent value.",
    ),
    Stage3CatalogOption(
        id="StandardScaler",
        label="Standard Z-Score Scaler",
        category="prep_and_split",
        applicable_tasks=["classification", "regression", "clustering"],
        when_to_use="Distance-based or linear models with scale_disparity and moderate tails (fit on train only).",
        description="Center features to zero mean and unit variance.",
    ),
    Stage3CatalogOption(
        id="RobustScaler",
        label="Median / IQR Robust Scaler",
        category="prep_and_split",
        applicable_tasks=["classification", "regression", "clustering"],
        when_to_use="Scale_disparity combined with heavy skewness or extreme outliers.",
        description="Scale numeric features using median and interquartile range.",
    ),
    Stage3CatalogOption(
        id="OneHotEncoder",
        label="One-Hot Categorical Encoder",
        category="prep_and_split",
        applicable_tasks=["classification", "regression", "clustering"],
        when_to_use="Low-to-medium cardinality nominal categorical features (fit on train if supervised).",
        description="Convert nominal categories to binary indicator columns with handle_unknown='ignore'.",
    ),
    Stage3CatalogOption(
        id="StratifiedTrainTestSplit",
        label="Stratified Train/Test Split",
        category="prep_and_split",
        applicable_tasks=["classification"],
        when_to_use="Supervised classification (especially with target_imbalance); fix random_state=42.",
        description="Partition raw cleaned data into stratified train and untouched held-out test sets.",
    ),
    Stage3CatalogOption(
        id="RandomTrainTestSplit",
        label="Random Train/Test Split",
        category="prep_and_split",
        applicable_tasks=["regression", "classification"],
        when_to_use="Supervised regression without time ordering; fix random_state=42.",
        description="Partition dataset uniformly into train and held-out test sets.",
    ),
    Stage3CatalogOption(
        id="TimeBasedSplit",
        label="Temporal Forward Split",
        category="prep_and_split",
        applicable_tasks=["classification", "regression", "hypothesis_testing"],
        when_to_use="Task includes a time_index predicting future outcomes from past records.",
        description="Split records chronologically so all test observations occur strictly after training observations.",
    ),
    # Assumptions & Balance (5)
    Stage3CatalogOption(
        id="ChiSquareSRM",
        label="Chi-Square Sample Ratio Mismatch Check",
        category="assumptions_and_balance",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="Every A/B experiment or randomized comparative study with treatment_or_group.",
        description="Test observed arm counts against expected allocation using Pearson chi-square goodness-of-fit.",
    ),
    Stage3CatalogOption(
        id="CovariateBalanceCheck",
        label="Pre-Treatment Covariate Balance Check",
        category="assumptions_and_balance",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="When treatment arms should be balanced across baseline covariates (e.g., device_type, prior metrics).",
        description="Compare baseline covariates across groups via chi-square or Mann-Whitney/standardized differences.",
    ),
    Stage3CatalogOption(
        id="ShapiroWilk",
        label="Shapiro-Wilk Normality Test",
        category="assumptions_and_balance",
        applicable_tasks=["hypothesis_testing", "regression", "eda"],
        when_to_use="Before trusting small-sample parametric t-tests or linear residual normality.",
        description="Test whether a continuous variable or residual sample departs significantly from normality.",
    ),
    Stage3CatalogOption(
        id="LeveneTest",
        label="Levene Homogeneity of Variance Test",
        category="assumptions_and_balance",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Comparing continuous metrics across two or more groups.",
        description="Test equality of group variances to justify Welch vs pooled-variance assumptions.",
    ),
    Stage3CatalogOption(
        id="VIFCheck",
        label="Variance Inflation Factor Check",
        category="assumptions_and_balance",
        applicable_tasks=["regression", "classification"],
        when_to_use="Stage 2 reports high_multicollinearity among linear/logistic predictors.",
        description="Quantify predictor collinearity inflation prior to interpreting linear model coefficients.",
    ),
    # Hypothesis Testing & Sensitivity (11)
    Stage3CatalogOption(
        id="TwoProportionZTest",
        label="Two-Proportion Z-Test",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="Comparing binary conversion/rate outcomes across two adequately sized arms.",
        description="Asymptotic z-test for difference between two independent binomial proportions.",
    ),
    Stage3CatalogOption(
        id="ChiSquareTest",
        label="Pearson Chi-Square Contingency Test",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Testing independence between categorical variables or 2+ categorical groups.",
        description="Chi-square test of independence across contingency table counts.",
    ),
    Stage3CatalogOption(
        id="FisherExactTest",
        label="Fisher Exact Test",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="2x2 binary comparisons with small counts or cross-check alongside TwoProportionZTest.",
        description="Exact hypergeometric p-value for 2x2 contingency tables.",
    ),
    Stage3CatalogOption(
        id="WelchTTest",
        label="Welch Two-Sample t-Test",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Comparing continuous means across two groups without assuming equal variances.",
        description="Unequal-variance t-test for difference in group means.",
    ),
    Stage3CatalogOption(
        id="MannWhitneyU",
        label="Mann-Whitney U Non-Parametric Test",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Skewed, zero-inflated, ordinal, or outlier-heavy group comparisons.",
        description="Rank-sum non-parametric test robust to non-normality and heavy tails.",
    ),
    Stage3CatalogOption(
        id="BootstrapCI",
        label="Bootstrap Confidence Interval",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "eda", "regression"],
        when_to_use="Estimating uncertainty for skewed means, ratios, or relative lifts; fix random_state=42.",
        description="Non-parametric percentile/BCa resampling confidence interval.",
    ),
    Stage3CatalogOption(
        id="PermutationTest",
        label="Exact / Monte-Carlo Permutation Test",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="Exact distribution-free sensitivity check on mean/median differences; fix random_state=42.",
        description="Randomly permute group labels to compute an empirical two-sided p-value.",
    ),
    Stage3CatalogOption(
        id="WinsorizedMeanSensitivity",
        label="Winsorized Mean Sensitivity Check",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Continuous outcomes with extreme whales/outliers (executed in Stage 5).",
        description="Re-evaluate group differences after capping upper/lower tails (e.g., 99th percentile).",
    ),
    Stage3CatalogOption(
        id="OutlierExclusionSensitivity",
        label="Outlier-Excluded Sensitivity Check",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "regression", "eda"],
        when_to_use="Verifying whether conclusions survive exclusion of IQR/quantile outliers (executed in Stage 5).",
        description="Compare primary results with and without extreme observations.",
    ),
    Stage3CatalogOption(
        id="LogTransformSensitivity",
        label="Log1p Transform Sensitivity Check",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing", "regression", "eda"],
        when_to_use="Positive heavily right-skewed or zero-inflated financial/duration outcomes (Stage 5).",
        description="Re-run group or regression tests on log1p-transformed positive scale.",
    ),
    Stage3CatalogOption(
        id="HolmBonferroni",
        label="Holm-Bonferroni Multiplicity Adjustment",
        category="hypothesis_and_sensitivity",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="Testing multiple primary/secondary outcomes or multiple subgroup hypotheses simultaneously.",
        description="Step-down family-wise error rate control across p-values.",
    ),
    # Supervised Modeling (8)
    Stage3CatalogOption(
        id="LogisticRegression",
        label="Logistic Regression Classifier",
        category="supervised_modeling",
        applicable_tasks=["classification"],
        when_to_use="Interpretable linear baseline for binary/multiclass classification (supports class_weight).",
        description="Regularized linear probability classifier with interpretable log-odds coefficients.",
    ),
    Stage3CatalogOption(
        id="RandomForestClassifier",
        label="Random Forest Classifier",
        category="supervised_modeling",
        applicable_tasks=["classification"],
        when_to_use="Non-linear tabular classification capturing interactions (random_state=42).",
        description="Bagged decision tree ensemble robust to monotonic feature transforms and outliers.",
    ),
    Stage3CatalogOption(
        id="GradientBoostingClassifier",
        label="Gradient Boosting Classifier",
        category="supervised_modeling",
        applicable_tasks=["classification"],
        when_to_use="High-accuracy non-linear tabular classification for small-to-medium datasets (n_rows < 10,000; random_state=42).",
        description="Stage-wise additive boosted tree classifier for structured tabular predictors.",
    ),
    Stage3CatalogOption(
        id="HistGradientBoostingClassifier",
        label="Histogram-Based Gradient Boosting Classifier",
        category="supervised_modeling",
        applicable_tasks=["classification"],
        when_to_use="Default boosted-tree classifier for medium-to-large tabular datasets (n_rows >= 10,000, matching scikit-learn's official threshold; random_state=42). Keep canonical 0-missing Stage 4 prep when comparing across model families.",
        description="LightGBM-inspired histogram-based gradient boosting classifier with fast binned splits and automatic early stopping above 10,000 rows.",
    ),
    Stage3CatalogOption(
        id="RidgeRegression",
        label="L2-Regularized Ridge Regression",
        category="supervised_modeling",
        applicable_tasks=["regression"],
        when_to_use="Interpretable linear regression, especially with multicollinearity across scaled features.",
        description="OLS regression with L2 penalty shrinking correlated coefficients stably.",
    ),
    Stage3CatalogOption(
        id="RandomForestRegressor",
        label="Random Forest Regressor",
        category="supervised_modeling",
        applicable_tasks=["regression"],
        when_to_use="Non-linear tabular regression benchmark resilient to skewness (random_state=42).",
        description="Tree ensemble regressor predicting continuous outcomes without linearity assumptions.",
    ),
    Stage3CatalogOption(
        id="HistGradientBoostingRegressor",
        label="Histogram-Based Gradient Boosting Regressor",
        category="supervised_modeling",
        applicable_tasks=["regression"],
        when_to_use="Default non-linear boosted-tree regressor alongside RidgeRegression and RandomForestRegressor (random_state=42; scales efficiently for n_rows >= 10,000).",
        description="LightGBM-inspired histogram-based gradient boosting regressor for structured tabular prediction.",
    ),
    Stage3CatalogOption(
        id="PermutationImportance",
        label="Held-Out Permutation Feature Importance",
        category="supervised_modeling",
        applicable_tasks=["classification", "regression"],
        when_to_use="Stage 1 includes feature_importance_ranking (computed on held-out/CV fold, random_state=42).",
        description="Model-agnostic importance measuring metric drop when each predictor is randomly shuffled.",
    ),
    # Clustering & EDA (5)
    Stage3CatalogOption(
        id="DescriptiveSummaryStats",
        label="Stratified Descriptive Summary & Association Stats",
        category="clustering_and_eda",
        applicable_tasks=["eda", "clustering", "hypothesis_testing"],
        when_to_use="Computing subgroup tables, medians/IQRs, Spearman/Pearson correlations in EDA or profiling.",
        description="Structured descriptive distributions and non-causal bivariate summaries.",
    ),
    Stage3CatalogOption(
        id="KMeans",
        label="K-Means Centroid Clustering",
        category="clustering_and_eda",
        applicable_tasks=["clustering"],
        when_to_use="Partitioning scaled numeric entities into compact spherical segments (random_state=42).",
        description="Centroid-based clustering partitioning observations into k convex segments.",
    ),
    Stage3CatalogOption(
        id="HierarchicalClustering",
        label="Agglomerative Hierarchical Clustering",
        category="clustering_and_eda",
        applicable_tasks=["clustering"],
        when_to_use="Comparing cluster structure across linkage methods or validating KMeans partitions.",
        description="Bottom-up hierarchical clustering (e.g., Ward linkage) without random centroid initialization.",
    ),
    Stage3CatalogOption(
        id="SilhouetteAnalysis",
        label="Internal Validity & K-Selection Analysis",
        category="clustering_and_eda",
        applicable_tasks=["clustering"],
        when_to_use="Selecting optimal cluster count k and evaluating segment cohesion/separation.",
        description="Evaluate Silhouette, Davies-Bouldin, and Calinski-Harabasz scores across candidate k values.",
    ),
    Stage3CatalogOption(
        id="PCA",
        label="Principal Component Analysis",
        category="clustering_and_eda",
        applicable_tasks=["clustering", "eda", "regression"],
        when_to_use="Inspecting collinearity structure or orthogonal variance directions in scaled features.",
        description="Linear orthogonal projection summarizing explained variance across principal components.",
    ),
    # Extension (1)
    Stage3CatalogOption(
        id="other",
        label="Custom Method Extension",
        category="extension",
        applicable_tasks=["all"],
        when_to_use="Only when no fixed Stage 3 method fits (e.g., CoxPH, LightGBM, DBSCAN); requires justification.",
        description="Specialized method documented in custom_methods or custom_method_name with justification.",
    ),
]

EVALUATION_METRICS: list[Stage3CatalogOption] = [
    Stage3CatalogOption(
        id="roc_auc",
        label="ROC-AUC",
        category="classification",
        applicable_tasks=["classification"],
        when_to_use="Threshold-independent discrimination on binary classification.",
        description="Area under the Receiver Operating Characteristic curve.",
    ),
    Stage3CatalogOption(
        id="pr_auc",
        label="PR-AUC (Average Precision)",
        category="classification",
        applicable_tasks=["classification"],
        when_to_use="Essential when target_imbalance makes ROC-AUC overly optimistic.",
        description="Area under the Precision-Recall curve.",
    ),
    Stage3CatalogOption(
        id="f1_score",
        label="F1 Score",
        category="classification",
        applicable_tasks=["classification"],
        when_to_use="Balancing precision and recall at decision threshold, especially under class imbalance.",
        description="Harmonic mean of precision and recall.",
    ),
    Stage3CatalogOption(
        id="precision",
        label="Precision",
        category="classification",
        applicable_tasks=["classification"],
        when_to_use="When false positives are costly.",
        description="Fraction of predicted positives that are truly positive.",
    ),
    Stage3CatalogOption(
        id="recall",
        label="Recall (Sensitivity)",
        category="classification",
        applicable_tasks=["classification"],
        when_to_use="When missing positive cases (e.g., churn/fraud) is costly.",
        description="Fraction of actual positives correctly identified.",
    ),
    Stage3CatalogOption(
        id="accuracy",
        label="Classification Accuracy",
        category="classification",
        applicable_tasks=["classification"],
        when_to_use="Balanced classification only (never use alone under target_imbalance).",
        description="Overall proportion of correct class predictions.",
    ),
    Stage3CatalogOption(
        id="rmse",
        label="Root Mean Squared Error",
        category="regression",
        applicable_tasks=["regression"],
        when_to_use="Standard regression metric emphasizing larger prediction errors.",
        description="Square root of mean squared prediction residuals.",
    ),
    Stage3CatalogOption(
        id="mae",
        label="Mean Absolute Error",
        category="regression",
        applicable_tasks=["regression"],
        when_to_use="Robust regression error metric when targets have heavy tails or outliers.",
        description="Average absolute residual magnitude on target scale.",
    ),
    Stage3CatalogOption(
        id="r2",
        label="Coefficient of Determination (R^2)",
        category="regression",
        applicable_tasks=["regression"],
        when_to_use="Quantifying variance explained on held-out test split.",
        description="Proportion of target variance explained by predictions.",
    ),
    Stage3CatalogOption(
        id="p_value",
        label="Hypothesis Test p-Value",
        category="hypothesis_testing",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="All formal statistical hypothesis and SRM/balance checks.",
        description="Probability of observing a test statistic at least as extreme under the null hypothesis.",
    ),
    Stage3CatalogOption(
        id="effect_size_abs",
        label="Absolute Effect Size / Difference",
        category="hypothesis_testing",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Quantifying practical magnitude (e.g., pp conversion difference or mean delta).",
        description="Raw difference in rates, means, or medians between treatment and control.",
    ),
    Stage3CatalogOption(
        id="effect_size_rel",
        label="Relative Lift (%)",
        category="hypothesis_testing",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="Reporting percentage change relative to baseline control group.",
        description="Proportional uplift ((treatment - control) / control).",
    ),
    Stage3CatalogOption(
        id="confidence_interval",
        label="95% Confidence Interval",
        category="hypothesis_testing",
        applicable_tasks=["hypothesis_testing", "regression", "eda"],
        when_to_use="Pairing point estimates of lifts or parameters with uncertainty bounds.",
        description="Lower and upper uncertainty bounds around estimated effect.",
    ),
    Stage3CatalogOption(
        id="silhouette_score",
        label="Mean Silhouette Score",
        category="clustering",
        applicable_tasks=["clustering"],
        when_to_use="Primary cluster separation and cohesion score for selecting k.",
        description="Mean silhouette coefficient in [-1, 1] measuring intra-cluster cohesion vs separation.",
    ),
    Stage3CatalogOption(
        id="davies_bouldin",
        label="Davies-Bouldin Index",
        category="clustering",
        applicable_tasks=["clustering"],
        when_to_use="Secondary clustering validity index (lower indicates better separation).",
        description="Average similarity ratio between each cluster and its most similar neighbor.",
    ),
    Stage3CatalogOption(
        id="calinski_harabasz",
        label="Calinski-Harabasz Score",
        category="clustering",
        applicable_tasks=["clustering"],
        when_to_use="Variance-ratio criterion for evaluating convex cluster compactness (higher is better).",
        description="Ratio of between-cluster dispersion to within-cluster dispersion.",
    ),
    Stage3CatalogOption(
        id="bootstrap_ari",
        label="Bootstrap Adjusted Rand Index Stability",
        category="clustering",
        applicable_tasks=["clustering"],
        when_to_use="Validating cluster stability across bootstrap resamples or random seeds.",
        description="Mean pairwise ARI measuring reproducibility of cluster assignments.",
    ),
    Stage3CatalogOption(
        id="other",
        label="Custom Metric Extension",
        category="extension",
        applicable_tasks=["all"],
        when_to_use="Only when domain-specific metrics (e.g., Brier score, NDCG, C-index) are needed.",
        description="Custom evaluation metrics listed in custom_metrics.",
    ),
]

SPLIT_STRATEGIES: list[Stage3CatalogOption] = [
    Stage3CatalogOption(
        id="stratified_train_test_cv",
        label="Stratified Train/Test Split + Train CV",
        category="supervised",
        applicable_tasks=["classification"],
        when_to_use="Supervised classification (especially with imbalanced binary/multiclass targets).",
        description="Hold out a stratified test split first, then tune/validate with StratifiedKFold on train only.",
    ),
    Stage3CatalogOption(
        id="random_train_test_cv",
        label="Random Train/Test Split + Train CV",
        category="supervised",
        applicable_tasks=["regression", "classification"],
        when_to_use="Non-temporal regression or balanced classification.",
        description="Hold out a random test split (random_state=42) and run KFold CV on train only.",
    ),
    Stage3CatalogOption(
        id="time_based_split",
        label="Chronological Time-Based Split",
        category="supervised",
        applicable_tasks=["classification", "regression", "hypothesis_testing"],
        when_to_use="Datasets with time_index where future records must not leak into training.",
        description="Partition train before cutoff timestamp and test strictly after cutoff.",
    ),
    Stage3CatalogOption(
        id="group_kfold",
        label="Group-Aware Split / GroupKFold",
        category="supervised",
        applicable_tasks=["classification", "regression"],
        when_to_use="Repeated observations per entity (user/account) that must never span train and test.",
        description="Group-disjoint train/test and cross-validation splitting.",
    ),
    Stage3CatalogOption(
        id="full_sample_inference",
        label="Full-Sample Observational / Experimental Inference",
        category="inference_eda",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="A/B testing or exploratory EDA without out-of-sample prediction models.",
        description="Analyze full cleaned dataset while documenting subgroup and randomization balance.",
    ),
    Stage3CatalogOption(
        id="full_sample_with_bootstrap",
        label="Full-Sample Fit + Bootstrap Stability Resampling",
        category="unsupervised",
        applicable_tasks=["clustering", "eda", "hypothesis_testing"],
        when_to_use="Clustering or unsupervised structure discovery requiring stability validation.",
        description="Fit clustering on cleaned scaled data and quantify ARI stability over bootstrap resamples.",
    ),
    Stage3CatalogOption(
        id="other",
        label="Custom Split Strategy Extension",
        category="extension",
        applicable_tasks=["all"],
        when_to_use="Only when a specialized validation scheme is required; requires split_strategy_justification.",
        description="Custom splitting or validation protocol documented in split_strategy_justification.",
    ),
]

ASSUMPTION_TYPES: list[Stage3CatalogOption] = [
    Stage3CatalogOption(
        id="sample_ratio_mismatch",
        label="Randomization Sample Ratio Mismatch (SRM)",
        category="experimental",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="A/B experiments and randomized group studies.",
        description="Check observed vs expected treatment allocation via chi-square goodness-of-fit.",
    ),
    Stage3CatalogOption(
        id="covariate_balance",
        label="Pre-Treatment Covariate Balance",
        category="experimental",
        applicable_tasks=["hypothesis_testing", "eda"],
        when_to_use="Checking whether baseline covariates are evenly distributed across arms.",
        description="Verify baseline covariates do not confound treatment assignment.",
    ),
    Stage3CatalogOption(
        id="normality",
        label="Distribution / Residual Normality",
        category="parametric",
        applicable_tasks=["hypothesis_testing", "regression", "eda"],
        when_to_use="Parametric mean tests or OLS regression inference.",
        description="Assess normality (ShapiroWilk, skewness) with non-parametric fallback if violated.",
    ),
    Stage3CatalogOption(
        id="homogeneity_of_variance",
        label="Homogeneity of Variance",
        category="parametric",
        applicable_tasks=["hypothesis_testing"],
        when_to_use="Multi-group continuous outcome comparisons.",
        description="Check variance equality (LeveneTest) with Welch/rank-based fallback.",
    ),
    Stage3CatalogOption(
        id="no_target_leakage",
        label="Zero Target & Train/Test Leakage",
        category="integrity",
        applicable_tasks=["classification", "regression", "hypothesis_testing", "eda"],
        when_to_use="All predictive tasks or datasets with Stage 2 suspected_leakage warnings.",
        description="Confirm post-outcome variables are dropped and prep transformers fit strictly on train.",
    ),
    Stage3CatalogOption(
        id="multicollinearity",
        label="Low Predictor Multicollinearity",
        category="modeling",
        applicable_tasks=["regression", "classification", "clustering"],
        when_to_use="Stage 2 detects HIGH_MULTICOLLINEARITY or using linear/distance models.",
        description="Check VIF/correlation structure and fall back to Ridge or feature selection.",
    ),
    Stage3CatalogOption(
        id="class_imbalance",
        label="Target Class Balance Sufficiency",
        category="modeling",
        applicable_tasks=["classification"],
        when_to_use="Classification targets with minority class imbalance.",
        description="Use stratified splits, class weights, and PR-AUC/F1 metrics.",
    ),
    Stage3CatalogOption(
        id="feature_scale_uniformity",
        label="Comparable Feature Scales",
        category="modeling",
        applicable_tasks=["clustering", "regression", "classification"],
        when_to_use="Stage 2 reports SCALE_DISPARITY before KMeans, PCA, or regularized linear fits.",
        description="Apply StandardScaler or RobustScaler to prevent large-scale columns from dominating.",
    ),
    Stage3CatalogOption(
        id="cluster_stability",
        label="Cluster Assignment Stability",
        category="unsupervised",
        applicable_tasks=["clustering"],
        when_to_use="All clustering tasks to ensure segments are not seed/sample artifacts.",
        description="Validate cluster reproducibility via bootstrap_ari and alternative linkage check.",
    ),
    Stage3CatalogOption(
        id="other",
        label="Custom Assumption Extension",
        category="extension",
        applicable_tasks=["all"],
        when_to_use="Only when domain-specific assumptions (e.g., proportional hazards, stationarity) apply.",
        description="Custom assumption check documented with justification.",
    ),
]


def _filter_by_task(
    options: list[Stage3CatalogOption], task_type: str | None
) -> list[Stage3CatalogOption]:
    if task_type is None or task_type in {"mixed", "other"}:
        return list(options)
    return [
        o for o in options if "all" in o.applicable_tasks or task_type in o.applicable_tasks
    ]


def get_stage3_catalog_dict(task_type: str | None = None) -> dict[str, Any]:
    """Return the Stage 3 semi-open catalog (optionally filtered by task_type) as JSON-ready dict."""
    return {
        "stage": 3,
        "catalog_version": STAGE3_CATALOG_VERSION,
        "filtered_task_type": task_type,
        "decision_playbook": STAGE3_DECISION_PLAYBOOK,
        "catalogs": {
            "methods": [o.model_dump() for o in _filter_by_task(METHODS, task_type)],
            "evaluation_metrics": [
                o.model_dump() for o in _filter_by_task(EVALUATION_METRICS, task_type)
            ],
            "split_strategies": [
                o.model_dump() for o in _filter_by_task(SPLIT_STRATEGIES, task_type)
            ],
            "assumption_types": [
                o.model_dump() for o in _filter_by_task(ASSUMPTION_TYPES, task_type)
            ],
        },
    }


def format_stage3_catalog_markdown(task_type: str | None = None) -> str:
    """Format Stage 3 decision playbook and catalog options as readable Markdown."""
    sections: list[tuple[str, list[Stage3CatalogOption]]] = [
        ("1. Atomic Methods (`selected_methods` / `steps[*].method`)", _filter_by_task(METHODS, task_type)),
        ("2. Evaluation Metrics (`evaluation_metrics`)", _filter_by_task(EVALUATION_METRICS, task_type)),
        ("3. Split & Validation Strategies (`split_strategy`)", _filter_by_task(SPLIT_STRATEGIES, task_type)),
        ("4. Assumption Categories (`assumptions_to_check[*].assumption_type`)", _filter_by_task(ASSUMPTION_TYPES, task_type)),
    ]
    filter_suffix = f" [filtered for task_type={task_type}]" if task_type else ""
    lines: list[str] = [
        f"# Stage 3 Semi-Open Catalog (v{STAGE3_CATALOG_VERSION}){filter_suffix}",
        "",
        "## Decision Playbook (Default Stage 1 + Stage 2 -> Stage 3 Mappings)",
        "",
    ]
    lines.extend(STAGE3_DECISION_PLAYBOOK)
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
