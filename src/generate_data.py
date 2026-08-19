"""Generate a deterministic, user-level e-commerce A/B test dataset.

The dataset is synthetic and intended for a portfolio demonstration.  It
contains controlled treatment effects, realistic user mix, a small number of
duplicate rows, and missing latency values so that the cleaning workflow is
reviewable and reproducible.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
SEED = 20260814
N_USERS = 80_000


def bounded_probability(values: np.ndarray) -> np.ndarray:
    return np.clip(values, 0.01, 0.95)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    user_id = np.array([f"U{i:06d}" for i in range(1, N_USERS + 1)])
    groups = np.array(["control"] * (N_USERS // 2) + ["treatment"] * (N_USERS // 2))
    rng.shuffle(groups)

    device = rng.choice(["mobile", "desktop", "tablet"], N_USERS, p=[0.68, 0.24, 0.08])
    channel = rng.choice(
        ["organic", "paid_search", "social", "direct", "referral"],
        N_USERS,
        p=[0.34, 0.24, 0.18, 0.14, 0.10],
    )
    region = rng.choice(["tier_1", "new_tier_1", "tier_2", "other"], N_USERS, p=[0.20, 0.28, 0.31, 0.21])
    is_new_user = rng.binomial(1, 0.58, N_USERS)
    exposure_date = pd.Timestamp("2026-07-01") + pd.to_timedelta(rng.integers(0, 21, N_USERS), unit="D")

    treatment = (groups == "treatment").astype(float)
    mobile = (device == "mobile").astype(float)
    desktop = (device == "desktop").astype(float)
    paid = (channel == "paid_search").astype(float)
    organic = (channel == "organic").astype(float)

    click_p = bounded_probability(
        0.31 + 0.035 * mobile + 0.020 * desktop + 0.025 * organic - 0.010 * paid + 0.022 * treatment
    )
    clicked = rng.binomial(1, click_p)

    cart_p = bounded_probability(
        0.135 + 0.025 * mobile + 0.015 * organic - 0.008 * paid + 0.016 * treatment
    )
    add_to_cart = rng.binomial(1, cart_p)

    purchase_p = bounded_probability(
        0.091
        + 0.012 * (1 - is_new_user)
        + 0.008 * desktop
        + 0.006 * organic
        - 0.007 * paid
        + treatment * (0.009 + 0.005 * is_new_user + 0.003 * mobile)
    )
    purchased = rng.binomial(1, purchase_p)

    # Keep a coherent user journey for portfolio funnel calculations.
    add_to_cart = np.maximum(add_to_cart, purchased)
    clicked = np.maximum(clicked, add_to_cart)

    order_value = np.where(
        purchased == 1,
        rng.lognormal(mean=np.log(205) - 0.5 * 0.45**2, sigma=0.45, size=N_USERS) * (1 + 0.008 * treatment),
        0.0,
    )
    refunded = np.where(purchased == 1, rng.binomial(1, 0.044 + 0.002 * treatment), 0)
    latency_ms = rng.normal(785 + 57 * treatment + 18 * mobile, 95, N_USERS).clip(350, 1400)
    sessions = 1 + rng.poisson(1.7 + 0.15 * treatment + 0.25 * (1 - is_new_user), N_USERS)

    df = pd.DataFrame(
        {
            "user_id": user_id,
            "experiment_group": groups,
            "exposure_date": exposure_date.strftime("%Y-%m-%d"),
            "device": device,
            "channel": channel,
            "region": region,
            "is_new_user": is_new_user,
            "sessions": sessions,
            "clicked": clicked,
            "add_to_cart": add_to_cart,
            "purchased": purchased,
            "order_value": np.round(order_value, 2),
            "refunded": refunded,
            "latency_ms": np.round(latency_ms, 1),
        }
    )

    # Inject bounded, documented quality issues for the cleaning step.
    missing_latency_idx = rng.choice(df.index, size=80, replace=False)
    df.loc[missing_latency_idx, "latency_ms"] = np.nan
    duplicate_rows = df.sample(120, random_state=SEED)
    raw = pd.concat([df, duplicate_rows], ignore_index=True).sample(frac=1, random_state=SEED).reset_index(drop=True)

    raw_path = RAW_DIR / "ab_test_users_raw.csv"
    raw.to_csv(raw_path, index=False, encoding="utf-8-sig")

    metadata = {
        "synthetic": True,
        "seed": SEED,
        "unique_users": N_USERS,
        "raw_rows": int(len(raw)),
        "duplicate_rows_added": 120,
        "missing_latency_values": 80,
        "experiment_window": ["2026-07-01", "2026-07-21"],
        "assignment": "1:1 randomized, exactly balanced before duplicate injection",
        "primary_metric": "purchase conversion rate",
    }
    (RAW_DIR / "generation_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated {len(raw):,} raw rows for {N_USERS:,} unique users: {raw_path}")


if __name__ == "__main__":
    main()

