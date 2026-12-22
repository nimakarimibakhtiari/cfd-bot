"""Backtest that uses the live strategy, live rails and dated-CFD costs."""
import numpy as np
import pandas as pd
from .strategy import targets
from .risk import Rails, core_holding, next_positions

# Full spread in basis points, from IG's published tables on 22 December 2026 at that day's prices. Dated contracts, so currencies include the
# forward spread. Markets not listed use their class.
SPREAD_BP = {"US500": 1.4, "USTECH": 1.4, "GERMANY40": 4, "FTSE100": 4, "JAPAN225": 4, "HONGKONG": 8, "EURUSD": 10, "GBPUSD": 8, "JPYUSD": 6, "AUDUSD": 17, "CADUSD": 5.5, "CHFUSD": 11.5, "NZDUSD": 11,
             "MXNUSD": 20, "GOLD": 1.7, "SILVER": 7, "COPPER": 7.5, "PLATINUM": 15, "USCRUDE": 7.5, "NATGAS": 9.5, "CORN": 22, "WHEAT": 18, "SOYBEANS": 15, "SUGAR": 28, "COCOA": 14, "COFFEE": 14, "US10Y": 4.2,
             "US30Y": 4.7, "BUND": 1.5, "GILT": 3, "US5Y": 3, "BOBL": 2, "BTP": 3, "OAT": 4, "idx": 5, "fx": 10, "metal": 8, "energy": 8, "agri": 20, "bond": 4}
SLIP_BP = 1.0                                                                         # extra per side
# Traded on IG's undated contract, which never rolls but charges a yearly fee. The dated gas future costs 64 basis points at every monthly roll.
HOLD_FEE = {"NATGAS": 0.03}


def side_cost(market, cls):
    """Cost of one side of a trade, as a fraction of its size."""
    return (SPREAD_BP.get(market, SPREAD_BP[cls]) / 2 + SLIP_BP) / 1e4


def run(close, classes, raw=None, rolls=None, rails=Rails(), cost_mult=1.0, halt=False, carry=None):
    t, d = targets(close, classes, raw, carry)
    T, U, n = t.values, d["unit_size"].values, len(t)
    w, cur = np.zeros_like(T), np.zeros(T.shape[1])
    side = np.array([side_cost(m, classes[m]) for m in close]) * cost_mult
    fee = np.array([HOLD_FEE.get(m, 0.0) for m in close]) / 261 * cost_mult
    R, OK = d["ret"].values, d["ok"].values
    RL = np.zeros_like(T) if rolls is None else rolls.reindex(index=close.index, columns=close.columns).fillna(0).values
    RL = np.where(fee > 0, 0.0, RL)
    pnl, eq, peak, stopped = np.zeros(n), 1.0, 1.0, None
    for i in range(1, n):
        pnl[i] = (cur * R[i]).sum() - (np.abs(cur) * (RL[i] * 2 * side + fee)).sum()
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
