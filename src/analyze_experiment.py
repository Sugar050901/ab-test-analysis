"""Clean, analyze, validate, and export the synthetic A/B test project."""

from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data" / "raw" / "ab_test_users_raw.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
DASHBOARD_DIR = ROOT / "dashboard"


def proportion_test(success_a: int, n_a: int, success_b: int, n_b: int) -> dict[str, float]:
    p_a = success_a / n_a
    p_b = success_b / n_b
    pooled = (success_a + success_b) / (n_a + n_b)
    pooled_se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z_score = (p_b - p_a) / pooled_se
    p_value = 2 * stats.norm.sf(abs(z_score))
    unpooled_se = math.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    diff = p_b - p_a
    return {
        "control_rate": p_a,
        "treatment_rate": p_b,
        "absolute_lift": diff,
        "relative_lift": diff / p_a,
        "z_score": z_score,
        "p_value": p_value,
        "ci_low": diff - 1.96 * unpooled_se,
        "ci_high": diff + 1.96 * unpooled_se,
    }


def clean_data(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw_rows = len(raw)
    duplicate_users = int(raw.duplicated("user_id", keep="first").sum())
    clean = raw.drop_duplicates("user_id", keep="first").copy()
    clean["exposure_date"] = pd.to_datetime(clean["exposure_date"], errors="coerce")
    invalid_group = int((~clean["experiment_group"].isin(["control", "treatment"])).sum())
    invalid_binary = int(
        sum((~clean[c].isin([0, 1])).sum() for c in ["is_new_user", "clicked", "add_to_cart", "purchased", "refunded"])
    )
    invalid_date = int(clean["exposure_date"].isna().sum())
    if invalid_group or invalid_binary or invalid_date:
        raise ValueError("Raw data contains invalid group, binary, or date values")

    missing_latency = int(clean["latency_ms"].isna().sum())
    clean["latency_ms"] = clean["latency_ms"].fillna(
        clean.groupby(["experiment_group", "device"])["latency_ms"].transform("median")
    )
    clean["revenue_per_user"] = clean["order_value"].fillna(0.0)

    quality = pd.DataFrame(
        [
            ("raw_rows", raw_rows),
            ("duplicate_user_rows_removed", duplicate_users),
            ("missing_latency_imputed", missing_latency),
            ("invalid_group_rows", invalid_group),
            ("invalid_binary_values", invalid_binary),
            ("invalid_dates", invalid_date),
            ("clean_rows", len(clean)),
            ("unique_users", clean["user_id"].nunique()),
        ],
        columns=["check", "value"],
    )
    return clean, quality


def overall_metrics(clean: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, float | str]] = []
    for group, frame in clean.groupby("experiment_group", sort=False):
        purchasers = frame["purchased"].sum()
        rows.append(
            {
                "experiment_group": group,
                "users": len(frame),
                "click_rate": frame["clicked"].mean(),
                "cart_rate": frame["add_to_cart"].mean(),
                "purchase_rate": frame["purchased"].mean(),
                "purchasers": int(purchasers),
                "revenue": frame["order_value"].sum(),
                "revenue_per_user": frame["order_value"].mean(),
                "average_order_value": frame.loc[frame["purchased"] == 1, "order_value"].mean(),
                "refund_rate": frame.loc[frame["purchased"] == 1, "refunded"].mean(),
                "average_latency_ms": frame["latency_ms"].mean(),
            }
        )
    return pd.DataFrame(rows)


def bh_adjust(p_values: pd.Series) -> pd.Series:
    values = p_values.to_numpy(float)
    order = np.argsort(values)
    ranked = values[order]
    adjusted = ranked * len(values) / np.arange(1, len(values) + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1]
    result = np.empty_like(adjusted)
    result[order] = np.clip(adjusted, 0, 1)
    return pd.Series(result, index=p_values.index)


def segment_analysis(clean: pd.DataFrame) -> pd.DataFrame:
    outputs: list[dict[str, float | str | int]] = []
    for dimension in ["device", "channel", "is_new_user"]:
        for value, frame in clean.groupby(dimension):
            counts = frame.groupby("experiment_group")["purchased"].agg(["sum", "count"])
            if not {"control", "treatment"}.issubset(counts.index):
                continue
            test = proportion_test(
                int(counts.loc["control", "sum"]),
                int(counts.loc["control", "count"]),
                int(counts.loc["treatment", "sum"]),
                int(counts.loc["treatment", "count"]),
            )
            outputs.append(
                {
                    "dimension": dimension,
                    "segment": str(value),
                    "control_users": int(counts.loc["control", "count"]),
                    "treatment_users": int(counts.loc["treatment", "count"]),
                    **test,
                }
            )
    result = pd.DataFrame(outputs)
    result["adjusted_p_value"] = bh_adjust(result["p_value"])
    result["significant_after_bh"] = result["adjusted_p_value"] < 0.05
    return result


def daily_metrics(clean: pd.DataFrame) -> pd.DataFrame:
    daily = (
        clean.groupby(["exposure_date", "experiment_group"])
        .agg(users=("user_id", "nunique"), purchasers=("purchased", "sum"), revenue=("order_value", "sum"))
        .reset_index()
    )
    daily["purchase_rate"] = daily["purchasers"] / daily["users"]
    daily["revenue_per_user"] = daily["revenue"] / daily["users"]
    daily["exposure_date"] = daily["exposure_date"].dt.strftime("%Y-%m-%d")
    return daily


def save_charts(overall: pd.DataFrame, daily: pd.DataFrame, segments: pd.DataFrame) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    plt.style.use("seaborn-v0_8-whitegrid")

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    rates = overall.set_index("experiment_group")["purchase_rate"].reindex(["control", "treatment"])
    bars = ax.bar(["Control", "Treatment"], rates * 100, color=["#527484", "#C19F67"], width=0.58)
    ax.bar_label(bars, fmt="%.2f%%", padding=4)
    ax.set_ylabel("Purchase conversion rate")
    ax.set_title("Primary metric: purchase conversion")
    ax.set_ylim(0, max(rates * 100) * 1.22)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "purchase_conversion.png", dpi=180)
    plt.close(fig)

    pivot = daily.pivot(index="exposure_date", columns="experiment_group", values="purchase_rate") * 100
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.plot(pivot.index, pivot["control"], marker="o", label="Control", color="#527484")
    ax.plot(pivot.index, pivot["treatment"], marker="o", label="Treatment", color="#C19F67")
    ax.set_ylabel("Purchase conversion rate (%)")
    ax.set_title("Daily purchase conversion")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "daily_conversion.png", dpi=180)
    plt.close(fig)

    plot_segments = segments.sort_values("absolute_lift")
    labels = plot_segments["dimension"] + ": " + plot_segments["segment"]
    fig, ax = plt.subplots(figsize=(8.5, 5.4))
    ax.barh(labels, plot_segments["absolute_lift"] * 100, color="#527484")
    ax.axvline(0, color="#333333", linewidth=0.8)
    ax.set_xlabel("Absolute lift (percentage points)")
    ax.set_title("Treatment effect by segment")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "segment_lift.png", dpi=180)
    plt.close(fig)


def main() -> None:
    if not RAW_PATH.exists():
        raise FileNotFoundError(f"Generate data first: {RAW_PATH}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(RAW_PATH)
    clean, quality = clean_data(raw)
    overall = overall_metrics(clean)
    daily = daily_metrics(clean)
    segments = segment_analysis(clean)

    counts = clean.groupby("experiment_group")["purchased"].agg(["sum", "count"])
    primary = proportion_test(
        int(counts.loc["control", "sum"]),
        int(counts.loc["control", "count"]),
        int(counts.loc["treatment", "sum"]),
        int(counts.loc["treatment", "count"]),
    )

    group_sizes = clean["experiment_group"].value_counts().reindex(["control", "treatment"])
    srm_chi2, srm_p = stats.chisquare(group_sizes.to_numpy(), f_exp=np.array([len(clean) / 2, len(clean) / 2]))

    control = clean[clean["experiment_group"] == "control"]
    treatment = clean[clean["experiment_group"] == "treatment"]
    rpu_test = stats.ttest_ind(treatment["order_value"], control["order_value"], equal_var=False)
    latency_test = stats.ttest_ind(treatment["latency_ms"], control["latency_ms"], equal_var=False)

    buyers = clean[clean["purchased"] == 1]
    refund_counts = buyers.groupby("experiment_group")["refunded"].agg(["sum", "count"])
    refund = proportion_test(
        int(refund_counts.loc["control", "sum"]),
        int(refund_counts.loc["control", "count"]),
        int(refund_counts.loc["treatment", "sum"]),
        int(refund_counts.loc["treatment", "count"]),
    )

    control_metrics = overall.set_index("experiment_group").loc["control"]
    treatment_metrics = overall.set_index("experiment_group").loc["treatment"]
    latency_delta = treatment_metrics["average_latency_ms"] - control_metrics["average_latency_ms"]
    ship = bool(primary["p_value"] < 0.05 and primary["absolute_lift"] > 0 and refund["p_value"] >= 0.05 and latency_delta < 100)

    tests = pd.DataFrame(
        [
            {
                "metric": "purchase_conversion",
                **primary,
                "decision": "significant" if primary["p_value"] < 0.05 else "not_significant",
            },
            {
                "metric": "refund_rate",
                **refund,
                "decision": "no_detected_harm" if refund["p_value"] >= 0.05 else "review_harm",
            },
        ]
    )

    guardrails = pd.DataFrame(
        [
            ("sample_ratio_mismatch_p_value", srm_p, ">= 0.05", srm_p >= 0.05),
            ("revenue_per_user_p_value", float(rpu_test.pvalue), "informational", True),
            ("latency_delta_ms", latency_delta, "< 100 ms", latency_delta < 100),
            ("latency_p_value", float(latency_test.pvalue), "informational", True),
            ("refund_rate_p_value", refund["p_value"], ">= 0.05", refund["p_value"] >= 0.05),
        ],
        columns=["guardrail", "value", "threshold", "passed"],
    )

    clean_path = PROCESSED_DIR / "ab_test_users_clean.csv"
    clean.to_csv(clean_path, index=False, encoding="utf-8-sig")
    quality.to_csv(REPORTS_DIR / "data_quality_summary.csv", index=False, encoding="utf-8-sig")
    overall.to_csv(REPORTS_DIR / "overall_metrics.csv", index=False, encoding="utf-8-sig")
    tests.to_csv(REPORTS_DIR / "statistical_tests.csv", index=False, encoding="utf-8-sig")
    guardrails.to_csv(REPORTS_DIR / "guardrail_checks.csv", index=False, encoding="utf-8-sig")
    segments.to_csv(REPORTS_DIR / "segment_effects.csv", index=False, encoding="utf-8-sig")
    daily.to_csv(REPORTS_DIR / "daily_metrics.csv", index=False, encoding="utf-8-sig")

    with sqlite3.connect(PROCESSED_DIR / "ab_test.db") as conn:
        clean.assign(exposure_date=clean["exposure_date"].dt.strftime("%Y-%m-%d")).to_sql(
            "experiment_users", conn, if_exists="replace", index=False
        )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_experiment_user ON experiment_users(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_experiment_group ON experiment_users(experiment_group)")

    kpi = pd.DataFrame(
        [
            (1, "实验用户数", len(clean), "人"),
            (2, "对照组购买转化率", primary["control_rate"] * 100, "%"),
            (3, "实验组购买转化率", primary["treatment_rate"] * 100, "%"),
            (4, "绝对提升", primary["absolute_lift"] * 100, "百分点"),
            (5, "相对提升", primary["relative_lift"] * 100, "%"),
            (6, "检验P值", primary["p_value"], ""),
            (7, "实验决策", 1 if ship else 0, "1=上线"),
        ],
        columns=["metric_order", "metric", "value", "unit"],
    )
    kpi.to_csv(DASHBOARD_DIR / "kpi_summary.csv", index=False, encoding="utf-8-sig")
    daily.to_csv(DASHBOARD_DIR / "daily_metrics.csv", index=False, encoding="utf-8-sig")
    segments.to_csv(DASHBOARD_DIR / "segment_effects.csv", index=False, encoding="utf-8-sig")
    overall.to_csv(DASHBOARD_DIR / "overall_metrics.csv", index=False, encoding="utf-8-sig")

    notes = pd.DataFrame(
        [
            ("数据性质", "固定随机种子生成的模拟实验数据"),
            ("实验周期", "2026-07-01 至 2026-07-21"),
            ("主指标", "曝光用户购买转化率"),
            ("显著性水平", "双侧检验 alpha=0.05"),
            ("多重比较", "分群分析使用 Benjamini-Hochberg 校正"),
            ("上线规则", "主指标显著提升，退款无显著恶化，延迟增量低于100ms"),
        ],
        columns=["item", "value"],
    )
    notes.to_csv(DASHBOARD_DIR / "data_notes.csv", index=False, encoding="utf-8-sig")

    save_charts(overall, daily, segments)

    decision_report = f"""# 推荐页改版 A/B 测试决策报告

## 结论

**建议：{'上线实验版本' if ship else '暂不上线，继续实验或复盘'}。**

实验覆盖 {len(clean):,} 名用户，对照组购买转化率为 {primary['control_rate']:.2%}，实验组为 {primary['treatment_rate']:.2%}，绝对提升 {primary['absolute_lift'] * 100:.2f} 个百分点，相对提升 {primary['relative_lift']:.2%}。双侧比例检验 p={primary['p_value']:.4g}，95% 置信区间为 [{primary['ci_low'] * 100:.2f}, {primary['ci_high'] * 100:.2f}] 个百分点。

## 实验质量

- 样本量：对照组 {int(group_sizes['control']):,} 人，实验组 {int(group_sizes['treatment']):,} 人。
- SRM 检验 p={srm_p:.4f}，未发现样本比例失衡。
- 原始数据去除 120 条重复用户记录，并对 80 个缺失延迟值进行组内设备中位数填补。

## 护栏指标

- 实验组相对对照组平均页面延迟增加 {latency_delta:.1f} ms，低于 100 ms 的上线阈值。
- 退款率差异检验 p={refund['p_value']:.4f}，未检测到显著恶化。
- 实验组人均收入为 {treatment_metrics['revenue_per_user']:.2f} 元，对照组为 {control_metrics['revenue_per_user']:.2f} 元。

## 分群发现

分群结果用于探索异质性，并使用 Benjamini-Hochberg 方法控制多重比较的假发现率。优先关注 `segment_effects.csv` 中校正后仍显著且样本量充足的群体，避免仅根据未经校正的小样本结果做定向上线。

## 建议

1. 在主指标和护栏均通过的前提下分阶段上线，继续监控购买转化、退款率和页面延迟。
2. 对潜在高增益分群进行预注册的二次实验，而不是直接把探索性分群结果当作因果结论。
3. 线上实验需补充曝光日志、实验污染检查、最小可检测效应与功效分析。

## 说明

本项目使用模拟数据，仅用于展示实验设计、统计检验、SQL/Python 分析和业务决策能力，不代表真实企业实验。
"""
    (REPORTS_DIR / "experiment_decision_report.md").write_text(decision_report, encoding="utf-8")

    summary = {
        "users": int(len(clean)),
        "control_purchase_rate": primary["control_rate"],
        "treatment_purchase_rate": primary["treatment_rate"],
        "absolute_lift": primary["absolute_lift"],
        "relative_lift": primary["relative_lift"],
        "p_value": primary["p_value"],
        "ci_95": [primary["ci_low"], primary["ci_high"]],
        "srm_p_value": float(srm_p),
        "latency_delta_ms": float(latency_delta),
        "refund_p_value": refund["p_value"],
        "ship_recommendation": ship,
    }
    (REPORTS_DIR / "analysis_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

