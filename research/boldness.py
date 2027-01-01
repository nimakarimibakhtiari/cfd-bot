"""The same two methods at other position sizes. Stops stay where they are, so bigger positions are stopped out sooner."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from account_choice import *
_, _, D, S = data(); F = plan(TWO, 0); ms = ["SPX", "GOLD"]; J = lambda L, b, c=.0002, e=0.: joint(D, S, ms, L, b, c, e)
def checks(L, b):
    j, k = J(L, b), J(L, b, .0004, 1.4 / 27500)
    return {"2005-20 half edge": lambda n: list(shuffled(j[:"2020"], .5, n)), "2021-26 half edge": lambda n: list(shuffled(j["2021":], .5, n)), "real order 2005-25": lambda n: list(real(j, "2005", "2025-12")), "May 2024 on, full": lambda n: list(shuffled(j["2024-05":], 1, n)), "no edge at all": lambda n: list(shuffled(j, 0, n)), "real order, double costs": lambda n: list(real(k, "2005", "2025-12"))}, j
print("2005-20 half edge, GBP 300, 15K"); best = None
for L in (1.5, 2, 2.5, 3):
    for b in (.10, .12, .15, .18, .22):
        q = stats(checks(L, b)[0]["2005-20 half edge"](1200), F); ok = round(q["ahead"], 2) >= .5 and round(q["lost"], 2) <= .35
        print(f"  {L}x / {100 * b:.0f}%: ahead {100 * q['ahead']:2.0f}% lose {100 * q['lost']:2.0f}% avg {q['avg']:5.0f}{' *' if ok else '  '}", end="\n" if b == .22 else " |")
        if ok and (best is None or q["avg"] > best[0]): best = (q["avg"], L, b)
_, L, b = best; print("CHOSEN", L, b)
for s in (15, 25):
    for nm, (x, y) in {"steady 1.5x / 10%": (1.5, .10), f"bold {L}x / {100 * b:.0f}%": (L, b)}.items():
        c, j = checks(x, y); print(f"## {nm}, first account {s}K | Sharpe {sr(j.y):.2f} vol {100 * j.y.std() * 15.9:.0f}% days past -5%: {(j.m <= -.05).sum()} of {len(j)}")
        for k, f in c.items(): line(k, stats(f(2500), F, start=s))
