"""Round 5: how the risk is split between the two methods, and a 200-day filter on the holdings. Rules were written before running."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
import swapfree_accounts as W, account_choice as A
from swapfree import P, sr
c, h, l = W.load(); d = pd.read_csv(W.R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); O = d.pivot_table(index=d.index, columns="m", values="o").reindex(c.index)
S = pd.read_csv(W.R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); ms = ["SPX", "GOLD"]; F = A.plan(A.TWO, 0)


def hold(b, cap, cost=.0002, trend=False):
    Y = M = 0
    for m in ms:
        C = c[m].dropna(); L, Op = l[m].reindex(C.index).fillna(C), O[m].reindex(C.index).fillna(C); v = (C.pct_change().fillna(0).ewm(span=35, min_periods=60).std() * 16).clip(lower=.06); n = (b / 2 ** .5 / v).clip(upper=1.5).shift(1).fillna(0).values
        hi, up = C.rolling(20).max().values, (C > C.rolling(200).mean()).values if trend else np.ones(len(C), bool); C_, L_, O_ = C.values, np.minimum(L.values, C.values), Op.values; pos = ent = 0.; out = False; y, mm = np.zeros(len(C_)), np.zeros(len(C_))
        for i in range(1, len(C_)):
            if pos > 0:
                stop = ent * (1 - cap / pos)
                if L_[i] <= stop: px = min(O_[i], stop); y[i] = pos * (px / C_[i - 1] - 1) - pos * (cost + .0003); mm[i] = y[i]; pos, out = 0., True
                else: y[i] = pos * (C_[i] / C_[i - 1] - 1); mm[i] = pos * (L_[i] / C_[i - 1] - 1)
            if out and C_[i] >= hi[i]: out = False
            if pos > 0 and not up[i]: y[i] -= pos * cost; pos = 0.
            if not out and up[i] and n[i] > 0 and (pos == 0 or abs(n[i] / pos - 1) > .25): y[i] -= abs(n[i] - pos) * cost; ent = C_[i] if pos == 0 else (ent if n[i] < pos else (ent * pos + C_[i] * (n[i] - pos)) / n[i]); pos = n[i]
        f = lambda z: pd.Series(z, C.index); Y, M = (f(y), f(mm)) if isinstance(Y, int) else (Y.add(f(y), fill_value=0), M.add(f(mm), fill_value=0))
    return pd.DataFrame({"y": Y, "m": np.minimum(M, Y)})


def joint(day=.012, cap=.008, trend=False, double=False):
    W.CAPS = day; s, k = W.same(S, 1.5, 1.4 / 27500 if double else 0.), hold(.10, cap, .0004 if double else .0002, trend).reindex(S.index).fillna(0)
    return pd.DataFrame({"y": s.y + k.y, "m": s.m + k.m, "x": s.x + np.minimum(k.y, 0), "ys": s.y, "yh": k.y})


def three(J): return {"2005-20 half edge": list(W.shuffled(J[:"2020"], .5, 2500)), "2021-26 half edge": list(W.shuffled(J["2021":], .5, 2500)), "real order 2005-25": list(W.real(J, "2005", "2025-12"))}


if __name__ == "__main__":
    V = {"now 1.2 / 0.8": {}, "1.4 / 0.7": dict(day=.014, cap=.007), "1.0 / 0.9": dict(day=.010, cap=.009), "0.8 / 1.0": dict(day=.008, cap=.010), "0.6 / 1.1": dict(day=.006, cap=.011), "T7 200-day filter": dict(trend=True)}; R = {}
    for k, v in V.items():
        J = joint(**v); print(f"{k:20s} whole mix", [round(float(sr(J.y[a:b])), 2) for a, b in P], round(float(sr(J.y)), 2), "| holdings alone", [round(float(sr(J.yh[a:b])), 2) for a, b in P], "| worst fall %.1f%%" % (100 * (J.y.cumsum() - J.y.cumsum().cummax()).min()))
        for lab, X in three(J).items(): R[k, lab] = q = A.stats(X, F); print(f"    {lab:22s} ahead {100 * q['ahead']:4.1f}% | lose most {100 * q['lost']:4.1f}% | {q['pm']:5.1f} a month", flush=True)
    t, b = "2005-20 half edge", "now 1.2 / 0.8"; ok = [k for k in V if "/" in k and R[k, t]["ahead"] >= R[b, t]["ahead"]]; best = max(ok, key=lambda k: R[k, t]["pm"]); print("T4 picks", best)
    for k in (best, "T7 200-day filter"): print(k, "passes:", {lab: bool(R[k, lab]["ahead"] > R[b, lab]["ahead"] and R[k, lab]["pm"] > R[b, lab]["pm"]) for lab in ("2005-20 half edge", "2021-26 half edge", "real order 2005-25")})
