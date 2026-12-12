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

### Stage 2 — Data Inspection & Profiling (`rda profile-data` / `rda exec-inspect` → `rda submit-profile`)
- **What happens:** In standard mode, `rda profile-data` computes a deterministic `02_deterministic_profile.json` (descriptive stats, quantiles, skewness, IQR outliers, high numeric correlations, target class balance, and automated warnings such as `POSSIBLE_ID_COLUMN`, `DUPLICATE_ROWS`, `HIGH_MISSINGNESS`, `STRING_WHITESPACE_OR_CASING`, `CLASS_IMBALANCE`). An ad-hoc `rda exec-inspect` path is also available for unassisted baseline ablation. The Agent then assigns semantic column roles (such as `id` or `potential_leakage`) and records a `readiness_status` (`ready`, `ready_with_cleaning`, `blocked`) in `02_data_profile.json`.
- **Why it matters:** Real-world tables contain silent traps (numeric IDs, dirty categories, leakage columns, non-normality). Performing context-aware readiness checks *before* planning prevents "garbage in, plausible-sounding garbage out."

### Stage 3 — Analytical Planning & Approval Gate (`rda submit-plan` → `rda approve-plan` / `rda replan`)
- **What happens:** The Agent decomposes the task into an acyclic execution **DAG** (`03_plan_v{k}.json`) specifying ordered steps (`stage4_prep` / `stage5_execution`), preprocessing decisions, `selected_methods`, `evaluation_metrics`, `assumptions_to_check` with fallback strategies, and `split_strategy`.
  - **Interactive Gate (`--mode interactive`, default):** Execution pauses here so the Agent presents `TaskSpec`, `DataProfile`, and `AnalysisPlan` to the user; `StageGatekeeper` blocks Stage 4 until `rda approve-plan` records user confirmation.
  - **Autonomous Mode (`--mode autonomous`):** Proceeds automatically for blind multi-run consistency experiments (`pass^k`).
- **Why it matters:** Stage 3 is the primary source of methodological divergence. Requiring an explicit, acyclic DAG plus assumption-fallback pairs (and human alignment in interactive mode) prevents impulsive coding and makes strategy changes auditable.

### Stage 4 — Data Preparation (`rda exec-prep`)
- **What happens:** The Agent writes a preparation script using `rda.runtime` (`load_raw_dataframe`, `save_prepared_dataframe`, `save_train_test`) and executes it inside `SandboxExecutor`. Before each run, `prepared_data/` is cleared; after exit 0, `rda` computes `PrepDiffSummary` (before/after row & column counts, missing-value delta, SHA-256 of outputs) and `SplitInfo` into `04_prep_result.json`.
- **Why it matters:** Isolates data cleaning and train/test splitting from modeling, enforces clean-before-split / fit-on-train-only discipline to prevent data leakage, and produces a hash-verified dataset snapshot for Stage 5.

### Stage 5 — Core Execution & Mining (`rda exec-analysis`)
- **What happens:** The Agent runs statistical tests, clustering, or predictive models against the hash-verified Stage 4 output inside `SandboxExecutor`, logging structured scalar findings via `record_metric(...)` into `workspace/metrics_ledger.json` and summary breakdowns via `record_table(...)` into `artifacts/tables/`. Outputs are captured in `05_execution_outputs.json`.
  - **Local Code Retry vs. Bounded Re-plan:** Syntax or runtime bugs are fixed locally within Stage 4/5 (`attempts[]`) without altering the plan; however, if statistical assumptions fail (e.g., severe non-normality invalidating a parametric test), the Agent triggers `rda replan` with a `ReplanTrigger` (capped by `max_replans`), invalidating Stage 4–6 so the pipeline re-runs cleanly under the revised plan.
- **Why it matters:** Prevents silent methodological failures via assumption checks and bounded re-planning, while extracting machine-readable quantitative evidence instead of relying solely on free-text `stdout`.

### Stage 6 — Insight Synthesis & Evidence Audit (`rda submit-report`)
- **What happens:** The Agent synthesizes `ExecutionOutputs` into a structured `FinalReport` (`06_final_report.json` and `06_final_report.md`), linking every `AnalyticalClaim` to explicit `evidence_keys` and `cited_values`, plus honest `limitations` and `recommendations`. `rda` automatically audits every cited key against Stage 5 `metrics_ledger.json` and records `evidence_coverage_rate`.
- **Why it matters:** Blocks "statistical hallucination" by anchoring every narrative claim to verifiable numerical artifacts computed in Stage 5 and creates an end-to-end provenance trail from raw CSV to final conclusion.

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
| **1** | `rda describe-stage` | Print versioned semi-open catalog options and selection rules (`--stage 1`) |
| **1** | `rda submit-task-spec` | Validate and save `01_task_spec.json` (checks column partition and catalog rules) |
| **2** | `rda profile-data` | Compute deterministic `02_deterministic_profile.json` with automated readiness warnings |
| **2** | `rda exec-inspect` | Run ad-hoc Stage 2 inspection script in sandbox (for baseline comparison runs) |
| **2** | `rda submit-profile` | Save Agent semantic annotations and readiness status (`02_data_profile.json`) |
| **3** | `rda submit-plan` | Validate DAG and save initial `03_plan_v1.json` |
| **3** | `rda approve-plan` | Record explicit user approval for the active plan before Stage 4 in `interactive` mode |
| **3** | `rda replan` | Record `ReplanTrigger`, advance plan version, and invalidate downstream stages |
| **4** | `rda exec-prep` | Run Stage 4 preparation script in sandbox, compute `PrepDiffSummary` & `SplitInfo` |
| **5** | `rda exec-analysis` | Run Stage 5 analysis/mining script in sandbox, collect `metrics_ledger.json` & artifacts |
| **6** | `rda submit-report` | Audit `evidence_keys` against Stage 5 ledger and render `06_final_report.md` |
| **Eval** | `rda compare-runs` | Compare 2+ independent runs stage-by-stage (Jaccard, hash match, metric variance/CV) |

---

## Using with AI Agents

1. Load or reference the Agent Skill at [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) (or invoke `/rda` in chat) — along with its schema & naming reference at [`.agents/skills/reliable-data-agent/references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) — so the Agent follows the 6-stage protocol and CLI contracts.
2. Inside Stage 4 & Stage 5 Python scripts, use [`src/rda/runtime.py`](src/rda/runtime.py) helpers:
   - `load_raw_dataframe()`, `save_prepared_dataframe()`, `save_train_test()`
   - `load_prepared_data()`, `record_metric()`, `record_table()`, `load_run_context()`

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
- [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) — Agent operating instructions (`/rda`) and [`references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) schema cheat sheet
- `src/rda/` — Core package (`cli.py`, `runtime.py`, `schemas/`, `core/`, `tools/`, `policies/`, `eval/`)
- `tests/` — Automated unit and end-to-end integration tests

---

## Development Status

- [x] **Phase 1 (Complete):** End-to-end 6-stage (+ Stage 0) `rda` CLI & Python package, `StageGatekeeper` (with interactive plan approval gate), `SandboxExecutor`, `VanillaPolicy`, `compare-runs`, `/rda` Agent Skill, 3 pilot datasets, and `pytest` suite (`10/10` passing).
- [ ] **Phase 2 (Next):** Run multi-trial baseline variance benchmarks (`compare-runs`) and design `ConsistencyPolicy` to ground the Consistency dimension.
- [ ] **Phase 3 (Planned):** Extend policy framework to Robustness, Predictability, and Safety dimensions.
