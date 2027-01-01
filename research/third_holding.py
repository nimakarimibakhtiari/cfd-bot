"""Round 5: a third holding (Bitcoin or silver) beside the S&P and gold on an account without overnight fees. Rules were written before running."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd, requests
import holding_ideas as H
from holding_ideas import W, A, S, F, c, l, O, P, sr


def yahoo(t):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}", params={"period1": 1096000000, "period2": 1798800000, "interval": "1d"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).json()["chart"]["result"][0]; q = r["indicators"]["quote"][0]
    d = pd.DataFrame({k: q[k] for k in ("open", "low", "close")}, pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float).dropna(); return d[~d.index.duplicated()]


def one(d, b, cap, cost):
    """One market under the bot's holding rules. Weekend moves of a coin land on the next weekday."""
    C = d.close; v = (C.pct_change().fillna(0).ewm(span=35, min_periods=60).std() * 16).clip(lower=.06); n = (b / v).clip(upper=1.5).shift(1).fillna(0).values; hi = C.rolling(20).max().values; C_, L_, O_ = C.values, np.minimum(d.low, C).values, d.open.values; pos = ent = 0.; out = False; y, m = np.zeros(len(C_)), np.zeros(len(C_))
    for i in range(1, len(C_)):
        if pos > 0:
            stop = ent * (1 - cap / pos)
            if L_[i] <= stop: px = min(O_[i], stop); y[i] = pos * (px / C_[i - 1] - 1) - pos * (cost + .0003); m[i] = y[i]; pos, out = 0., True
            else: y[i] = pos * (C_[i] / C_[i - 1] - 1); m[i] = pos * (L_[i] / C_[i - 1] - 1)
        if out and C_[i] >= hi[i]: out = False
        if not out and n[i] > 0 and (pos == 0 or abs(n[i] / pos - 1) > .25): y[i] -= abs(n[i] - pos) * cost; ent = C_[i] if pos == 0 else (ent if n[i] < pos else (ent * pos + C_[i] * (n[i] - pos)) / n[i]); pos = n[i]
    return pd.DataFrame({"y": y, "m": np.minimum(m, y)}, C.index)


def frame(m): return pd.DataFrame({"close": c[m], "low": l[m], "open": O[m]}).dropna(subset=["close"]).assign(low=lambda d: d.low.fillna(d.close), open=lambda d: d.open.fillna(d.close))


def mix(extra=None, cost=0., b=.10):
    n = 3 if extra is not None else 2; L = [(frame("SPX"), .0002), (frame("GOLD"), .0002)] + ([(extra, cost)] if extra is not None else []); k = pd.DataFrame(0., S.index, ["y", "m"]); first = extra.index[200] if extra is not None else None
    def put(z): z = z[S.index[0]:]; g = np.searchsorted(S.index, z.index); ok = g < len(S); return z[ok].groupby(S.index[g[ok]]).sum().reindex(S.index).fillna(0)
    two = sum(put(one(d, b / 2 ** .5, .008, q)) for d, q in L[:2])
    if extra is None: k = two
    else: three = sum(put(one(d, b / 3 ** .5, .016 / 3, q)) for d, q in L); k = pd.concat([two[S.index < first], three[S.index >= first]])
    s = W.same(S, 1.5); return pd.DataFrame({"y": s.y + k.y, "m": s.m + k.m, "x": s.x + np.minimum(k.y, 0), "ys": s.y, "yh": k.y})


if __name__ == "__main__":
    base = mix(); show = lambda nm, J: print(f"{nm:14s} whole mix", [round(float(sr(J.y[a:b])), 2) for a, b in P], "| holdings alone", [round(float(sr(J.yh[a:b])), 2) for a, b in P]); show("now", base); print("  (the earlier figures left out short days: [0.54, 0.31, 1.34, 1.31, 0.61])")
    for nm, t, q in (("T8 Bitcoin", "BTC-USD", .0005), ("T9 silver", "SI=F", .0004)):
        e = yahoo(t); J = mix(e, q); show(nm, J); X = {"2021-26 half edge": lambda J: W.shuffled(J["2021":], .5, 2500), "May 2024 on, full": lambda J: W.shuffled(J["2024-05":], 1, 2000), "real order 2021-25": lambda J: W.real(J, "2021", "2025-12")} if "Bit" in nm else {"2005-20 half edge": lambda J: W.shuffled(J[:"2020"], .5, 2500), "2021-26 half edge": lambda J: W.shuffled(J["2021":], .5, 2500), "real order 2005-25": lambda J: W.real(J, "2005", "2025-12")}
        for lab, f in X.items():
            a, z = A.stats(list(f(base)), F), A.stats(list(f(J)), F); print(f"    {lab:20s} now: ahead {100 * a['ahead']:4.1f}%, {a['pm']:5.1f} a month | with it: ahead {100 * z['ahead']:4.1f}%, {z['pm']:5.1f} a month | better on both: {bool(z['ahead'] > a['ahead'] and z['pm'] > a['pm'])}", flush=True)
