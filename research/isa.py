"""What GBP 300 (and 20,000) would do in an ISA: no borrowing, no betting on falls, no overnight fee. Prices only, in dollars, so dividends (about 1.5% a year on shares) and the pound's moves are left out."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from swapfree import load
c, _, _ = load(); p = c[["SPX", "GOLD"]].ffill().dropna()["2004":]; r = p.pct_change()["2005":]
rows = {"S&P 500 only": r.SPX, "gold only": r.GOLD, "half S&P, half gold": r.mean(axis=1)}
years = lambda y: (y.index[-1] - y.index[0]).days / 365.25
rate = lambda y: 100 * ((1 + y).prod() ** (1 / years(y)) - 1)
print(r.index[0].date(), "to", r.index[-1].date(), p.iloc[[0, -1]].round(0).values.tolist(), len(r))
for k, y in rows.items():
    b = (1 + y).cumprod(); later = b.reindex(b.index + pd.DateOffset(years=2), method="ffill"); later.index = b.index; two = (later / b - 1)[b.index <= b.index[-1] - pd.DateOffset(years=2)]; f = b / b.cummax() - 1
    print(f"{k:52s} a year {rate(y):5.1f}% | worst fall {100 * f.min():4.0f}% | any two years: middle {100 * two.median():4.0f}%, worst {100 * two.min():4.0f}%, ahead {100 * (two > 0).mean():3.0f}% | 2005-20 {rate(y[:'2020']):5.1f}% | since 2021 {rate(y['2021':]):5.1f}%")
