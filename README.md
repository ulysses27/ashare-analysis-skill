# A股分析 Skill（ashare-analysis）

输入股票代码，一键生成中文个股分析报告：技术面 + 精算风险面 + 走势图。

![贵州茅台示例](examples/600519_chart.png)

## 特性

- **技术面**：MA5/MA20/MA60 均线排列、MACD、RSI(14)
- **精算风险面**：年化波动率、夏普比率、最大回撤、相对沪深300的 Beta
- **VaR 双口径**：历史模拟法与参数法（正态）对照，95%/99% 置信度
- **免费数据源**：新浪财经公开接口（无需 token），失败自动回退东方财富
- **零重型依赖**：仅需 Python 3 + matplotlib

## 快速开始

```bash
pip install matplotlib
python3 scripts/analyze.py 600519 --out examples   # 贵州茅台
python3 scripts/analyze.py 000001 --days 120       # 平安银行，近120个交易日
```

报告示例见 [`examples/600519_report.md`](examples/600519_report.md)；
8 只股票（茅台、平安银行、宁德时代、长鑫科技、宇树科技、中际旭创、
寒武纪、绿的谐波）的横向对比见 [`examples/SUMMARY.md`](examples/SUMMARY.md)。

## 项目背景与致谢

本项目受 [AlphaGBM/skills](https://github.com/AlphaGBM/skills)（MIT）的
AI Skill 任务拆分设计启发；其数据层依赖付费后端，本项目将数据层替换为
免费公开行情接口，并新增精算视角的风险评估模块（VaR/夏普/回撤/Beta）。

## 路线图

- [ ] 基本面模块（PE/PB/ROE、财报摘要）
- [ ] 多股对比与组合风险（协方差矩阵、组合 VaR）
- [ ] 策略回测（均线交叉等）
- [ ] 蒙特卡洛模拟股价路径

## 免责声明

本工具仅供研究学习，输出为量化指标整理，不构成任何投资建议。
