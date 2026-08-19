# 推荐页改版 A/B 测试分析

这是一个面向数据分析实习岗位的可复现实验分析项目。项目模拟电商推荐页改版实验，以购买转化率为主指标，完成数据质量检查、样本比例失衡检查、统计显著性检验、置信区间、收入与退款护栏、分群异质性分析，并形成上线建议。

> 数据为固定随机种子生成的模拟数据，不代表真实企业实验结果。

## 业务问题

推荐页改版是否能提升购买转化率，同时不显著恶化退款率和页面性能？若整体有效，哪些用户群体可能获得更高收益？

## 实验设计

- 实验单位：用户。
- 分流比例：Control : Treatment = 1 : 1。
- 实验周期：2026-07-01 至 2026-07-21。
- 主指标：曝光用户购买转化率。
- 次要指标：点击率、加购率、人均收入、客单价。
- 护栏指标：退款率、平均页面延迟。
- 显著性水平：双侧检验 `alpha = 0.05`。
- 分群分析：设备、渠道、新老用户；使用 Benjamini-Hochberg 校正。

## 技术栈

Python（Pandas、NumPy、SciPy、Matplotlib）、SQL、SQLite、Jupyter Notebook、Git。

## 项目结构

```text
ab-test-analysis/
├─ src/          # 数据生成、统计分析和 Notebook 构建脚本
├─ data/         # 原始模拟数据、清洗数据与 SQLite 数据库
├─ sql/          # 数据质量、总体指标和分群分析查询
├─ notebooks/    # 可复现分析 Notebook
├─ reports/      # 指标、检验结果、图表和决策报告
└─ dashboard/    # 可供 Power BI/Excel 使用的聚合表
```

## 运行方式

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src/generate_data.py
python src/analyze_experiment.py
python src/build_notebook.py
jupyter notebook notebooks/01_ab_test_analysis.ipynb
```

## 分析方法

1. 去除重复用户记录，对少量缺失延迟值按“实验组 × 设备”中位数填补。
2. 使用卡方检验检查样本比例失衡（SRM）。
3. 使用两比例 Z 检验评估购买转化差异，同时报告绝对提升、相对提升和 95% 置信区间。
4. 使用 Welch t 检验评估人均收入和页面延迟差异。
5. 对购买用户的退款率进行两比例检验。
6. 对设备、渠道、新老用户的探索性分群结果进行 BH 多重比较校正。

## 决策规则

仅当以下条件同时满足时建议上线：

- 主指标显著提升且方向为正；
- 退款率未检测到显著恶化；
- 实验组平均页面延迟增量小于 100ms。

最终数字以 `reports/experiment_decision_report.md` 和 `reports/analysis_summary.json` 为准。

