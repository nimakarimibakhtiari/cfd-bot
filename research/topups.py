"""GBP 300 to start plus a weekly top-up: the ISA (half S&P, half gold) against the same-day and holding methods on your own CFD account. In pounds, after costs.
Two views of each: as good as the past, and half as good. The ISA rows use every real start date since 2005. The CFD rows shuffle 20-day blocks of past days."""
import sys, io, contextlib
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
with contextlib.redirect_stdout(io.StringIO()):
    import isa_ideas as I
    from swapfree_accounts import *
y = I.Y[.001][I.plain]; D = I.load(); E = .98; FEE = .07
d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); c, h, l = D
S = pd.read_csv(R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); J = joint((c, h, l, d.pivot_table(index=d.index, columns="m", values="o").reindex(c.index)), S, ["SPX", "GOLD"], 1.5, .10)
def grow(r, add, start=300.):
    """r: paths x days. A top-up every fifth trading day."""
    b = np.full(len(r), start); put = start
    for i in range(r.shape[1]):
        b = b * (1 + r[:, i])
        if i % 5 == 4: b = b + add; put += add
    return b, put
def blocks(x, T, n=4000, seed=3):
    g = np.random.default_rng(seed); s = g.integers(0, len(x) - 20, (n, T // 20 + 1)); return x[(s[:, :, None] + np.arange(20)).reshape(n, -1)[:, :T]]
def real(x, T): return np.lib.stride_tricks.sliding_window_view(x, T)[::5]
v = y.values; days = lambda yrs: int(round(len(v) / 22 * yrs)); half = v - .5 * v.mean()
both, same = J.y.values, J.ys.values
V = {"ISA, as good as the past": lambda T: real(v, T), "ISA, half as good": lambda T: real(half, T),
     "CFD both methods, half as good, with overnight fees": lambda T: blocks(both - .5 * both.mean() - FEE * E / 252, T),
     "CFD same-day Nasdaq only, as good as the past": lambda T: blocks(same, T), "CFD same-day Nasdaq only, half as good": lambda T: blocks(same - .5 * same.mean(), T)}
print("a year: ISA %.1f%% | CFD both %.1f%% before fees | same-day Nasdaq %.1f%%, risk a year: ISA %.0f%%, both %.0f%%, same-day %.0f%%" % (100 * (I.rate(y)), 100 * both.mean() * 252, 100 * same.mean() * 252, 100 * v.std() * 252 ** .5, 100 * both.std() * 252 ** .5, 100 * same.std() * 252 ** .5))
for add in (50, 100, 200):
    for yrs in (1, 2, 5, 10):
        T = days(yrs); print(f"\nGBP {add} a week, {yrs} years")
        for k, f in V.items():
            b, put = grow(f(T), add); g = b - put; print(f"  {k:52s} put in {put:6.0f} | worst {g.min():7.0f} | 1 in 10 {np.percentile(g, 10):7.0f} | middle {np.median(g):7.0f} | 9 in 10 {np.percentile(g, 90):7.0f} | ahead {100 * (g > 0).mean():3.0f}%")
