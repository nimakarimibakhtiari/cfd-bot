"""Same-day Nasdaq plus holding S&P and gold on accounts without overnight fees, inside each firm's rules. Everything is in shares of the account."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from swapfree import load, R, sr, P, SH
GBP, CAPH, CAPS = .75, .008, .012
FIRMS = {"Fintokei Swing": dict(t=(.08, .06), days=3, fee={5: 69, 10: 125, 20: 219}, first=10, nxt=10, minpay=.01, split=.8, refund=0),
         "FundedNext swap-free": dict(t=(.08, .05), days=5, fee={6: 59.99 * 1.1 + 5, 15: 119.99 * 1.1 + 5, 25: 199.99 * 1.1 + 5}, first=15, nxt=10, minpay=.01, split=.8, refund=1)}


def hold(D, ms, b, cost, cap=None):
    """Each market sized to b / sqrt(n) yearly risk, with a stop cap x the account below its entry."""
    cap = CAPH * 2 / len(ms) if cap is None else cap; c, h, l, o = D; Y = M = T = 0
    for m in ms:
        C, L, O = c[m].dropna(), l[m], o[m]; L, O = L.reindex(C.index).fillna(C), O.reindex(C.index).fillna(C); r = C.pct_change().fillna(0)
        v = (r.ewm(span=35, min_periods=60).std() * 16).clip(lower=.06); n = (b / len(ms) ** .5 / v).clip(upper=1.5).shift(1).fillna(0).values; hi = C.rolling(20).max().values
        C_, L_, O_, pos, ent, out = C.values, np.minimum(L.values, C.values), O.values, 0., 0., False; y, mm, t = np.zeros(len(C_)), np.zeros(len(C_)), np.zeros(len(C_))
        for i in range(1, len(C_)):
            if pos > 0:
                stop = ent * (1 - cap / pos)
                if L_[i] <= stop:
                    px = min(O_[i], stop) if O_[i] < stop else stop; y[i] = pos * (px / C_[i - 1] - 1) - pos * (cost + .0003); mm[i] = y[i]; t[i] = pos; pos, out = 0., True
                else:
                    y[i] = pos * (C_[i] / C_[i - 1] - 1); mm[i] = pos * (L_[i] / C_[i - 1] - 1)
            if out and C_[i] >= hi[i]: out = False
            if not out and n[i] > 0 and (pos == 0 or abs(n[i] / pos - 1) > .25):                        # open at the close, or resize when off by a quarter
                y[i] -= abs(n[i] - pos) * cost; t[i] += abs(n[i] - pos); ent = C_[i] if pos == 0 else (ent if n[i] < pos else (ent * pos + C_[i] * (n[i] - pos)) / n[i]); pos = n[i]
        f = lambda z: pd.Series(z, C.index); Y, M, T = (f(y), f(mm), f(t)) if isinstance(Y, int) else (Y.add(f(y), fill_value=0), M.add(f(mm), fill_value=0), T.add(f(t), fill_value=0))
    return pd.DataFrame({"y": Y, "m": np.minimum(M, Y)})


def same(S, L, extra=0.):
    w = L * S.w; x = S.y / S.w.replace(0, np.nan); mm = S.m / S.w.replace(0, np.nan); w = np.minimum(w, 5)
    y, m = (x * w - S.n * w * extra).fillna(0), (mm * w - S.n * w * extra).fillna(0); hit = m <= -CAPS
    return pd.DataFrame({"y": y.where(~hit, -CAPS - .0005 * w), "m": m.clip(lower=-CAPS * 1.03), "x": (S.x / S.w.replace(0, np.nan) * w).fillna(0).where(~hit, 0)})


def walk(y, m, x, F, pot0=200., top=99):
    pot, T, st, tries, paid = pot0, len(y), None, 0, 0; cash = np.zeros(T // 21 + 1); sizes = sorted(F["fee"])
    for i in range(T):
        if st is None:
            z = [s for s in sizes if s <= top and F["fee"][s] * GBP <= pot and (s == sizes[0] or paid)]
            if not z: break
            size = z[-1]; fee = F["fee"][size] * GBP; pot -= fee; cash[i // 21] -= fee; tries += 1; st, bal, nd, since, k = 0, 1., 0, 0, 0
        f = st == 2; room = bal - .90; q = min(1., max(.8 * room, .002) / .028)                          # near the line everything shrinks so that all stops together stay inside what is left
        d = q * y[i]; lo = q * m[i]; nd += y[i] != 0; since += 1
        if not f and nd >= F["days"] and bal + d + 0 < 1 + F["t"][st] and bal + q * x[i] >= 1 + F["t"][st] + .001: d = 1 + F["t"][st] + .001 - bal
        bal += d
        if bal <= .905 or bal - d + lo <= .90: st = None; continue
        if not f and bal >= 1 + F["t"][st] and nd >= F["days"]: st, bal, nd, since = st + 1, 1., 0, 0
        elif f and since >= (F["nxt"] if k else F["first"]) and bal >= 1 + F["minpay"]:
            g = F["split"] * (bal - 1) * size * 1000 * GBP + (fee if F["refund"] and not k else 0); pot += g; cash[i // 21] += g; paid += 1; k += 1; bal, since = 1., 0
    return cash, tries, paid


def shuffled(J, e, n, T=504, seed=3):
    y = J.y.values - (1 - e) * (J.ys.mean() * (J.ys.values != 0) / max((J.ys.values != 0).mean(), .01) + J.yh.mean()); m, x = np.minimum(J.m.values, y), J.x.values; g = np.random.default_rng(seed)
    for _ in range(n):
        s = g.integers(0, len(y) - 20, T // 20 + 1); ix = (s[:, None] + np.arange(20)).ravel()[:T]; yield y[ix], m[ix], x[ix]


def real(J, a, b, T=504):
    for i in range(1, len(J) - 252):
        if J.index[i].month != J.index[i - 1].month and a <= str(J.index[i].date()) <= b: q = J.iloc[i:i + T]; yield q.y.values, q.m.values, q.x.values


def stats(Ps, F, **k):
    Z = [walk(*p, F, **k) for p in Ps]; n = max(len(z[0]) for z in Z); C = np.array([np.pad(z[0], (0, n - len(z[0]))) for z in Z]); e = C.sum(1); pd_ = np.array([z[2] for z in Z]); pot = k.get("pot0", 200.)
    return dict(paid=(pd_ > 0).mean(), ahead=(e > 0).mean(), lost=(e <= -.65 * pot).mean(), mid=np.median(e), avg=e.mean(), pm=e.mean() / n, mo=(C > 0).mean(), tries=np.mean([z[1] for z in Z]), C=C)


def line(nm, q): print(f"  {nm:36s} ever paid {100 * q['paid']:3.0f}% | ahead {100 * q['ahead']:3.0f}% | lose most {100 * q['lost']:3.0f}% | middle {q['mid']:6.0f} | average {q['avg']:6.0f} = {q['pm']:4.0f}/month | months paid {100 * q['mo']:3.0f}% | tries {q['tries']:.1f}", flush=True)


def joint(D, S, ms, L, b, cost=.0002, extra=0.):
    s, h = same(S, L, extra), hold(D, ms, b, cost) if b else pd.DataFrame({"y": 0., "m": 0.}, S.index); h = h.reindex(S.index).fillna(0)
    return pd.DataFrame({"y": s.y + h.y, "m": s.m + h.m, "x": s.x + np.minimum(h.y, 0), "ys": s.y, "yh": h.y})


if __name__ == "__main__":
    c, h, l = load(); d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); o = d.pivot_table(index=d.index, columns="m", values="o").reindex(c.index); D = (c, h, l, o)
    S = pd.read_csv(R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); two, seven = ["SPX", "GOLD"], SH + ["GOLD"]
    print("Hold sleeve with stops, Sharpe by period", *P)
    for ms, nm in ((two, "S&P + gold"), (seven, "six indices + gold")):
        for b in (.04, .06, .08, .10): z = hold(D, ms, b, .0002); z = z["2005":]; print(f"  {nm:20s} b={b:.2f}", " ".join(f"{sr(z.y[a:e]):5.2f}" for a, e in P), f"| all {sr(z.y):.2f} vol {100 * z.y.std() * 15.9:.1f}% a year {100 * z.y.mean() * 252:.1f}%")
    for fn, F in FIRMS.items():
        print("\n##", fn, "- choosing size on 2005-2020, half the edge, GBP 200"); best = None
        for L in (0, 1, 1.5, 2):
            for b in (0, .04, .06, .08, .10):
                if L + b == 0: continue
                q = stats(list(shuffled(joint(D, S, two, L, b)[:"2020"], .5, 500)), F); best = max(best or (-1,), (q["ahead"], q["avg"], L, b)); print(f"   L={L} b={b:.2f}: ahead {100 * q['ahead']:3.0f}%  average {q['avg']:5.0f}  paid {100 * q['paid']:3.0f}%", end="\n" if b == .10 else " |")
        _, _, L, b = best; L0 = max((stats(list(shuffled(joint(D, S, two, x, 0)[:"2020"], .5, 500)), F)["ahead"], x) for x in (1, 1.5, 2))[1]
        print(f" chosen L={L} b={b}; same-day only best L={L0}")
        V = {"SAME-DAY ONLY": (two, L0, 0), "SAME-DAY + S&P + GOLD": (two, L, b), "same-day + six indices + gold": (seven, L, b)}
        for lab, mk in (("2005-20 half edge", lambda J, J2: shuffled(J[:"2020"], .5, 1500)), ("2021-26 half edge", lambda J, J2: shuffled(J["2021":], .5, 1500)), ("real order, starts 2005-25", lambda J, J2: real(J, "2005", "2025-12")), ("May 2024 on, full", lambda J, J2: shuffled(J["2024-05":], 1, 1000)), ("no edge at all", lambda J, J2: shuffled(J, 0, 1000)), ("real order, double costs", lambda J, J2: real(J2, "2005", "2025-12"))):
            print(" --", lab)
            for nm, (ms, a, e) in V.items(): line(nm, stats(list(mk(joint(D, S, ms, a, e), joint(D, S, ms, a, e, .0004, 1.4 / 27500))), F))
        J = joint(D, S, two, L, b); print("  the mix, Sharpe by period", " ".join(f"{sr(J.y[a:e]):5.2f}" for a, e in P), f"| worst day {100 * J.y.min():.1f}% worst open {100 * J.m.min():.1f}%"); line("GBP 300, half edge, all years", stats(list(shuffled(J, .5, 1500)), F, pot0=300.)); line("GBP 300, real order", stats(list(real(J, "2005", "2025-12")), F, pot0=300.))
