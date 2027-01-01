"""Saves minute prices and recorded spreads from whichever MetaTrader 5 account is logged in. Looks only, never trades. Run with .venv-mt5's Python."""
import sys, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import MetaTrader5 as m

OUT = Path(__file__).resolve().parents[1] / "state" / "research" / "mt5"; OUT.mkdir(parents=True, exist_ok=True)
WANT = {"NAS": r"^(NAS100|US100|NDX100|USTEC|USTECH)", "SPX": r"^(US500|SPX500|SP500|USA500)", "DOW": r"^(US30|DJ30|WS30|USA30)", "RUS": r"^(US2000|RUS2000|RTY|US2K)", "DAX": r"^(GER40|DE40|GER30|DE30|DAX40)", "FTSE": r"^(UK100|FTSE100)", "CAC": r"^(FRA40|FR40|F40)",
        "STOXX": r"^(EUSTX50|EU50|STOXX50|EUR50|ESTX50)", "NIKKEI": r"^(JPN225|JP225|JAP225|NIK225)", "ASX": r"^(AUS200|AU200)", "HSI": r"^(HK50|HSI|HKG50|HKG33)", "IBEX": r"^(SPA35|ES35|ESP35)", "SMI": r"^(SWI20|CH20|SMI|SUI20)", "AEX": r"^(NETH25|NED25|NL25|AEX)", "GOLD": r"^XAUUSD"}
if not m.initialize(timeout=60000): sys.exit(f"MetaTrader 5 not reachable: {m.last_error()}")
a, t = m.account_info(), m.terminal_info(); print("account", a and (a.server, "real money" if a.trade_mode == 2 else "simulated", a.balance, a.currency, "hedging" if a.margin_mode == 2 else "netting"), "| most bars:", t.maxbars, "| clock now", datetime.now(timezone.utc))
names = [s.name for s in m.symbols_get() or ()]; print(len(names), "symbols")
for k, rx in WANT.items():
    hit = sorted([n for n in names if re.match(rx, n, re.I)], key=len)
    if not hit: print(k, "not offered"); continue
    n = hit[0]; m.symbol_select(n, True); i = m.symbol_info(n); parts, end = [], datetime.now(timezone.utc) + timedelta(days=1)
    for _ in range(140):                                        # a month at a time, backwards, until the broker has no more
        r = m.copy_rates_range(n, m.TIMEFRAME_M1, end - timedelta(days=30), end); end -= timedelta(days=30)
        if r is None or not len(r):
            if parts or end < datetime(2026, 6, 1, tzinfo=timezone.utc): break
            continue
        parts.append(r)
        if end < datetime(2016, 1, 1, tzinfo=timezone.utc): break
    if not parts: print(k, n, "no minute history", m.last_error()); continue
    x = np.concatenate(parts[::-1]); x = x[np.unique(x["time"], return_index=True)[1]]; np.savez_compressed(OUT / f"{k}.npz", **{c: x[c] for c in ("time", "open", "high", "low", "close", "tick_volume", "spread")}, point=i.point)
    print(f"{k:7s}{n:10s} {len(x):8d} minutes from {datetime.fromtimestamp(int(x['time'][0]), timezone.utc):%Y-%m-%d} to {datetime.fromtimestamp(int(x['time'][-1]), timezone.utc):%Y-%m-%d} | price {x['close'][-1]} | usual spread {np.median(x['spread']) * i.point:.2f} | swap long {i.swap_long} mode {i.swap_mode}", flush=True)
