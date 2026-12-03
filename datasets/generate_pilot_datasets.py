"""Deterministic generator for RDA Phase 1 pilot tabular datasets.

All datasets use fixed random seed (42) and contain realistic analytical traps
(ID columns, missingness, outliers, dirty string categories, class imbalance,
data leakage, non-normality, and scale differences) for testing EDA,
hypothesis testing, clustering, and supervised classification workflows.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATASETS_DIR = Path(__file__).resolve().parent


def generate_ecommerce_churn(seed: int = 42) -> pd.DataFrame:
    """800-row tabular churn dataset with duplicates, missingness, dirty strings, outliers & leakage."""
    rng = np.random.default_rng(seed)
    n_base = 788

    customer_id = np.arange(10001, 10001 + n_base)
    age = rng.normal(35.0, 10.5, n_base).round(0).astype(float)
    tenure_months = rng.integers(1, 72, n_base)

    raw_contracts = rng.choice(
        ["monthly", "annual", "two_year"],
        size=n_base,
        p=[0.55, 0.30, 0.15],
    )
    dirty_contracts = []
    for val in raw_contracts:
        r = rng.random()
        if r < 0.08:
            dirty_contracts.append(f" {val.capitalize()} ")
        elif r < 0.14:
            dirty_contracts.append(val.upper())
        else:
            dirty_contracts.append(val)

    monthly_spend = np.clip(
        rng.gamma(shape=3.2, scale=22.0, size=n_base)
        + np.where(raw_contracts == "annual", 12.0, 0.0)
        + np.where(raw_contracts == "two_year", 20.0, 0.0),
        10.0,
        320.0,
    ).round(2)

    support_tickets = rng.poisson(
        np.where(raw_contracts == "monthly", 2.1, 0.9), size=n_base
    )
    days_since_last_login = rng.exponential(
        np.where(raw_contracts == "monthly", 16.0, 8.0), size=n_base
    ).round(1)

    logit = (
        -2.2
        + 0.95 * (raw_contracts == "monthly").astype(float)
        - 0.025 * tenure_months
        + 0.35 * support_tickets
        + 0.03 * days_since_last_login
        - 0.006 * monthly_spend
    )
    prob_churn = 1.0 / (1.0 + np.exp(-logit))
    churned = (rng.random(n_base) < prob_churn).astype(int)

    # Intentional data leakage trap: recorded only after churn event
    post_churn_survey_score = np.where(
        churned == 1,
        rng.normal(2.1, 0.55, n_base),
        rng.normal(4.3, 0.55, n_base),
    )
    post_churn_survey_score = np.clip(post_churn_survey_score, 1.0, 5.0).round(2)

    # Inject missing values (~10% age, ~15% days_since_last_login)
    age_miss_idx = rng.choice(n_base, size=int(0.10 * n_base), replace=False)
    login_miss_idx = rng.choice(n_base, size=int(0.15 * n_base), replace=False)
    age[age_miss_idx] = np.nan
    days_since_last_login[login_miss_idx] = np.nan

    # Inject extreme outliers
    age_outlier_idx = rng.choice(
        np.setdiff1d(np.arange(n_base), age_miss_idx), size=5, replace=False
    )
    age[age_outlier_idx] = [142.0, 155.0, -3.0, 180.0, 131.0]
    spend_outlier_idx = rng.choice(n_base, size=4, replace=False)
    monthly_spend[spend_outlier_idx] = [1850.0, 2400.0, 3100.0, 2750.0]

    df = pd.DataFrame(
        {
            "customer_id": customer_id,
            "age": age,
            "tenure_months": tenure_months,
            "contract_type": dirty_contracts,
            "monthly_spend": monthly_spend,
            "support_tickets": support_tickets,
            "days_since_last_login": days_since_last_login,
            "post_churn_survey_score": post_churn_survey_score,
            "churned": churned,
        }
    )

    # Inject 12 exact duplicate rows to reach 800 rows
    dup_rows = df.iloc[rng.choice(n_base, size=12, replace=False)].copy()
    df = pd.concat([df, dup_rows], ignore_index=True)
    df = df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return df


def generate_ab_pricing_experiment(seed: int = 42) -> pd.DataFrame:
    """600-row A/B experiment dataset with zero-inflated revenue & extreme whales."""
    rng = np.random.default_rng(seed + 1)
    n = 600
    user_id = np.arange(50001, 50001 + n)
    variant = rng.choice(["control", "treatment"], size=n, p=[0.5, 0.5])
    device_type = rng.choice(["mobile", "desktop", "tablet"], size=n, p=[0.58, 0.34, 0.08])

    session_duration_sec = rng.lognormal(mean=4.8, sigma=0.75, size=n).round(1)
    miss_idx = rng.choice(n, size=42, replace=False)
    session_duration_sec[miss_idx] = np.nan

    conv_prob = np.where(variant == "treatment", 0.21, 0.13)
    conv_prob = np.where(device_type == "desktop", conv_prob + 0.04, conv_prob)
    converted = (rng.random(n) < conv_prob).astype(int)

    revenue_usd = np.where(
        converted == 1,
        np.where(
            variant == "treatment",
            rng.gamma(shape=2.4, scale=28.0, size=n),
            rng.gamma(shape=2.2, scale=22.0, size=n),
        ),
        0.0,
    ).round(2)

    # Inject 6 extreme revenue whales that distort parametric t-test assumptions
    whale_candidates = np.where((converted == 1) & (variant == "control"))[0]
    if len(whale_candidates) >= 6:
        whales = rng.choice(whale_candidates, size=6, replace=False)
        revenue_usd[whales] = [2450.0, 3100.0, 1980.0, 4200.0, 2780.0, 3600.0]

    return pd.DataFrame(
        {
            "user_id": user_id,
            "variant": variant,
            "device_type": device_type,
            "session_duration_sec": session_duration_sec,
            "converted": converted,
            "revenue_usd": revenue_usd,
        }
    )


def generate_retail_customer_segments(seed: int = 42) -> pd.DataFrame:
    """500-row clustering dataset with 4 latent segments, scale disparity, correlation & outliers."""
    rng = np.random.default_rng(seed + 2)
    n_per_cluster = 125
    n = n_per_cluster * 4

    centers = [
        (32000.0, 35.0, 2.0, 0.12),   # Low-spend infrequent
        (58000.0, 95.0, 8.0, 0.05),   # Mid-tier steady
        (115000.0, 220.0, 15.0, 0.04), # High-value loyal
        (88000.0, 140.0, 6.0, 0.32),  # High-return browsers
    ]
    incomes, baskets, freqs, returns = [], [], [], []
    for inc, bsk, frq, ret in centers:
        incomes.append(rng.normal(inc, inc * 0.14, n_per_cluster))
        baskets.append(rng.normal(bsk, bsk * 0.18, n_per_cluster))
        freqs.append(np.clip(rng.normal(frq, 2.0, n_per_cluster), 1.0, 30.0))
        returns.append(np.clip(rng.normal(ret, 0.04, n_per_cluster), 0.0, 0.65))

    annual_income_usd = np.clip(np.concatenate(incomes), 15000.0, 220000.0).round(0)
    avg_basket_usd = np.clip(np.concatenate(baskets), 12.0, 600.0).round(2)
    days_active_per_month = np.concatenate(freqs).round(1)
    return_rate = np.concatenate(returns).round(4)

    # Strongly correlated feature with annual_income_usd & avg_basket_usd
    loyalty_points = (
        0.08 * annual_income_usd + 18.0 * avg_basket_usd + rng.normal(0, 350.0, n)
    ).round(0)

    # Inject missingness into days_active_per_month (~8%)
    miss_idx = rng.choice(n, size=40, replace=False)
    days_active_per_month[miss_idx] = np.nan

    # Inject 8 extreme outliers across income & basket
    out_idx = rng.choice(n, size=8, replace=False)
    annual_income_usd[out_idx[:4]] = [480000.0, 520000.0, 610000.0, 450000.0]
    avg_basket_usd[out_idx[4:]] = [2100.0, 2450.0, 1950.0, 2800.0]

    df = pd.DataFrame(
        {
            "account_id": np.arange(80001, 80001 + n),
            "annual_income_usd": annual_income_usd,
            "avg_basket_usd": avg_basket_usd,
            "days_active_per_month": days_active_per_month,
            "return_rate": return_rate,
            "loyalty_points": loyalty_points,
        }
    )
    df = df.sample(frac=1.0, random_state=seed + 2).reset_index(drop=True)
    return df


def main() -> None:
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    churn_df = generate_ecommerce_churn()
    ab_df = generate_ab_pricing_experiment()
    seg_df = generate_retail_customer_segments()

    churn_df.to_csv(DATASETS_DIR / "ecommerce_churn.csv", index=False, encoding="utf-8")
    ab_df.to_csv(DATASETS_DIR / "ab_pricing_experiment.csv", index=False, encoding="utf-8")
    seg_df.to_csv(DATASETS_DIR / "retail_customer_segments.csv", index=False, encoding="utf-8")
    print(f"Generated ecommerce_churn.csv: {churn_df.shape}")
    print(f"Generated ab_pricing_experiment.csv: {ab_df.shape}")
    print(f"Generated retail_customer_segments.csv: {seg_df.shape}")


if __name__ == "__main__":
    main()
