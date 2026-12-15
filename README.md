[English](README.md) | [Tiếng Việt](README.vi.md)

# Reliable Data-Agent (`rda`)

**A 6-Stage (+ Stage 0 Deterministic Ingestion) Workflow Protocol, Sandboxed CLI Toolset, and Experimental Testbed for Reliable Agentic Tabular Data Analysis & Mining.**

`rda` separates **agentic reasoning** (task interpretation, DAG planning, script authoring, insight synthesis) from **deterministic tooling** (schema snapshotting, profiling, stage gatekeeping, isolated sandbox execution, SHA-256 provenance, and cross-run consistency comparison).

---

## How It Works

```text
[User Query + Tabular Dataset]
       │
       ▼
(0) Deterministic Ingestion  ──► 00_raw_schema.json (real schema, sample rows, sha256)
       │
       ▼
(1) Task Formulation         ──► 01_task_spec.json (task_type, target, columns verified)
       │
       ▼
(2) Data Profiling           ──► 02_data_profile.json (+ 02_deterministic_profile.json)
       │
       ▼
(3) Analytical Planning      ──► 03_plan_v{k}.json (acyclic DAG, assumptions, split_strategy)
       │         ▲                 └─► [Interactive Gate: `rda approve-plan` with user confirmation]
       ▼         │ Bounded Re-plan (03_replan_trigger_v{k}.json, capped by max_replans)
(4) Data Preparation         ──► 04_prep_result.json + workspace/prepared_data/
       │                         (local code retries tracked separately from replan)
       ▼
(5) Core Execution & Mining  ──► 05_execution_outputs.json + workspace/metrics_ledger.json
       │                         (local code retries tracked separately from replan)
       ▼
(6) Insight Synthesis        ──► 06_final_report.json + 06_final_report.md (evidence_audit)
```

### Core Safeguards
- **`StageGatekeeper`**: Enforces sequential stage completion, verifies referenced columns exist in raw data, validates `AnalysisPlan` as an acyclic DAG, enforces user plan approval in `interactive` mode, and caps `max_replans`.
- **`SandboxExecutor`**: Runs Agent-authored preparation and analysis scripts in isolated subprocesses with UTF-8 stdio and timeouts.
- **`RunManager` & `trace.jsonl`**: Persists every stage artifact, script snapshot, SHA-256 hash, and execution attempt inside `runs/<run_id>/`.
- **Pluggable `PolicyHooks`**: Currently ships with `VanillaPolicy` (Phase 1 baseline) and provides stage validation hooks (`validate_stage1`–`validate_stage6`) for Phase 2+ reliability policies.

---

## Stage-by-Stage Breakdown & Rationale

Each stage in `rda` separates **what the Agent reasons about** from **what deterministic tools verify and lock**, directly targeting a specific failure mode of unconstrained LLM data analysis:

### Stage 0 — Deterministic Ingestion (`rda init-run`)
- **What happens:** Creates an isolated `runs/<run_id>/` workspace, copies the raw dataset without modifying it, computes its `SHA-256` hash, and deterministically extracts column names, dtypes, non-null/null counts, unique counts, and 5 sample rows into `00_raw_schema.json`.
- **Why it matters:** Guarantees input immutability and forces the Agent to ground its task formulation in real column names and types rather than hallucinating schema details before seeing the table.

### Stage 1 — Task Formulation (`rda describe-stage --stage 1` → `rda submit-task-spec`)
- **What happens:** Using the versioned **Semi-Open Catalog (`v1.0`)**, the Agent selects a standardized `task_type` (with tie-breaker rules + optional `secondary_tasks`), `inference_goal`, `required_deliverables`, `methodological_constraints`, and partitions **every** raw column into `column_roles` (`primary_outcome`, `secondary_outcome`, `treatment_or_group`, `predictor_or_covariate`, `identifier`, `time_index`, `excluded_or_suspected_leakage`, or `other`). When a novel dataset/problem falls outside the catalog, `other` is allowed with mandatory justification (`CATALOG_EXTENSION_USED`). `StageGatekeeper` validates column existence and complete partition.
- **Why it matters:** Eliminates free-form scope and column-role drift across repeated runs without boxing out unfamiliar data types or analytical tasks.

<details>
<summary><strong>View Stage 1 Semi-Open Catalog details (v1.0 — 5 decision lists &amp; tie-breaker rules)</strong></summary>

> **Source of truth:** [`src/rda/catalogs/stage1_catalog.py`](src/rda/catalogs/stage1_catalog.py) (`Catalog v1.0`) — also inspectable via `rda describe-stage --stage 1`.

**Task Type Tie-Breaker Rules**
1. Prefer selecting ONE primary `task_type` plus `secondary_tasks` rather than `mixed` whenever a main deliverable dominates.
2. If the query asks to predict a label AND also explore data/drivers (e.g., churn prediction + key drivers), set `task_type='classification'` and put `'eda'` in `secondary_tasks`.
3. If the query compares control vs. treatment arms in an experiment on one or more outcomes, set `task_type='hypothesis_testing'` (never `classification`) and capture secondary outcomes via `column_roles` (`secondary_outcome`).
4. Only use `other` if the core problem genuinely falls outside tabular EDA, hypothesis testing, clustering, classification, and regression, and provide `task_type_justification`.

**1. Task Types (`task_type` / `secondary_tasks`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `classification` | Supervised Classification | Query asks to predict/classify an outcome (e.g. churn, conversion, fraud) and optionally rank predictive drivers. | Predict a discrete categorical or binary target variable from predictors and evaluate generalization on held-out data. |
| `regression` | Supervised Regression | Query asks to predict or estimate a continuous quantity (e.g. price, spend, duration). | Predict a continuous numeric target variable and evaluate error/fit on held-out data. |
| `hypothesis_testing` | Hypothesis Testing & Experiment Analysis | Query asks whether a treatment/variant/group differs significantly or improves outcomes compared to control. | Compare groups or experimental arms (e.g. A/B test) using statistical inference, effect size, and assumption checks. |
| `clustering` | Unsupervised Clustering / Segmentation | Query asks to segment customers/records, determine optimal k, or profile cluster characteristics. | Discover latent segments or groupings across observations without a supervised target label. |
| `eda` | Exploratory Data Analysis | Query focuses strictly on understanding data quality, patterns, and key associations. | Profile distributions, missingness, anomalies, correlations, and bivariate associations without fitting a predictive model. |
| `mixed` | Mixed Multi-Objective Analysis | Only use when two primary analytical paradigms carry equal weight and neither is clearly primary. | Composite workflow spanning equally weighted primary tasks that cannot be subordinated into primary + `secondary_tasks`. |
| `other` | Other (Justified Extension) | Only when none of the above fit; requires non-empty `task_type_justification`. | Analytical paradigm outside the standard v1.0 catalog (e.g., survival analysis, time-series forecasting, anomaly detection). |

**2. Column Roles (`column_roles` — must partition all raw columns)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `primary_outcome` | Primary Outcome / Target | Target column for supervised learning or primary metric in an A/B or comparative test. | Main dependent variable being predicted or tested. |
| `secondary_outcome` | Secondary Outcome | Secondary KPI in experiments (e.g. `revenue_usd` alongside `converted`). | Additional outcome evaluated alongside the primary outcome (must NOT be placed into `predictor_or_covariate`). |
| `treatment_or_group` | Treatment / Grouping Variable | A/B variant column or grouping factor in hypothesis testing / stratified comparisons. | Experimental assignment arm or primary comparison cohort. |
| `predictor_or_covariate` | Predictor / Covariate Feature | Legitimate explanatory variables, features for clustering/modeling, or randomization balance covariates. | Valid pre-outcome input feature or baseline covariate. |
| `identifier` | Entity / Record Identifier | Columns like `customer_id`, `user_id`, `account_id` (must be excluded from modeling/scaling). | Unique row or entity key carrying no generalizable signal. |
| `time_index` | Timestamp / Time Index | Date/time columns used for temporal ordering, split, or trend slicing. | Temporal ordering or event timestamp column. |
| `excluded_or_suspected_leakage` | Excluded / Suspected Leakage | Known post-event leakage variables or explicit exclusions. | Post-outcome variable, redundant constant, or column excluded at formulation time. |
| `other` | Other Column Role (Justified Extension) | Only when no standard role applies; requires non-empty `justification` on `ColumnRoleAssignment`. | Specialized column role outside the standard v1.0 roles (e.g., survey `sample_weight`, `geo_coordinate`). |

**3. Inference Goals (`inference_goal`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `descriptive` | Descriptive Summary | Pure data quality audits or baseline reporting. | Summarize distributions, counts, missingness, and summary tables. |
| `associative_exploratory` | Associative / Exploratory | Observational EDA or driver exploration. | Identify correlations and subgroup differences without making causal claims. |
| `comparative_statistical` | Comparative Statistical Inference | A/B testing or formal group comparisons. | Quantify group differences, confidence intervals, and hypothesis test p-values with assumption verification. |
| `predictive_modeling` | Predictive Generalization | Classification or regression tasks. | Train and evaluate predictive models on held-out splits with strict leakage prevention. |
| `segmentation_discovery` | Latent Segmentation Discovery | Unsupervised clustering tasks. | Partition entities into coherent clusters and validate cluster separation/stability. |
| `other` | Other Inference Goal (Justified Extension) | Requires non-empty `inference_goal_justification`. | Specialized inference objective outside the v1.0 options. |

**4. Required Deliverables (`required_deliverables`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `data_quality_audit` | Data Quality & Readiness Audit | Recommended for all tasks. | Inventory missingness, duplicates, outliers, dirty categories, and schema risks. |
| `assumption_verification` | Statistical / Modeling Assumption Verification | Hypothesis testing, linear/parametric models, clustering. | Explicitly test normality, variance homogeneity, collinearity, or leakage assumptions. |
| `randomization_srm_check` | Randomization & SRM Check | A/B experiments and randomized trials. | Verify sample ratio mismatch (SRM) and baseline covariate balance across arms. |
| `primary_effect_estimation` | Primary Effect & Uncertainty Estimation | Hypothesis testing and comparative analyses. | Report absolute/relative lifts and confidence intervals. |
| `statistical_significance_test` | Statistical Significance Testing | Hypothesis testing tasks. | Run appropriate parametric and/or non-parametric tests with multiplicity control if needed. |
| `sensitivity_robustness_check` | Sensitivity & Robustness Analysis | Skewed/outlier-prone datasets, A/B tests, or clustering. | Evaluate stability under outlier removal, winsorization, alternative methods, or seed changes. |
| `heldout_test_evaluation` | Held-Out Test Evaluation | Supervised classification and regression. | Report generalization metrics on an untouched held-out test split (plus CV on train). |
| `feature_importance_ranking` | Feature Importance / Driver Ranking | When query asks for key drivers alongside modeling or EDA. | Quantify and rank predictor contributions via coefficients or permutation importance. |
| `cluster_stability_validation` | Cluster Selection & Stability Validation | Clustering tasks. | Select k via internal validity indices and test cluster stability across resamples/seeds. |
| `subgroup_analysis` | Subgroup / Stratified Analysis | When subgroup covariates exist and heterogeneity check is informative. | Check effect or performance heterogeneity across key strata (e.g., `device_type`, `contract_type`). |
| `other` | Custom Deliverable Extension | Only when domain-specific deliverables outside the list are required. | Include custom deliverables listed in `custom_deliverables`. |

**5. Methodological Constraints (`methodological_constraints`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `prevent_target_leakage` | Prevent Target Leakage | Supervised modeling and predictive pipelines. | Exclude post-outcome variables and fit all imputers/scalers/encoders strictly on train. |
| `exclude_identifiers` | Exclude Identifiers | All tasks when identifier columns are present. | Never pass identifier columns into scaling, clustering, correlation, or modeling. |
| `check_statistical_assumptions` | Check Statistical Assumptions | Hypothesis testing and parametric inference. | Verify normality, equal variance, or sample size expectations before trusting parametric tests. |
| `handle_class_imbalance` | Handle Class Imbalance | Classification with skewed target classes. | Use stratified splits, class weighting, and imbalance-aware metrics (PR-AUC, F1, Recall). |
| `require_sensitivity_analysis` | Require Sensitivity Analysis | Heavy-tailed distributions, outliers, or unstable clustering. | Cross-check conclusions under winsorization, outlier exclusion, or non-parametric alternatives. |
| `fix_random_seed` | Fix Random Seed | All tasks involving stochastic steps. | Set deterministic `random_state` (e.g. 42) for splits, resampling, bootstrap, and models. |
| `no_causal_claim_without_experiment` | No Causal Claims from Observational Data | Observational EDA, classification, and clustering. | Restrict observational findings to associative language unless randomization is verified. |
| `other` | Custom Constraint Extension | Only when a specialized constraint outside the list is required. | Include domain constraints listed in `custom_constraints`. |

</details>

### Stage 2 — Data Inspection & Profiling (`rda describe-stage --stage 2` + `rda profile-data` / `rda exec-inspect` → `rda submit-profile`)
- **What happens:**
  1. The Agent inspects Stage 2's **Semi-Open Extensible Catalog (`v1.0`)** via `rda describe-stage --stage 2` (or `rda describe-stage --stage 2 --json-out`).
  2. In standard mode, `rda profile-data` runs a **task-aware** deterministic profiler parameterized by Stage 1's `TaskSpec`, saving `02_deterministic_profile.json` (descriptive stats including `zero_rate`, correlations, target/group balance with chi-square SRM check, and automated warnings including `POSSIBLE_ID_COLUMN`, `DUPLICATE_ROWS`, `HIGH_MISSINGNESS`, `STRING_WHITESPACE_OR_CASING`, `ZERO_INFLATION`, `SUSPECTED_LEAKAGE_CORRELATION`, `HIGH_MULTICOLLINEARITY`, `SCALE_DISPARITY`, `CLASS_IMBALANCE`, and `GROUP_IMBALANCE_SRM`). An ad-hoc `rda exec-inspect` path remains available for custom formatting/date checks or baseline ablation.
  3. The Agent assigns a semantic role to every raw column (`semantic_annotations`), records catalog-standardized `structured_anomalies` (paired with `recommended_action`), and sets `readiness_status` (`ready`, `ready_with_cleaning`, `blocked`) in `02_data_profile.json`. Custom `"other"` entries require non-empty `justification` and trigger `CATALOG_EXTENSION_USED` trace flags; `StageGatekeeper` warns on Stage 1→2 role shifts and **hard-blocks Stage 3** whenever `readiness_status == "blocked"`.
- **Why it matters:** Real-world tables contain silent traps (numeric IDs, dirty categories, zero-inflated metrics, leakage columns, extreme scale gaps, sample ratio mismatch). Coupling task-aware deterministic detection with a guided anomaly/action catalog prevents silent traps while leaving a justified escape hatch for unexpected domain anomalies.

<details>
<summary><strong>Stage 2 Sandbox Mechanism (<code>rda exec-inspect</code>) — Role, 3 Modes & Quick Try</strong></summary>

In Stage 2, inspecting the raw dataset supports **3 `profiling_mode` options**:

| Mode (`profiling_mode`) | CLI Command(s) | When to Use | Role in RDA Research |
| :--- | :--- | :--- | :--- |
| `standardized_tool` (Default) | `rda profile-data` | Standard workflows: uses the task-aware deterministic profiler so core traps are never missed. | **Standardized RDA arm:** guarantees 100% deterministic baseline evidence across repeated runs. |
| `hybrid` | `rda profile-data` **+** `rda exec-inspect` | When custom domain/cross-column checks are needed beyond fixed heuristics (e.g., impossible domain ranges, mixed date strings, cross-column contradictions). | **Safe escape hatch:** keeps deterministic core coverage while allowing targeted deep inspection. |
| `ad_hoc_sandbox` | `rda exec-inspect` only | Ablation experiments where the Agent writes its own EDA script from scratch without the standardized profiler. | **Unassisted baseline arm:** measures natural cross-run variance when the Agent improvises inspection code. |

**What does the Stage 2 Sandbox (`SandboxExecutor`) guarantee during `rda exec-inspect`?**
1. **Subprocess Isolation & Timeout:** Runs the inspection script in an isolated subprocess (`cwd = runs/<run_id>/workspace`) with UTF-8 stdio and an enforced timeout (`120s` default via `--timeout`).
2. **Immutable Raw Input:** Scripts read raw data via `from rda.runtime import load_raw_dataframe` (backed by `RDA_RAW_DATA_PATH`), keeping Stage 4's `prepared_data/` untouched.
3. **Full Audit Trail:** Automatically snapshots the script to `workspace/inspect_v{n}.py`, hashes it with SHA-256, and logs `exit_code` and execution duration into `trace.jsonl`.

**Quick Try on a run that already completed Stage 0 & Stage 1 (`runs/<run_id>/`):**

1. Create `runs/<run_id>/workspace/tmp/check_logic.py` to test custom cross-column invariants (e.g., on `ab_pricing_experiment.csv`):

```python
from rda.runtime import load_raw_dataframe

df = load_raw_dataframe()
bad_rev = df[(df["converted"] == 0) & (df["revenue_usd"] > 0)]
neg_dur = df[df["session_duration_sec"] < 0]
print("converted==0 with revenue>0:", len(bad_rev))
print("session_duration_sec < 0:", len(neg_dur))
```

2. Execute it inside the `rda` sandbox:

```bash
rda exec-inspect --run <run_id> --script runs/<run_id>/workspace/tmp/check_logic.py
```

3. When submitting `02_data_profile.json` via `rda submit-profile`, set `"profiling_mode": "hybrid"` (if combined with `profile-data`) or `"ad_hoc_sandbox"` (if only `exec-inspect` was used), and record any discovered issues in `structured_anomalies`.

</details>

<details>
<summary><strong>Stage 2 Semi-Open Catalog Reference (v1.0) — Click to expand all 4 categories</strong></summary>

> Fixed catalog options used by `rda describe-stage --stage 2` to stabilize column semantics, anomaly classification, and remediation recommendations in Stage 2 (`02_data_profile.json`). Using `other` requires a non-empty `justification`.

**1. Semantic Column Roles (`semantic_annotations[*].semantic_role`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `id` | Identifier | Columns used only for joining, deduplication, or record lookup. | Unique or semi-unique record identifier (e.g., `user_id`, `row_id`, `account_id`) excluded from modeling. |
| `target` | Target / Primary Outcome | Supervised targets or primary KPI metrics in hypothesis testing. | Primary dependent variable, label, or outcome metric evaluated in the task. |
| `continuous_feature` | Continuous Feature | Ages, amounts, durations, counts, or continuous sensor/financial values. | Numeric measurement on a continuous or ratio scale suitable for arithmetic and scaling. |
| `categorical_feature` | Categorical Feature | Group/variant assignments, channels, regions, device types, or string categories. | Discrete nominal feature representing unordered groups, treatments, or categories. |
| `ordinal_feature` | Ordinal Feature | Tiers, satisfaction ratings (1-5), education levels, or ordered severity bands. | Discrete feature with a meaningful rank ordering but not necessarily uniform intervals. |
| `datetime` | Datetime / Timestamp | Event timestamps, signup dates, or observation periods. | Temporal timestamp or date column used for ordering, windowing, or time-based splits. |
| `potential_leakage` | Potential Leakage Column | Columns with suspiciously high target correlation or post-treatment timestamps. | Post-outcome feature, proxy target, or deterministic derivative of the target that would leak future info. |
| `drop_candidate` | Drop Candidate | Constant columns, >90% missing columns, or duplicated redundant signals. | Redundant, near-constant, excessively missing, or uninformative column recommended for removal. |
| `other` | Custom Semantic Role Extension | Only when none of the fixed semantic roles capture the column; requires `justification`. | Specialized column semantics (e.g., free text, geo-coordinate, JSON blob, survival censoring flag). |

**2. Structured Anomaly Types (`structured_anomalies[*].anomaly_type`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `missing_values` | Missing Values | When `missing_pct > 0` requires imputation, missingness flags, or column exclusion. | Null, NaN, or empty entries present in one or more columns. |
| `duplicate_rows` | Duplicate Rows | When `duplicate_rows > 0` can bias counts, splits, or standard errors. | Exact duplicate records detected across the dataset. |
| `constant_or_near_constant` | Constant or Near-Constant Column | Columns carrying no discriminative signal across rows. | Column containing `<= 1` distinct non-null value or near-zero variance. |
| `skewness` | Heavy Skewness | Long-tailed distributions (`revenue`, `latency`, `session length`) sensitive to mean-based tests. | Numeric column with strong asymmetry (e.g., `\|skewness\| > 2.0`). |
| `outliers` | Extreme Outliers | Heavy outlier contamination (`>5%` IQR outliers) requiring winsorization or robust estimators. | Substantial fraction of observations outside `1.5*IQR` fences. |
| `zero_inflation` | Zero Inflation | Semi-continuous metrics (`spend`, `clicks`, `conversions`) with excess zero mass. | High concentration of exact zeros (e.g., `zero_rate >= 0.30`) distorting means or variance. |
| `suspected_leakage` | Suspected Target Leakage | When a predictor closely mirrors or derives from the target variable. | Feature exhibiting suspiciously extreme correlation (`\|r\| >= 0.90`) or conceptual post-outcome dependency with target. |
| `high_multicollinearity` | High Multicollinearity | Linear/logistic modeling or feature attribution stability concerns. | Pair of predictors with strong linear correlation (`\|r\| >= 0.85`) inflating coefficient variance. |
| `scale_disparity` | Feature Scale Disparity | Distance-based (`K-Means`, `KNN`) or regularized linear models sensitive to feature scale. | Numeric features span orders-of-magnitude different standard deviations (`>= 100x` ratio). |
| `group_imbalance_srm` | Group Imbalance / Sample Ratio Mismatch | A/B tests or comparative studies where group sizes show unexpected skew. | Experiment or comparison groups deviate significantly from expected balanced allocation (`chi-square p < 0.001`). |
| `target_imbalance` | Target Class Imbalance | Classification tasks needing stratified splits, class weights, or PR-AUC/F1 metrics. | Dominant target class represents a high majority (e.g., `>= 80%`), risking accuracy traps. |
| `type_or_format_mismatch` | Type or Format Mismatch | Identified via `exec-inspect` when raw dtype does not match true domain semantics. | Numeric values stored as strings, mixed date formats, sentinel codes (e.g., `-999`), or dirty whitespace. |
| `other` | Custom Anomaly Extension | Only when none of the fixed anomaly types fit; requires `justification`. | Domain-specific or structural anomaly outside the standard list. |

**3. Recommended Actions (`structured_anomalies[*].recommended_action`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `drop_column` | Drop Column | Constant columns, unrecoverable high-missingness columns, or redundant duplicates. | Remove column entirely before modeling or downstream testing. |
| `drop_duplicates` | Drop Duplicate Rows | Exact duplicate rows skewing sample size or leaking across train/test splits. | Deduplicate identical rows in Stage 4 with logged row-count reconciliation. |
| `impute` | Impute Missing Values | Informative features with moderate missingness. | Fill missing entries (e.g., median/mode within CV/train fold, plus optional missingness indicator). |
| `log_or_power_transform` | Log or Power Transform | Heavily right-skewed positive metrics or linear-assumption models. | Apply `log1p`, Box-Cox, or Yeo-Johnson transformation to stabilize variance and reduce skew. |
| `winsorize_or_clip` | Winsorize or Clip Outliers | Valid extreme values that unduly leverage parametric means or linear fits. | Cap extreme values at quantile bounds (fit on training split when supervised). |
| `robust_or_nonparametric` | Use Robust or Non-Parametric Method | Heavy skewness, zero inflation, or outliers where transformation is undesirable. | Select Mann-Whitney U, Spearman, Huber/quantile regression, or tree-based models resilient to skew/zeros. |
| `scale_features` | Standardize / Scale Features | Scale disparity across features used in K-Means, PCA, SVM, or regularized regression. | Apply `StandardScaler` or `RobustScaler` fitted on training data in Stage 4. |
| `encode_categorical` | Encode Categorical / Ordinal Features | Nominal or ordinal features required by numeric estimators. | Apply one-hot, ordinal, or target encoding consistently across splits. |
| `flag_leakage_exclude` | Flag Leakage & Exclude | Columns exhibiting `suspected_leakage` against the target. | Explicitly drop suspected leakage column from predictors and document sensitivity check. |
| `reconcile_srm_or_reweight` | Reconcile SRM / Check Allocation | Significant `group_imbalance_srm` in A/B or comparative cohorts. | Audit experiment assignment pipeline, check covariates, or block causal claims until SRM is explained. |
| `stratify_or_rebalance` | Stratify Splits or Rebalance Classes | Notable `target_imbalance` in supervised classification. | Use stratified train/test splitting, class weights, and imbalance-aware metrics (PR-AUC, F1). |
| `keep_and_document` | Keep As-Is & Document | Benign structural variation (e.g., expected zero inflation in conversion spend) that needs no mutation. | Retain column or distribution unchanged while recording its properties as analytical context. |
| `block_and_escalate` | Block Run & Escalate to User | Critical data corruption, missing target/group column, or severe unresolved SRM. | Set `readiness_status='blocked'` and require user clarification or repaired input data before Stage 3. |
| `other` | Custom Action Extension | Only when fixed recommended actions do not cover the needed step; requires `justification`. | Specialized remediation action outside the fixed catalog. |

**4. Data Readiness Statuses (`readiness_status`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `ready` | Ready for Planning | Clean schema, no critical anomalies, and validated group/target alignment. | Dataset is structurally sound with no blocking issues and minimal or zero cleaning needed. |
| `ready_with_cleaning` | Ready with Cleaning | Standard missingness, duplicates, skewness, scale disparity, or drop/leakage exclusions. | Dataset can proceed to Stage 3 planning provided Stage 4 addresses documented anomalies/preprocessing. |
| `blocked` | Blocked (Requires User Intervention) | Missing/corrupted target or group column, severe unexplained SRM, or insufficient usable rows. | Hard gate blocks progression to Stage 3/4 due to critical structural, leakage, or integrity failures. |

</details>

### Stage 3 — Analytical Planning & Approval Gate (`rda describe-stage --stage 3` + `rda submit-plan` → `rda approve-plan` / `rda replan`)
- **What happens:**
  1. The Agent inspects Stage 3's **Semi-Open Extensible Catalog (`v1.1`)** via `rda describe-stage --stage 3 --run <run_id>` (or `--task-type <task_type>`), which filters the 4 Stage 3 registries (`methods`, `evaluation_metrics`, `split_strategies`, `assumption_types`) to the active problem class and provides the default **Decision Playbook**.
  2. The Agent builds an acyclic execution **DAG** (`03_plan_v{k}.json`) specifying ordered steps (`stage4_prep` / `stage5_execution`), Stage 2-aligned `preprocessing_ops`, atomic `selected_methods`, `evaluation_metrics`, `assumptions_to_check` (`assumption_type` + fallback strategies), `split_strategy` (+ `split_details`), and deterministic `random_state` parameters. Custom `"other"` entries require explicit justification/`custom_*` names.
  3. `StageGatekeeper` blocks reverse cross-stage dependencies (`stage4_prep` depending on `stage5_execution`) and `VanillaPolicy` cross-checks Stage 1 deliverables + Stage 2 anomalies (`STAGE2_ANOMALY_UNADDRESSED`, `STAGE1_DELIVERABLE_UNCOVERED`, `SEED_NOT_FIXED`, `STEP_METHOD_MISMATCH`, `CATALOG_EXTENSION_USED`).
  - **Interactive Gate (`--mode interactive`, default):** Execution pauses here so the Agent presents `TaskSpec`, `DataProfile`, and `AnalysisPlan` to the user; `StageGatekeeper` blocks Stage 4 until `rda approve-plan` records user confirmation.
  - **Autonomous Mode (`--mode autonomous`):** Proceeds automatically for blind multi-run consistency experiments (`pass^k`).
- **Why it matters:** Stage 3 is the primary source of methodological divergence. Coupling a task-filtered atomic method catalog, explicit Stage 1–2 cross-checks, and human alignment before execution slashes arbitrary drift across repeated runs while keeping a justified `other` escape hatch.

<details>
<summary><strong>Stage 3 Semi-Open Catalog Reference (v1.1) — Click to expand Decision Playbook & all 4 categories</strong></summary>

> Standardized choices served by `rda describe-stage --stage 3 [--run <run_id> | --task-type <type>]` for `03_plan_v{k}.json`. Using `other` requires explicit `justification` / `custom_methods` / `custom_metrics` / `split_strategy_justification`.

**Decision Playbook (Stage 1 + Stage 2 → Stage 3 Default Rules)**
1. Always map high-severity Stage 2 `structured_anomalies` into Stage 4 prep steps (`DeduplicateRows`, `DropIdAndLeakage`, `NormalizeCategories`, `SimpleImputer`, `StandardScaler`/`RobustScaler`).
2. Keep canonical cleaning and splitting in Stage 4, and experimental sensitivity transforms (`WinsorizedMeanSensitivity`, `OutlierExclusionSensitivity`, `LogTransformSensitivity`) in Stage 5.
3. For `hypothesis_testing` with `treatment_or_group`: start with `ChiSquareSRM` + `CovariateBalanceCheck`; use `TwoProportionZTest`/`FisherExactTest` for binary outcomes and `ShapiroWilk` + `LeveneTest` → `WelchTTest` + `MannWhitneyU` + `BootstrapCI` for skewed/zero-inflated continuous outcomes.
4. For `classification`: use `stratified_train_test_cv` (`StratifiedTrainTestSplit`) prior to fitting transformers; pair `roc_auc`, `pr_auc`, and `f1_score` under `target_imbalance`.
5. For `regression`: use `random_train_test_cv` or `time_based_split`; run `VIFCheck` under `high_multicollinearity` and evaluate `rmse`, `mae`, `r2`.
6. For `clustering`: apply `StandardScaler`/`RobustScaler` under `scale_disparity`, select `k` via `SilhouetteAnalysis`, and validate stability with `full_sample_with_bootstrap` (`bootstrap_ari`).
7. Use `other` only when no fixed option applies, always providing justification and fixing `random_state=42` on stochastic steps.

**1. Atomic Methods (`selected_methods` / `steps[*].method`)**

| ID | Category | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `DeduplicateRows` | Prep & Split | Stage 2 reports `duplicate_rows > 0`. | Drop exact duplicate records in Stage 4 with row-count diff tracking. |
| `DropIdAndLeakage` | Prep & Split | Dataset contains `identifier`, `drop_candidate`, or `potential_leakage` columns. | Remove non-predictive IDs and post-outcome leakage features before splitting/modeling. |
| `NormalizeCategories` | Prep & Split | Stage 2 detects `STRING_WHITESPACE_OR_CASING` or `type_or_format_mismatch`. | Trim whitespace, unify casing, and normalize canonical category spellings. |
| `SimpleImputer` | Prep & Split | Features have `missing_values` requiring imputation (fit strictly on train split if supervised). | Impute numeric features with median and categorical features with most frequent value. |
| `StandardScaler` | Prep & Split | Distance-based or linear models with `scale_disparity` and moderate tails (fit on train only). | Center features to zero mean and unit variance. |
| `RobustScaler` | Prep & Split | `scale_disparity` combined with heavy skewness or extreme outliers. | Scale numeric features using median and interquartile range. |
| `OneHotEncoder` | Prep & Split | Low-to-medium cardinality nominal categorical features (fit on train if supervised). | Convert nominal categories to binary indicator columns with `handle_unknown='ignore'`. |
| `StratifiedTrainTestSplit` | Prep & Split | Supervised classification (especially with `target_imbalance`); fix `random_state=42`. | Partition raw cleaned data into stratified train and untouched held-out test sets. |
| `RandomTrainTestSplit` | Prep & Split | Supervised regression without time ordering; fix `random_state=42`. | Partition dataset uniformly into train and held-out test sets. |
| `TimeBasedSplit` | Prep & Split | Task includes a `time_index` predicting future outcomes from past records. | Split records chronologically so test observations occur strictly after training observations. |
| `ChiSquareSRM` | Assumptions & Balance | Every A/B experiment or randomized comparative study with `treatment_or_group`. | Test observed arm counts against expected allocation using Pearson chi-square goodness-of-fit. |
| `CovariateBalanceCheck` | Assumptions & Balance | When treatment arms should be balanced across baseline covariates. | Compare baseline covariates across groups via chi-square or Mann-Whitney/standardized differences. |
| `ShapiroWilk` | Assumptions & Balance | Before trusting small-sample parametric t-tests or linear residual normality. | Test whether a continuous variable or residual sample departs significantly from normality. |
| `LeveneTest` | Assumptions & Balance | Comparing continuous metrics across two or more groups. | Test equality of group variances to justify Welch vs pooled-variance assumptions. |
| `VIFCheck` | Assumptions & Balance | Stage 2 reports `high_multicollinearity` among linear/logistic predictors. | Quantify predictor collinearity inflation prior to interpreting linear model coefficients. |
| `TwoProportionZTest` | Hypothesis & Sensitivity | Comparing binary conversion/rate outcomes across two adequately sized arms. | Asymptotic z-test for difference between two independent binomial proportions. |
| `ChiSquareTest` | Hypothesis & Sensitivity | Testing independence between categorical variables or 2+ categorical groups. | Chi-square test of independence across contingency table counts. |
| `FisherExactTest` | Hypothesis & Sensitivity | 2x2 binary comparisons with small counts or cross-check alongside `TwoProportionZTest`. | Exact hypergeometric p-value for 2x2 contingency tables. |
| `WelchTTest` | Hypothesis & Sensitivity | Comparing continuous means across two groups without assuming equal variances. | Unequal-variance t-test for difference in group means. |
| `MannWhitneyU` | Hypothesis & Sensitivity | Skewed, zero-inflated, ordinal, or outlier-heavy group comparisons. | Rank-sum non-parametric test robust to non-normality and heavy tails. |
| `BootstrapCI` | Hypothesis & Sensitivity | Estimating uncertainty for skewed means, ratios, or relative lifts; fix `random_state=42`. | Non-parametric percentile/BCa resampling confidence interval. |
| `PermutationTest` | Hypothesis & Sensitivity | Exact distribution-free sensitivity check on mean/median differences; fix `random_state=42`. | Randomly permute group labels to compute an empirical two-sided p-value. |
| `WinsorizedMeanSensitivity` | Hypothesis & Sensitivity | Continuous outcomes with extreme whales/outliers (executed in Stage 5). | Re-evaluate group differences after capping upper/lower tails (e.g., 99th percentile). |
| `OutlierExclusionSensitivity` | Hypothesis & Sensitivity | Verifying whether conclusions survive exclusion of IQR/quantile outliers (Stage 5). | Compare primary results with and without extreme observations. |
| `LogTransformSensitivity` | Hypothesis & Sensitivity | Positive heavily right-skewed or zero-inflated financial/duration outcomes (Stage 5). | Re-run group or regression tests on `log1p`-transformed positive scale. |
| `HolmBonferroni` | Hypothesis & Sensitivity | Testing multiple primary/secondary outcomes or multiple subgroup hypotheses simultaneously. | Step-down family-wise error rate control across p-values. |
| `LogisticRegression` | Supervised Modeling | Interpretable linear baseline for binary/multiclass classification. | Regularized linear probability classifier with interpretable log-odds coefficients. |
| `RandomForestClassifier` | Supervised Modeling | Non-linear tabular classification capturing interactions (`random_state=42`). | Bagged decision tree ensemble robust to monotonic transforms and outliers. |
| `GradientBoostingClassifier` | Supervised Modeling | High-accuracy non-linear tabular classification for small-to-medium datasets (`n_rows < 10,000`; `random_state=42`). | Stage-wise additive boosted tree classifier for structured tabular predictors. |
| `HistGradientBoostingClassifier` | Supervised Modeling | Default boosted-tree classifier for medium-to-large datasets (`n_rows >= 10,000`, matching scikit-learn threshold; `random_state=42`). Keep 0-missing Stage 4 prep when comparing across model families. | LightGBM-inspired histogram-based gradient boosting classifier with fast binned splits. |
| `RidgeRegression` | Supervised Modeling | Interpretable linear regression, especially with multicollinearity across scaled features. | OLS regression with L2 penalty shrinking correlated coefficients stably. |
| `RandomForestRegressor` | Supervised Modeling | Non-linear tabular regression benchmark resilient to skewness (`random_state=42`). | Tree ensemble regressor predicting continuous outcomes without linearity assumptions. |
| `HistGradientBoostingRegressor` | Supervised Modeling | Default non-linear boosted-tree regressor alongside `RidgeRegression` and `RandomForestRegressor` (`random_state=42`; scales for `n_rows >= 10,000`). | LightGBM-inspired histogram-based gradient boosting regressor for structured tabular prediction. |
| `PermutationImportance` | Supervised Modeling | Stage 1 includes `feature_importance_ranking` (`random_state=42`). | Model-agnostic importance measuring metric drop when each predictor is randomly shuffled. |
| `DescriptiveSummaryStats` | Clustering & EDA | Computing subgroup tables, medians/IQRs, Spearman/Pearson correlations in EDA. | Structured descriptive distributions and non-causal bivariate summaries. |
| `KMeans` | Clustering & EDA | Partitioning scaled numeric entities into compact spherical segments (`random_state=42`). | Centroid-based clustering partitioning observations into k convex segments. |
| `HierarchicalClustering` | Clustering & EDA | Comparing cluster structure across linkage methods or validating KMeans partitions. | Bottom-up hierarchical clustering (e.g., Ward linkage) without random initialization. |
| `SilhouetteAnalysis` | Clustering & EDA | Selecting optimal cluster count k and evaluating segment cohesion/separation. | Evaluate Silhouette, Davies-Bouldin, and Calinski-Harabasz scores across candidate k values. |
| `PCA` | Clustering & EDA | Inspecting collinearity structure or orthogonal variance directions in scaled features. | Linear orthogonal projection summarizing explained variance across principal components. |
| `other` | Extension | Only when no fixed Stage 3 method fits (e.g., `CoxPH`, `LightGBM`, `DBSCAN`); requires justification. | Specialized method documented in `custom_methods` or `custom_method_name` with `justification`. |

**2. Evaluation Metrics (`evaluation_metrics`)**

| ID | Scope | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `roc_auc` | Classification | Threshold-independent discrimination on binary classification. | Area under the Receiver Operating Characteristic curve. |
| `pr_auc` | Classification | Essential when `target_imbalance` makes ROC-AUC overly optimistic. | Area under the Precision-Recall curve. |
| `f1_score` | Classification | Balancing precision and recall at decision threshold, especially under class imbalance. | Harmonic mean of precision and recall. |
| `precision` | Classification | When false positives are costly. | Fraction of predicted positives that are truly positive. |
| `recall` | Classification | When missing positive cases (e.g., churn/fraud) is costly. | Fraction of actual positives correctly identified. |
| `accuracy` | Classification | Balanced classification only (never use alone under `target_imbalance`). | Overall proportion of correct class predictions. |
| `rmse` | Regression | Standard regression metric emphasizing larger prediction errors. | Square root of mean squared prediction residuals. |
| `mae` | Regression | Robust regression error metric when targets have heavy tails or outliers. | Average absolute residual magnitude on target scale. |
| `r2` | Regression | Quantifying variance explained on held-out test split. | Proportion of target variance explained by predictions. |
| `p_value` | Hypothesis / EDA | All formal statistical hypothesis and SRM/balance checks. | Probability of observing a test statistic at least as extreme under the null hypothesis. |
| `effect_size_abs` | Hypothesis / EDA | Quantifying practical magnitude (e.g., pp conversion difference or mean delta). | Raw difference in rates, means, or medians between treatment and control. |
| `effect_size_rel` | Hypothesis Testing | Reporting percentage change relative to baseline control group. | Proportional uplift (`(treatment - control) / control`). |
| `confidence_interval` | Hypothesis / Regression | Pairing point estimates of lifts or parameters with uncertainty bounds. | Lower and upper uncertainty bounds around estimated effect. |
| `silhouette_score` | Clustering | Primary cluster separation and cohesion score for selecting k. | Mean silhouette coefficient in `[-1, 1]` measuring intra-cluster cohesion vs separation. |
| `davies_bouldin` | Clustering | Secondary clustering validity index (lower indicates better separation). | Average similarity ratio between each cluster and its most similar neighbor. |
| `calinski_harabasz` | Clustering | Variance-ratio criterion for evaluating convex cluster compactness (higher is better). | Ratio of between-cluster dispersion to within-cluster dispersion. |
| `bootstrap_ari` | Clustering | Validating cluster stability across bootstrap resamples or random seeds. | Mean pairwise ARI measuring reproducibility of cluster assignments. |
| `other` | Extension | Only when domain-specific metrics (e.g., `Brier score`, `NDCG`, `C-index`) are needed. | Custom evaluation metrics listed in `custom_metrics`. |

**3. Split & Validation Strategies (`split_strategy`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `stratified_train_test_cv` | Stratified Train/Test + CV | Supervised classification (especially with imbalanced targets). | Hold out a stratified test split first, then tune/validate with `StratifiedKFold` on train only. |
| `random_train_test_cv` | Random Train/Test + CV | Non-temporal regression or balanced classification. | Hold out a random test split (`random_state=42`) and run `KFold` CV on train only. |
| `time_based_split` | Chronological Time-Based Split | Datasets with `time_index` where future records must not leak into training. | Partition train before cutoff timestamp and test strictly after cutoff. |
| `group_kfold` | Group-Aware Split / GroupKFold | Repeated observations per entity (`user`/`account`) that must never span train and test. | Group-disjoint train/test and cross-validation splitting. |
| `full_sample_inference` | Full-Sample Observational / Experimental Inference | A/B testing or exploratory EDA without out-of-sample prediction models. | Analyze full cleaned dataset while documenting subgroup and randomization balance. |
| `full_sample_with_bootstrap` | Full-Sample Fit + Bootstrap Resampling | Clustering or unsupervised structure discovery requiring stability validation. | Fit clustering on cleaned scaled data and quantify ARI stability over bootstrap resamples. |
| `other` | Custom Split Strategy Extension | Only when a specialized validation scheme is required; requires `split_strategy_justification`. | Custom splitting or validation protocol documented in `split_strategy_justification`. |

**4. Assumption Categories (`assumptions_to_check[*].assumption_type`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `sample_ratio_mismatch` | Randomization SRM | A/B experiments and randomized group studies. | Check observed vs expected treatment allocation via chi-square goodness-of-fit. |
| `covariate_balance` | Pre-Treatment Covariate Balance | Checking whether baseline covariates are evenly distributed across arms. | Verify baseline covariates do not confound treatment assignment. |
| `normality` | Distribution / Residual Normality | Parametric mean tests or OLS regression inference. | Assess normality (`ShapiroWilk`, skewness) with non-parametric fallback if violated. |
| `homogeneity_of_variance` | Homogeneity of Variance | Multi-group continuous outcome comparisons. | Check variance equality (`LeveneTest`) with Welch/rank-based fallback. |
| `no_target_leakage` | Zero Target & Train/Test Leakage | All predictive tasks or datasets with Stage 2 `suspected_leakage` warnings. | Confirm post-outcome variables are dropped and prep transformers fit strictly on train. |
| `multicollinearity` | Low Predictor Multicollinearity | Stage 2 detects `HIGH_MULTICOLLINEARITY` or using linear/distance models. | Check VIF/correlation structure and fall back to Ridge or feature selection. |
| `class_imbalance` | Target Class Balance Sufficiency | Classification targets with minority class imbalance. | Use stratified splits, class weights, and `PR-AUC`/`F1` metrics. |
| `feature_scale_uniformity` | Comparable Feature Scales | Stage 2 reports `SCALE_DISPARITY` before `KMeans`, `PCA`, or regularized linear fits. | Apply `StandardScaler` or `RobustScaler` to prevent large-scale columns from dominating. |
| `cluster_stability` | Cluster Assignment Stability | All clustering tasks to ensure segments are not seed/sample artifacts. | Validate cluster reproducibility via `bootstrap_ari` and alternative linkage check. |
| `other` | Custom Assumption Extension | Only when domain-specific assumptions (e.g., proportional hazards, stationarity) apply. | Custom assumption check documented with `justification`. |

</details>

### Stage 4 — Data Preparation (`rda exec-prep`)
- **What happens:** The Agent writes `prep.py` (preferring deterministic, leak-free helpers in `rda.runtime` such as `deduplicate_rows`, `drop_columns`, `normalize_string_columns`, `stratified_train_test_split`, `fit_impute_train_test`, `fit_scale_train_test`, `fit_encode_onehot_train_test`, or logging custom logic via `record_prep_step`) and runs it inside `SandboxExecutor`. Before each run, `prepared_data/` is cleared; after exit 0, `rda` computes `PrepDiffSummary` (row/column deltas, `output_columns`, SHA-256 of data outputs), `SplitInfo`, `prep_steps`, and an automatic **`PrepAudit`** verified by `validate_stage4` (`LEAKAGE_COLUMN_REMAINING`, `ID_COLUMN_REMAINING`, `DUPLICATES_REMAINING`, `TRAIN_TEST_SCHEMA_MISMATCH`, `TRAIN_TEST_OVERLAP`, `SPLIT_SEED_MISSING`, `STAGE3_PREP_OP_UNEXECUTED`) into `04_prep_result.json`.
- **Why it matters:** Bridges Stage 3 plans and Stage 5 execution without *Plan–Execution Drift*: shared deterministic helpers eliminate arbitrary pandas variations, train-only `fit_*` transforms stop data leakage, and `PrepAudit` catches leftover ID/leakage columns or split overlaps automatically.

<details>
<summary><strong>Stage 4 Deterministic Helpers (<code>rda.runtime</code>) &amp; Automated PrepAudit Checks — Click to expand</strong></summary>

**1. Deterministic & Leak-Free Helpers in `rda.runtime` (`prep_steps.json` auto-logged)**

| Helper / Op (`PrepOpId`) | Role & Leakage / Consistency Guarantee |
| :--- | :--- |
| `deduplicate_rows(df)` (`drop_duplicates`) | Drops exact duplicates, resets index deterministically, logs row delta. |
| `drop_columns(df, cols, op=...)` (`drop_column` / `flag_leakage_exclude`) | Drops identifier or suspected-leakage columns and records exclusions. |
| `normalize_string_columns(df, cols, case="lower")` (`normalize_strings`) | Strips whitespace, collapses spaces, unifies case while preserving `NaN`. |
| `stratified_train_test_split` / `random_train_test_split` (`train_test_split`) | Splits with fixed `random_state=42`, resets indices, builds `split_meta`. |
| `fit_impute_train_test` (`impute`) | Learns medians/means/modes strictly from `train_df` and fills both splits. |
| `fit_scale_train_test` (`scale_features`) | Fits `StandardScaler` / `RobustScaler` strictly on `train_df` only. |
| `fit_encode_onehot_train_test` (`encode_categorical`) | Fits `OneHotEncoder(handle_unknown='ignore')` on `train_df` with fixed column order. |
| `record_prep_step(op, columns, details, justification)` (`other`) | Escape hatch to log custom pandas transforms (requires `justification` for `other`). |

**2. Automated Post-Prep Integrity Audit (`PrepAudit` + `validate_stage4`)**
- `LEAKAGE_COLUMN_REMAINING`: flagged if declared leakage columns remain in `prepared_data/`.
- `ID_COLUMN_REMAINING`: flagged if declared identifiers remain despite `exclude_identifiers`.
- `DUPLICATES_REMAINING`: flagged if duplicates remain despite Stage 3 deduplication plan.
- `TRAIN_TEST_SCHEMA_MISMATCH` & `TRAIN_TEST_OVERLAP`: flagged if `train`/`test` differ in columns/order or share identical rows.
- `SPLIT_SEED_MISSING` & `STAGE3_PREP_OP_UNEXECUTED`: flagged if `fix_random_seed` lacked `random_state` in `split_meta.json` or planned Stage 3 `preprocessing_ops` were skipped.

</details>

### Stage 5 — Core Execution & Mining (`rda exec-analysis`)
- **What happens:** Before running `analysis.py` inside `SandboxExecutor`, `rda exec-analysis` clears stale `artifacts/`, `metrics_ledger.json`, and `assumption_checks.json`. The Agent runs statistical tests, clustering, or predictive models against the hash-verified Stage 4 output — preferring deterministic `rda.runtime` helpers (`run_srm_check`, `run_binary_ab_tests`, `run_continuous_ab_tests`, `evaluate_binary_classifier`, `evaluate_regressor`, `evaluate_kmeans_clustering`) or logging custom code via `record_metric(...)`, `record_table(...)`, and `record_assumption_check(...)`. On exit 0, `rda` re-verifies Stage 4 `prepared_data/` hashes and runs **`ExecutionAudit`** (`PREP_HASH_MISMATCH`, `NON_FINITE_METRIC_VALUE`, `NON_CANONICAL_METRIC_KEY`, `METRIC_LEDGER_BLOATED`, `STAGE3_STEP_UNCOVERED`, `STAGE3_ASSUMPTION_UNCHECKED`, `FAILED_ASSUMPTION_NO_FALLBACK`) into `05_execution_outputs.json`.
  - **Local Code Retry vs. Bounded Re-plan:** Syntax or runtime bugs are fixed locally within Stage 4/5 (`attempts[]`) without altering the plan; however, if statistical assumptions fail (e.g., severe non-normality invalidating a parametric test), the Agent records `status="failed"` with `fallback_triggered` or triggers `rda replan` with a `ReplanTrigger` (capped by `max_replans`), invalidating Stage 4–6 so the pipeline re-runs cleanly under the revised plan.
- **Why it matters:** Prevents stale artifacts across retries, eliminates arbitrary metric-key drift (`Metric key Jaccard`), anchors assumption checks to explicit outcomes/fallbacks, and guarantees every Stage 5 scalar came from hash-verified Stage 4 data.

<details>
<summary><strong>Stage 5 Deterministic Helpers (<code>rda.runtime</code>) &amp; Automated ExecutionAudit Checks — Click to expand</strong></summary>

**1. Deterministic Analysis & Assumption Helpers in `rda.runtime`**

| Helper | Canonical Outputs & Built-In Assumption Checks |
| :--- | :--- |
| `run_srm_check(df, group_col, ...)` | Records `n_total`, `n_<group>`, `srm_chi2_stat`, `srm_chi2_p_value` + `sample_ratio_mismatch` (`ChiSquareSRM`). |
| `run_binary_ab_tests(...)` | Records `<out>_<ctrl>_rate`, `<out>_<treat>_rate`, `<out>_abs_diff`, `<out>_rel_lift`, `<out>_z_p_value`, `<out>_fisher_p_value`. |
| `run_continuous_ab_tests(..., random_state=42)` | Checks `ShapiroWilk` (`normality`) & `LeveneTest` (`homogeneity_of_variance`); records Welch, Mann-Whitney U, Bootstrap 95% CI, and Winsorized Welch p-values. |
| `evaluate_binary_classifier(..., cv=5, random_state=42)` | Stratified CV on `train` + held-out `test` metrics (`cv_roc_auc_mean`, `test_roc_auc`, `test_pr_auc`, `test_f1`, `test_precision`, `test_recall`). |
| `evaluate_regressor(..., cv=5, random_state=42)` | KFold CV RMSE on `train` + held-out `test` metrics (`cv_rmse_mean`, `test_rmse`, `test_mae`, `test_r2`). |
| `evaluate_kmeans_clustering(X, k_range=..., random_state=42)` | Sweeps `k` (`clustering_k_sweep` table), logs `cluster_stability` bootstrap ARI check, and records validity indices. |
| `record_assumption_check(assumption_type, status, method, ...)` | Escape hatch to log custom assumption checks (`justification` required for `other`). |

**2. Automated Post-Execution Audit (`ExecutionAudit` + `validate_stage5`)**
- `PREP_HASH_MISMATCH`: `prepared_data/` files changed since Stage 4 (`04_prep_result.json`).
- `NON_FINITE_METRIC_VALUE` & `NON_CANONICAL_METRIC_KEY`: detects `NaN`/`Inf` metrics or non-`snake_case` keys.
- `METRIC_LEDGER_BLOATED`: flags >50 scalar metrics in ledger (recommending `record_table()`).
- `STAGE3_STEP_UNCOVERED` & `STAGE3_ASSUMPTION_UNCHECKED`: verifies planned Stage 5 `step_id`s and `assumptions_to_check` were covered.
- `FAILED_ASSUMPTION_NO_FALLBACK`: flags failed assumptions that did not log a `fallback_triggered` strategy.

</details>

### Stage 6 — Insight Synthesis & Evidence Audit (`rda describe-stage --stage 6` + `rda submit-report`)
- **What happens:**
  1. The Agent inspects Stage 6's **Semi-Open Extensible Catalog (`v1.0`)** via `rda describe-stage --stage 6`.
  2. It synthesizes `ExecutionOutputs` into a structured `FinalReport` (`06_final_report.json` and `06_final_report.md`) with an explicit `overall_verdict` (`supported`, `partially_supported`, `not_supported`, `inconclusive`, `other`), structured claim conclusion tags (`claim_type`, `support_level`, `effect_direction`, `confidence_level`), exact `evidence_keys` + `cited_values`, honest `limitations`, and `recommendations`.
  3. `rda` automatically audits **both** key existence (`evidence_coverage_rate`) **and numerical value fidelity** (`cited_value_fidelity_rate` within rounding tolerance), renders a `Match` column + Stage 5 Assumption Checks table in Markdown, and flags `CITED_VALUE_MISMATCH`, `MISSING_EVIDENCE_KEYS`, `CLAIM_WITHOUT_EVIDENCE`, `CAUSAL_OVERCLAIM_WARNING` (for observational tasks under `no_causal_claim_without_experiment`), `EMPTY_LIMITATIONS_WITH_FAILED_ASSUMPTIONS`, and `CATALOG_EXTENSION_USED`.
- **Why it matters:** Blocks "statistical hallucination" (invented or misquoted numbers), stabilizes cross-run conclusion agreement (`overall_verdict_agreement`, `claim_conclusions_jaccard`), and completes the provenance trail from raw CSV to final decision.

<details>
<summary><strong>Stage 6 Semi-Open Catalog Reference (v1.0) &amp; Value-Fidelity Audit — Click to expand</strong></summary>

> Fixed conclusion labels served by `rda describe-stage --stage 6` for `06_final_report.json`. Selecting `other` requires non-empty justification (`overall_verdict_justification` or `justification`).

**1. Overall Verdicts (`overall_verdict`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `supported` | Hypothesis / Objective Supported | Primary outcome checks pass assumption/sensitivity thresholds or modeling meets held-out criteria cleanly. | Primary empirical findings consistently support the analytical hypothesis or predictive objective. |
| `partially_supported` | Partially Supported | Primary metric succeeds but secondary metric is null, or sensitivity checks attenuate certainty. | Some outcomes or sub-hypotheses show reliable evidence while others remain null, mixed, or caveat-bound. |
| `not_supported` | Not Supported | Statistical tests show null/negative results or model generalization fails to beat baseline. | Observed evidence shows no meaningful effect or contradicts the hypothesized direction. |
| `inconclusive` | Inconclusive | Underpowered runs, unresolved SRM, unstable clustering, or conflicting primary/sensitivity tests. | Sample size, severe assumption violations, SRM, or instability prevent a reliable conclusion. |
| `other` | Custom Verdict Extension | Only when none of the fixed `overall_verdict` values reflect the report outcome. | Specialized verdict framing outside the standard options; requires `overall_verdict_justification`. |

**2. Claim Types (`claims[*].claim_type`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `primary_finding` | Primary Finding | Main claim directly addressing the Stage 1 objective. | Core analytical result answering the primary outcome, model performance, or cluster structure. |
| `secondary_finding` | Secondary Finding | Claims about secondary KPIs (e.g., `revenue_usd` alongside conversion) or feature rankings. | Supporting result on secondary outcomes, auxiliary predictors, or feature importance. |
| `assumption_and_quality` | Assumption & Data Quality Finding | Reporting whether key randomization, leakage, or distributional assumptions held. | Evidence from SRM, covariate balance, normality, variance, or data readiness checks. |
| `sensitivity_check` | Sensitivity & Robustness Check | Demonstrating whether primary conclusions survive robustness checks. | Stability comparison under winsorization, outlier exclusion, non-parametric tests, or resampling. |
| `subgroup_finding` | Subgroup / Stratified Finding | Claims specific to an entity subgroup or cluster segment. | Heterogeneity or segment-level breakdown across strata such as `device_type` or `contract_type`. |
| `other` | Custom Claim Type Extension | Only when none of the fixed `claim_type` tags fit. | Specialized claim role outside the standard categories; requires `justification`. |

**3. Support Levels (`claims[*].support_level`)**

| ID | Label | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `strong_support` | Strong Support | Low p-values/strong held-out performance consistent across robustness checks. | Clear, consistent quantitative evidence corroborated across primary and sensitivity analyses. |
| `moderate_or_tentative` | Moderate or Tentative Support | Suggestive effect where sensitivity checks or assumption caveats warrant caution. | Directional or borderline signal tempered by noise, assumption caveats, or small effect magnitude. |
| `no_significant_effect` | No Significant Effect | Null results where data supports no detectable difference. | Confidence intervals span zero or p-values remain well above significance thresholds. |
| `inconclusive_or_conflicting` | Inconclusive or Conflicting | Outlier-driven disagreement or violated test assumptions. | Parametric vs non-parametric tests disagree, or data limitations prevent firm inference. |
| `refuted` | Refuted / Opposite Evidence | Significant result in opposite direction or assumption check decisively failed. | Empirical evidence reliably contradicts the initial claim or hypothesis. |
| `other` | Custom Support Level Extension | Only when none of the standard `support_level` options apply. | Specialized evidentiary stance outside fixed options; requires `justification`. |

**4. Effect Directions (`claims[*].effect_direction`) &amp; 5. Confidence Levels (`claims[*].confidence_level`)**

| Field | ID | When to Use | Description |
| :--- | :--- | :--- | :--- |
| `effect_direction` | `positive` | Estimated delta or directional relationship is positive. | Treatment lift, positive association, above-baseline metric, or improved outcome. |
| `effect_direction` | `negative` | Estimated delta or directional relationship is negative. | Negative treatment delta, inverse association, or outcome reduction. |
| `effect_direction` | `neutral_or_none` | Null or near-zero effect findings. | Observed delta is negligible or statistically indistinguishable from zero. |
| `effect_direction` | `not_applicable` | Model discrimination, clustering validity, or goodness-of-fit diagnostics. | Non-directional metrics such as overall model ROC-AUC, cluster silhouette score, or SRM p-value. |
| `confidence_level` | `high` | Strong agreement between primary and sensitivity evidence with verified data integrity. | Well-powered, assumption-verified, and invariant across sensitivity analyses. |
| `confidence_level` | `medium` | Reasonable findings with documented secondary limitations. | Supported by primary evidence with minor caveats (e.g., moderate skew or limited sample strata). |
| `confidence_level` | `low` | Fragile findings requiring follow-up data or replication. | Exploratory, assumption-violated, high-variance, or preliminary signal only. |

</details>

---

## Quick Start

### 1. Install (Editable Mode)
Requires Python `>=3.10` (`pydantic`, `typer`, `pandas`, `numpy`, `pyarrow`, `scipy`, `scikit-learn`).

```bash
# Offline / fast editable install (if dependencies are already present)
python -m pip install --no-build-isolation --no-deps -e .

# Or standard editable install
pip install -e ".[dev]"
```

### 2. Verify CLI
```bash
rda --help
# or
python -m rda --help
```

### 3. Regenerate Pilot Datasets (Optional)
The 3 deterministic pilot CSVs (`seed=42`) are included under `datasets/`. To regenerate them:
```bash
python datasets/generate_pilot_datasets.py
```

### 4. Run Tests
```bash
pytest -v
```

---

## CLI Commands

| Stage | Command | Purpose |
| :--- | :--- | :--- |
| **0** | `rda init-run` | Create isolated `runs/<run_id>/`, set `--mode interactive\|autonomous`, hash raw data, extract `00_raw_schema.json` |
| **—** | `rda status` | Inspect `manifest.json`, completed stages, plan/approval version, and retry/replan counts |
| **1** | `rda describe-stage` | Print versioned semi-open catalog options and selection rules (`--stage 1\|2\|3\|6`; supports `--run` / `--task-type` for Stage 3) |
| **1** | `rda submit-task-spec` | Validate and save `01_task_spec.json` (checks column partition and catalog rules) |
| **2** | `rda profile-data` | Compute deterministic `02_deterministic_profile.json` with automated readiness warnings |
| **2** | `rda exec-inspect` | Run ad-hoc Stage 2 inspection script in sandbox (for baseline comparison runs) |
| **2** | `rda submit-profile` | Save Agent semantic annotations and readiness status (`02_data_profile.json`) |
| **3** | `rda submit-plan` | Validate DAG and save initial `03_plan_v1.json` |
| **3** | `rda approve-plan` | Record explicit user approval for the active plan before Stage 4 in `interactive` mode |
| **3** | `rda replan` | Record `ReplanTrigger`, advance plan version, and invalidate downstream stages |
| **4** | `rda exec-prep` | Run Stage 4 preparation script in sandbox, compute `PrepDiffSummary`, `SplitInfo` & `PrepAudit` |
| **5** | `rda exec-analysis` | Run Stage 5 analysis/mining script in sandbox, verify Stage 4 hashes, collect `metrics_ledger.json`, `assumption_checks`, `ExecutionAudit` & artifacts |
| **6** | `rda submit-report` | Audit `evidence_keys` and numerical `cited_values` fidelity against Stage 5 ledger, check causal overclaims, and render `06_final_report.md` |
| **Eval** | `rda compare-runs` | Compare 2+ independent runs stage-by-stage (Jaccard, hash match, metric variance/CV) |

---

## Using with AI Agents

1. Load or reference the Agent Skill at [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) (or invoke `/rda` in chat) — along with its schema & naming reference at [`.agents/skills/reliable-data-agent/references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) — so the Agent follows the 6-stage protocol and CLI contracts.
2. Inside Stage 4 & Stage 5 Python scripts, use [`src/rda/runtime.py`](src/rda/runtime.py) helpers:
   - **Stage 4 (Prep):** `load_raw_dataframe()`, `deduplicate_rows()`, `drop_columns()`, `normalize_string_columns()`, `stratified_train_test_split()`, `random_train_test_split()`, `fit_impute_train_test()`, `fit_scale_train_test()`, `fit_encode_onehot_train_test()`, `record_prep_step()`, `save_prepared_dataframe()`, `save_train_test()`
   - **Stage 5 (Analysis):** `load_prepared_data()`, `record_metric()`, `record_table()`, `record_assumption_check()`, `canonicalize_model_name()`, `run_srm_check()`, `run_binary_ab_tests()`, `run_continuous_ab_tests()`, `run_vif_check()`, `evaluate_binary_classifier()`, `evaluate_regressor()`, `run_permutation_importance()`, `evaluate_kmeans_clustering()`, `load_run_context()`

---

## Empirical Comparison & Baseline Archive

- The original Phase 1 baseline is archived on branch `vanila` (`be6caa9`) for controlled ablation studies.
- In a controlled 3-way blind ablation (`3 × vanila` → `3 × Hà v1` → `3 × Hà v2`) on the real-world Kaggle *Credit Risk Dataset* (`32,581 × 12`, see [`docs/report/credit_risk_vanila_vs_ha_experiment.md`](docs/report/credit_risk_vanila_vs_ha_experiment.md)):
  - **Stage 3 (`Selected methods Jaccard`):** `0.5946 → 0.7659 → 0.844` (`+41.9%` vs. `vanila`), with `1.0` agreement on `split_strategy` and `assumptions`.
  - **Stage 4 (`Prepared shape` & `Output hash agreement`):** `0.3333 → 0.6667 → 1.0`, reaching `0` remaining missing values and **bit-for-bit identical** `train.parquet` / `test.parquet` / `split_meta.json` SHA-256 across all `3/3` runs in `Hà v2`.
  - **Stage 5 (`Metric key Jaccard` & Stability):** jumped `0.1001 → 0.1393 → 0.6169` (`6.2×` vs. `vanila`), with `24` shared `3/3` numeric metrics (`18/24` at `Std = 0.0, CV = 0.0`), `max_vif = 3.796917` (`CV = 0.0`), and `HistGradientBoosting` achieving `test ROC-AUC = 0.945359` (`CV = 0.0`).
  - **Stage 6 (Evidence fidelity):** `Cited evidence Jaccard` jumped `0.0809 → 0.1076 → 0.5021` (`6.2×`), with `100%` numerical citation fidelity (`107/107` in `v1`, `122/122` in `v2`, `0` mismatches).

---

## Pilot Datasets (`datasets/`)

Three deterministic synthetic datasets (`seed=42`) with planted analytical traps for testing EDA, classification, hypothesis testing, and clustering. See [`datasets/PILOT_TASKS.md`](datasets/PILOT_TASKS.md) for benchmark queries and evaluator notes.

| Dataset | Shape | Target Tasks | Planted Traps |
| :--- | :--- | :--- | :--- |
| `datasets/ecommerce_churn.csv` | `800 × 9` | EDA, Classification | Numeric ID, 12 duplicate rows, missing values, extreme outliers, dirty string casing/whitespace, class imbalance, post-event target leakage (`post_churn_survey_score`) |
| `datasets/ab_pricing_experiment.csv` | `600 × 6` | Hypothesis Testing, EDA | Numeric ID, missingness, zero-inflated skewed revenue + 6 extreme whales distorting parametric t-tests |
| `datasets/retail_customer_segments.csv` | `500 × 6` | Clustering, EDA | Numeric ID, 4 latent segments across wide feature scales, multicollinearity, missingness, extreme outliers |

---

## Project Layout & Documentation

- [`docs/WORKFLOW_6_STAGES.md`](docs/WORKFLOW_6_STAGES.md) — Formal 6-stage specification, artifact contracts, retry vs. bounded replan semantics, and `PolicyHook` extension points
- [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md) — Detailed directory tree and file-by-file reference
- [`docs/report/credit_risk_vanila_vs_ha_experiment.md`](docs/report/credit_risk_vanila_vs_ha_experiment.md) — Empirical consistency ablation report (`vanila` vs. upgraded Stage 1–6 on Credit Risk Dataset)
- [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) — Agent operating instructions (`/rda`) and [`references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) schema cheat sheet
- `src/rda/` — Core package (`cli.py`, `runtime.py`, `catalogs/`, `schemas/`, `core/`, `tools/`, `policies/`, `eval/`)
- `tests/` — Automated unit and end-to-end integration tests

---

## Development Status

- [x] **Phase 1 (Complete — archived on branch `vanila` @ `be6caa9`):** End-to-end 6-stage (+ Stage 0) `rda` CLI & Python package, `StageGatekeeper`, `SandboxExecutor`, `VanillaPolicy`, `compare-runs`, pilot datasets, and baseline test suite.
- [x] **Phase 2A (Complete — Stage 1–6 Consistency Upgrades):** Interactive/autonomous modes with Stage 3 plan approval gate, `/rda` Agent Skill, Semi-Open Extensible Catalogs (`v1.0` for Stages 1, 2, 6; `v1.1` for Stage 3 with `HistGradientBoosting`), task-aware profiler & hybrid sandbox inspection, deterministic `rda.runtime` Stage 4–5 helpers (including `canonicalize_model_name`, `run_vif_check`, `run_permutation_importance`), `PrepAudit` / `ExecutionAudit`, numerical `cited_value_fidelity_rate` audit, expanded `compare-runs` (with `>=2` run partial-overlap stats), `31/31` passing `pytest` suite, and 3-way real-world ablation report (`docs/report/credit_risk_vanila_vs_ha_experiment.md`).
- [ ] **Phase 2B (Next):** Formalize `ConsistencyPolicy` (addressing `step_id` naming & Stage 6 claim-type drift).
- [ ] **Phase 3 (Planned):** Extend policy framework to Robustness, Predictability, and Safety dimensions.
