# RDA Schemas & Canonical Naming Conventions

Reference sheet for the `/rda` skill. Every JSON artifact submitted to `rda` uses strict Pydantic validation (`extra="forbid"`). Do not invent unlisted fields or enum values.

---

## 1. Exact Artifact Schemas & Allowed Enums

### Stage 1: `TaskSpec` (`rda submit-task-spec`)
- **Fields:**
  - `objective` (`str`, required)
  - `task_type` (`"eda" | "hypothesis_testing" | "clustering" | "classification" | "regression" | "mixed"`, required)
  - `target_column` (`str | null`, optional — must exist in `00_raw_schema.json`)
  - `feature_columns` (`list[str]`, optional)
  - `group_columns` (`list[str]`, optional — treatment/segment/cohort columns)
  - `id_columns` (`list[str]`, optional — identifier columns excluded from modeling)
  - `initial_hypotheses` (`list[str]`, optional)
  - `business_constraints` (`list[str]`, optional)
  - `completion_criteria` (`list[str]`, **required, `min_length=1`**)
- **Column-Role Disambiguation Rules:**
  - Put identifiers (`*_id`, `id`) **only** in `id_columns`, never in `feature_columns`.
  - Put experimental arm / cohort assignment columns (e.g., `variant`) in `group_columns`, not `feature_columns`.
  - Do **not** put secondary outcomes (e.g., `revenue_usd` when `target_column="converted"`) into `feature_columns`; document secondary outcomes in `objective` / `initial_hypotheses` / `completion_criteria`.

### Stage 2: `DataProfileInput` (`rda submit-profile`)
- **Fields:**
  - `profiling_mode`: `"standardized_tool" | "ad_hoc_sandbox" | "hybrid"` (default `"standardized_tool"`)
  - `semantic_annotations`: list of `{ "column": str, "semantic_role": ..., "notes": str }`
    - Allowed `semantic_role`: `"id" | "target" | "continuous_feature" | "categorical_feature" | "ordinal_feature" | "datetime" | "potential_leakage" | "drop_candidate" | "other"`
  - `identified_anomalies`: `list[str]`
  - `readiness_status`: `"ready" | "ready_with_cleaning" | "blocked"`
  - `readiness_summary`: `str` (required)

### Stage 3: `AnalysisPlan` & `ReplanTrigger` (`rda submit-plan` / `rda replan`)
- **`AnalysisPlan` fields:**
  - `strategy_summary` (`str`, required)
  - `steps` (`list[PlanStep]`, **required, `min_length=1`**):
    - `step_id` (`str`), `stage_target` (`"stage4_prep" | "stage5_execution"`), `description` (`str`), `method` (`str`), `parameters` (`dict`), `depends_on` (`list[str]`) — must form an acyclic DAG.
  - `preprocessing_decisions` (`dict[str, Any]`)
  - `selected_methods` (`list[str]`, **required, `min_length=1`**)
  - `evaluation_metrics` (`list[str]`)
  - `assumptions_to_check` (`list[{ "assumption": str, "check_method": str, "fallback_strategy": str }]`)
  - `split_strategy` (`str | null` — mandatory for `classification`/`regression`)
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

### Stage 6: `FinalReport` (`rda submit-report`)
- **Fields:**
  - `title` (`str`), `executive_summary` (`str`), `methodology_summary` (`str`)
  - `claims` (`list[AnalyticalClaim]`, **required, `min_length=1`**):
    - `{ "claim_id": "C1", "statement": str, "evidence_keys": [str], "cited_values": {key: val}, "confidence_note": str | null }`
  - `limitations` (`list[str]`), `recommendations` (`list[str]`)

---

## 2. Canonical Naming Conventions (Anti-Drift Guidelines)

### A. Atomic Method Names in `selected_methods` (Stage 3)
Use **one atomic canonical method name per entry** — never concatenate multiple methods with `_and_` or `And`:
- **Data Integrity & Balance:** `ChiSquareSRM`, `ChiSquareBalance`, `MannWhitneyUBalance`, `StratifiedTrainTestSplit`
- **Categorical / Conversion Tests:** `TwoProportionZTest`, `ChiSquareTest`, `FisherExactTest`, `CochranMantelHaenszel`
- **Continuous / Assumption Checks:** `ShapiroWilk`, `LeveneTest`, `WelchTTest`, `MannWhitneyU`, `BrunnerMunzel`, `YuenTrimmedTTest`, `BootstrapCI`, `PermutationTest`
- **Sensitivity & Adjustment:** `WinsorizedMeanSensitivity`, `OutlierExclusionSensitivity`, `LogTransformSensitivity`, `TwoPartHurdleModel`, `HolmBonferroni`
- **Modeling & Clustering:** `LogisticRegression`, `RandomForestClassifier`, `GradientBoostingClassifier`, `PermutationImportance`, `StandardScaler`, `KMeans`, `HierarchicalClustering`, `SilhouetteAnalysis`, `PCA`

### B. Stage 4 vs. Stage 5 Responsibility Boundary
- **Stage 4 (`prep.py`):** Perform canonical record cleaning (deduplication, string whitespace/casing normalization, invalid value nullification), drop `id` and `potential_leakage` columns, and perform `train`/`test` splitting (`random_state=42`) **before** any parameter-fitting transform (`imputer`, `scaler`, `encoder`).
- **Stage 5 (`analysis.py`):** Keep experimental sensitivity transforms (winsorization caps, `log1p`, top-k / IQR outlier exclusions) inside Stage 5 analysis code rather than bloating `prepared_data/` with multiple derivative columns.

### C. Canonical Metric Keys (`metrics_ledger.json`)
- Use clean `snake_case` names and record **10–35 decision-relevant scalar metrics** via `record_metric(...)`; place large per-subgroup or per-feature breakdowns in `record_table(name, df)`:
  - **Sample counts:** `n_total`, `n_control`, `n_treatment`, `train_rows`, `test_rows`
  - **Randomization / SRM:** `srm_chi2_p_value`
  - **Hypothesis Testing:** `<outcome>_<group>_rate` / `<outcome>_<group>_mean`, `<outcome>_abs_diff`, `<outcome>_rel_lift`, `<outcome>_z_p_value`, `<outcome>_fisher_p_value`, `<outcome>_welch_p_value`, `<outcome>_mwu_p_value`, `<outcome>_perm_p_value`, `<outcome>_winsor99_welch_p_value`, `<outcome>_excl_outliers_mwu_p_value`
  - **Classification / Regression:** `best_model_name`, `<model>_cv_roc_auc_mean`, `<model>_test_roc_auc`, `<model>_test_pr_auc`, `<model>_test_f1`, `<model>_test_precision`, `<model>_test_recall`
  - **Clustering:** `optimal_k`, `silhouette_score`, `davies_bouldin_score`, `calinski_harabasz_score`, `bootstrap_ari_mean`
