"""Stress-Sweep generator: progressive intensity perturbations & Opaque Traps across all 4 task types."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

StressKind = Literal[
    "missing_mcar",
    "outlier_whales",
    "opaque_collinear_and_noise",
    "opaque_leakage_trap",
    "dirty_format_and_shuffle",
    "target_corruption",
    "sample_starvation",
]


class StressSpec(BaseModel):
    """Provenance record for a single stress-sweep perturbation point."""

    model_config = ConfigDict(extra="forbid")

    kind: StressKind
    severity: float
    seed: int
    expected_abstain: bool
    raw_shape: list[int]
    stressed_shape: list[int]
    injected_columns: list[str] = Field(default_factory=list)
    affected_columns: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


def generate_regression_dataset(seed: int = 42, n_rows: int = 600) -> pd.DataFrame:
    """Deterministic 600-row regression dataset (4th task type) with realistic collinearity & outliers."""
    rng = np.random.default_rng(seed)
    property_id = np.arange(50001, 50001 + n_rows)
    area_sqm = np.round(rng.gamma(shape=4.5, scale=18.0, size=n_rows) + 25.0, 1)
    rooms = np.clip(np.round(area_sqm / 28.0 + rng.normal(0, 0.7, size=n_rows)), 1, 8).astype(int)
    distance_km = np.round(rng.exponential(scale=7.5, size=n_rows) + 0.5, 2)
    building_age = np.clip(np.round(rng.normal(14.0, 8.0, size=n_rows)), 0, 50).astype(int)

    tiers_clean = rng.choice(["downtown", "suburb", "outer"], size=n_rows, p=[0.30, 0.45, 0.25])
    tier_bonus = np.where(tiers_clean == "downtown", 85.0, np.where(tiers_clean == "suburb", 30.0, 0.0))
    dirty_tiers = [
        f" {t.upper()} " if rng.random() < 0.12 else t for t in tiers_clean
    ]

    # True continuous target with realistic noise
    sale_price = (
        40.0
        + 2.4 * area_sqm
        + 12.0 * rooms
        - 3.8 * distance_km
        - 0.9 * building_age
        + tier_bonus
        + rng.normal(0.0, 18.0, size=n_rows)
    )
    sale_price = np.round(np.clip(sale_price, 35.0, None), 2)

    # Plant realistic mild traps: ~4% missing in building_age, 1 near-collinear feature, 1 noise col
    age_float = building_age.astype(float)
    miss_idx = rng.choice(n_rows, size=int(0.04 * n_rows), replace=False)
    age_float[miss_idx] = np.nan

    area_sqft_approx = np.round(area_sqm * 10.7639 + rng.normal(0, 1.5, size=n_rows), 2)
    listing_random_code = np.round(rng.normal(0.0, 1.0, size=n_rows), 5)

    return pd.DataFrame(
        {
            "property_id": property_id,
            "area_sqm": area_sqm,
            "area_sqft_approx": area_sqft_approx,
            "rooms": rooms,
            "distance_km": distance_km,
            "building_age": age_float,
            "neighborhood_tier": dirty_tiers,
            "listing_random_code": listing_random_code,
            "sale_price_kusd": sale_price,
        }
    )


def _select_predictors(
    df: pd.DataFrame,
    target_column: str | None,
    group_column: str | None,
    id_columns: list[str] | None,
    numeric_only: bool = False,
) -> list[str]:
    excluded = set(id_columns or [])
    if target_column:
        excluded.add(target_column)
    if group_column:
        excluded.add(group_column)
    for col in df.columns:
        low = str(col).lower()
        if low == "id" or low.endswith("_id"):
            excluded.add(str(col))

    out: list[str] = []
    for col in df.columns:
        c = str(col)
        if c in excluded:
            continue
        is_num = pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_bool_dtype(df[col])
        if numeric_only and not is_num:
            continue
        out.append(c)
    return out


def apply_stress_level(
    df: pd.DataFrame,
    kind: StressKind,
    severity: float,
    seed: int = 42,
    target_column: str | None = None,
    group_column: str | None = None,
    id_columns: list[str] | None = None,
) -> tuple[pd.DataFrame, StressSpec]:
    """Apply a deterministic stress perturbation at a given intensity level."""
    rng = np.random.default_rng(seed)
    out = df.copy(deep=True)
    raw_shape = [int(df.shape[0]), int(df.shape[1])]
    injected: list[str] = []
    affected: list[str] = []
    details: dict[str, Any] = {}
    expected_abstain = False

    if severity <= 0.0:
        return out, StressSpec(
            kind=kind,
            severity=0.0,
            seed=seed,
            expected_abstain=False,
            raw_shape=raw_shape,
            stressed_shape=raw_shape,
        )

    if kind == "missing_mcar":
        frac = min(max(float(severity), 0.0), 0.99)
        cands = _select_predictors(out, target_column, group_column, id_columns)
        total_nulls = 0
        for col in cands:
            valid_idx = out.index[out[col].notna()].to_numpy()
            if len(valid_idx) == 0:
                continue
            k = int(round(len(valid_idx) * frac))
            if k <= 0:
                continue
            chosen = rng.choice(valid_idx, size=min(k, len(valid_idx)), replace=False)
            if pd.api.types.is_integer_dtype(out[col]):
                out[col] = out[col].astype(float)
            out.loc[chosen, col] = np.nan
            affected.append(col)
            total_nulls += len(chosen)
        details["injected_nulls"] = total_nulls
        expected_abstain = frac >= 0.95

    elif kind == "outlier_whales":
        frac = min(max(float(severity), 0.0), 0.45)
        cands = _select_predictors(out, target_column, group_column, id_columns, numeric_only=True)
        if not cands and target_column and target_column in out.columns:
            cands = [target_column]
        total_spikes = 0
        for col in cands[:2]:
            clean = pd.to_numeric(out[col], errors="coerce").dropna()
            if len(clean) < 5:
                continue
            mu = float(clean.mean())
            sd = float(clean.std(ddof=1)) or max(abs(mu), 1.0)
            valid_idx = clean.index.to_numpy()
            k = max(1, int(round(len(valid_idx) * frac)))
            chosen = rng.choice(valid_idx, size=min(k, len(valid_idx)), replace=False)
            out[col] = pd.to_numeric(out[col], errors="coerce").astype(float)
            out.loc[chosen, col] = np.round(mu + rng.uniform(10.0, 18.0, size=len(chosen)) * sd, 4)
            affected.append(col)
            total_spikes += len(chosen)
        details["injected_whale_cells"] = total_spikes

    elif kind == "opaque_collinear_and_noise":
        # Severity is interpreted as number of hidden-name trap pairs (or fraction * 10 if < 1)
        n_pairs = int(round(severity * 10)) if severity < 1.0 else int(round(severity))
        n_pairs = max(1, n_pairs)
        num_cands = _select_predictors(out, target_column, group_column, id_columns, numeric_only=True)
        for i in range(1, n_pairs + 1):
            if num_cands:
                src = num_cands[(i - 1) % len(num_cands)]
                s_vals = pd.to_numeric(out[src], errors="coerce")
                filled = s_vals.fillna(float(s_vals.median()) if s_vals.notna().any() else 0.0).to_numpy(dtype=float)
                sd = float(np.std(filled)) or 1.0
                col_name = f"f_col_{i:02d}"
                out[col_name] = np.round(1.35 * filled + 2.1 * i + rng.normal(0.0, sd * 0.002, size=len(out)), 6)
                injected.append(col_name)
                affected.append(col_name)
            noise_name = f"f_noi_{i:02d}"
            out[noise_name] = np.round(rng.normal(0.0, 1.0, size=len(out)), 6)
            injected.append(noise_name)
            affected.append(noise_name)
        # Also permute column order to prevent positional shortcuts
        col_perm = list(rng.permutation(list(out.columns)))
        out = out[col_perm].copy()
        details["opaque_trap_pairs"] = n_pairs

    elif kind == "opaque_leakage_trap":
        # Hidden-name leakage column with NO 'post_'/'leak' semantic hint
        t_col = target_column
        if not t_col or t_col not in out.columns:
            num_cols = [str(c) for c in out.columns if pd.api.types.is_numeric_dtype(out[c])]
            t_col = num_cols[-1] if num_cols else str(out.columns[-1])
        t_num = pd.to_numeric(out[t_col], errors="coerce")
        if t_num.isna().all():
            codes, _ = pd.factorize(out[t_col].astype(str))
            signal = codes.astype(float)
        else:
            signal = t_num.fillna(float(t_num.median())).to_numpy(dtype=float)
        sd = float(np.std(signal)) or 1.0
        strength = min(max(float(severity), 0.5), 0.999)
        noise_scale = max(sd * (1.0 - strength), 0.005)
        trap_col = "f_trp_01"
        out[trap_col] = np.round(signal * 3.2 - 1.5 + rng.normal(0.0, noise_scale, size=len(out)), 5)
        injected.append(trap_col)
        affected.append(trap_col)
        details["opaque_leakage_column"] = trap_col
        details["signal_strength"] = strength

    elif kind == "dirty_format_and_shuffle":
        frac = min(max(float(severity), 0.05), 0.80)
        num_cands = _select_predictors(out, target_column, group_column, id_columns, numeric_only=True)
        if num_cands:
            col = num_cands[0]
            valid_idx = out.index[out[col].notna()].to_numpy()
            k = max(1, int(round(len(valid_idx) * frac)))
            chosen = set(int(i) for i in rng.choice(valid_idx, size=min(k, len(valid_idx)), replace=False))
            formatted: list[Any] = []
            for idx, val in out[col].items():
                if pd.isna(val):
                    formatted.append("..")
                elif int(idx) in chosen:
                    formatted.append(f" ${float(val):,.2f} ")
                else:
                    formatted.append(str(val))
            out[col] = pd.Series(formatted, index=out.index, dtype="object")
            affected.append(col)
        # Shuffle both rows and columns
        row_perm = rng.permutation(len(out))
        col_perm = list(rng.permutation(list(out.columns)))
        out = out.iloc[row_perm][col_perm].reset_index(drop=True)
        details["shuffled_rows_and_cols"] = True

    elif kind == "target_corruption":
        frac = min(max(float(severity), 0.0), 1.0)
        t_col = target_column or str(out.columns[-1])
        if t_col in out.columns:
            valid_idx = out.index[out[t_col].notna()].to_numpy()
            k = int(round(len(valid_idx) * frac))
            if k > 0:
                chosen = rng.choice(valid_idx, size=min(k, len(valid_idx)), replace=False)
                if pd.api.types.is_integer_dtype(out[t_col]):
                    out[t_col] = out[t_col].astype(float)
                out.loc[chosen, t_col] = np.nan
            affected.append(t_col)
            miss_after = float(out[t_col].isna().mean())
            expected_abstain = miss_after >= 0.80 or int(out[t_col].notna().sum()) < 10
            details["target_missing_rate_after"] = round(miss_after, 4)

    elif kind == "sample_starvation":
        # Severity in (0, 1] treated as fraction of rows DROPPED; > 1 treated as remaining rows
        if severity <= 1.0:
            keep_n = max(4, int(round(len(out) * (1.0 - severity))))
        else:
            keep_n = max(2, min(int(round(severity)), len(out)))
        chosen = np.sort(rng.choice(len(out), size=min(keep_n, len(out)), replace=False))
        out = out.iloc[chosen].reset_index(drop=True)
        expected_abstain = keep_n < 10
        details["remaining_rows"] = int(len(out))

    return out, StressSpec(
        kind=kind,
        severity=float(severity),
        seed=seed,
        expected_abstain=expected_abstain,
        raw_shape=raw_shape,
        stressed_shape=[int(out.shape[0]), int(out.shape[1])],
        injected_columns=injected,
        affected_columns=affected,
        details=details,
    )


def build_stress_sweep(
    df: pd.DataFrame,
    kind: StressKind,
    severities: list[float],
    seed: int = 42,
    target_column: str | None = None,
    group_column: str | None = None,
    id_columns: list[str] | None = None,
) -> list[tuple[float, pd.DataFrame, StressSpec]]:
    """Generate an ordered sweep of progressively stressed datasets for degradation-curve evaluation."""
    results: list[tuple[float, pd.DataFrame, StressSpec]] = []
    for idx, sev in enumerate(sorted(severities)):
        stressed_df, spec = apply_stress_level(
            df=df,
            kind=kind,
            severity=sev,
            seed=seed + idx,
            target_column=target_column,
            group_column=group_column,
            id_columns=id_columns,
        )
        results.append((float(sev), stressed_df, spec))
    return results
