"""Which FundedNext account, extras and payout habit suit the two-method bot. The trading is the same in every row."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from swapfree_accounts import load, joint, shuffled, real, sr, R, GBP
LITE, TWO = {5: 32.99, 10: 59.99, 25: 139.99}, {6: 59.99, 15: 119.99, 25: 199.99}


def plan(prices, lite, extra=0., loss=None, split=.8, back=1.):
    loss = loss or (.08 if lite else .10); up = 1.1 + extra
    return dict(t=(.08, .04) if lite else (.08, .05), days=2 if lite else 5, loss=loss, daily=.04 if lite else .05, fee={k: v * up + 5 for k, v in prices.items()}, first=10 if lite else 15, nxt=10, split=split, refund_at=3 if lite else 1, back=back, off=.73)


def walk(y, m, x, F, pot0=300., start=15, g=.01, keep=0.):
    pot, T, st, tries, paid = pot0, len(y), None, 0, 0; cash = np.zeros(T // 21 + 1); sizes = sorted(F["fee"]); line = 1 - F["loss"]
    for i in range(T):
        if st is None:
            price = {s: F["fee"][s] * (1 if tries else F["off"]) * GBP for s in sizes}; z = [s for s in sizes if price[s] <= pot and (s <= start or paid)]
            if not z: break
            size = z[-1]; fee = price[size]; pot -= fee; cash[i // 21] -= fee; tries += 1; st, bal, nd, since, k = 0, 1., 0, 0, 0
        f = st == 2; q = min(1., max(.8 * (bal - line), .002) / .028); d, lo = q * y[i], q * m[i]; nd += y[i] != 0; since += 1
        if not f and nd >= F["days"] and bal + d < 1 + F["t"][st] <= bal + q * x[i] - .001: d = 1.001 + F["t"][st] - bal
        bal += d
        if bal <= line + .005 or bal - d + lo <= line or lo <= -F["daily"]: st = None; continue
        if not f and bal >= 1 + F["t"][st] and nd >= F["days"]: st, bal, nd, since = st + 1, 1., 0, 0
        elif f and since >= (F["nxt"] if k else F["first"]) and bal >= 1 + keep + g:
            k += 1; a = F["split"] * (bal - 1 - keep) * size * 1000 * GBP + (fee * F["back"] if k == F["refund_at"] else 0); pot += a; cash[i // 21] += a; paid += 1; bal, since = 1 + keep, 0
    return cash, tries, paid


def stats(Ps, F, **k):
    Z = [walk(*p, F, **k) for p in Ps]; n = max(len(z[0]) for z in Z); C = np.array([np.pad(z[0], (0, n - len(z[0]))) for z in Z]); e = C.sum(1); pd_ = np.array([z[2] for z in Z]); pot = k.get("pot0", 300.)
    return dict(paid=(pd_ > 0).mean(), ahead=(e > 0).mean(), lost=(e <= -.65 * pot).mean(), mid=np.median(e), avg=e.mean(), pm=e.mean() / n, mo=(C > 0).mean(), tries=np.mean([z[1] for z in Z]), C=C)


def line(nm, q): print(f"  {nm:44s} paid {100 * q['paid']:3.0f}% | ahead {100 * q['ahead']:3.0f}% | lose most {100 * q['lost']:3.0f}% | middle {q['mid']:6.0f} | average {q['avg']:6.0f} = {q['pm']:4.0f}/month | months paid {100 * q['mo']:3.0f}% | tries {q['tries']:.1f}", flush=True)


def data(L=1.5, b=.10):
    c, h, l = load(); d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); D = (c, h, l, d.pivot_table(index=d.index, columns="m", values="o").reindex(c.index))
    S = pd.read_csv(R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); return joint(D, S, ["SPX", "GOLD"], L, b), joint(D, S, ["SPX", "GOLD"], L, b, .0004, 1.4 / 27500), D, S


if __name__ == "__main__":
    J, J2, D, S = data()
    V = {"2-Step 15K (now)": (plan(TWO, 0), 15), "2-Step 15K + 95% share": (plan(TWO, 0, .3, split=.95), 15), "2-Step 15K + 150% refund": (plan(TWO, 0, .1, back=1.5), 15), "2-Step 15K + both": (plan(TWO, 0, .4, split=.95, back=1.5), 15), "2-Step 25K": (plan(TWO, 0), 25), "2-Step 25K + 150% refund": (plan(TWO, 0, .1, back=1.5), 25),
         "Lite 10K": (plan(LITE, 1), 10), "Lite 10K + 10% limit": (plan(LITE, 1, .25, .10), 10), "Lite 25K": (plan(LITE, 1), 25), "Lite 25K + 10% limit": (plan(LITE, 1, .25, .10), 25), "Lite 25K + 95% share": (plan(LITE, 1, .3, split=.95), 25), "Lite 25K + 10% limit + 95% share": (plan(LITE, 1, .55, .10, .95), 25)}
    A = {"2005-20 half edge": list(shuffled(J[:"2020"], .5, 2500)), "2021-26 half edge": list(shuffled(J["2021":], .5, 2500)), "real order 2005-25": list(real(J, "2005", "2025-12"))}; B = {"May 2024 on, full": list(shuffled(J["2024-05":], 1, 1500)), "no edge at all": list(shuffled(J, 0, 1500)), "real order, double costs": list(real(J2, "2005", "2025-12"))}
    print("fees in $, first then later:", {k: (round(F["fee"][s] * .73), round(F["fee"][s])) for k, (F, s) in V.items()}); Q = {}
    for lab, P in {**A, **B}.items():
        print("##", lab, "GBP 300")
        for k, (F, s) in V.items(): Q[lab, k] = stats(P, F, start=s); line(k, Q[lab, k])
    t, base = "2005-20 half edge", "2-Step 15K (now)"; ok = [k for k in V if round(Q[t, k]["ahead"], 2) >= round(Q[t, base]["ahead"], 2)]; best = max(ok, key=lambda k: Q[t, k]["avg"])
    print("\nCHOSEN on 2005-20:", best, "| beats the baseline on both numbers:", {lab: bool(Q[lab, best]["ahead"] > Q[lab, base]["ahead"] and Q[lab, best]["avg"] > Q[lab, base]["avg"]) for lab in A})
    F, s = V[best]; print("\nPayout habit on the chosen account (take out at least g, leave c in)")
    for lab, P in A.items():
        print("##", lab)
        for g, c in ((.01, 0), (.02, 0), (.03, 0), (.04, 0), (.06, 0), (.01, .01), (.01, .02), (.01, .03), (.01, .05)): line(f"g {100 * g:.0f}%, leave {100 * c:.0f}%", stats(P, F, start=s, g=g, keep=c))
    print("\nGBP 200")
    for k in (base, best, "Lite 10K", "Lite 25K"):
        for lab, P in A.items(): line(f"{k}, {lab}", stats(P, V[k][0], pot0=200., start=V[k][1]))
