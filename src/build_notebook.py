"""Create a concise, runnable notebook from the validated report outputs."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "notebooks" / "01_ab_test_analysis.ipynb"


def main() -> None:
    nb = nbf.v4.new_notebook()
    nb["metadata"]["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }
    nb["metadata"]["language_info"] = {"name": "python", "version": "3.12"}
    nb["cells"] = [
        nbf.v4.new_markdown_cell(
            "# 推荐页改版 A/B 测试分析\n\n"
            "本 Notebook 使用固定随机种子生成的模拟实验数据，演示数据清洗、样本比例检查、"
            "主指标显著性检验、护栏指标与分群异质性分析。"
        ),
        nbf.v4.new_code_cell(
            "from pathlib import Path\n"
            "import json\n"
            "import pandas as pd\n"
            "from IPython.display import Image, Markdown, display\n\n"
            "ROOT = Path.cwd().resolve().parent if Path.cwd().name == 'notebooks' else Path.cwd().resolve()\n"
            "REPORTS = ROOT / 'reports'\n"
            "summary = json.loads((REPORTS / 'analysis_summary.json').read_text(encoding='utf-8'))\n"
            "summary"
        ),
        nbf.v4.new_markdown_cell("## 1. 数据质量与实验分流"),
        nbf.v4.new_code_cell(
            "quality = pd.read_csv(REPORTS / 'data_quality_summary.csv')\n"
            "guardrails = pd.read_csv(REPORTS / 'guardrail_checks.csv')\n"
            "display(quality)\n"
            "display(guardrails)"
        ),
        nbf.v4.new_markdown_cell("## 2. 总体指标与主假设检验"),
        nbf.v4.new_code_cell(
            "overall = pd.read_csv(REPORTS / 'overall_metrics.csv')\n"
            "tests = pd.read_csv(REPORTS / 'statistical_tests.csv')\n"
            "display(overall.round(4))\n"
            "display(tests.round(5))\n"
            "display(Image(filename=str(REPORTS / 'figures' / 'purchase_conversion.png')))"
        ),
        nbf.v4.new_markdown_cell(
            "主指标采用双侧两比例 Z 检验，并报告未合并标准误计算的 95% 置信区间。"
            "上线判断同时要求转化显著提升、退款率未显著恶化、延迟增量低于 100ms。"
        ),
        nbf.v4.new_markdown_cell("## 3. 每日趋势"),
        nbf.v4.new_code_cell(
            "daily = pd.read_csv(REPORTS / 'daily_metrics.csv')\n"
            "display(daily.head())\n"
            "display(Image(filename=str(REPORTS / 'figures' / 'daily_conversion.png')))"
        ),
        nbf.v4.new_markdown_cell("## 4. 分群异质性"),
        nbf.v4.new_code_cell(
            "segments = pd.read_csv(REPORTS / 'segment_effects.csv')\n"
            "display(segments.sort_values('absolute_lift', ascending=False).round(5))\n"
            "display(Image(filename=str(REPORTS / 'figures' / 'segment_lift.png')))"
        ),
        nbf.v4.new_markdown_cell(
            "分群结果属于探索性分析，使用 Benjamini-Hochberg 校正控制多重比较。"
            "不根据单个未经校正的小样本分群直接做产品上线决策。"
        ),
        nbf.v4.new_markdown_cell("## 5. 决策摘要"),
        nbf.v4.new_code_cell(
            "decision = '建议上线实验版本' if summary['ship_recommendation'] else '建议暂不上线'\n"
            "display(Markdown(\n"
            "    f\"**{decision}**。实验组购买转化率 {summary['treatment_purchase_rate']:.2%}，\"\n"
            "    f\"对照组 {summary['control_purchase_rate']:.2%}，绝对提升 \"\n"
            "    f\"{summary['absolute_lift']*100:.2f} 个百分点，p={summary['p_value']:.4g}。\"\n"
            "))"
        ),
        nbf.v4.new_markdown_cell(
            "## 项目说明\n\n"
            "该数据为模拟数据，重点展示实验分析方法。真实线上实验还需要预注册假设、功效分析、"
            "曝光日志校验、实验污染检查及长期护栏监控。"
        ),
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, OUTPUT)
    print(f"Notebook written: {OUTPUT}")


if __name__ == "__main__":
    main()

