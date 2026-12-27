[English](README.md) | [Tiếng Việt](README.vi.md)

# Reliable Data-Agent (`rda`)

[![Python >=3.10](https://img.shields.io/badge/Python-%3E%3D3.10-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)
[![Agent Skill: /rda](https://img.shields.io/badge/Agent%20Skill-%2Frda-0e7490)](.agents/skills/reliable-data-agent/SKILL.md)
[![Process-Level Reliability](https://img.shields.io/badge/Focus-Process--Level%20Reliability-0f2942)](#why-rda)

**A 6-Stage (+ Stage 0 Deterministic Ingestion) Workflow Protocol, Sandboxed CLI Toolset, and Agent Skill (`/rda`) for Reliable Agentic Tabular Data Analysis & Mining.**

`rda` separates **agentic reasoning** (task interpretation, DAG planning, script authoring, insight synthesis) from **deterministic tooling** (schema snapshotting, profiling, stage gatekeeping, isolated sandbox execution, SHA-256 provenance, and cross-run consistency comparison).

### Table of Contents
- [Why RDA?](#why-rda)
- [How It Works](#how-it-works)
- [Stages & Rationale](#stages--rationale)
- [Installation Guide](#installation-guide)
- [Usage with AI Agents](#usage-with-ai-agents)
- [CLI Commands](#cli-commands)
- [Empirical Comparison](#empirical-comparison)
- [Project Structure](#project-structure)
- [Scope, Limitations & Roadmap](#scope-limitations--roadmap)
- [Contributing & Feedback](#contributing--feedback)
- [Authors, License & Citation](#authors-license--citation)
- [References](#references)

---

## Why RDA?

- **Challenges of Autonomous Data Agents:** LLM-based agents can decompose tasks, call tools, and execute code at L2–L3 autonomy levels (*Zhu et al., 2025*). However, real-world operational datasets are rarely AI-ready (*Data Readiness*: mixed formats, implicit semantics, duplicates, post-outcome leakage traps).
- **Compounding Drift in Unconstrained Runs:** Without a structured protocol, intermediate choices (feature selection, splitting, preprocessing, model choice) diverge across runs — producing plausible-sounding insights that **change from run to run**, **lack numerical grounding**, and **cannot be audited**.
- **RDA's Approach — Process-Level Reliability:** Rather than evaluating reports post-hoc, `rda` embeds deterministic checks, verification gates, and provenance tracking across all 6 stages, anchored in the 4 core agent reliability dimensions (*Rabanser et al., 2026*: **Consistency**, **Robustness**, extending toward **Predictability** & **Safety**) plus two data-analysis enablers: **Groundedness** and **Traceability**.

---

## How It Works

![RDA 6-Stage Workflow Diagram](docs/assets/rda_workflow_en.svg)

### Stage Inputs & Outputs

- **`Stage 0` (Ingestion):** Raw tabular file (`CSV`/`Parquet`) + user query → `00_raw_schema.json` (real column names, dtypes, 5 sample rows, `SHA-256`).
- **`Stage 1` (Task Formulation):** `00_raw_schema.json` + query → `01_task_spec.json` (`task_type`, target column, full column-role partition).
- **`Stage 2` (Data Profiling):** Raw data + `01_task_spec.json` → `02_deterministic_profile.json` and `02_data_profile.json` (anomalies, semantics, `readiness_status`).
- **`Stage 3` (Analytical Planning):** `01_task_spec.json` + `02_data_profile.json` → `03_plan_v{k}.json` (acyclic DAG, methods, assumptions, `split_strategy`); revised via `03_replan_trigger_v{k}.json` on `rda replan`.
- **`Stage 4` (Data Preparation):** Raw data + `03_plan_v{k}.json` (approved in `interactive` mode) → `04_prep_result.json` + `workspace/prepared_data/` (`train`/`test`/`split_meta`, `PrepAudit`, `SHA-256`).
- **`Stage 5` (Core Execution & Mining):** `workspace/prepared_data/` + `03_plan_v{k}.json` → `05_execution_outputs.json` + `workspace/metrics_ledger.json` (`assumption_checks`, `ExecutionAudit`, tables/figures).
- **`Stage 6` (Insight Synthesis & Audit):** `05_execution_outputs.json` + `metrics_ledger.json` → `06_final_report.json` + `06_final_report.md` (with `evidence_audit` & `cited_value_fidelity_rate`).

### Core Safeguards
- **`StageGatekeeper`**: Enforces sequential stage completion, verifies referenced columns exist in raw data, validates `AnalysisPlan` as an acyclic DAG, enforces user plan approval in `interactive` mode, and caps `max_replans`.
- **`SandboxExecutor`**: Runs Agent-authored preparation and analysis scripts in isolated subprocesses with UTF-8 stdio and timeouts.
- **`RunManager` & `trace.jsonl`**: Persists every stage artifact, script snapshot, SHA-256 hash, and execution attempt inside `runs/<run_id>/`.
- **Pluggable `PolicyHooks`**: Enforces cross-stage checks (`validate_stage1`–`validate_stage6`) and lets you plug in custom reliability policies as the system grows.

---

## Stages & Rationale

Each stage separates **agentic reasoning** from **deterministic verification and provenance locking**, targeting a specific failure mode or source of variance in automated data analysis:

### `Stage 0` — Deterministic Ingestion

**Command:** `rda init-run`

- Creates an isolated `runs/<run_id>/` workspace, copies the raw dataset intact, and computes its `SHA-256` hash.
- Deterministically extracts real column names, dtypes, null/unique counts, and 5 sample rows into `00_raw_schema.json`.

> **Why it matters:** Guarantees input immutability and grounds the Agent in the real schema from the start, preventing hallucinated column names.

---

### `Stage 1` — Task Formulation

**Commands:** `rda describe-stage --stage 1` → `rda submit-task-spec`

- Using the **Semi-Open Catalog (`v1.0`)**, the Agent picks `task_type`, `inference_goal`, `required_deliverables`, `methodological_constraints`, and partitions **every** raw column in `column_roles` (keeping a justified `other` escape hatch).
- `StageGatekeeper` verifies that every referenced column exists and the partition is complete.

> **Why it matters:** Eliminates scope and column-role drift across repeated runs without boxing out unfamiliar tasks.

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

---

### `Stage 2` — Data Inspection & Profiling

**Commands:** `rda describe-stage --stage 2` + `rda profile-data` / `rda exec-inspect` → `rda submit-profile`

- Runs task-aware `rda profile-data` to detect silent traps (missingness, duplicates, dirty strings, `zero_inflation`, leakage, multicollinearity, scale disparity, SRM), with optional `rda exec-inspect` sandbox checks (`hybrid` / `ad_hoc_sandbox`).
- The Agent tags semantic roles and anomalies/actions via **Catalog `v1.0`**, setting `readiness_status` (`blocked` hard-stops Stage 3).

> **Why it matters:** Catches real-world data traps consistently while keeping a justified escape hatch for domain-specific inspection.

<details>
<summary><strong>Stage 2 Sandbox Mechanism (<code>rda exec-inspect</code>) — Role, 3 Modes & Quick Try</strong></summary>

In Stage 2, inspecting the raw dataset supports **3 `profiling_mode` options**:

| Mode (`profiling_mode`) | CLI Command(s) | When to Use | Benefit in Practice |
| :--- | :--- | :--- | :--- |
| `standardized_tool` (Default) | `rda profile-data` | Standard workflows: uses the task-aware deterministic profiler so core traps are never missed. | Guarantees 100% deterministic baseline checks across repeated runs. |
| `hybrid` | `rda profile-data` **+** `rda exec-inspect` | When custom domain/cross-column checks are needed beyond fixed heuristics (e.g., impossible domain ranges, mixed date strings, cross-column contradictions). | Keeps core coverage while remaining flexible for domain-specific anomalies. |
| `ad_hoc_sandbox` | `rda exec-inspect` only | When you want the Agent to run a completely custom exploration script inside the isolated sandbox. | Full flexibility with SHA-256 script tracking and enforced timeouts. |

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

---

### `Stage 3` — Analytical Planning & Approval Gate

**Commands:** `rda describe-stage --stage 3` + `rda submit-plan` → `rda approve-plan` / `rda replan`

- Using the task-filtered **Semi-Open Catalog (`v1.1`)** and **Decision Playbook**, the Agent builds an acyclic **DAG** (`03_plan_v{k}.json`) covering Stage 4/5 steps, `preprocessing_ops`, atomic methods, metrics, assumptions + fallbacks, `split_strategy`, and fixed `random_state`.
- In `--mode interactive`, execution pauses for user approval via `rda approve-plan`; in `--mode autonomous`, the workflow runs end-to-end without pausing.

> **Why it matters:** Constrains the biggest source of methodological divergence using standardized options, Stage 1–2 cross-checks, and human sign-off before execution.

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

---

### `Stage 4` — Data Preparation

**Command:** `rda exec-prep`

- Runs `prep.py` inside `SandboxExecutor` using deterministic, leak-free `rda.runtime` helpers (deduplication, ID/leakage drop, string normalization, splitting, and train-only `fit_*` transforms).
- Automatically computes row/column deltas, `SHA-256` hashes, and runs **`PrepAudit`** (leftover ID/leakage, duplicates, schema mismatch, or `train`/`test` overlap).

> **Why it matters:** Eliminates *Plan–Execution Drift*, prevents train/test leakage, and drives repeated runs toward reproducible prepared data.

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

---

### `Stage 5` — Core Execution & Mining

**Command:** `rda exec-analysis`

- Clears stale artifacts, then runs `analysis.py` in the sandbox against hash-verified Stage 4 outputs via deterministic `rda.runtime` helpers, logging `metrics_ledger.json` and `assumption_checks`.
- Re-verifies `SHA-256` and runs **`ExecutionAudit`**, separating *local code retry* (syntax bugs) from *bounded replan* (`rda replan` on violated assumptions).

> **Why it matters:** Prevents stale outputs, standardizes metric keys, pairs assumption checks with explicit fallbacks, and ties every number to verified Stage 4 data.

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

---

### `Stage 6` — Insight Synthesis & Evidence Audit

**Commands:** `rda describe-stage --stage 6` + `rda submit-report`

- Using **Catalog `v1.0`**, the Agent writes `FinalReport` (`overall_verdict`, claim tags, `evidence_keys`, `cited_values`, `limitations`, `recommendations`).
- `rda` audits key coverage (`evidence_coverage_rate`), checks cited numbers directly against Stage 5 (`cited_value_fidelity_rate`), flags causal overclaims (`CAUSAL_OVERCLAIM_WARNING`), and renders `06_final_report.md`.

> **Why it matters:** Blocks statistical hallucination, stabilizes final conclusions across runs, and completes the provenance chain from raw CSV to recommendation.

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

## Installation Guide

### 1. Clone & Install (Editable Mode)
Requires Python `>=3.10` (`pydantic`, `typer`, `pandas`, `numpy`, `pyarrow`, `scipy`, `scikit-learn`).

```bash
git clone https://github.com/vha06/rda.git
cd rda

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

### 3. Sample Datasets (Optional)
Three deterministic sample CSVs (`seed=42`) are included under `datasets/`. To regenerate them:
```bash
python datasets/generate_pilot_datasets.py
```

### 4. Run Tests
```bash
pytest -v
```

---

## Usage with AI Agents

### 1. Activate the Agent Skill (`/rda`)
- The skill package lives at [`.agents/skills/reliable-data-agent/`](.agents/skills/reliable-data-agent/SKILL.md) (containing `SKILL.md` and `references/schemas_and_conventions.md`).
- When opening this repository in Agent-Skills-compatible coding agents (such as **Antigravity**, **Claude Code**, **Cursor**, **Codex CLI**, etc.), the `/rda` skill is discovered automatically. To use it in another project, copy `.agents/skills/reliable-data-agent/` and make sure the `rda` CLI is installed in your Python environment.

### 2. Two Execution Modes
- **`interactive` (Default with a user):** Runs `Stage 0` through `Stage 3`, presents a concise summary of `TaskSpec`, `DataProfile`, and `AnalysisPlan`, and **pauses for your confirmation** (`rda approve-plan`) before running preparation or modeling scripts.
- **`autonomous`:** Runs `Stage 0 → Stage 6` end-to-end without pausing — intended for multi-run consistency benchmarks (`rda compare-runs`).

### 3. Example Prompt
```text
Use the /rda skill to analyze datasets/ecommerce_churn.csv:
identify key drivers of customer churn, build and evaluate a churn risk
prediction model, and provide actionable operational recommendations.
```

All outputs and audit artifacts are stored cleanly in an isolated `runs/<run_id>/` directory:
- `06_final_report.md` & `06_final_report.json`: Final analytical report with automated evidence & numerical fidelity audit.
- `workspace/metrics_ledger.json`: Canonical Stage 5 quantitative ledger (source of truth for 100% of cited figures).
- `trace.jsonl` & `manifest.json`: Full execution trace, `SHA-256` integrity hashes, and script snapshots.

### 4. Compare Consistency Across Runs (Optional)
```bash
rda compare-runs --runs run_01 run_02 run_03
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
| **2** | `rda exec-inspect` | Run custom Stage 2 data inspection scripts inside the isolated sandbox |
| **2** | `rda submit-profile` | Save Agent semantic annotations and readiness status (`02_data_profile.json`) |
| **3** | `rda submit-plan` | Validate DAG and save initial `03_plan_v1.json` |
| **3** | `rda approve-plan` | Record explicit user approval for the active plan before Stage 4 in `interactive` mode |
| **3** | `rda replan` | Record `ReplanTrigger`, advance plan version, and invalidate downstream stages |
| **4** | `rda exec-prep` | Run Stage 4 preparation script in sandbox, compute `PrepDiffSummary`, `SplitInfo` & `PrepAudit` |
| **5** | `rda exec-analysis` | Run Stage 5 analysis/mining script in sandbox, verify Stage 4 hashes, collect `metrics_ledger.json`, `assumption_checks`, `ExecutionAudit` & artifacts |
| **6** | `rda submit-report` | Audit `evidence_keys` and numerical `cited_values` fidelity against Stage 5 ledger, check causal overclaims, and render `06_final_report.md` |
| **Eval** | `rda compare-runs` | Compare 2+ independent runs stage-by-stage (Jaccard, hash match, metric variance/CV) |

---

## Empirical Comparison

### 4 Consistency & Audit Metrics ($k$ Independent Runs)
1. **Exact Agreement:** $\text{Agreement} = \frac{\max_v \text{count}(v)}{k} \in [1/k, 1]$ — for single-valued decisions (task type, target column, split strategy, Stage 4 shape & SHA-256, final champion model, overall verdict).
2. **Mean Pairwise Jaccard:** $\bar{J} = \frac{1}{\binom{k}{2}} \sum_{i < j} \frac{|A_i \cap A_j|}{|A_i \cup A_j|} \in [0, 1]$ — for set-valued decisions (feature sets, Stage 2 anomalies, Stage 3 methods, metric keys, cited evidence).
3. **Coefficient of Variation (CV):** $CV = \frac{s}{|\bar{x}|} \times 100\%$ — for quantitative metrics (ROC-AUC, PR-AUC, F1, feature importance, train/test row counts); `0%` means exact match.
4. **Evidence Fidelity & Coverage:** $\text{Fidelity} = \frac{N_{\text{matched}}}{N_{\text{checked}}}$ (rounding tolerance $\le 0.1\%$) — checks cited report numbers against Stage 5 `metrics_ledger.json`; `Coverage` measures the share of claims linked to valid evidence keys.

### 3-Run Blind Comparison (`k = 3`): `Raw Agent` vs. `RDA`

- **Dataset:** [Hotel Booking Demand (Kaggle)](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand) — `hotel_bookings.csv` (`119,390 × 32`)
- **Analysis Prompt (identical across both groups):**
  > *"Analyze the factors influencing hotel booking cancellations (`is_canceled`) from `hotel_bookings.csv`, build and evaluate a predictive model for cancellation risk on new bookings, and derive operational insights and booking-management recommendations."*

| Criterion | Raw Agent | Consistency | RDA | Consistency |
| :--- | :--- | :--- | :--- | :--- |
| **File Structure** | 45 / 30 / 39 files (3 layouts) | `Jaccard = 0.031` | 00→06 standard (3/3) | **`Jaccard = 1.0`** |
| **Split Cutoff / Strategy** | `<03 · <05 · <01/2017` | `3/3 different` | Stratified 80/20 (3/3) | **`Agreement = 1.0`** |
| **Train / Test Rows** | 78.7–97.2k / 22.2–40.7k | `CV 10.6% / 29.1%` | 69,704 / 17,426 (3/3) | **`CV = 0.0%`** |
| **High-Cardinality Encoding** | top 25 · 25/30/15 · Target | `3 different methods` | `top_k = 15` on train | **`Agreement = 1.0`** |
| **Feature Set** | 45 / 45 / 41 features | `Jaccard = 0.498` | 29 clean features (3/3) | **`Jaccard = 1.0`** |
| **Model Variants** | 7 different variants | `Jaccard = 0.315` | LR · RF · HGB (3/3) | **`Jaccard = 1.0`** |
| **Final Champion Model** | HGB-TW · Ens(2) · Ens(3) | `3/3 different` | HGB (3/3 runs) | **`Agreement = 1.0`** |
| **HGB AUC / F1** | 0.860–0.870 / 0.669–0.687 | `CV 0.63% / 1.32%` | 0.9156 / 0.7219 (3/3) | **`CV = 0.0%`** |
| **RF AUC / F1** | 0.842–0.867 / 0.644–0.678 | `CV 1.60% / 2.56%` | 0.9149 / 0.7045 (3/3) | **`CV 0.025% / 0.21%`** |
| **Top-1..4 Importance** | Top-1: 0.114 / 0.132 / 0.086 | `CV 10.1–21.0%` | `country_PRT` #1 (3/3) | **`CV 0.08–0.46%`** |
| **Audit & Traceability** | No hash, manual check | `Manual` | SHA-256 · 111/111 values | **`Fidelity = 100%`** |

> **Note:** Absolute ROC-AUC values are evaluated under different split protocols (`Raw Agent` independently chose Out-of-Time temporal splits, whereas `RDA` used `Stratified 80/20`), so this table compares **cross-run consistency and auditability across 3 independent runs** rather than raw model score.

#### Summary of Conclusions Across 3 Independent Runs

- **Conclusions from 3 `Raw Agent` Reports** *(Divergent · Inconsistent)*
  - Recommended **3 different final models** (`HGB-TW`, `Ensemble 2`, `Ensemble 3`) with Champion F1 fluctuating across **0.671–0.740** (`CV = 4.87%`).
  - Used 3 different temporal split cutoffs, retained duplicate rows in training (`37.0%` raw cancellation rate), and showed high variance in Top-1..4 feature importance weights (`CV 10.1–21.0%`).
- **Conclusions from 3 `RDA` Reports** *(3/3 Convergent · 100% Audited)*
  - All 3/3 runs selected **HistGradientBoosting** on `87,130` clean bookings (`27.28%` cancellation rate), reproducing **ROC-AUC = 0.9156 | PR-AUC = 0.8023 | F1 = 0.7219** (`CV = 0.0%`).
  - All 3/3 runs matched the Top-3 risk drivers (**#1 `country_PRT`**, #2 required car parking spaces, #3 Online TA), confirmed higher cancellation rates for City Hotel vs. Resort Hotel (`29.8%` vs. `23.3%`), and retained `AUC ≈ 0.908` even after dropping booking-lifecycle features.

---

## Project Structure

```text
rda/
├── .gitignore                                  # Git ignore rules
├── LICENSE                                     # MIT License
├── pyproject.toml                              # Python package & CLI config
├── README.md                                   # Project overview (English)
├── README.vi.md                                # Project overview (Vietnamese)
│
├── .agents/
│   └── skills/
│       └── reliable-data-agent/
│           ├── SKILL.md                        # Agent Skill guide (/rda)
│           └── references/
│               └── schemas_and_conventions.md  # Schema & naming reference
│
├── docs/
│   ├── PROJECT_STRUCTURE.md                    # Project directory structure
│   ├── WORKFLOW_6_STAGES.md                    # 6-stage workflow specification
│   ├── assets/                                 # SVG workflow diagrams
│   │   ├── rda_workflow_en.svg                 # Workflow diagram (English)
│   │   └── rda_workflow_vi.svg                 # Workflow diagram (Vietnamese)
│   └── report/                                 # Local reports (gitignored)
│
├── datasets/
│   ├── generate_pilot_datasets.py              # Sample data generator script
│   ├── PILOT_TASKS.md                          # Sample datasets & tasks overview
│   ├── ecommerce_churn.csv                     # Sample data: Classification
│   ├── ab_pricing_experiment.csv               # Sample data: A/B Testing
│   └── retail_customer_segments.csv            # Sample data: Clustering
│
├── src/
│   └── rda/
│       ├── __init__.py                         # Package declaration
│       ├── __main__.py                         # CLI entry (python -m rda)
│       ├── cli.py                              # CLI commands
│       ├── runtime.py                          # Stage 4 & 5 helper functions
│       │
│       ├── catalogs/                           # Semi-open stage catalogs
│       │   ├── __init__.py                     # Catalog exports
│       │   ├── stage1_catalog.py               # Stage 1 catalog (v1.0)
│       │   ├── stage2_catalog.py               # Stage 2 catalog (v1.0)
│       │   ├── stage3_catalog.py               # Stage 3 catalog (v1.1)
│       │   └── stage6_catalog.py               # Stage 6 catalog (v1.0)
│       │
│       ├── schemas/                            # Pydantic data schemas
│       │   ├── __init__.py                     # Schema exports
│       │   ├── trace.py                        # Run state & trace logs
│       │   ├── stage0_schema.py                # Stage 0 schema
│       │   ├── stage1_task.py                  # Stage 1 schema
│       │   ├── stage2_profile.py               # Stage 2 schema
│       │   ├── stage3_plan.py                  # Stage 3 schema
│       │   ├── stage4_prep.py                  # Stage 4 schema
│       │   ├── stage5_execution.py             # Stage 5 schema
│       │   └── stage6_report.py                # Stage 6 schema
│       │
│       ├── core/                               # Core orchestration layer
│       │   ├── __init__.py                     # Core exports
│       │   ├── state.py                        # State & SHA-256 management
│       │   ├── gatekeeper.py                   # Stage transition gatekeeper
│       │   └── sandbox.py                      # Isolated script sandbox
│       │
│       ├── tools/                              # Stage execution tools
│       │   ├── __init__.py                     # Tool exports
│       │   ├── ingestion.py                    # Schema ingestion (Stage 0)
│       │   ├── profiler.py                     # Data profiling (Stage 2)
│       │   ├── runner.py                       # Sandbox runner (Stages 2, 4, 5)
│       │   └── reporter.py                     # Audit & report output (Stage 6)
│       │
│       ├── policies/                           # Pluggable validation policies
│       │   ├── __init__.py                     # Policy registry
│       │   ├── base.py                         # Base policy interface
│       │   └── vanilla.py                      # Default validation policy
│       │
│       └── eval/                               # Cross-run evaluation
│           ├── __init__.py                     # Eval exports
│           └── comparator.py                   # Cross-run consistency comparator
│
├── tests/                                      # Automated pytest suite
│   ├── test_schemas_and_gatekeeper.py          # Schema & gatekeeper tests
│   ├── test_profiler_and_sandbox.py            # Profiler & sandbox tests
│   └── test_end_to_end_flow.py                 # End-to-end flow tests (0→6)
│
└── runs/                                       # Runtime outputs (gitignored)
```

---

## Scope, Limitations & Roadmap

### Scope
- Designed for **structured tabular datasets** (`CSV`, `Parquet`) at the agentic workflow level.
- Does not train or fine-tune foundation LLMs, and is not intended to replace enterprise data engineering / ETL infrastructure.

### Current Limitations
1. **Evaluation Scale:** Controlled cross-run experiments currently cover `k = 3` independent runs on a single LLM family, focusing primarily on classification and clustering tasks.
2. **Stage 3 Method Coverage:** The built-in Stage 3 catalog focuses on core `scikit-learn` estimators and has not yet bundled specialized methods such as `XGBoost`/`LightGBM`, `DBSCAN`, `TargetEncoder`, or automated Out-of-Time splitting rules.
3. **Reliability Before Raw Score Tuning:** Current development prioritizes cross-run consistency and process auditability over aggressive predictive accuracy optimization.
4. **Unquantified Cost & Latency Overhead:** Adding 6-stage gates and auditing may increase token usage and runtime, which has not yet been quantitatively benchmarked.

### Roadmap
- Expand evaluation scale (`k = 5`, regression benchmarks, and multi-LLM cross-comparisons).
- Extend the Stage 3 Playbook (`XGBoost`/`LightGBM`, `DBSCAN`, Out-of-Time splitting) and refine Stage 2–4 preprocessing utilities.
- Deepen **Consistency** and **Robustness** mechanisms, then extend to **Predictability**, **Safety**, and downstream accuracy optimization.

---

## Contributing & Feedback

Contributions, real-world test reports, and feedback from the community are warmly welcome:
- **Bug Reports & Suggestions:** Open a [GitHub Issue](https://github.com/vha06/rda/issues) for setup issues, edge-case datasets, or workflow improvements.
- **Trial Cases:** Share new tabular datasets or prompts to help stress-test RDA's consistency and robustness.
- **Pull Requests:** Contribute new Stage 3 catalog methods, deterministic helpers in `src/rda/runtime.py`, or custom validation policies in `src/rda/policies/`.

---

## Authors, License & Citation

- **Authors:** Chu Việt Hà, Bùi Quang Lê
- **License:** Released under the [MIT License](LICENSE).

If you use or build upon the `RDA` framework in your research or projects, please cite:

```bibtex
@software{chu2026rda,
  author  = {Chu, Viet Ha and Bui, Quang Le},
  title   = {Reliable Data-Agent (RDA): Process-Level Reliability Framework for Agentic Tabular Data Analysis and Mining},
  year    = {2026},
  url     = {https://github.com/vha06/rda},
  license = {MIT}
}
```

---

## References

1. Rabanser, S., Kapoor, S., Kirgis, P., Liu, K., Utpala, S., & Narayanan, A. (2026). *Towards a Science of AI Agent Reliability*. International Conference on Machine Learning (ICML 2026). [arXiv:2602.16666](https://arxiv.org/abs/2602.16666)
2. Zhu, Y., et al. (2025). *A Survey of Data Agents: Emerging Paradigm or Overstated Hype?* [arXiv:2510.23587](https://arxiv.org/abs/2510.23587)
3. Fu, Y., Wang, D., Ying, W., Zhang, X., Liu, H., & Pei, J. (2025). *Autonomous Data Agents: A New Opportunity for Smart Data*. [arXiv:2509.18710](https://arxiv.org/abs/2509.18710)
4. Yao, S., Shinn, N., Razavi, P., & Narasimhan, K. (2024). *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains*. [arXiv:2406.12045](https://arxiv.org/abs/2406.12045)
5. António, N., de Almeida, A., & Nunes, L. (2019). *Hotel booking demand datasets*. Data in Brief, 22, 41–49. [doi:10.1016/j.dib.2018.11.126](https://doi.org/10.1016/j.dib.2018.11.126)
