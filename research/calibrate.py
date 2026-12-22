"""Set constants.json from 2000-2020 only, then report every period. Needs a clone of robcarver17/pysystemtrade.
   python research/calibrate.py /path/to/pysystemtrade/data/futures"""
import json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
D = Path(sys.argv[1])
CJ = ROOT / "cfdbot/constants.json"
SRC = {"US500": ("SP500", "idx"), "USTECH": ("NASDAQ", "idx"), "GERMANY40": ("DAX", "idx"), "FTSE100": ("FTSE100", "idx"), "JAPAN225": ("NIKKEI", "idx"), "HONGKONG": ("HANG", "idx"),
       "EURUSD": ("EUR", "fx"), "GBPUSD": ("GBP", "fx"), "JPYUSD": ("JPY", "fx"), "AUDUSD": ("AUD", "fx"), "CADUSD": ("CAD", "fx"), "CHFUSD": ("CHF", "fx"), "NZDUSD": ("NZD", "fx"), "MXNUSD": ("MXP", "fx"),
       "GOLD": ("GOLD", "metal"), "SILVER": ("SILVER", "metal"), "COPPER": ("COPPER", "metal"), "PLATINUM": ("PLAT", "metal"),
       "USCRUDE": ("CRUDE_W", "energy"), "NATGAS": ("GAS_US", "energy"),
       "CORN": ("CORN", "agri"), "WHEAT": ("WHEAT", "agri"), "SOYBEANS": ("SOYBEAN", "agri"), "SUGAR": ("SUGAR11", "agri"), "COCOA": ("COCOA", "agri"), "COFFEE": ("COFFEE", "agri"),
       "US10Y": ("US10", "bond"), "US30Y": ("US30", "bond"), "BUND": ("BUND", "bond"), "GILT": ("GILT", "bond")}


def load():
    A, R, L, C = {}, {}, {}, {}
    day = lambda s: s.groupby(s.index.normalize()).last()
    for k, (m, _) in SRC.items():
        A[k] = day(pd.read_csv(D / f"adjusted_prices_csv/{m}.csv", index_col=0, parse_dates=True).iloc[:, 0].dropna())
        x = pd.read_csv(D / f"multiple_prices_csv/{m}.csv", index_col=0, parse_dates=True)
        R[k], L[k] = day(x.PRICE.dropna()), day(x.PRICE_CONTRACT.dropna())
        y = x.dropna(subset=["PRICE", "CARRY"])
        when = lambda q: pd.to_datetime(q.astype(float).astype(int).astype(str).str[:6], format="%Y%m")
        gap = (when(y.CARRY_CONTRACT) - when(y.PRICE_CONTRACT)).dt.days / 365.25
        C[k] = day(((y.PRICE - y.CARRY) / y.PRICE.abs() / gap).where(gap != 0).dropna())
    A = pd.DataFrame(A)
    A = A[A.index.dayofweek < 5]
    L = pd.DataFrame(L).reindex(A.index).ffill()
    return A, pd.DataFrame(R).reindex(A.index), ((L != L.shift()) & L.shift().notna()).astype(float), pd.DataFrame(C).reindex(A.index)


if __name__ == "__main__":
    close, raw, rolls, carry = load()
    cls = {k: c for k, (_, c) in SRC.items()}
    k = dict.fromkeys(["ew16", "ew32", "ew64", "breakout", "momentum", "trend", "skew", "combined", "risk", "scale"], 1.0)
    CJ.write_text(json.dumps(k))
    import numpy as np
    from cfdbot import strategy as s, backtest as bt
    IS = slice("2000", "2020")
    live = close.notna().cummax()
    a, lv = close.ffill(), raw.ffill().abs()
    unit = s._vol((a.diff() / lv.shift()).where(live.shift(fill_value=False)).where(live)) * lv
    mean = lambda x: float(x.where(live)[IS].abs().stack().mean())
    for n in (16, 32, 64):
        s.K[f"ew{n}"] = mean((a.ewm(span=n, min_periods=n).mean() - a.ewm(span=4 * n, min_periods=4 * n).mean()) / unit)
    s.K["breakout"] = np.mean([mean(((a - (a.rolling(n).max() + a.rolling(n).min()) / 2) / (a.rolling(n).max() - a.rolling(n).min())).ewm(span=n // 4).mean()) for n in (40, 80, 160, 320)])
    s.K["momentum"] = np.mean([mean(np.tanh(a.diff(n) / (unit * n ** .5))) for n in (63, 126, 261)])
    # signals are clipped at 2, so solve each scale after clipping
    for key in ("trend", "skew"):
        for _ in range(6):
            s.K[key] *= float(s.raw_signals(close, raw)[0][key][IS].abs().stack().mean())
    for _ in range(6):
        s.K["combined"] *= float(s.targets(close, cls, raw)[1]["forecast"].where(live)[IS].abs().stack().mean())
    t, d = s.targets(close, cls, raw)
    # typical portfolio risk before the brake
    s.K["risk"] = 1.0
    b = s.targets(close, cls, raw)[1]["brake"][IS] ** (1 / .7)
    lo = 1e-4
    s.K["risk"] = lo
    q = s.targets(close, cls, raw)[1]
    f, size = q["forecast"], q["unit_size"]
    x = (q["ret"] / (q["vol"].shift() / 16)).fillna(0).clip(-5, 5).values
    r = (f * size * q["vol"]).fillna(0).values
    c, e, g, kk = np.eye(x.shape[1]), np.eye(x.shape[1]), 1 - .5 ** (1 / 125), []
    for i in range(len(x)):
        c = (1 - g) * c + g * np.outer(x[i], x[i]); kk.append(np.sqrt(max(r[i] @ (.8 * c + .2 * e) @ r[i], 1e-12)))
    s.K["risk"] = float(pd.Series(kk, close.index)[IS].mean())
    from cfdbot.risk import Rails
    free = Rails(max_gross=99, max_market=99, sp500_core=0, min_trade=0)
    p = bt.run(close, cls, raw, rolls, free)[0]
    s.K["scale"] = float(.10 / (p[IS].std() * 261 ** .5))
    CJ.write_text(json.dumps({a_: round(float(b_), 6) for a_, b_ in s.K.items()}, indent=1))
    print(CJ.read_text())
    P = {"1980-1999": slice("1980", "1999"), "2000-2020 (design)": IS, "2021-Mar 2024": slice("2021", "2024-03-28")}
    for name, kw in {"no limits": dict(rails=free), "without the carry filter (version 1.3)": {}, "AS SHIPPED": dict(carry=carry), "as shipped, double costs": dict(cost_mult=2.0, carry=carry)}.items():
        p, w, d, _ = bt.run(close, cls, raw, rolls, **kw)
        print("\n" + name, "| average exposure", round(w.abs().sum(axis=1)[IS].mean(), 2), "| trades a day", round((w.diff().abs() > 1e-6).sum(axis=1)[IS].mean(), 1), "| turnover a year", round(w.diff().abs().sum(axis=1)[IS].mean() * 261, 1))
        for n, per in P.items():
            print(f"  {n:20s}", {a_: round(float(b_), 3) for a_, b_ in {**bt.stats(p[per]), **bt.trades(w[per], d["ret"][per])}.items()})
        if name == "AS SHIPPED":
            print("  yearly", ((1 + p["2000":]).resample("YE").prod() - 1).round(3).tolist())
            p.to_csv(ROOT / "research/shipped_daily_returns.csv")
            print("  halt test from 2000:", bt.run(close["1998":], cls, raw["1998":], rolls["1998":], halt=True, carry=carry)[3])
