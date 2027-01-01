"""Behaves like the MetaTrader5 package: one hedging account, orders fill at bid or ask, stops trigger on the price it is given."""
from types import SimpleNamespace as N
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL, SYMBOL_TRADE_MODE_FULL, TIMEFRAME_M30 = 0, 2, 4, 30
    POSITION_TYPE_BUY, POSITION_TYPE_SELL, ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1, 0, 1
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN, TRADE_ACTION_DEAL, ORDER_TIME_GTC = 0, 1, 2, 1, 0

    def __init__(x, balance=6000.0, price=25000.0, spread=1.8, name="NDX100", mode=0, lot=1.0):
        x.balance, x.price, x.spread, x.name, x.mode, x.lot = balance, price, spread, name, mode, lot
        x.pos, x.n, x.login, x.orders, x.reject, x.algo, x.m30, x.clock, x.stale, x.stopped = {}, 100, 555, [], False, True, None, None, False, 0
    def initialize(x): return True
    def last_error(x): return (1, "ok")
    def bid(x): return x.price - x.spread / 2
    def ask(x): return x.price + x.spread / 2
    def pnl(x, p): return p.volume * x.lot * ((x.bid() - p.price_open) if p.type == 0 else (p.price_open - x.ask()))
    def account_info(x): return N(login=x.login, server="Fake", trade_mode=x.mode, balance=x.balance, equity=x.balance + sum(map(x.pnl, x.pos.values())), currency="USD", trade_allowed=True, trade_expert=x.algo)
    def symbol_info(x, s): return N(name=s, volume_min=0.01, volume_step=0.01, trade_tick_value=0.01 * x.lot, trade_tick_size=0.01, trade_mode=4, currency_profit="USD", trade_contract_size=x.lot, filling_mode=2, digits=2) if s == x.name else None
    def symbol_select(x, s, on): return s == x.name
    def symbols_get(x): return [N(name=x.name), N(name="EURUSD")]
    def server(x, t): return int((pd.Timestamp(t).tz_convert(ZoneInfo("America/New_York")).tz_localize(None) + pd.Timedelta(hours=7) - pd.Timestamp("1970-01-01")).total_seconds())
    def symbol_info_tick(x, s): return N(bid=x.bid(), ask=x.ask(), time=x.server(x.clock()) - (4000 if x.stale else 0))
    def copy_rates_from_pos(x, s, tf, start, count):
        d = x.m30[x.m30.index <= x.clock().replace(tzinfo=None)].tail(count)
        sec = ((d.index + pd.Timedelta(hours=7)) - pd.Timestamp("1970-01-01")).total_seconds().astype(int)
        return np.array([(a, o, c) for a, o, c in zip(sec, d["open"], d["close"])], dtype=[("time", "i8"), ("open", "f8"), ("close", "f8")])
    def positions_get(x): return tuple(x.pos.values())
    def order_send(x, r):
        x.orders.append(r)
        if x.reject: return N(retcode=10016, comment="Invalid stops", price=0.0)
        fill = x.ask() if r["type"] == 0 else x.bid()
        if "position" in r:
            p = x.pos.pop(r["position"]); assert p.type != r["type"] and abs(p.volume - r["volume"]) < 1e-9
            x.balance += p.volume * x.lot * ((fill - p.price_open) if p.type == 0 else (p.price_open - fill))
        else:
            assert abs(r["volume"] * 100 - round(r["volume"] * 100)) < 1e-6 and (r["sl"] < fill if r["type"] == 0 else r["sl"] > fill)
            x.n += 1; x.pos[x.n] = N(ticket=x.n, symbol=r["symbol"], volume=r["volume"], type=r["type"], price_open=fill, sl=r["sl"], magic=r["magic"])
        return N(retcode=10009, comment="done", price=fill)
    def tick(x, price, low=None, high=None):
        """Move the market; low and high are the worst prices on the way."""
        for t, p in list(x.pos.items()):
            worst = (low if low is not None else price) - x.spread / 2 if p.type == 0 else (high if high is not None else price) + x.spread / 2
            if (worst <= p.sl) if p.type == 0 else (worst >= p.sl):
                x.pos.pop(t); x.stopped += 1; x.balance += p.volume * x.lot * ((p.sl - p.price_open) if p.type == 0 else (p.price_open - p.sl))
        x.price = price
