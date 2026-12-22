"""The strategy. The backtest and the running bot both call targets(), so they cannot drift apart.

Three signals, each scaled so 1.0 is an average reading and 2.0 the maximum:
  trend : is the market rising or falling, judged at many speeds
  skew  : markets prone to sudden drops tend to pay a premium for holding them
  long  : a small constant lean to the long side
One filter: a trade is halved when carry points the other way, meaning you would be paid to hold the opposite side.
Every value on row t uses prices up to and including the close of row t. Trades are made at the next close.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

K = json.loads((Path(__file__).parent / "constants.json").read_text(encoding="utf8"))
WEIGHTS = {"trend": 3.0, "skew": 1.0, "long": 1.0}
MIN_DAYS = 330
CARRY_CUT = 0.5


def _vol(ret):
    fast = ret.ewm(span=35, min_periods=60).std()
    slow = fast.rolling(2520, min_periods=60).mean()
    v = 0.7 * fast + 0.3 * slow
    return v.clip(lower=v.rolling(500, min_periods=60).quantile(0.05))


def raw_signals(close, raw=None):
    """close: back-adjusted or continuous daily closes, one column per market. raw: unadjusted level, if different."""
    live = close.notna().cummax()
    a = close.ffill()
    level = (a if raw is None else raw.ffill()).abs()
    ret = (a.diff() / level.shift()).where(live.shift(fill_value=False)).fillna(0.0)
    vol = _vol(ret.where(live))
    unit = vol * level
    ew = lambda s: (a.ewm(span=s, min_periods=s).mean() - a.ewm(span=4 * s, min_periods=4 * s).mean()) / unit
    trend = [ew(16) / K["ew16"], ew(32) / K["ew32"], ew(64) / K["ew64"]]
    for n in (40, 80, 160, 320):
        hi, lo = a.rolling(n).max(), a.rolling(n).min()
        trend.append(((a - (hi + lo) / 2) / (hi - lo)).ewm(span=n // 4).mean() / K["breakout"])
    for n in (63, 126, 261):
        trend.append(np.tanh(a.diff(n) / (unit * n ** 0.5)) / K["momentum"])
    w = [1 / 3] * 3 + [1 / 4] * 4 + [1 / 3] * 3                    # each family counts equally
    sig = {
        "trend": sum(x * y for x, y in zip(trend, w)) / K["trend"],
        "skew": -ret.where(live).rolling(261, min_periods=200).skew().ewm(span=30).mean() / K["skew"],
        "long": live.astype(float),
    }
    ok = live & (close.notna().cumsum() >= MIN_DAYS)
    return {k: v.clip(-2, 2).where(ok) for k, v in sig.items()}, ret, vol, ok


def carry_side(carry, like):
    """+1 where holding long is paid, -1 where it costs, 0 where unknown or out of date. carry: annual roll yield, daily."""
    if carry is None:
        return pd.DataFrame(0.0, like.index, like.columns)
    c = carry.reindex(columns=like.columns)
    c = c.reindex(c.index.union(like.index)).ffill(limit=10).reindex(like.index)
    return np.sign(c.ewm(span=60, min_periods=20).mean()).where(c.notna()).fillna(0.0)


def targets(close, classes, raw=None, carry=None):
    """Target position per market as a fraction of equity (before the risk rails), plus a detail dict."""
    sig, ret, vol, ok = raw_signals(close, raw)
    f = (sum(WEIGHTS[k] * sig[k].fillna(0.0) for k in WEIGHTS) / K["combined"]).clip(-2, 2).where(ok, 0.0)
    cls = pd.Series(classes).reindex(close.columns)
    count = pd.DataFrame({m: ok[cls.index[cls == cls[m]]].sum(axis=1) for m in close.columns})
    share = ok / count.clip(lower=1) ** 0.75
    share = share.div(share.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    ann = vol * 16
    size = (share * 0.10 / ann).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    t = f * size
    x = (ret / vol.shift()).fillna(0.0).clip(-5, 5).values
    risk = (t * ann).fillna(0.0).values
    c, eye, k, d = np.eye(x.shape[1]), np.eye(x.shape[1]), np.ones(len(x)), 1 - 0.5 ** (1 / 125)
    for i in range(len(x)):
        c = (1 - d) * c + d * np.outer(x[i], x[i])
        k[i] = np.sqrt(max(risk[i] @ (0.8 * c + 0.2 * eye) @ risk[i], 1e-12))
    brake = pd.Series((K["risk"] / k).clip(0.4, 2.0) ** 0.7, close.index)
    t = t.mul(brake, axis=0) * K["scale"]
    side = carry_side(carry, t)
    t = t.where(np.sign(t) * side >= 0, t * CARRY_CUT)
    return t, {"signals": sig, "forecast": f, "unit_size": size * K["scale"], "vol": ann, "brake": brake, "carry_side": side, "ret": ret, "ok": ok}


def rebalance(target, current, unit_size, buffer=0.2):
    """Trade only when the gap is worth the cost: move to the edge of a band around the target."""
    lo, hi = target - buffer * unit_size, target + buffer * unit_size
    new = np.clip(current, lo, hi)
    return np.where(target == 0, 0.0, new)
