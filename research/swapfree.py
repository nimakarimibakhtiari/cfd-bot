"""Does holding shares, gold and currencies for weeks pay when the account charges no overnight fee? Rules were written down before the first run.
Needs state/research/cash_daily.csv.gz (Yahoo daily cash prices). Run: python research/swapfree.py"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from cfdbot.strategy import raw_signals
SH, ME, FX = ["SPX", "NDX", "DOW", "DAX", "FTSE", "NIKKEI"], ["GOLD", "SILVER"], ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]
P = (("2000", "2010"), ("2011", "2015"), ("2016", "2020"), ("2021", "2024-04"), ("2024-05", "2026"))
sr = lambda y: float(y.mean() / y.std() * 252 ** .5) if len(y) > 50 and y.std() else np.nan


def load():
    d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True)
    o = {k: d.pivot_table(index=d.index, columns="m", values=k).pipe(lambda x: x[x.index.dayofweek < 5]) for k in "ohlc"}
    c = o["c"]; r = c.ffill().pct_change(fill_method=None)
    bad = (r.abs() > .06) & (r.shift(-1).abs() > .04) & (np.sign(r) != np.sign(r.shift(-1)))          # a spike that reverses next day in a currency is a bad quote
    for m in FX: c.loc[bad[m], m] = np.nan
    return c, o["h"], o["l"]


def sleeve(c, h, l, ms, side, cost, vol=.10, flat_long=False):
    """-> daily result and worst open loss of a portfolio run at about 10% yearly volatility. Trades a full day after the signal."""
    a = c[ms]; sig, ret, v, ok = raw_signals(a); f = (sig["trend"].fillna(0) if not flat_long else ok.astype(float)).copy()
    for m in ms:
        if side.get(m) == "long": f[m] = f[m].clip(lower=0)
    w = (f / (v * 16)).where(ok, 0).fillna(0); w = w.div(ok.sum(axis=1).clip(lower=1), axis=0)
    raw = (w.shift(1) * ret).sum(axis=1); k = (vol / 16 / raw.ewm(span=125, min_periods=60).std()).clip(upper=60).shift(1).fillna(0)
    w = w.mul(k, axis=0); held = w.copy()
    x = w.values.copy(); unit = (w.abs().ewm(span=60).mean() * .2).values
    for i in range(1, len(x)): x[i] = np.clip(x[i - 1], x[i] - unit[i], x[i] + unit[i])                 # skip small changes
    held = pd.DataFrame(x, w.index, w.columns); pos = held.shift(1).fillna(0); pos_next = held.shift(2).fillna(0)      # decided at yesterday's close, traded by the next one
    turn = pos_next.diff().abs().sum(axis=1).fillna(0); prev = a.ffill().shift(1)
    lo, hi = (l[ms] / prev - 1).fillna(0).clip(upper=0), (h[ms] / prev - 1).fillna(0).clip(lower=0)
    for m in FX:
        if m in ms: lo[m], hi[m] = lo[m].clip(-.05), hi[m].clip(upper=.05)
    y = (pos_next * ret).sum(axis=1) - turn * cost; worst = (pos_next.clip(lower=0) * lo + pos_next.clip(upper=0) * hi).sum(axis=1) - turn * cost
    return pd.DataFrame({"y": y, "m": np.minimum(worst, y)}), pos_next, turn


def table(nm, d): print(f"{nm:38s}", " ".join(f"{sr(d.y[a:b]):6.2f}" for a, b in P), f"| all {sr(d.y['2000':]):5.2f} | vol {100 * d.y['2000':].std() * 252 ** .5:4.1f}% worst day {100 * d.y['2000':].min():5.1f}% worst fall {100 * (d.y['2000':].cumsum() - d.y['2000':].cumsum().cummax()).min():5.1f}%", flush=True)


if __name__ == "__main__":
    c, h, l = load(); S = pd.read_csv(R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); ALL = SH + ME + FX; LO = {m: "long" for m in SH + ME}
    print("Sharpe by period:", *P)
    for cost in (.0002, .0004):
        print("## cost", cost)
        out = {}
        for nm, ms, side, fl in (("T1 all, both ways", ALL, {}, False), ("T2 shares+metals long only, fx both", ALL, LO, False), ("   shares long only", SH, LO, False), ("   metals long only", ME, LO, False), ("   currencies both ways", FX, {}, False), ("hold S&P and gold, no trend", ["SPX", "GOLD"], {}, True), ("hold six indices and gold", SH + ["GOLD"], {}, True)):
            d, w, t = sleeve(c, h, l, ms, side, cost, flat_long=fl); out[nm] = d; table(nm, d)
        s = S[["y", "m"]] * 1.0; s = s * (.10 / 16 / S.y.std()); table("same-day Nasdaq at the same risk", s)
        for nm in ("T1 all, both ways", "T2 shares+metals long only, fx both", "hold S&P and gold, no trend", "hold six indices and gold"):
            j = out[nm].reindex(s.index).fillna(0); print(f"   correlation {j.y.corr(s.y):.2f}", end=" "); table("half and half with " + nm.strip()[:18], (j + s) / 2 ** .5)
