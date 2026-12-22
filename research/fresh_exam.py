"""Test the shipped bot on contract-level CME data from AJYS-Arc/futures_trend_following (2010 to June 2026).
   python research/fresh_exam.py /path/to/futures_trend_following"""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cfdbot import backtest as bt
from cfdbot.risk import Rails
M = {"ES": ("US500", "idx"), "NQ": ("USTECH", "idx"), "NIY": ("JAPAN225", "idx"), "6A": ("AUDUSD", "fx"), "6B": ("GBPUSD", "fx"), "6C": ("CADUSD", "fx"), "6E": ("EURUSD", "fx"), "6J": ("JPYUSD", "fx"),
     "6S": ("CHFUSD", "fx"), "GC": ("GOLD", "metal"), "SI": ("SILVER", "metal"), "HG": ("COPPER", "metal"), "PL": ("PLATINUM", "metal"), "CL": ("USCRUDE", "energy"), "NG": ("NATGAS", "energy"),
     "ZC": ("CORN", "agri"), "ZW": ("WHEAT", "agri"), "ZS": ("SOYBEANS", "agri"), "ZN": ("US10Y", "bond"), "ZB": ("US30Y", "bond")}
c = pd.read_parquet(Path(sys.argv[1]) / "src/rolling_data/continuous_oi_returns.parquet")
c = c[c.root.isin(M)].assign(day=lambda x: pd.to_datetime(x.trade_date), market=lambda x: x.root.map(lambda r: M[r][0]))
r = c.pivot(index="day", columns="market", values="continuous_return")
r = r[r.index.dayofweek < 5]
close = (100 * (1 + r.fillna(0)).cumprod()).where(r.notna().cummax())
held = c.pivot(index="day", columns="market", values="held_symbol").reindex(r.index).ffill()
rolls = ((held != held.shift()) & held.shift().notna()).astype(float)
gap = (pd.to_datetime(c.next_expiration) - pd.to_datetime(c.held_expiration)).dt.days / 365.25
c["carry"] = ((c.held_settlement - c.next_settlement) / c.held_settlement / gap).where(gap > 0.02)
carry = c.pivot(index="day", columns="market", values="carry").reindex(r.index)
for name, rails in {"as shipped": Rails(), "no carry filter": Rails()}.items():
    p = bt.run(close, {v[0]: v[1] for v in M.values()}, rolls=rolls, rails=rails, carry=carry if name == "as shipped" else None)[0]
    for a, b in (("2012", "2020"), ("2021", "2024-03"), ("2024-04", "2026-06-30")):
        print(f"{name:18s} {a} to {b:11s}", {k: round(float(v), 3) for k, v in bt.stats(p[a:b]).items()})
