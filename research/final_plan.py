"""The plan exactly as built: 1.5x same-day Nasdaq, S&P 500 and gold at 10% yearly risk, same size in every stage."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from swapfree_accounts import *
c, h, l = load(); d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); D = (c, h, l, d.pivot_table(index=d.index, columns="m", values="o").reindex(c.index))
S = pd.read_csv(R / "research/sameday_daily.csv.gz", index_col=0, parse_dates=True); ms = ["SPX", "GOLD"]; J, J2 = joint(D, S, ms, 1.5, .10), joint(D, S, ms, 1.5, .10, .0004, 1.4 / 27500)
print("Sharpe", [round(sr(J.y[a:b]), 2) for a, b in P], "all", round(sr(J.y), 2), "| a year at full size %.1f%%, worst fall %.1f%%, worst day %.1f%%, days past the 5%% line %d of %d" % (100 * J.y.mean() * 252, 100 * (J.y.cumsum() - J.y.cumsum().cummax()).min(), 100 * J.y.min(), (J.m <= -.05).sum(), len(J)))
yr = J.y.groupby(J.index.year).sum(); print("by year %:", {int(k): round(100 * v, 1) for k, v in yr.items()})
mo = J.y.groupby([J.index.year, J.index.month]).sum(); print("months up %.0f%%, since 2021 %.0f%%, since May 2024 %.0f%%" % tuple(100 * (x > 0).mean() for x in (mo, J.y["2021":].groupby(pd.Grouper(freq="ME")).sum(), J.y["2024-05":].groupby(pd.Grouper(freq="ME")).sum())))
T = {"half edge, all years": lambda: shuffled(J, .5, 4000), "2021-26 half edge (not used to choose)": lambda: shuffled(J["2021":], .5, 3000), "real order, starts 2005-25": lambda: real(J, "2005", "2025-12"), "May 2024 on, full": lambda: shuffled(J["2024-05":], 1, 2000), "real order, double costs": lambda: real(J2, "2005", "2025-12"), "no edge at all": lambda: shuffled(J, 0, 3000)}
for fn, pot, st in (("FundedNext swap-free", 300., 15), ("FundedNext swap-free", 200., 15), ("FundedNext swap-free", 200., 6), ("Fintokei Swing", 300., 10), ("Fintokei Swing", 200., 5)):
    print("\n##", fn, f"GBP {pot:.0f}, first account {st}K")
    for k, f in T.items():
        q = stats(list(f()), FIRMS[fn], pot0=pot, start=st); line(k, q)
        if k.startswith("half edge"):
            C = q["C"]; e = C.sum(1); w = [int(np.argmax(r > 0)) + 1 for r in C if (r > 0).any()]
            print("    after 2 years 10/25/50/75/90 of 100:", np.percentile(e, (10, 25, 50, 75, 90)).round(), "| a month by half-year", [round(float(C[:, a:a + 6].mean()), 1) for a in (0, 6, 12, 18)], "| first money middle month %.0f, by month 3/6/12: %s%%" % (np.median(w), [round(100 * sum(z <= m for z in w) / len(C)) for m in (3, 6, 12)]), "| most out of pocket", round(float(C.cumsum(1).min(1).mean())))
F = dict(FIRMS["FundedNext swap-free"])
for e in (.5, 1):
    g = []
    for y, m, x in shuffled(J, e, 3000, 252):
        b, t, since, k, alive = 1., 0., 0, 0, True
        for i in range(252):
            q = min(1., max(.8 * (b - .9), .002) / .028); b += q * y[i]; since += 1
            if b <= .905 or q * m[i] <= -.05: alive = False; break
            if since >= (15 if not k else 10) and b >= 1.01: t += .8 * (b - 1); b, since, k = 1., 0, k + 1
        g.append((t, alive))
    t = np.array([a for a, _ in g]); print(f"already funded with 25K, edge x{e}: average GBP {t.mean() * 25000 * GBP / 12:.0f} a month over the first year, account still alive {100 * np.mean([a for _, a in g]):.0f}%")
