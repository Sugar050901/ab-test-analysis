"""Reconcile the A/B test deliverables before portfolio handoff."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import nbformat
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    clean = pd.read_csv(ROOT / "data" / "processed" / "ab_test_users_clean.csv")
    summary = json.loads((ROOT / "reports" / "analysis_summary.json").read_text(encoding="utf-8"))
    overall = pd.read_csv(ROOT / "reports" / "overall_metrics.csv").set_index("experiment_group")

    assert len(clean) == 80_000
    assert clean["user_id"].nunique() == 80_000
    assert clean["experiment_group"].value_counts().to_dict() == {"control": 40_000, "treatment": 40_000}
    assert clean["latency_ms"].isna().sum() == 0
    assert abs(overall.loc["control", "purchase_rate"] - summary["control_purchase_rate"]) < 1e-12
    assert abs(overall.loc["treatment", "purchase_rate"] - summary["treatment_purchase_rate"]) < 1e-12

    with sqlite3.connect(ROOT / "data" / "processed" / "ab_test.db") as conn:
        sql_rows = pd.read_sql_query(
            "SELECT experiment_group, COUNT(*) users, AVG(purchased) purchase_rate "
            "FROM experiment_users GROUP BY experiment_group",
            conn,
        ).set_index("experiment_group")
    assert sql_rows["users"].to_dict() == {"control": 40_000, "treatment": 40_000}
    assert abs(sql_rows.loc["treatment", "purchase_rate"] - summary["treatment_purchase_rate"]) < 1e-12

    required = [
        ROOT / "reports" / "experiment_decision_report.md",
        ROOT / "reports" / "statistical_tests.csv",
        ROOT / "reports" / "segment_effects.csv",
        ROOT / "reports" / "figures" / "purchase_conversion.png",
        ROOT / "reports" / "figures" / "daily_conversion.png",
        ROOT / "reports" / "figures" / "segment_lift.png",
        ROOT / "dashboard" / "kpi_summary.csv",
        ROOT / "notebooks" / "01_ab_test_analysis.ipynb",
    ]
    assert all(path.exists() and path.stat().st_size > 0 for path in required)

    notebook = nbformat.read(ROOT / "notebooks" / "01_ab_test_analysis.ipynb", as_version=4)
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert code_cells and all(cell.execution_count is not None for cell in code_cells)
    assert all(cell.outputs for cell in code_cells)

    print("All A/B test output checks passed")
    print(f"Users: {len(clean):,}")
    print(f"Control conversion: {summary['control_purchase_rate']:.2%}")
    print(f"Treatment conversion: {summary['treatment_purchase_rate']:.2%}")
    print(f"Absolute lift: {summary['absolute_lift'] * 100:.2f} pp")
    print(f"P-value: {summary['p_value']:.3g}")


if __name__ == "__main__":
    main()

