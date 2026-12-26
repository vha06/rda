# RDA Schemas & Canonical Naming Conventions

Reference sheet for the `/rda` skill. Every JSON artifact submitted to `rda` uses strict Pydantic validation (`extra="forbid"`). Do not invent unlisted fields or enum values.

---

## 1. Exact Artifact Schemas & Allowed Enums

### Stage 1: `TaskSpec` (`rda describe-stage --stage 1` → `rda submit-task-spec`) — Catalog `v1.0`
- **Core Fields:**
  - `catalog_version`: `"1.0"` (auto-populated)
  - `objective` (`str`, required)
  - `task_type`: `"classification" | "regression" | "hypothesis_testing" | "clustering" | "eda" | "mixed" | "other"`
  - `task_type_justification` (`str | null` — **required** when `task_type="other"`)
  - `secondary_tasks`: `list[TaskType]` (optional; prefer primary `task_type` + `secondary_tasks` over `mixed`)
  - `inference_goal`: `"descriptive" | "associative_exploratory" | "comparative_statistical" | "predictive_modeling" | "segmentation_discovery" | "other"`
  - `inference_goal_justification` (`str | null` — **required** when `inference_goal="other"`)
  - `column_roles`: `list[{ "column": str, "role": ColumnRole, "justification": str | null }]` — **must partition every column in `00_raw_schema.json` with no duplicates**:
    - Allowed `role`: `"primary_outcome" | "secondary_outcome" | "treatment_or_group" | "predictor_or_covariate" | "identifier" | "time_index" | "excluded_or_suspected_leakage" | "other"`
    - `justification` is **required** when `role="other"`.
    - `StageGatekeeper` auto-derives `target_column`, `feature_columns`, `group_columns`, `id_columns` from `column_roles` if omitted.
  - `required_deliverables`: list of `"data_quality_audit" | "assumption_verification" | "randomization_srm_check" | "primary_effect_estimation" | "statistical_significance_test" | "sensitivity_robustness_check" | "heldout_test_evaluation" | "feature_importance_ranking" | "cluster_stability_validation" | "subgroup_analysis" | "other"`
  - `custom_deliverables`: `list[str]` (**required** if `"other"` is in `required_deliverables`)
  - `methodological_constraints`: list of `"prevent_target_leakage" | "exclude_identifiers" | "check_statistical_assumptions" | "handle_class_imbalance" | "require_sensitivity_analysis" | "fix_random_seed" | "no_causal_claim_without_experiment" | "other"`
  - `custom_constraints`: `list[str]` (**required** if `"other"` is in `methodological_constraints`)
  - `initial_hypotheses` (`list[str]`), `business_constraints` (`list[str]`), `completion_criteria` (`list[str]`), `rationale` (`str | null`)
- **Tie-Breaker & Role Rules:**
  - Predict a label + explore drivers → `task_type="classification"`, `secondary_tasks=["eda"]`.
  - Experimental A/B comparison across conversion & revenue → `task_type="hypothesis_testing"`, `converted` as `primary_outcome`, `revenue_usd` as `secondary_outcome`, `variant` as `treatment_or_group` (never put `revenue_usd` or `variant` into `predictor_or_covariate`).
  - Put IDs (`*_id`, `id`) only in `identifier`, never in `predictor_or_covariate`.

### Stage 2: `DataProfileInput` (`rda describe-stage --stage 2` → `rda submit-profile`)
- **Fields (Semi-Open Catalog `v1.0`):**
  - `catalog_version`: `"1.0"` (defaults to `STAGE2_CATALOG_VERSION`)
  - `profiling_mode`: `"standardized_tool" | "ad_hoc_sandbox" | "hybrid"` (default `"standardized_tool"`)
  - `semantic_annotations`: list of `{ "column": str, "semantic_role": ..., "justification": str | null, "notes": str }` (covering every raw column without duplicates)
    - Allowed `semantic_role`: `"id" | "target" | "continuous_feature" | "categorical_feature" | "ordinal_feature" | "datetime" | "potential_leakage" | "drop_candidate" | "other"` (`justification` **required** if `"other"`)
  - `structured_anomalies`: list of `{ "column": str | null, "anomaly_type": ..., "severity": "info" | "warning" | "high", "recommended_action": ..., "description": str, "justification": str | null }`
    - Allowed `anomaly_type`: `"missing_values" | "duplicate_rows" | "constant_or_near_constant" | "skewness" | "outliers" | "zero_inflation" | "suspected_leakage" | "high_multicollinearity" | "scale_disparity" | "group_imbalance_srm" | "target_imbalance" | "type_or_format_mismatch" | "other"` (`justification` **required** if `"other"`)
    - Allowed `recommended_action`: `"drop_column" | "drop_duplicates" | "impute" | "log_or_power_transform" | "winsorize_or_clip" | "robust_or_nonparametric" | "scale_features" | "encode_categorical" | "flag_leakage_exclude" | "reconcile_srm_or_reweight" | "stratify_or_rebalance" | "keep_and_document" | "block_and_escalate" | "other"` (`justification` **required** if `"other"`)
  - `identified_anomalies`: `list[str]` (optional legacy summary strings)
  - `readiness_status`: `"ready" | "ready_with_cleaning" | "blocked"` (`"blocked"` hard-stops `submit-plan`)
  - `readiness_summary`: `str` (required)

### Stage 3: `AnalysisPlan` & `ReplanTrigger` (`rda describe-stage --stage 3 --run <run_id>` → `rda submit-plan` / `rda replan`)
- **`AnalysisPlan` fields (Semi-Open Catalog `v1.1`):**
  - `catalog_version`: `"1.1"` (defaults to `STAGE3_CATALOG_VERSION`)
  - `strategy_summary` (`str`, required)
  - `steps` (`list[PlanStep]`, **required, `min_length=1`**):
    - `step_id` (`str`), `stage_target` (`"stage4_prep" | "stage5_execution"`), `description` (`str`), `method` (`MethodId` or `"other"`), `custom_method_name` (`str | null`, **required** if `method="other"`), `justification` (`str | null`, **required** if `method="other"`), `parameters` (`dict` — include `"random_state": 42` for stochastic methods), `depends_on` (`list[str]`) — must form an acyclic DAG and `stage4_prep` steps cannot depend on `stage5_execution` steps.
  - `preprocessing_ops`: `list[RecommendedAction]` (reuses Stage 2 action IDs, e.g. `"drop_duplicates"`, `"flag_leakage_exclude"`, `"scale_features"`)
  - `preprocessing_decisions` (`dict[str, Any]` — detailed column-level parameters)
  - `selected_methods` (`list[MethodId]`, **required, `min_length=1`**) & `custom_methods` (`list[str]`, **required** if `"other"` in `selected_methods`)
  - `evaluation_metrics` (`list[EvaluationMetricId]`) & `custom_metrics` (`list[str]`, **required** if `"other"` in `evaluation_metrics`)
  - `assumptions_to_check` (`list[{ "assumption_type": AssumptionTypeId | null, "assumption": str, "check_method": str, "fallback_strategy": str, "justification": str | null }]`, `justification` **required** if `assumption_type="other"`)
  - `split_strategy` (`SplitStrategyId | null` — mandatory for `classification`/`regression`; `"other"` requires `split_strategy_justification`) & `split_details` (`str | null`)
- **`ReplanTrigger` fields (for `rda replan --trigger ...`):**
  - `source_stage`: `"stage4_prep" | "stage5_execution"`
  - `reason_category`: `"assumption_violation" | "data_insufficiency" | "model_non_convergence" | "methodological_issue" | "other"`
  - `evidence_summary`: `str`

```json
{
  "source_stage": "stage5_execution",
  "reason_category": "assumption_violation",
  "evidence_summary": "Shapiro-Wilk and Levene checks failed due to extreme control outliers; elevating non-parametric and winsorized tests."
}
```

### Stage 6: `FinalReport` (`rda describe-stage --stage 6` → `rda submit-report`)
- **Fields (Semi-Open Catalog `v1.0`):**
  - `catalog_version`: `"1.0"` (defaults to `STAGE6_CATALOG_VERSION`)
  - `title` (`str`), `overall_verdict`: `"supported" | "partially_supported" | "not_supported" | "inconclusive" | "other"`, `overall_verdict_justification` (`str | null` — **required** if `"other"`)
  - `executive_summary` (`str`), `methodology_summary` (`str`)
  - `claims` (`list[AnalyticalClaim]`, **required, `min_length=1`**):
    - `claim_id`, `statement`, `claim_type` (`"primary_finding" | "secondary_finding" | "assumption_and_quality" | "sensitivity_check" | "subgroup_finding" | "other"`), `support_level` (`"strong_support" | "moderate_or_tentative" | "no_significant_effect" | "inconclusive_or_conflicting" | "refuted" | "other"`), `effect_direction` (`"positive" | "negative" | "neutral_or_none" | "not_applicable"`), `confidence_level` (`"high" | "medium" | "low"`), `evidence_keys` (`list[str]`), `cited_values` (`dict[str, Any]` — checked for numerical fidelity against Stage 5 `metrics_ledger`), `confidence_note`, `justification` (**required** if `claim_type="other"` or `support_level="other"`)
  - `limitations` (`list[str]`), `recommendations` (`list[str]`)
- **Conclusion Tagging Tie-Breakers (`rda describe-stage --stage 6`):**
  - `primary_finding`: best-model discrimination/fit, optimal `k`, or primary A/B outcome (`effect_direction="not_applicable"` for ROC-AUC/PR-AUC/F1/RMSE/R^2/Silhouette; signed only for directional effects).
  - `secondary_finding`: feature-importance rankings (`not_applicable` for unsigned permutation importance) and secondary outcomes.
  - `subgroup_finding`: subgroup rate/risk comparisons (`positive` = higher, `negative` = lower).
  - `sensitivity_check`: outlier-exclusion, winsorization, borderline-feature ablation, alternative-scaler checks (`not_applicable`).
  - `assumption_and_quality`: VIF, SRM, target-leakage, normality, or scale-uniformity checks (`not_applicable`).

---

## 2. Canonical Naming Conventions (Anti-Drift Guidelines)

### A. Atomic Method Names in `selected_methods` & `steps[*].method` (Stage 3 Catalog v1.1)
Use **one atomic canonical method ID per entry** (run `rda describe-stage --stage 3 --run <run_id>` for filtered options; never concatenate methods with `_and_` or `And`):
- **Prep & Split:** `DeduplicateRows`, `DropIdAndLeakage`, `NormalizeCategories`, `SimpleImputer`, `StandardScaler`, `RobustScaler`, `OneHotEncoder`, `StratifiedTrainTestSplit`, `RandomTrainTestSplit`, `TimeBasedSplit`
- **Assumptions & Balance:** `ChiSquareSRM`, `CovariateBalanceCheck`, `ShapiroWilk`, `LeveneTest`, `VIFCheck`
- **Hypothesis Testing & Sensitivity:** `TwoProportionZTest`, `ChiSquareTest`, `FisherExactTest`, `WelchTTest`, `MannWhitneyU`, `BootstrapCI`, `PermutationTest`, `WinsorizedMeanSensitivity`, `OutlierExclusionSensitivity`, `LogTransformSensitivity`, `HolmBonferroni`
- **Supervised Modeling:** `LogisticRegression`, `RandomForestClassifier`, `GradientBoostingClassifier` (`n_rows < 10,000`), `HistGradientBoostingClassifier` (`n_rows >= 10,000`), `RidgeRegression`, `RandomForestRegressor`, `HistGradientBoostingRegressor`, `PermutationImportance`
- **Clustering & EDA:** `DescriptiveSummaryStats`, `KMeans`, `HierarchicalClustering`, `SilhouetteAnalysis`, `PCA`
- **Custom Extension:** `other` (with `custom_methods` / `custom_method_name` + `justification`)

- **Canonical `step_id` Naming (`03_plan_v{k}.json`):**
  - Use `s4_<method_snake>` for `stage4_prep` and `s5_<method_snake>` for `stage5_execution` (e.g., `s4_deduplicate_rows`, `s4_collapse_rare_categories`, `s5_vif_check`, `s5_hist_gradient_boosting`, `s5_permutation_importance`).

### B. Stage 4 Deterministic Helpers (`rda.runtime`) & Stage 4/5 Boundary
- **Deterministic `rda.runtime` Stage 4 Helpers (auto-log to `prepared_data/prep_steps.json`):**
  - Cleaning & exclusions: `deduplicate_rows(df, subset=None)`, `drop_columns(df, columns, op="drop_column" | "flag_leakage_exclude")`, `normalize_string_columns(df, columns, case="lower")`
  - Splitting (`random_state=42`): `stratified_train_test_split(df, target_col, test_size=0.2, random_state=42)`, `random_train_test_split(df, test_size=0.2, random_state=42)` → returns `(train_df, test_df, split_meta)`
  - Train-only transforms (zero leakage): `fit_impute_train_test(train_df, test_df, num_cols=..., cat_cols=..., numeric_strategy="median")`, `fit_scale_train_test(train_df, test_df, num_cols, method="standard" | "robust")`, `fit_collapse_rare_categories_train_test(train_df, test_df, cat_cols, top_k=15, other_label="other")`, `fit_encode_onehot_train_test(train_df, test_df, cat_cols)`
  - Custom logging (`PrepOpId`): `record_prep_step(op, columns=..., details=..., justification=...)` where `op` is `"drop_duplicates" | "drop_column" | "flag_leakage_exclude" | "normalize_strings" | "impute" | "scale_features" | "collapse_rare_categories" | "encode_categorical" | "log_or_power_transform" | "winsorize_or_clip" | "train_test_split" | "other"` (`justification` **required** if `op="other"`).
- **Stage 4 vs. Stage 5 Responsibility Boundary:**
  - **Stage 4 (`prep.py`):** Perform canonical record cleaning, drop `id` and `potential_leakage` columns, and split `train`/`test` **before** any parameter-fitting transform (`imputer`, `scaler`, `encoder`).
  - **Stage 5 (`analysis.py`):** Keep experimental sensitivity transforms (winsorization caps, `log1p`, top-k / IQR outlier exclusions) inside Stage 5 analysis code rather than bloating `prepared_data/` with multiple derivative columns.

### C. Stage 5 Deterministic Analysis Helpers & Canonical Metric Keys
- **Deterministic `rda.runtime` Stage 5 Helpers (auto-record canonical metrics + assumption checks):**
  - **Assumption logging:** `record_assumption_check(assumption_type, status="passed"|"failed"|"inconclusive", method=..., statistic=..., p_value=..., fallback_triggered=..., step_id=..., notes="", justification=...)` (`justification` **required** when `assumption_type="other"`).
  - **Hypothesis Testing:** `run_srm_check(df, group_col, ...)`, `run_binary_ab_tests(df, group_col, outcome_col, control_label, treatment_label, step_id=...)`, `run_continuous_ab_tests(df, group_col, outcome_col, control_label, treatment_label, n_boot=1000, winsor_quantile=0.99, random_state=42, step_id=...)`
  - **Supervised & Diagnostics:** `build_baseline_estimator(method_id, task="classification"|"regression", class_weight=None, random_state=42)`, `run_vif_check(df, columns=None, threshold=10.0, step_id=...)`, `evaluate_binary_classifier(model, X_train, y_train, X_test, y_test, model_name, cv=5, random_state=42, step_id=...)`, `evaluate_regressor(model, X_train, y_train, X_test, y_test, model_name, cv=5, random_state=42, step_id=...)`, `run_permutation_importance(model, X, y, scoring="roc_auc", n_repeats=10, top_k=3, random_state=42, step_id=...)`, `canonicalize_model_name(model_name)`
  - **Clustering:** `evaluate_kmeans_clustering(X, k_range=(2,3,4,5,6), n_bootstrap=10, random_state=42, step_id=...)`
- **Canonical `<model>` Prefixes (auto-enforced by `canonicalize_model_name`):**
  - Use full canonical `snake_case` model prefixes instead of abbreviations: `logistic_regression`, `random_forest`, `gradient_boosting`, `hist_gradient_boosting`, `ridge`, `linear_regression`, `decision_tree`, `extra_trees`, `xgboost`, `lightgbm`, `catboost` (aliases like `logreg`, `rf`, `gb`, `LogisticRegression` automatically normalize to these canonical prefixes; assign `best_model_name = canonicalize_model_name(...)`).
- **Canonical Metric Keys (`metrics_ledger.json`, `snake_case`, 10–35 keys; put detailed tables in `record_table`):**
  - **Sample counts:** `n_total`, `n_control`, `n_treatment`, `train_rows`, `test_rows`
  - **Randomization / SRM:** `srm_chi2_stat`, `srm_chi2_p_value`
  - **Hypothesis Testing:** `<outcome>_<group>_rate` / `<outcome>_<group>_mean`, `<outcome>_abs_diff`, `<outcome>_rel_lift`, `<outcome>_z_p_value`, `<outcome>_fisher_p_value`, `<outcome>_welch_p_value`, `<outcome>_mwu_p_value`, `<outcome>_boot_ci_low`, `<outcome>_boot_ci_high`, `<outcome>_winsor99_welch_p_value`
  - **Classification / Regression:** `best_model_name`, `<model>_cv_roc_auc_mean`, `<model>_test_roc_auc`, `<model>_test_pr_auc`, `<model>_test_f1`, `<model>_test_precision`, `<model>_test_recall`, `<model>_cv_rmse_mean`, `<model>_test_rmse`, `<model>_test_mae`, `<model>_test_r2`
  - **Diagnostics & Sensitivity:** `max_vif`, `top1_feature_name`, `top1_perm_importance`, `top2_feature_name`, `top2_perm_importance`, `top3_feature_name`, `top3_perm_importance`, `sens_<scenario>_<metric>` (e.g., `sens_no_outliers_test_roc_auc`)
  - **Clustering:** `optimal_k`, `silhouette_score`, `davies_bouldin_score`, `calinski_harabasz_score`, `bootstrap_ari_mean`
