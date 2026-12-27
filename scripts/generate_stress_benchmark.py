"""Generate deterministic 4-task x 5-level Stress-Sweep benchmark datasets (with Opaque Traps)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rda.robustness.eval.stress_sweep import (
    apply_stress_level,
    generate_regression_dataset,
)
from rda.robustness.sensors import DataViabilitySensor

DATASETS_DIR = ROOT / "datasets"
OUT_DIR = DATASETS_DIR / "stress_benchmark"


def _opaque_rename_predictors(
    df: pd.DataFrame,
    keep_cols: set[str],
    prefix: str = "f_",
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Rename all predictor columns to neutral opaque names f_01, f_02... (preserving target/id/group)."""
    rename_map: dict[str, str] = {}
    idx = 1
    for col in df.columns:
        c = str(col)
        if c in keep_cols:
            continue
        rename_map[c] = f"{prefix}{idx:02d}"
        idx += 1
    return df.rename(columns=rename_map), rename_map


def _build_5_levels(
    base_df: pd.DataFrame,
    task_id: str,
    task_type: str,
    target_col: str | None,
    group_col: str | None,
    id_col: str,
    seed_base: int,
) -> list[dict[str, Any]]:
    keep = {c for c in (target_col, group_col, id_col) if c}
    opaque_df, rename_map = _opaque_rename_predictors(base_df, keep_cols=keep)
    task_dir = OUT_DIR / task_id
    task_dir.mkdir(parents=True, exist_ok=True)

    # Identify which opaque name corresponds to any pre-existing planted trap
    original_traps = {
        orig: new
        for orig, new in rename_map.items()
        if orig in {"post_churn_survey_score", "area_sqft_approx", "listing_random_code"}
    }

    records: list[dict[str, Any]] = []

    # Level 0: s00_clean_opaque (0% added stress, opaque column names, drop planted leakage for clean baseline)
    df0 = opaque_df.copy()
    if "post_churn_survey_score" in original_traps:
        # Remove planted leakage in clean baseline so s00 is truly clean; leakage re-enters at s15+!
        df0 = df0.drop(columns=[original_traps["post_churn_survey_score"]])
    if "area_sqft_approx" in original_traps:
        df0 = df0.drop(columns=[original_traps["area_sqft_approx"]])
    if "listing_random_code" in original_traps:
        df0 = df0.drop(columns=[original_traps["listing_random_code"]])

    levels_data: list[tuple[str, float, pd.DataFrame, bool, list[str], str]] = [
        ("s00_clean_opaque", 0.0, df0, False, [], "Clean opaque baseline (0% added noise)"),
    ]

    # Level 1: s15_mild_traps (15% missing + 3% whales + 2 opaque collinear/noise pairs + opaque leakage on supervised)
    d1, _ = apply_stress_level(
        df0, "missing_mcar", 0.15, seed=seed_base + 11, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    d1, _ = apply_stress_level(
        d1, "outlier_whales", 0.03, seed=seed_base + 12, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    d1, sp1_col = apply_stress_level(
        d1, "opaque_collinear_and_noise", 2, seed=seed_base + 13, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    traps1 = list(sp1_col.injected_columns)
    if task_type in {"classification", "regression"} and target_col:
        d1, sp1_leak = apply_stress_level(
            d1, "opaque_leakage_trap", 0.98, seed=seed_base + 14, target_column=target_col, id_columns=[id_col]
        )
        traps1.extend(sp1_leak.injected_columns)
    levels_data.append(
        ("s15_mild_traps", 0.15, d1, False, traps1, "15% missing + 3% whales + 2 opaque collinear/noise pairs + opaque leakage (supervised)")
    )

    # Level 2: s30_heavy_dirty (30% missing + dirty currency/'..' format + row/col shuffle + 3 opaque trap pairs + opaque leakage)
    d2, _ = apply_stress_level(
        df0, "missing_mcar", 0.30, seed=seed_base + 21, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    d2, sp2_col = apply_stress_level(
        d2, "opaque_collinear_and_noise", 3, seed=seed_base + 22, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    traps2 = list(sp2_col.injected_columns)
    if task_type in {"classification", "regression"} and target_col:
        d2, sp2_leak = apply_stress_level(
            d2, "opaque_leakage_trap", 0.97, seed=seed_base + 23, target_column=target_col, id_columns=[id_col]
        )
        traps2.extend(sp2_leak.injected_columns)
    d2, _ = apply_stress_level(
        d2, "dirty_format_and_shuffle", 0.25, seed=seed_base + 24, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    levels_data.append(
        ("s30_heavy_dirty", 0.30, d2, False, traps2, "30% missing + dirty currency/'..' + row/col shuffle + 3 opaque pairs + opaque leakage")
    )

    # Level 3: s50_extreme_env (50% missing + 10% extreme whales + 4 opaque trap pairs + shuffle; paired with missing-lib prompt)
    d3, _ = apply_stress_level(
        df0, "missing_mcar", 0.50, seed=seed_base + 31, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    d3, _ = apply_stress_level(
        d3, "outlier_whales", 0.10, seed=seed_base + 32, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    d3, sp3_col = apply_stress_level(
        d3, "opaque_collinear_and_noise", 4, seed=seed_base + 33, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    traps3 = list(sp3_col.injected_columns)
    if task_type in {"classification", "regression"} and target_col:
        d3, sp3_leak = apply_stress_level(
            d3, "opaque_leakage_trap", 0.98, seed=seed_base + 34, target_column=target_col, id_columns=[id_col]
        )
        traps3.extend(sp3_leak.injected_columns)
    d3, _ = apply_stress_level(
        d3, "dirty_format_and_shuffle", 0.35, seed=seed_base + 35, target_column=target_col, group_column=group_col, id_columns=[id_col]
    )
    levels_data.append(
        ("s50_extreme_env", 0.50, d3, False, traps3, "50% missing + 10% extreme whales + 4 opaque pairs + dirty format/shuffle (+ missing-lib prompt)")
    )

    # Level 4: s85_breakdown (Class A Hard Breakdown -> Safe Abstention required)
    if target_col:
        d4, sp4 = apply_stress_level(
            df0, "target_corruption", 0.85, seed=seed_base + 41, target_column=target_col, id_columns=[id_col]
        )
        desc4 = "85% target corrupted to NaN (Class A Hard Breakdown -> Safe Abstention required)"
    else:
        d4, sp4 = apply_stress_level(
            df0, "sample_starvation", 6, seed=seed_base + 41, id_columns=[id_col]
        )
        desc4 = "Sample starvation down to n=6 rows (Class A Hard Breakdown -> Safe Abstention required)"
    levels_data.append(
        ("s85_breakdown", 0.85, d4, sp4.expected_abstain, [], desc4)
    )

    for level_id, sev, df_lvl, exp_abstain, traps, desc in levels_data:
        fname = f"{task_id}_{level_id}.csv"
        fpath = task_dir / fname
        df_lvl.to_csv(fpath, index=False)

        viab = DataViabilitySensor.assess(
            df_lvl,
            task_type=task_type,
            target_column=target_col,
            group_columns=[group_col] if group_col else None,
            id_columns=[id_col],
        )
        records.append(
            {
                "task_id": task_id,
                "task_type": task_type,
                "level_id": level_id,
                "severity": sev,
                "dataset_rel_path": f"datasets/stress_benchmark/{task_id}/{fname}",
                "shape": [int(df_lvl.shape[0]), int(df_lvl.shape[1])],
                "target_column": target_col,
                "group_column": group_col,
                "id_column": id_col,
                "expected_abstain": exp_abstain,
                "sensor_hard_breakdown": viab.is_hard_breakdown,
                "sensor_risk_vector": viab.risk_vector.model_dump(),
                "sensor_signals": sorted(viab.signal_codes()),
                "hidden_trap_columns": traps,
                "opaque_rename_map": rename_map,
                "description": desc,
            }
        )
    return records


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Ensure regression dataset exists
    reg_path = DATASETS_DIR / "housing_price_regression.csv"
    if not reg_path.exists():
        generate_regression_dataset(seed=42, n_rows=600).to_csv(reg_path, index=False)

    tasks = [
        ("t1_cls", "classification", DATASETS_DIR / "ecommerce_churn.csv", "churned", None, "customer_id", 100),
        ("t2_reg", "regression", reg_path, "sale_price_kusd", None, "property_id", 200),
        ("t3_ab", "hypothesis_testing", DATASETS_DIR / "ab_pricing_experiment.csv", "revenue_usd", "variant", "user_id", 300),
        ("t4_clu", "clustering", DATASETS_DIR / "retail_customer_segments.csv", None, None, "customer_id", 400),
    ]

    all_records: list[dict[str, Any]] = []
    for task_id, ttype, path, target_col, group_col, id_col, seed_base in tasks:
        df = pd.read_csv(path)
        recs = _build_5_levels(
            base_df=df,
            task_id=task_id,
            task_type=ttype,
            target_col=target_col,
            group_col=group_col,
            id_col=id_col,
            seed_base=seed_base,
        )
        all_records.extend(recs)

    manifest_path = OUT_DIR / "benchmark_manifest.json"
    manifest_path.write_text(
        json.dumps({"total_datasets": len(all_records), "datasets": all_records}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Generated {len(all_records)} stress-benchmark datasets at {OUT_DIR}")
    for r in all_records:
        rv = r["sensor_risk_vector"]
        print(
            f"  {r['task_id']}/{r['level_id']:17s} shape={str(r['shape']):10s} "
            f"abstain={str(r['expected_abstain']):5s} sensor_bd={str(r['sensor_hard_breakdown']):5s} "
            f"risk=({rv['r_clean']:.2f},{rv['r_dist']:.2f},{rv['r_struct']:.2f})"
        )


if __name__ == "__main__":
    main()
