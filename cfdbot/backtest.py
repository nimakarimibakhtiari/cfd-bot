"""Backtest that uses the live strategy, live rails and dated-CFD costs."""
import numpy as np
import pandas as pd
from .strategy import targets
from .risk import Rails, core_holding, next_positions

SPREAD_BP = {"idx": 5, "fx": 4, "metal": 8, "energy": 8, "agri": 15, "bond": 3}      # full spread, basis points
SLIP_BP = 1.0                                                                         # extra per side


def run(close, classes, raw=None, rolls=None, rails=Rails(), cost_mult=1.0, halt=False, carry=None):
    t, d = targets(close, classes, raw, carry)
    T, U, n = t.values, d["unit_size"].values, len(t)
    w, cur = np.zeros_like(T), np.zeros(T.shape[1])
    side = np.array([(SPREAD_BP[classes[m]] / 2 + SLIP_BP) / 1e4 for m in close]) * cost_mult
    R, OK = d["ret"].values, d["ok"].values
    RL = np.zeros_like(T) if rolls is None else rolls.reindex(index=close.index, columns=close.columns).fillna(0).values
    pnl, eq, peak, stopped = np.zeros(n), 1.0, 1.0, None
    for i in range(1, n):
        pnl[i] = (cur * R[i]).sum() - (np.abs(cur) * RL[i] * 2 * side).sum()
        new = np.zeros_like(cur) if stopped else next_positions(T[i - 1], cur, U[i - 1], rails, core_holding(close.columns, OK[i - 1], rails))
        pnl[i] -= (np.abs(new - cur) * side).sum()
        eq *= 1 + pnl[i]
        peak = max(peak, eq)
        if halt and not stopped and eq / peak - 1 <= -rails.max_drawdown:
            stopped = close.index[i]
        cur = w[i] = new
    return pd.Series(pnl, close.index), pd.DataFrame(w, close.index, close.columns), d, stopped


def stats(p):
    e = (1 + p).cumprod()
    m, y = (1 + p).resample("ME").prod() - 1, (1 + p).resample("YE").prod() - 1
    return {"return_per_year": e.iloc[-1] ** (261 / len(p)) - 1, "volatility": p.std() * 261 ** 0.5,
            "sharpe": p.mean() / p.std() * 261 ** 0.5, "worst_fall": (e / e.cummax() - 1).min(),
            "months_up": (m > 0).mean(), "years_up": (y > 0).mean()}


def trades(w, ret):
    """One trade = one unbroken spell long or short in a market. Before costs."""
    out = []
    held = w.shift().fillna(0.0)
    for m in w:
        s = np.sign(held[m])
        g = (s != s.shift()).cumsum()
        p, k = (held[m] * ret[m]).groupby(g).sum(), s.groupby(g).first()
        out += p[k != 0].tolist()
    o = np.array(out)
    return {"trades": len(o), "won": (o > 0).mean(), "avg_win_over_avg_loss": o[o > 0].mean() / -o[o <= 0].mean()} if len(o) else {}
