"""Behaves like the MetaTrader5 package: one hedging account, several markets, orders fill at bid or ask, stops trigger on the prices it is given."""
from types import SimpleNamespace as N
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL, SYMBOL_TRADE_MODE_FULL, TIMEFRAME_M30, TIMEFRAME_D1 = 0, 2, 4, 30, 1440
    POSITION_TYPE_BUY, POSITION_TYPE_SELL, ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1, 0, 1
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN, TRADE_ACTION_DEAL, TRADE_ACTION_SLTP, ORDER_TIME_GTC = 0, 1, 2, 1, 6, 0

    def __init__(x, balance=6000.0, price=25000.0, spread=1.8, name="NDX100", mode=0, lot=1.0, others=(("SPX500", 7000.0, 0.5, 1.0), ("XAUUSD", 4000.0, 0.3, 100.0))):
        x.balance, x.price, x.spread, x.name, x.mode, x.lot = balance, price, spread, name, mode, lot
        x.more = {a: [p, s, l] for a, p, s, l in others}; x.d1 = {a: np.full(260, p) * np.exp(np.cumsum(np.random.default_rng(len(a)).normal(0, .009, 260))) for a, p, s, l in others}
        x.pos, x.n, x.login, x.orders, x.reject, x.algo, x.m30, x.clock, x.stale, x.stopped = {}, 100, 555, [], False, True, None, None, False, 0
        x.button, x.loading = True, 0              # MetaTrader's own Algo Trading button; how many looks at a price still come back empty
        x.refuse, x.silent, x.part, x.down, x.lost = 0, 0, None, False, False       # next orders refused; done but reported as failed; only partly filled; no connection; connection lost until initialize() is called again
    def q(x, s): return (x.price, x.spread, x.lot) if s == x.name else tuple(x.more[s])
    def has(x, s): return s == x.name or s in x.more
    def initialize(x):
        if x.down: return False
        x.lost = False; return True
    def off(x): return x.down or x.lost
    def last_error(x): return (1, "ok")
    def bid(x, s=None): a = x.q(s or x.name); return a[0] - a[1] / 2
    def ask(x, s=None): a = x.q(s or x.name); return a[0] + a[1] / 2
    def pnl(x, p): return p.volume * x.q(p.symbol)[2] * ((x.bid(p.symbol) - p.price_open) if p.type == 0 else (p.price_open - x.ask(p.symbol)))
    def account_info(x): return None if x.off() else N(login=x.login, server="Fake", trade_mode=x.mode, balance=x.balance, equity=x.balance + sum(map(x.pnl, x.pos.values())), currency="USD", trade_allowed=True, trade_expert=x.algo)
    def symbol_info(x, s): return N(name=s, volume_min=0.01, volume_step=0.01, trade_tick_value=0.01 * x.q(s)[2], trade_tick_size=0.01, trade_mode=4, currency_profit="USD", trade_contract_size=x.q(s)[2], filling_mode=2, digits=2) if x.has(s) else None
    def symbol_select(x, s, on): return x.has(s)
    def symbols_get(x): return [N(name=x.name), N(name="EURUSD")] + [N(name=a) for a in x.more]
    def server(x, t): return int((pd.Timestamp(t).tz_convert(ZoneInfo("America/New_York")).tz_localize(None) + pd.Timedelta(hours=7) - pd.Timestamp("1970-01-01")).total_seconds())
    def terminal_info(x): return None if x.off() else N(trade_allowed=x.button, connected=True)
    def symbol_info_tick(x, s):
        if x.loading: x.loading -= 1; return N(bid=0.0, ask=0.0, time=0)
        return None if x.off() else N(bid=x.bid(s), ask=x.ask(s), time=x.server(x.clock()) - (4000 if x.stale else 0))
    def copy_rates_from_pos(x, s, tf, start, count):
        if x.off(): return None
        if tf == x.TIMEFRAME_D1: return np.array([(0, c, c) for c in x.d1[s][-count:]], dtype=[("time", "i8"), ("open", "f8"), ("close", "f8")])
        d = x.m30[x.m30.index <= x.clock().replace(tzinfo=None)].tail(count)
        sec = ((d.index + pd.Timedelta(hours=7)) - pd.Timestamp("1970-01-01")).total_seconds().astype(int)
        return np.array([(a, o, c) for a, o, c in zip(sec, d["open"], d["close"])], dtype=[("time", "i8"), ("open", "f8"), ("close", "f8")])
    def positions_get(x): return None if x.off() else tuple(N(**vars(p)) for p in x.pos.values())
    def order_send(x, r):
        x.orders.append(r); s = r["symbol"]
        if x.off(): return None
        if x.refuse: x.refuse -= 1; return N(retcode=10004, comment="Requote", price=0.0)
        if x.reject: return N(retcode=10016, comment="Invalid stops", price=0.0)
        if r["action"] == x.TRADE_ACTION_SLTP: assert r["sl"] < x.bid(s); x.pos[r["position"]].sl = r["sl"]; return N(retcode=10009, comment="done", price=0.0)
        fill = x.ask(s) if r["type"] == 0 else x.bid(s)
        if x.part: r = {**r, "volume": round(r["volume"] * x.part, 2)}
        assert abs(r["volume"] * 100 - round(r["volume"] * 100)) < 1e-6 and r["volume"] >= .01
        if "position" in r:
            p = x.pos[r["position"]]; assert p.type != r["type"] and r["volume"] <= p.volume + 1e-9
            x.balance += r["volume"] * x.q(s)[2] * ((fill - p.price_open) if p.type == 0 else (p.price_open - fill)); p.volume = round(p.volume - r["volume"], 8)
            if p.volume < 1e-9: x.pos.pop(r["position"])
        else:
            assert r["sl"] < fill if r["type"] == 0 else r["sl"] > fill
            x.n += 1; x.pos[x.n] = N(ticket=x.n, symbol=s, volume=r["volume"], type=r["type"], price_open=fill, sl=r["sl"], magic=r["magic"])
        if x.silent: x.silent -= 1; return None
        return N(retcode=10010 if x.part else 10009, comment="done", price=fill)
    def tick(x, price, low=None, high=None, name=None):
        """Move one market; low and high are the worst prices on the way."""
        s = name or x.name; half = x.q(s)[1] / 2
        for t, p in list(x.pos.items()):
            if p.symbol != s: continue
            worst = (low if low is not None else price) - half if p.type == 0 else (high if high is not None else price) + half
            if (worst <= p.sl) if p.type == 0 else (worst >= p.sl):
                x.pos.pop(t); x.stopped += 1; x.balance += p.volume * x.q(s)[2] * ((p.sl - p.price_open) if p.type == 0 else (p.price_open - p.sl))
        if s == x.name: x.price = price
        else: x.more[s][0] = price
