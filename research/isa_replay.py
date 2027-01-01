"""The ISA bot's own code, day by day, on the real funds' London prices since 2012, through a stand-in Trading 212. Needs state/research/funds.csv from isa_equal_risk.py."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / "tests")]
from cfdbot import isa, journal
from fake_t212 import FakeT212
px = pd.read_csv(R / "state/research/funds.csv", index_col=0, parse_dates=True)[["VUSA.L", "SGLN.L"]].dropna(); A, B = px["VUSA.L"], px["SGLN.L"]; A = A * (100 / A.iloc[-1]); B = B / 100
isa.PAUSE, NOW, log = 0, {}, []; journal.write = lambda k, **x: log.append((k, x)); journal.tell = lambda t: log.append(("tell", t)); journal.halted = lambda: None
isa.quote = lambda s: ("GBP", NOW["a"]) if s == "VUAG.L" else ("GBp", 100 * NOW["b"])
def risk(s):
    x = (A if s == "VUAG.L" else B).values[max(0, NOW["i"] - 61):NOW["i"]]; r = x[1:] / x[:-1] - 1
    if len(r) < 60: raise RuntimeError("too short")
    return float(r.std(ddof=1))
isa.risk, KEEP = risk, {}
def notes(mode, new=None):                       # in memory, because writing a file for every simulated day takes hours
    if new is None: return json.loads(KEEP.get(mode, 'null')) or {"given": 0., "month": "", "tried": "", "plan": None}
    KEEP[mode] = json.dumps(new)
isa.notes = notes
import os; os.environ.update({"T212_PRACTICE_KEY": "x", "T212_PRACTICE_SECRET": "x"})
def life(i0, n, add, trouble=0., seed=0):
    KEEP.clear(); log.clear(); f = FakeT212(1000.); g = np.random.default_rng(seed); put, idle, c, low = 1000., [], {"isa": {"mode": "practice", "use_gbp": 1e6}}, 0.
    for i in range(i0, min(i0 + n, len(px))):
        NOW.update(i=i, a=A.iloc[i], b=B.iloc[i]); f.price["VUAGl_EQ"], f.price["SGLNl_EQ"] = A.iloc[i], B.iloc[i]
        if i > i0 and (i - i0) % 5 == 0: f.cash += add; put += add
        f.lost, f.refuse = g.random() < trouble, g.random() < trouble
        if g.random() >= trouble: isa.run(c, f, px.index[i].to_pydatetime().replace(hour=10, minute=5))
        worth = f.cash + sum(q * f.price[t] for t, q in f.own.items()); idle.append(f.cash / worth); low = min(low, worth - put)
    return dict(put=put, gain=worth - put, lowest=low, idle=np.mean(idle[10:]), orders=len(f.sent), errors=sum("error" in str(x[1].get("result", "")) for x in log if x[0] == "isa"), halves=sum(x[0] == "isa_halves" for x in log))
if __name__ == "__main__":
    for add in (0, 50, 100, 200):
        for yrs in (1, 5):
            n = 252 * yrs; Q = pd.DataFrame([life(i, n, add) for i in range(61, len(px) - n, 63)]); print(f"GBP 1,000 and {add:3d} a week, {yrs} year(s): {len(Q)} starts | put in {Q.put.iloc[0]:.0f} | gain worst {Q.gain.min():.0f}, middle {Q.gain.median():.0f}, best {Q.gain.max():.0f} | ahead {100 * (Q.gain > 0).mean():.0f}% | furthest below what was put in {Q.lowest.min():.0f} | cash idle {100 * Q.idle.mean():.1f}% | orders a year {Q.orders.mean() / yrs:.0f} | errors {Q.errors.sum()}", flush=True)
    Q = pd.DataFrame([life(i, 252, 100, .1, i) for i in range(61, len(px) - 252, 63)]); print(f"with one day in ten going wrong: gain middle {Q.gain.median():.0f}, worst {Q.gain.min():.0f}, cash idle {100 * Q.idle.mean():.1f}%")
