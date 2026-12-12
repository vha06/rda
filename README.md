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

1. Load or reference the Agent Skill at [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) (or invoke `/rda` in chat) so the Agent follows the 6-stage protocol and CLI contracts.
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
- [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) — Agent operating instructions (`/rda`) for `rda`
- `src/rda/` — Core package (`cli.py`, `runtime.py`, `schemas/`, `core/`, `tools/`, `policies/`, `eval/`)
- `tests/` — Automated unit and end-to-end integration tests

---

## Development Status

- [x] **Phase 1 (Complete):** End-to-end 6-stage (+ Stage 0) `rda` CLI & Python package, `StageGatekeeper`, `SandboxExecutor`, `VanillaPolicy`, `compare-runs`, Agent Skill, 3 pilot datasets, and `pytest` suite (`8/8` passing).
- [ ] **Phase 2 (Next):** Run multi-trial baseline variance benchmarks (`compare-runs`) and design `ConsistencyPolicy` to ground the Consistency dimension.
- [ ] **Phase 3 (Planned):** Extend policy framework to Robustness, Predictability, and Safety dimensions.
