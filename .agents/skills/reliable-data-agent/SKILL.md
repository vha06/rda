---
name: rda
description: Run an end-to-end 6-stage Reliable Data-Agent (RDA) tabular data analysis and mining workflow using the rda CLI toolset with artifact contracts, sandboxed execution, and audit traces.
---

# Reliable Data-Agent (`/rda`) — 6-Stage Analysis Workflow

Follow this structured **6-stage (+ Stage 0 ingestion)** protocol whenever analyzing or mining a tabular dataset with the `rda` CLI toolset.

Detailed Pydantic field definitions, allowed enums, and canonical method/metric naming conventions are documented in [references/schemas_and_conventions.md](references/schemas_and_conventions.md) — consult it instead of guessing schema keys.

---

## Non-Negotiable Discipline & Workspace Hygiene

1. **Never skip stages or bypass `StageGatekeeper`:** Always advance strictly `0 → 1 → 2 → 3 → (approval) → 4 → 5 → 6`.
2. **Never fabricate or alter numbers:** Every numerical claim in Stage 6 must trace directly to `metrics_ledger.json` recorded in Stage 5 (`100%` claim evidence coverage).
3. **Blind-test integrity:** Unless the user explicitly asks to inspect benchmark ground truth, **never** read evaluator/answer-key files (such as `datasets/PILOT_TASKS.md`, `datasets/generate_pilot_datasets.py`, or prior folders inside `runs/`).
4. **Keep the repository root clean:** Store all temporary JSON payloads and draft scripts inside `runs/<run_id>/workspace/tmp/` (never create stray `.json` or `.py` files in the workspace root).
5. **Reproducibility by default:** Fix `random_state = 42` for all stochastic operations (train/test splits, cross-validation, bootstrap, permutation tests, clustering, tree ensembles).
6. **Language matching:** Write `FinalReport` (Stage 6) and user-facing summaries in the same language as the user's analytical query.

---

## Execution Modes & Human-in-the-Loop Approval Gate

`rda` supports two execution modes configured at `rda init-run --mode <mode>`:

1. **Interactive / Co-pilot Mode (`--mode interactive`, DEFAULT with a user):**
   - Execute **Stage 0 → Stage 1 → Stage 2 → Stage 3 (`rda submit-plan`)**, then **STOP before Stage 4 (`rda exec-prep`)**.
   - Present a concise 4-part summary to the user for confirmation:
     1. **`TaskSpec` (Stage 1):** Objective, `task_type`, `target_column` / `group_columns` / `feature_columns` / `id_columns`, and completion criteria.
     2. **`DataProfile` (Stage 2):** Readiness status and key anomalies/traps detected (missingness, duplicates, ID columns, outliers, dirty strings, potential leakage).
     3. **`AnalysisPlan` (Stage 3):** DAG steps, preprocessing & split strategy, canonical methods, assumptions to check, and evaluation metrics.
     4. **Approval Prompt:** Ask whether to proceed as planned or adjust before running code.
   - **NEVER run `rda approve-plan` without explicit user confirmation.** `StageGatekeeper` hard-blocks `rda exec-prep` in `interactive` mode until `rda approve-plan` is recorded for the active `plan_version`.
   - **On `rda replan`:** Revision resets approval in `interactive` mode — present the `ReplanTrigger` evidence and revised `AnalysisPlan` (`v2+`) to the user and get confirmation before running `rda approve-plan` and resuming Stage 4.

2. **Autonomous / Benchmark Mode (`--mode autonomous`):**
   - Use **ONLY** when the user explicitly requests autonomous execution or multi-run consistency benchmarking (`pass^k` / `rda compare-runs`) without human intervention.
   - Runs Stage 0 → Stage 6 end-to-end without pausing at the Stage 3 approval gate.

---

## Stage-by-Stage Execution Protocol

### Stage 0 — Deterministic Ingestion (`rda init-run`)
Initialize the isolated `runs/<run_id>/` directory, hash the raw file, and inspect `runs/<run_id>/00_raw_schema.json` (real column names, dtypes, and 5 sample rows).
```bash
rda init-run --dataset <path/to/data.csv> --query "<user query>" --run-id <run_id> --policy vanilla --mode interactive
```

### Stage 1 — Task Formulation (`rda describe-stage --stage 1` → `rda submit-task-spec`)
Inspect the semi-open catalog via `rda describe-stage --stage 1` (or [references/schemas_and_conventions.md](references/schemas_and_conventions.md)), then formulate `TaskSpec` grounded strictly in `00_raw_schema.json`:
- Choose `task_type` (using tie-breakers + optional `secondary_tasks`), `inference_goal`, `required_deliverables`, and `methodological_constraints` from the catalog.
- Assign `column_roles` partitioning **every** column in `00_raw_schema.json` into its exact role (`primary_outcome`, `secondary_outcome`, `treatment_or_group`, `predictor_or_covariate`, `identifier`, `time_index`, `excluded_or_suspected_leakage`, or `other` + `justification`).
- Only use `other` (with explicit `justification` / `custom_deliverables` / `custom_constraints`) when the dataset or analytical problem genuinely falls outside the `v1.0` catalog.
Write payload to `runs/<run_id>/workspace/tmp/task_spec.json` and submit:
```bash
rda describe-stage --stage 1
rda submit-task-spec --run <run_id> --input runs/<run_id>/workspace/tmp/task_spec.json
```

### Stage 2 — Data Inspection & Profiling (`rda describe-stage --stage 2` + `rda profile-data` / `rda exec-inspect` → `rda submit-profile`)
- **Inspect Stage 2 semi-open catalog:** Run `rda describe-stage --stage 2` (or consult [references/schemas_and_conventions.md](references/schemas_and_conventions.md)) for fixed `semantic_role`, `anomaly_type`, `recommended_action`, and `readiness_status` IDs.
- **Choose `profiling_mode` based on the run goal:**
  - `standardized_tool` (default): Run `rda profile-data --run <run_id>` (task-aware using Stage 1 `TaskSpec`) to generate `02_deterministic_profile.json` (stats including `zero_rate`, correlations, target/group balance with SRM chi-square check, and readiness warnings).
  - `hybrid`: Run `rda profile-data` first, then run targeted cross-column/format/domain checks via `rda exec-inspect --run <run_id> --script <path>` inside the isolated read-only sandbox (`from rda.runtime import load_raw_dataframe`).
  - `ad_hoc_sandbox`: Use `rda exec-inspect --run <run_id> --script <path>` alone **only** when running an unassisted baseline ablation without the standardized profiler.
- Assign `semantic_role` for **every** raw column (using `other` + `justification` only if needed), record `structured_anomalies` referencing catalog IDs and recommended actions, and set `readiness_status` (`blocked` hard-stops Stage 3 planning until resolved):
```bash
rda describe-stage --stage 2
rda profile-data --run <run_id>
# Optional (hybrid or ad_hoc_sandbox baseline):
# rda exec-inspect --run <run_id> --script runs/<run_id>/workspace/tmp/inspect.py
rda submit-profile --run <run_id> --input runs/<run_id>/workspace/tmp/profile_input.json
```

### Stage 3 — Analytical Planning & Approval Gate (`rda describe-stage --stage 3` + `rda submit-plan` → confirmation → `rda approve-plan`)
- **Inspect Stage 3 semi-open catalog:** Run `rda describe-stage --stage 3 --run <run_id>` (filters automatically by Stage 1 `task_type`) for the decision playbook, atomic `methods`, `evaluation_metrics`, `split_strategy`, and `assumption_types`.
- Build an acyclic DAG (`steps` with `step_id`, `stage_target`, `method`, `parameters`, `depends_on` — never depend a `stage4_prep` step on a `stage5_execution` step), align `preprocessing_ops` with Stage 2 `structured_anomalies`, set `assumptions_to_check` (`assumption_type`), `evaluation_metrics`, and `split_strategy` (+ `split_details`), fixing `"random_state": 42` in stochastic step parameters. Use canonical `step_id` naming (`s4_<method_snake>` / `s5_<method_snake>`, e.g., `s4_deduplicate_rows`, `s4_collapse_rare_categories`, `s5_vif_check`, `s5_hist_gradient_boosting`, `s5_permutation_importance`). Use `"other"` only with non-empty justification / `custom_*` fields.
```bash
rda describe-stage --stage 3 --run <run_id>
rda submit-plan --run <run_id> --input runs/<run_id>/workspace/tmp/plan_v1.json
```
- **Interactive mode:** Stop here, present the 4-part summary to the user, and wait for approval before running:
```bash
rda approve-plan --run <run_id> --note "User confirmed plan v1"
```

### Stage 4 — Data Preparation (`rda exec-prep`)
Write `runs/<run_id>/workspace/tmp/prep.py` using `rda.runtime`:
- Load raw data via `load_raw_dataframe()`.
- **Prefer the deterministic `rda.runtime` prep helpers** (see [references/schemas_and_conventions.md](references/schemas_and_conventions.md)) so repeated runs remain reproducible and auto-log `prep_steps.json`: `deduplicate_rows`, `drop_columns` (`op="flag_leakage_exclude"` for strict post-outcome leakage only), `normalize_string_columns`, `stratified_train_test_split` / `random_train_test_split` (`random_state=42`), and train-only `fit_impute_train_test`, `fit_scale_train_test`, `fit_collapse_rare_categories_train_test` (default `top_k=15` for >15-label categoricals), `fit_encode_onehot_train_test`.
- Keep Stage 4 canonical on original cleaned predictors without unrequested ad-hoc engineered columns; test borderline lifecycle/operational exclusions (e.g., `assigned_room_type`, `booking_changes`) via Stage 5 sensitivity ablation.
- For specialized pandas transforms outside those helpers, write custom code and record it explicitly via `record_prep_step("other", columns=[...], justification="...")`.
- Persist outputs via `save_train_test(train_df, test_df, split_meta=split_meta)` (supervised) or `save_prepared_dataframe(df)` (EDA/clustering/hypothesis testing). Keep experimental sensitivity transforms (winsorization, `log1p`, outlier-drop subsets) in Stage 5 so `prepared_data/` stays canonical.
- `rda exec-prep` automatically computes `PrepDiffSummary` (including `output_columns`) and `PrepAudit` (checking remaining ID/leakage columns, duplicates, train/test schema match, train/test overlap, and split seed).
```bash
rda exec-prep --run <run_id> --script runs/<run_id>/workspace/tmp/prep.py
```

### Stage 5 — Core Execution & Mining (`rda exec-analysis`)
Write `runs/<run_id>/workspace/tmp/analysis.py` using `rda.runtime`:
- Load prepared data via `load_prepared_data()`.
- **Prefer the deterministic `rda.runtime` analysis helpers** (passing `step_id` matching Stage 3 DAG steps so `ExecutionAudit` verifies full coverage): `build_baseline_estimator` (pass `class_weight="balanced"` when `target_imbalance` is present), `run_srm_check`, `run_binary_ab_tests`, `run_continuous_ab_tests`, `run_vif_check`, `evaluate_binary_classifier`, `evaluate_regressor`, `run_permutation_importance`, `evaluate_kmeans_clustering` (all deterministic with `random_state=42`, auto-canonicalizing model prefixes via `canonicalize_model_name`, and emitting canonical `snake_case` keys + assumption results).
- For custom analyses outside those helpers, use `record_metric(key, value, unit=..., step_id=..., notes=...)`, `record_table(name, df)`, and `record_assumption_check(assumption_type, status, method, ..., fallback_triggered=..., step_id=..., justification=...)` (`justification` required if `assumption_type="other"`).
- Keep total scalar metrics focused (~10–35 keys; avoid >50 scalars) and note that `rda exec-analysis` wipes stale `artifacts/` and re-verifies Stage 4 SHA-256 hashes before each attempt.
```bash
rda exec-analysis --run <run_id> --script runs/<run_id>/workspace/tmp/analysis.py
```

#### Local Code Retry vs. Bounded Re-plan Decision Rule
| Situation encountered in Stage 4 or Stage 5 | Action to take |
| :--- | :--- |
| Syntax error, `KeyError`, API mismatch, or script bug | Fix the script and re-run `rda exec-prep` / `rda exec-analysis` (**local code retry**; does not consume `replan_count`). |
| Statistical assumption violation, model non-convergence, or newly discovered data/methodology flaw requiring a different analytical strategy | Run `rda replan --run <run_id> --trigger <trigger.json> --input <plan_v2.json>` (obtain user confirmation + `rda approve-plan` in `interactive` mode), then re-run Stage 4 & Stage 5. |

### Stage 6 — Insight Synthesis (`rda describe-stage --stage 6` + `rda submit-report`)
Inspect Stage 6's semi-open catalog via `rda describe-stage --stage 6`, then synthesize `05_execution_outputs.json` (`metrics_ledger.json`, `assumption_checks`, tables) into a structured `FinalReport` in the user's query language:
- Set `overall_verdict` (`supported`, `partially_supported`, `not_supported`, `inconclusive`, or `other` + `overall_verdict_justification`).
- For every `AnalyticalClaim` in `claims[]`, assign structured conclusion tags (`claim_type`, `support_level`, `effect_direction`, `confidence_level`), link valid keys from `metrics_ledger.json` in `evidence_keys`, and copy **exact numerical values** into `cited_values` (audited for value fidelity within rounding tolerance).
- Document honest `limitations` (including any failed Stage 5 assumptions) and actionable `recommendations`, respecting `no_causal_claim_without_experiment` for observational tasks.
```bash
rda describe-stage --stage 6
rda submit-report --run <run_id> --input runs/<run_id>/workspace/tmp/report.json
```

---

## Cross-Run Consistency Inspection
After executing $k$ independent `--mode autonomous` runs (`run_1 ... run_k`), compare stage-by-stage consistency and numeric variance with:
```bash
rda compare-runs run_1 run_2 run_3 --output runs/comparison.md
```
