"""Bitcoin and Ether with the bot's own trend rule, long or flat, no overnight fee."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from account_choice import data, R, sr
from cfdbot.strategy import raw_signals
J, J2, D, S = data(); d = pd.read_csv(R / "state/research/cash_daily.csv.gz", index_col=0, parse_dates=True); c = d.pivot_table(index=d.index, columns="m", values="c")
Q = (("2015-09", "2017"), ("2018", "2020"), ("2021", "2024-04"), ("2024-05", "2026"))
for m in (["BTC"], ["BTC", "ETH"]):
    a = c[m].dropna(how="all"); sig, ret, v, ok = raw_signals(a)
    for nm, f in (("trend, long or flat", sig["trend"].clip(lower=0)), ("trend, both ways", sig["trend"]), ("always long", ok.astype(float))):
        w = (.10 / len(m) ** .5 / (v * 19.1) * f).where(ok, 0).fillna(0).clip(-1, 1)
        for cost in (.0005, .0010):
            y = (w.shift(2) * ret).sum(axis=1) - w.diff().abs().sum(axis=1).fillna(0) * cost; wk = y.groupby(J.index[np.clip(J.index.searchsorted(y.index), 0, len(J) - 1)]).sum(); wk = wk["2015-09":]
            print(f"{'+'.join(m):8s} {nm:20s} cost {cost}", " ".join(f"{sr(wk[x:z]):6.2f}" for x, z in Q), f"| all {sr(wk):5.2f} | a year {100 * wk.mean() * 252:.1f}% vol {100 * wk.std() * 15.9:.1f}% worst day {100 * wk.min():.1f}% | with the mix {wk.corr(J.y.reindex(wk.index)):.2f}")
