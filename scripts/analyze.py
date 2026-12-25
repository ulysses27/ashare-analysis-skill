#!/usr/bin/env python3
"""A股个股分析：技术指标 + 精算风险指标，生成中文 Markdown 报告与图表。

数据源：新浪财经公开行情接口（免费，无需 token）。
用法：python3 analyze.py 600519 [--days 250] [--out examples]
"""
import argparse
import json
import math
import os
import statistics
import sys
import urllib.request
from datetime import date, timedelta

UA = {"User-Agent": "Mozilla/5.0"}


INDEX_SECID = {"000300": "1.000300", "399001": "0.399001"}


def secid(code: str) -> str:
    """6/9开头为上交所(1)，0/2/3开头为深交所(0)；常用指数单独映射。"""
    if code in INDEX_SECID:
        return INDEX_SECID[code]
    return f"{'1' if code[0] in '69' else '0'}.{code}"


def symbol(code: str) -> str:
    if code in INDEX_SECID:
        return ("sh" if INDEX_SECID[code].startswith("1") else "sz") + code
    return ("sh" if code[0] in "69" else "sz") + code


def fetch_name(code: str) -> str:
    try:
        req = urllib.request.Request(
            f"https://hq.sinajs.cn/list={symbol(code)}",
            headers={**UA, "Referer": "https://finance.sina.com.cn"})
        text = urllib.request.urlopen(req, timeout=15).read().decode("gbk")
        return text.split('"')[1].split(",")[0] or code
    except Exception:
        return code


def fetch_kline(code: str, days: int):
    """主数据源：新浪财经K线接口；失败时回退东方财富。"""
    import time
    last_err = None
    for attempt in range(3):
        try:
            url = ("https://money.finance.sina.com.cn/quotes_service/api/"
                   "json_v2.php/CN_MarketData.getKLineData"
                   f"?symbol={symbol(code)}&scale=240&ma=no&datalen={days}")
            req = urllib.request.Request(
                url, headers={**UA, "Referer": "https://finance.sina.com.cn"})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = json.load(r)
            if not raw:
                raise ValueError("empty")
            rows = [{"date": x["day"], "open": float(x["open"]),
                     "close": float(x["close"]), "high": float(x["high"]),
                     "low": float(x["low"]),
                     "volume": float(x["volume"]) / 100,  # 股 -> 手
                     "amount": float(x["volume"]) * float(x["close"])}
                    for x in raw]
            return fetch_name(code), rows
        except Exception as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    # 回退：东方财富
    beg = (date.today() - timedelta(days=int(days * 1.8))).strftime("%Y%m%d")
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get"
           f"?secid={secid(code)}&klt=101&fqt=1&beg={beg}&end=20500101"
           "&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55,f56,f57")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)["data"]
    if not data or not data.get("klines"):
        raise SystemExit(f"未获取到 {code} 的行情（{last_err}），请检查代码")
    rows = []
    for line in data["klines"][-days:]:
        d, o, c, h, l, v, amt = line.split(",")
        rows.append({"date": d, "open": float(o), "close": float(c),
                     "high": float(h), "low": float(l),
                     "volume": float(v), "amount": float(amt)})
    return data["name"], rows


def ma(values, n):
    return sum(values[-n:]) / n if len(values) >= n else None


def ema_series(values, n):
    k = 2 / (n + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for i in range(-n, 0):
        diff = closes[i] - closes[i - 1]
        gains += max(diff, 0)
        losses += max(-diff, 0)
    if losses == 0:
        return 100.0
    rs = (gains / n) / (losses / n)
    return 100 - 100 / (1 + rs)


def percentile(sorted_vals, p):
    idx = (len(sorted_vals) - 1) * p
    lo, hi = math.floor(idx), math.ceil(idx)
    if lo == hi:
        return sorted_vals[int(idx)]
    return sorted_vals[lo] * (hi - idx) + sorted_vals[hi] * (idx - lo)


def risk_metrics(closes, rf=0.02):
    """精算/风险管理视角指标：波动率、VaR、夏普、最大回撤。"""
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    mu = statistics.mean(rets)
    sigma = statistics.stdev(rets)
    ann_vol = sigma * math.sqrt(252)
    ann_ret = mu * 252
    sharpe = (ann_ret - rf) / ann_vol if ann_vol else None
    # 历史模拟法 VaR（1日，95%/99%）
    s = sorted(rets)
    var95_hist = -percentile(s, 0.05)
    var99_hist = -percentile(s, 0.01)
    # 参数法 VaR（正态假设）
    var95_par = -(mu - 1.645 * sigma)
    var99_par = -(mu - 2.326 * sigma)
    # 最大回撤
    peak, mdd = closes[0], 0.0
    for c in closes:
        peak = max(peak, c)
        mdd = min(mdd, c / peak - 1)
    return {
        "ann_return": ann_ret, "ann_vol": ann_vol, "sharpe": sharpe,
        "var95_hist": var95_hist, "var99_hist": var99_hist,
        "var95_par": var95_par, "var99_par": var99_par,
        "max_drawdown": mdd,
        "best_day": max(rets), "worst_day": min(rets),
    }


def beta_vs_index(code, days):
    """相对沪深300的 Beta（000300）。"""
    try:
        _, stock = fetch_kline(code, days)
        _, index = fetch_kline("000300", days)
    except Exception:
        return None
    s = {r["date"]: r["close"] for r in stock}
    i = {r["date"]: r["close"] for r in index}
    dates = sorted(set(s) & set(i))
    if len(dates) < 60:
        return None
    sr = [math.log(s[dates[k]] / s[dates[k - 1]]) for k in range(1, len(dates))]
    ir = [math.log(i[dates[k]] / i[dates[k - 1]]) for k in range(1, len(dates))]
    ms, mi = statistics.mean(sr), statistics.mean(ir)
    cov = sum((a - ms) * (b - mi) for a, b in zip(sr, ir)) / (len(sr) - 1)
    var = statistics.variance(ir)
    return cov / var if var else None


def make_chart(name, code, rows, out_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.font_manager as fm
    for cand in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]:
        if os.path.exists(cand):
            fm.fontManager.addfont(cand)
    plt.rcParams["font.family"] = ["Noto Sans CJK SC", "Noto Sans CJK JP",
                                   "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    dates = [r["date"] for r in rows]
    closes = [r["close"] for r in rows]
    x = range(len(rows))

    def ma_line(n):
        return [sum(closes[i - n + 1:i + 1]) / n if i >= n - 1 else None
                for i in range(len(closes))]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 1]})
    ax1.plot(x, closes, color="#c0392b", lw=1.6, label="收盘价")
    for n, color in [(5, "#e67e22"), (20, "#2980b9"), (60, "#27ae60")]:
        ax1.plot(x, ma_line(n), color=color, lw=1, label=f"MA{n}")
    ax1.set_title(f"{name}（{code}）近{len(rows)}个交易日走势")
    ax1.legend(loc="best", fontsize=9)
    ax1.grid(alpha=0.3)
    colors = ["#c0392b" if rows[i]["close"] >= rows[i]["open"] else "#27ae60"
              for i in range(len(rows))]
    ax2.bar(x, [r["volume"] / 1e4 for r in rows], color=colors, width=1)
    ax2.set_ylabel("成交量(万手)")
    ax2.grid(alpha=0.3)
    step = max(1, len(dates) // 8)
    ax2.set_xticks(list(x)[::step])
    ax2.set_xticklabels([dates[i] for i in list(x)[::step]], rotation=30, fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def pct(v, digits=2):
    return "—" if v is None else f"{v * 100:.{digits}f}%"


def main():
    ap = argparse.ArgumentParser(description="A股个股分析报告生成器")
    ap.add_argument("code", help="股票代码，如 600519 / 000001")
    ap.add_argument("--days", type=int, default=250, help="回溯交易日数，默认250")
    ap.add_argument("--out", default=".", help="报告输出目录")
    args = ap.parse_args()

    name, rows = fetch_kline(args.code, args.days)
    closes = [r["close"] for r in rows]
    last = rows[-1]
    prev_close = closes[-2] if len(closes) > 1 else last["close"]
    change = last["close"] / prev_close - 1

    ma5, ma20, ma60 = ma(closes, 5), ma(closes, 20), ma(closes, 60)
    ema12, ema26 = ema_series(closes, 12), ema_series(closes, 26)
    dif = ema12[-1] - ema26[-1]
    dea = ema_series([a - b for a, b in zip(ema12, ema26)], 9)[-1]
    macd_hist = 2 * (dif - dea)
    rsi14 = rsi(closes)
    risk = risk_metrics(closes)
    beta = beta_vs_index(args.code, args.days)

    trend = ("多头排列（MA5>MA20>MA60）" if ma5 and ma20 and ma60 and ma5 > ma20 > ma60
             else "空头排列（MA5<MA20<MA60）" if ma5 and ma20 and ma60 and ma5 < ma20 < ma60
             else "均线交织，趋势不明确")
    rsi_note = ("超买区，注意回调风险" if rsi14 and rsi14 > 70
                else "超卖区，关注反弹机会" if rsi14 and rsi14 < 30 else "中性区")

    os.makedirs(args.out, exist_ok=True)
    chart = os.path.join(args.out, f"{args.code}_chart.png")
    make_chart(name, args.code, rows, chart)

    report = f"""# {name}（{args.code}）个股分析报告

> 数据截至 {last['date']}，回溯 {len(rows)} 个交易日。数据源：新浪财经公开行情。本报告为量化指标整理，不构成投资建议。{'（上市时间较短，样本不足120个交易日，年化指标仅供参考）' if len(rows) < 120 else ''}

## 行情概览
- 最新收盘价：**{last['close']:.2f} 元**（单日涨跌 {pct(change)}）
- 区间最高/最低：{max(r['high'] for r in rows):.2f} / {min(r['low'] for r in rows):.2f} 元
- 最新成交额（估算）：{last['amount'] / 1e8:.2f} 亿元

## 技术面
- 均线：MA5 {ma5:.2f} / MA20 {ma20:.2f} / MA60 {ma60:.2f}，{trend}
- MACD：DIF {dif:.3f}，DEA {dea:.3f}，柱 {macd_hist:.3f}（{'多头动能' if macd_hist > 0 else '空头动能'}）
- RSI(14)：{rsi14:.1f}，{rsi_note}

## 风险面（精算视角）
- 年化收益率（对数）：{pct(risk['ann_return'])}
- 年化波动率：{pct(risk['ann_vol'])}
- 夏普比率（无风险利率2%）：{risk['sharpe']:.2f}
- 最大回撤：{pct(risk['max_drawdown'])}
- Beta（相对沪深300）：{f'{beta:.2f}' if beta is not None else '—'}
- 单日最佳/最差收益：{pct(risk['best_day'])} / {pct(risk['worst_day'])}

### VaR（1日，在险价值）
| 方法 | 95% VaR | 99% VaR |
|---|---|---|
| 历史模拟法 | {pct(risk['var95_hist'])} | {pct(risk['var99_hist'])} |
| 参数法（正态） | {pct(risk['var95_par'])} | {pct(risk['var99_par'])} |

解读：以历史模拟法95% VaR为例，持有该股1天，有95%的把握亏损不超过 {pct(risk['var95_hist'])}。

![走势图]({os.path.basename(chart)})
"""
    report_path = os.path.join(args.out, f"{args.code}_report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    print(f"[已保存] {report_path} / {chart}", file=sys.stderr)


if __name__ == "__main__":
    main()
