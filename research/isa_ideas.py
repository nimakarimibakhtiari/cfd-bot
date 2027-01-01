"""How close can an ISA get to 10% a month? Funds only: no CFDs, no borrowing, no betting on falls. In pounds.

RULES, written before the first run. Every rule is fixed in advance and comes from published work (Faber 2007 for the 200-day average, Antonacci 2014 for
12-month momentum). Nothing is tuned. A signal at one close is traded at the NEXT close, so nothing is assumed about fast trading.
Costs: 0.10% of every pound traded, and 0.20% as the check. Dividends after US tax: S&P 1.5% a year, Nasdaq 0.6%. Fund fees: 0.15% a year, 0.75% for 2x and 3x funds,
which also pay the T-bill rate plus 0.5% on what they borrow. Cash earns the T-bill rate less 0.5%.
The plain choice is half S&P, half gold, put back to halves each month. Another rule replaces it only if, in at least 2 of the 3 periods (2005-11, 2012-18, 2019-26)
and at both costs, it earns more AND its worst fall is no deeper. All these years have been looked at before for other purposes, so a pass is weak evidence.
The 10% question is answered with: average month, share of months at 10% or more, and share of all two-year stretches that averaged 10% a month."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from swapfree import load
c, _, _ = load(); ix = c.SPX.dropna().index; ix = ix[ix >= "2001-01-01"]; c = c.ffill().reindex(ix); tb = c.TBILL / 100 / 252
DIV, W = {"SPX": .015, "NDX": .006, "GOLD": 0., "SILVER": 0.}, 21
fx = c.GBPUSD.pct_change().fillna(0); cash = (tb - .005 / 252).clip(lower=0)
def fund(m, L=1):
    """Daily result in pounds of a fund that gives L times the market's daily move."""
    r = L * (c[m].pct_change().fillna(0) + DIV[m] / 252) - (L - 1) * (tb + .005 / 252) - (.0015 if L == 1 else .0075) / 252
    return (1 + r.clip(lower=-1)) / (1 + fx) - 1
up = {m: (c[m] > c[m].rolling(200).mean()).astype(float) for m in DIV}; mom = {m: c[m] / c[m].shift(252) - 1 for m in DIV}; bill = (1 + tb).rolling(252).apply(np.prod, raw=True) - 1
month = pd.Series(ix.month, ix).diff().fillna(0) != 0
def frame(**k): return pd.DataFrame({a: (b if isinstance(b, pd.Series) else pd.Series(float(b), ix)) for a, b in k.items()})
M = pd.DataFrame(mom)[["SPX", "NDX", "GOLD", "SILVER"]]
top = lambda ms: frame(**{m: ((M[ms].fillna(-9).idxmax(axis=1) == m) & (M[ms].max(axis=1) > bill)).astype(float) for m in ms})
F = {("SPX", 1): fund("SPX"), ("NDX", 1): fund("NDX"), ("GOLD", 1): fund("GOLD"), ("SILVER", 1): fund("SILVER"), ("SPX", 2): fund("SPX", 2), ("SPX", 3): fund("SPX", 3), ("NDX", 3): fund("NDX", 3), ("GOLD", 3): fund("GOLD", 3)}
IDEAS = {  # name: (leverage of the funds, wanted weights, whether the weights are only looked at once a month)
    "half S&P, half gold (the plain choice)": (1, frame(SPX=.5, GOLD=.5), True),
    "S&P 500 only": (1, frame(SPX=1), True),
    "Nasdaq only": (1, frame(NDX=1), True),
    "S&P, Nasdaq and gold, a third each": (1, frame(SPX=1 / 3, NDX=1 / 3, GOLD=1 / 3), True),
    "half and half, each only above its 200-day average": (1, frame(SPX=.5 * up["SPX"], GOLD=.5 * up["GOLD"]), False),
    "Nasdaq and gold, each only above its 200-day average": (1, frame(NDX=.5 * up["NDX"], GOLD=.5 * up["GOLD"]), False),
    "best of S&P, Nasdaq, gold over 12 months": (1, top(["SPX", "NDX", "GOLD"]), True),
    "best of S&P, Nasdaq, gold, silver over 12 months": (1, top(["SPX", "NDX", "GOLD", "SILVER"]), True),
    "2x S&P, only above its 200-day average": (2, frame(SPX=up["SPX"]), False),
    "3x S&P, only above its 200-day average": (3, frame(SPX=up["SPX"]), False),
    "3x Nasdaq, only above its 200-day average": (3, frame(NDX=up["NDX"]), False),
    "3x Nasdaq and 3x gold, half each, above 200-day": (3, frame(NDX=.5 * up["NDX"], GOLD=.5 * up["GOLD"]), False),
    "3x Nasdaq, always held": (3, frame(NDX=1), True)}
def run(L, want, once, cost):
    want = want.fillna(0); tgt = (want.where(month) if once else want.where(month | (want.diff().abs().sum(axis=1) > 0))).shift(1)      # traded at the close after the signal
    R = np.column_stack([F[(m, L)].values for m in want]); T = tgt.values; h = np.zeros(R.shape[1]); free = 1.; out = np.zeros(len(ix)); z = cash.values; prev = 1.
    for i in range(len(ix)):
        h = h * (1 + R[i]); free *= 1 + z[i]; tot = h.sum() + free
        if np.isfinite(T[i]).all(): new = T[i] * tot; paid = np.abs(new - h).sum() * cost; h = new * (1 - paid / max(tot, 1e-9)); free = tot - paid - h.sum(); tot -= paid
        out[i] = tot / prev - 1; prev = tot
    return pd.Series(out, ix)["2005":]
P = (("2005", "2011"), ("2012", "2018"), ("2019", "2026")); yrs = lambda y: max((y.index[-1] - y.index[0]).days / 365.25, .1); rate = lambda y: (1 + y).prod() ** (1 / yrs(y)) - 1
fall = lambda y: ((1 + y).cumprod() / (1 + y).cumprod().cummax() - 1).min()
Y = {c_: {k: run(*v, c_) for k, v in IDEAS.items()} for c_ in (.001, .002)}; plain = list(IDEAS)[0]
print(f"{'':52s}| a year | avg month | months at 10%+ | months down | worst fall | 2-year stretches averaging 10%/month | GBP 300 after 2 years: worst, middle, best | passes")
for k in IDEAS:
    y = Y[.001][k]; m = (1 + y).resample("ME").prod() - 1; m = m[:"2026-12"]; lg = np.log1p(m.clip(lower=-.999)).rolling(24).sum().dropna(); two = 300 * np.exp(lg)
    ok = all(sum(rate(Y[q][k][a:b]) > rate(Y[q][plain][a:b]) and fall(Y[q][k][a:b]) >= fall(Y[q][plain][a:b]) for a, b in P) >= 2 for q in Y)
    print(f"{k:52s}| {100 * rate(y):5.1f}% | {100 * ((1 + rate(y)) ** (1 / 12) - 1):6.2f}%   | {100 * (m >= .1).mean():5.1f}%         | {100 * (m < 0).mean():4.0f}%       | {100 * fall(y):5.0f}%     | {100 * (lg >= 24 * np.log(1.1)).mean():4.1f}% | {two.min():5.0f} {two.median():5.0f} {two.max():5.0f} | {'-' if k == plain else 'PASS' if ok else 'fail'}   by period " + " ".join(f"{100 * rate(y[a:b]):.0f}%/{100 * fall(y[a:b]):.0f}%" for a, b in P))
