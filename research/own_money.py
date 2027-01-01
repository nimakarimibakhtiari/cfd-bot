"""The same bot on your own money instead of a funded account: GBP 300, two years, half the past edge, overnight fees charged. Smallest trade sizes are ignored, which flatters it."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from swapfree_accounts import *
FEE = .07                                       # a year, on what is held overnight: Pepperstone's demo on 1 January 2027 charged 6.6% on the S&P and about 7.8% on gold
c, h, l = load(); d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); D = (c, h, l, d.pivot_table(index=d.index, columns="m", values="o").reindex(c.index))
S = pd.read_csv(R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); J = joint(D, S, ["SPX", "GOLD"], 1.5, .10)
held = {}
for m in ("SPX", "GOLD"):
    r = c[m].dropna().pct_change(); held[m] = (.10 / 2 ** .5 / (r.ewm(span=35, min_periods=60).std() * 16).clip(lower=.06)).clip(upper=1.5)["2005":].mean()
E = sum(held.values()); print("typical size held:", {k: round(v, 2) for k, v in held.items()}, "| past result a year %.1f%%, half of it %.1f%%, risk a year %.0f%%" % (100 * J.y.mean() * 252, 50 * J.y.mean() * 252, 100 * J.y.std() * 252 ** .5))
for fee in (0, FEE):
    for lev in (1, 2, 3, 5, 10):
        end, low = [], []
        for y, _, _ in shuffled(J, .5, 4000):
            b = np.cumprod(np.maximum(0, 1 + lev * (y - fee * E / 252))); i = np.argmax(b < .2) if (b < .2).any() else len(b) - 1     # below a fifth it is over
            end.append(300 * b[i] - 300); low.append(b[:i + 1].min())
        o, w = np.array(end), np.array(low)
        print(f"fee {fee:.0%} size x{lev:<2d}: average GBP {o.mean() / 24:6.2f} a month | middle after 2 years {np.median(o):5.0f} | ahead {100 * (o > 0).mean():3.0f}% | ends having lost over half {100 * (o < -150).mean():3.0f}% | was down half at some point {100 * (w < .5).mean():3.0f}%")
q = stats(list(shuffled(J, .5, 4000)), FIRMS["FundedNext swap-free"], pot0=300., start=15); line("funded 15K, same days", q)
