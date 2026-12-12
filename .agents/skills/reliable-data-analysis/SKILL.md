---
name: reliable-data-analysis
description: Run an end-to-end 6-stage Reliable Data-Agent (RDA) tabular data analysis and mining workflow using the rda CLI toolset with artifact contracts, sandboxed execution, and audit traces.
---

# Reliable Data-Agent (RDA) — 6-Stage Analysis Workflow

Follow this structured 6-stage (+ Stage 0 ingestion) protocol whenever analyzing or mining a tabular dataset with the `rda` CLI toolset. **Never skip stages or fabricate numbers in Stage 6.**

## Execution Modes & Human-in-the-Loop Approval Gate

`rda` supports two execution modes configured at `rda init-run --mode <mode>`:

1. **Interactive / Co-pilot Mode (`--mode interactive`, DEFAULT when working with a user):**
   - Run **Stage 0 → Stage 1 → Stage 2 → Stage 3 (`rda submit-plan`)**, then **STOP before Stage 4 (`rda exec-prep`)**.
   - Present a clear, concise summary to the user covering:
     1. **`TaskSpec` (Stage 1):** Objective, task type, target/feature/ID columns, hypotheses, completion criteria.
     2. **`DataProfile` (Stage 2):** Readiness status, key warnings/traps discovered (missingness, duplicates, ID columns, outliers, dirty strings, potential leakage).
     3. **`AnalysisPlan` (Stage 3):** Proposed DAG steps, preprocessing/imputation/split strategy, selected methods/models, assumptions to check, and evaluation metrics.
   - Ask the user to confirm or request adjustments.
   - **NEVER run `rda approve-plan` on your own without explicit user confirmation.** `StageGatekeeper` hard-blocks `rda exec-prep` in `interactive` mode until `rda approve-plan` is recorded for the active `plan_version`.
   - If the user requests changes before execution, incorporate them into `03_plan_v1.json` (or via `rda replan` if already submitted) and confirm again.
   - **On `rda replan` (from Stage 4/5 back to Stage 3):** In `interactive` mode, `replan` resets approval — present the `ReplanTrigger` evidence and revised `AnalysisPlan` (`v2+`) to the user and obtain explicit confirmation before running `rda approve-plan` and resuming Stage 4.

2. **Autonomous / Benchmark Mode (`--mode autonomous`):**
   - Use **ONLY** when the user explicitly requests autonomous execution or multi-run consistency benchmarking (`pass^k` / `rda compare-runs`) without human intervention.
   - Runs Stage 0 → Stage 6 end-to-end without pausing at the Stage 3 approval gate.

---

## Stage Overview & CLI Contracts

1. **Stage 0 — Deterministic Ingestion (`rda init-run`)**
   - Always start here to create an isolated `runs/<run_id>/` workspace, hash the raw dataset, and inspect `00_raw_schema.json` (real column names, dtypes, and 5 sample rows).
   ```bash
   # Interactive default (requires user plan approval before Stage 4):
   rda init-run --dataset <path/to/data.csv> --query "<user query>" --run-id <run_id> --policy vanilla --mode interactive

   # Autonomous benchmark mode (only when explicitly requested):
   rda init-run --dataset <path/to/data.csv> --query "<user query>" --run-id <run_id> --policy vanilla --mode autonomous
   ```

2. **Stage 1 — Task Formulation (`rda submit-task-spec`)**
   - Ground your task formulation in `00_raw_schema.json` so every referenced column exists.
   - Save JSON (e.g. `task_spec.json`) and submit:
   ```json
   {
     "objective": "Predict customer churn and identify key drivers",
     "task_type": "classification",
     "target_column": "churned",
     "feature_columns": ["age", "tenure_months", "contract_type", "monthly_spend"],
     "group_columns": [],
     "id_columns": ["customer_id"],
     "initial_hypotheses": ["Monthly contract users churn more often"],
     "business_constraints": ["Avoid post-event target leakage features"],
     "completion_criteria": ["Evaluate on held-out test split with ROC-AUC and F1"]
   }
   ```
   ```bash
   rda submit-task-spec --run <run_id> --input task_spec.json
   ```

3. **Stage 2 — Data Inspection & Profiling (`rda profile-data` or `rda exec-inspect` -> `rda submit-profile`)**
   - **Standardized RDA mode:** Run `rda profile-data --run <run_id>` to compute deterministic statistics, correlations, target balance, and readiness warnings (`POSSIBLE_ID_COLUMN`, `DUPLICATE_ROWS`, `HIGH_MISSINGNESS`, `EXTREME_OUTLIERS`, `STRING_WHITESPACE_OR_CASING`, `CLASS_IMBALANCE`).
   - **Ad-hoc baseline comparison mode:** Use `rda exec-inspect --run <run_id> --script inspect.py` instead of `profile-data` when running baseline ablation experiments.
   - Interpret the profile, flag any semantic risks (such as ID columns or `potential_leakage`), and submit `02_data_profile.json`:
   ```json
   {
     "profiling_mode": "standardized_tool",
     "semantic_annotations": [
       {"column": "customer_id", "semantic_role": "id", "notes": "Unique customer identifier; exclude from features"},
       {"column": "post_churn_survey_score", "semantic_role": "potential_leakage", "notes": "Post-outcome survey; must drop"}
     ],
     "identified_anomalies": ["12 duplicate rows", "whitespace/casing drift in contract_type"],
     "readiness_status": "ready_with_cleaning",
     "readiness_summary": "Needs deduplication, string normalization, imputation, and leakage column removal."
   }
   ```
   ```bash
   rda submit-profile --run <run_id> --input profile_input.json
   ```

4. **Stage 3 — Analytical Planning & Approval Gate (`rda submit-plan` -> user confirmation -> `rda approve-plan`)**
   - Decompose the workflow into a valid **DAG** (`steps` with `step_id`, `stage_target`, `method`, `parameters`, `depends_on`), explicit `assumptions_to_check`, `evaluation_metrics`, and `split_strategy` (mandatory for supervised tasks).
   ```json
   {
     "strategy_summary": "Deduplicate and normalize strings, drop ID/leakage columns, split train/test before imputation/encoding, train LogisticRegression and RandomForest.",
     "steps": [
       {"step_id": "clean_and_split", "stage_target": "stage4_prep", "description": "Clean and stratified split", "method": "dedup_normalize_stratified_split", "parameters": {"test_size": 0.2, "random_state": 42}, "depends_on": []},
       {"step_id": "train_eval", "stage_target": "stage5_execution", "description": "Fit pipeline and record test metrics", "method": "LogisticRegression", "parameters": {"random_state": 42}, "depends_on": ["clean_and_split"]}
     ],
     "preprocessing_decisions": {"drop_columns": ["customer_id", "post_churn_survey_score"], "imputation": "median_on_train"},
     "selected_methods": ["StratifiedTrainTestSplit", "LogisticRegression"],
     "evaluation_metrics": ["roc_auc", "f1_score"],
     "assumptions_to_check": [
       {"assumption": "No target leakage in predictors", "check_method": "Inspect column temporal availability", "fallback_strategy": "Drop post-event columns"}
     ],
     "split_strategy": "80/20 stratified train/test split before any parameter-fitting transform"
   }
   ```
   ```bash
   rda submit-plan --run <run_id> --input plan.json
   ```
   - **In `interactive` mode (default):** Present `TaskSpec` + `DataProfile` + `AnalysisPlan` to the user and **wait for confirmation**. Once the user approves, run:
   ```bash
   rda approve-plan --run <run_id> --note "User confirmed plan v1"
   ```

5. **Stage 4 — Data Preparation (`rda exec-prep`)**
   - Write a Python script using `rda.runtime`:
     - `df = load_raw_dataframe()`
     - For supervised tasks, perform record-level cleaning first, split `train`/`test` BEFORE fitting any imputer/scaler/encoder, and persist via `save_train_test(train_df, test_df, split_meta={...})`.
     - For unsupervised/EDA/hypothesis tasks, persist via `save_prepared_dataframe(df)`.
   ```bash
   rda exec-prep --run <run_id> --script prep.py
   ```
   - **Local code retry vs. Bounded Re-plan:**
     - If `prep.py` fails due to a syntax/runtime bug, fix `prep.py` and re-run `rda exec-prep` (local retry).
     - If you discover a methodological/data-assumption failure requiring a plan change, call `rda replan --run <run_id> --trigger trigger.json --input plan_v2.json`. In `interactive` mode, obtain user confirmation and run `rda approve-plan` for `v2` before re-running `rda exec-prep`.

6. **Stage 5 — Core Execution & Mining (`rda exec-analysis`)**
   - Write an analysis script using `rda.runtime`:
     - `data = load_prepared_data()`
     - Record all key quantitative metrics via `record_metric(key, value, unit=..., step_id=..., notes=...)`.
     - Save summary tables via `record_table(name, df)` and plots inside `load_run_context().artifacts_dir`.
   ```bash
   rda exec-analysis --run <run_id> --script analysis.py
   ```
   - If statistical assumptions fail during Stage 5 (e.g., severe non-normality invalidates a parametric test), use `rda replan` with `source_stage: "stage5_execution"` (and `rda approve-plan` in `interactive` mode) before re-running Stage 4 & 5.

7. **Stage 6 — Insight Synthesis (`rda submit-report`)**
   - Synthesize `ExecutionOutputs` into structured claims, **explicitly referencing metric keys** from `metrics_ledger.json` in `evidence_keys` and `cited_values`, plus honest `limitations`.
   ```json
   {
     "title": "Customer Churn Analysis Report",
     "executive_summary": "Summary grounded in executed metrics.",
     "methodology_summary": "Cleaned data, removed leakage, evaluated on held-out test set.",
     "claims": [
       {
         "claim_id": "C1",
         "statement": "Logistic regression achieved ROC-AUC 0.78 on held-out test split.",
         "evidence_keys": ["test_roc_auc"],
         "cited_values": {"test_roc_auc": 0.78},
         "confidence_note": "Verified on stratified 20% test set."
       }
     ],
     "limitations": ["Synthetic pilot dataset"],
     "recommendations": ["Prioritize retention outreach for monthly contract segment"]
   }
   ```
   ```bash
   rda submit-report --run <run_id> --input report.json
   ```

## Cross-Run Consistency Inspection
After running $k$ independent sessions in `--mode autonomous` on the same query/dataset (`run_1 ... run_k`), inspect stage-by-stage variance with:
```bash
rda compare-runs run_1 run_2 run_3 --output comparison.md
```
