---
name: ashare-analysis
description: A股个股分析技能。输入股票代码，生成包含技术面（均线/MACD/RSI）与精算风险面（波动率/VaR/夏普比率/最大回撤/Beta）的中文分析报告和走势图。适用于个股研究、风险评估、组合调仓前的单票体检。
---

# A股分析 Skill

## 用法

```bash
python3 scripts/analyze.py <股票代码> [--days 250] [--out 输出目录]
# 例：python3 scripts/analyze.py 600519 --out examples
```

## 输出

- `<代码>_report.md`：中文分析报告（行情概览 / 技术面 / 风险面 / VaR 表）
- `<代码>_chart.png`：收盘价 + MA5/MA20/MA60 + 成交量图

## 指标说明

- 技术面：均线排列、MACD（12/26/9）、RSI(14)
- 风险面：年化收益与波动率（对数收益）、夏普比率（无风险利率 2%）、
  最大回撤、相对沪深300的 Beta
- VaR：1日 95%/99%，历史模拟法与参数法（正态）双口径对照

## 数据源

新浪财经公开行情接口（免费、无需 token），失败时自动回退东方财富接口，
带重试。仅供研究学习，不构成投资建议。

## 设计借鉴

任务拆分方式借鉴 AlphaGBM/skills（MIT）的 skill 结构；
数据层与风险模块为本项目自研（免费数据源 + 精算风险指标）。
