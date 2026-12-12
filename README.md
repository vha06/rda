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

### Stage 1 — Task Formulation (`rda submit-task-spec`)
- **What happens:** The Agent interprets the user's open-ended query into a structured `TaskSpec` (`01_task_spec.json`): `objective`, `task_type` (`eda`, `hypothesis_testing`, `clustering`, `classification`, `regression`, `mixed`), `target_column`, `feature_columns`, `group_columns`, `id_columns`, `initial_hypotheses`, and `completion_criteria`. `StageGatekeeper` rejects any nonexistent column name.
- **Why it matters:** Anchors the analytical scope early and separates column roles cleanly (e.g., identifiers vs. experimental groups vs. predictors), making scope drift measurable across repeated runs.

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
| **1** | `rda submit-task-spec` | Validate and save `01_task_spec.json` (checks column existence) |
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
