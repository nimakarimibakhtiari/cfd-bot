"""MetaTrader 5 connection for funded accounts. It uses whichever account the owner has logged in to in the MT5 program on this computer,
so there is no password here. It refuses real-money accounts: tests and funded accounts at prop firms are simulated ones."""
import json, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pandas as pd
from . import config

PAUSE = 0.3                                     # seconds between looks while a market's first price is still loading
MAGIC, HOLD = 27010114, 27010115                # marks the same-day trades, and the S&P and gold holdings
DONE = (10009, 10010)                           # done, and partly done


class BrokerError(RuntimeError):
    pass


class MT5:
    env = "mt5"

    def __init__(self, api=None, clock=None):
        if api is None:
            try:
                import MetaTrader5 as api
            except ImportError:
                raise BrokerError("The MetaTrader5 package is missing. It needs Windows and Python 3.13 or older.")
        self.a, self.clock = api, clock or (lambda: datetime.now(timezone.utc))
        if not api.initialize():
            raise BrokerError(f"Could not reach MetaTrader 5. Open it, log in, and try again. {api.last_error()}")
        i = api.account_info()
        if i is None:
            raise BrokerError("MetaTrader 5 is open but not logged in.")
        if i.trade_mode == api.ACCOUNT_TRADE_MODE_REAL:
            raise BrokerError("This is a real-money account. The funded-account bot only runs on simulated ones.")
        self.login, self.server, self.name, self._values = i.login, i.server, "mt5", {}

    def reconnect(self):
        """After a lost connection or a MetaTrader restart. account() still refuses a different login."""
        return bool(self.a.initialize())

    def _check(self, x, what):
        if x is None:
            raise BrokerError(f"MetaTrader 5 could not give {what}: {self.a.last_error()}")
        return x

    def find(self, names):
        """The Nasdaq 100 has a different name at every firm."""
        for n in names:
            if self.a.symbol_info(n) is not None and self.a.symbol_select(n, True):
                return n
        near = [x.name for x in self.a.symbols_get() or () if "100" in x.name or "NAS" in x.name.upper() or "USTEC" in x.name.upper()][:15]
        raise BrokerError(f"Could not find the Nasdaq 100. Put its name from Market Watch in config.toml as symbol. Close matches: {near}")

    def account(self):
        i = self._check(self.a.account_info(), "the account")
        if i.login != self.login:
            raise BrokerError("The account in MetaTrader 5 was changed while the bot was running.")
        return {"equity": float(i.equity), "balance": float(i.balance), "currency": i.currency, "can_trade": bool(i.trade_allowed and i.trade_expert and self._check(self.a.terminal_info(), "its settings").trade_allowed)}

    def market(self, symbol):
        if not self.a.symbol_select(symbol, True):
            raise BrokerError(f"{symbol} is not offered on this account. Check the name in MetaTrader's Market Watch.")
        for _ in range(20):                                      # a market that was only just selected has no price for a moment
            t = self._check(self.a.symbol_info_tick(symbol), f"a price for {symbol}")
            if t.bid > 0 and t.ask > 0:
                break
            time.sleep(PAUSE)
        else:
            raise BrokerError(f"MetaTrader 5 has no price for {symbol}.")
        i = self._check(self.a.symbol_info(symbol), symbol)
        self._value = self._values[symbol] = float(i.trade_tick_value) / float(i.trade_tick_size)
        return {"bid": float(t.bid), "offer": float(t.ask), "open": i.trade_mode == self.a.SYMBOL_TRADE_MODE_FULL and self._fresh(t), "smallest": float(i.volume_min), "step": float(i.volume_step),
                "currency": i.currency_profit, "lot": float(i.trade_contract_size)}

    def value_per_point(self, *_):
        """Account money gained when one lot moves one point, as the platform itself states it. Call market() first."""
        return self._value

    # MetaTrader stamps everything in the broker's own clock. Nearly all use either New York plus 7 hours or Eastern European time. They only
    # differ for a few weeks in March and around 1 November, so the choice is made then and remembered.
    def _clocks(self, when):
        ny = when.astimezone(ZoneInfo("America/New_York")).utcoffset() + timedelta(hours=7)
        return {"new york": ny, "eastern europe": when.astimezone(ZoneInfo("Europe/Athens")).utcoffset()}

    def _fresh(self, tick):
        now, f = self.clock(), config.STATE / "mt5_clock.json"
        ahead = tick.time - now.timestamp()
        fit = [k for k, v in self._clocks(now).items() if abs(ahead - v.total_seconds()) < 90]
        if len(fit) == 1:
            config.STATE.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"clock": fit[0]}), encoding="utf8")
        return bool(fit)

    def _ny(self, seconds):
        f = config.STATE / "mt5_clock.json"
        kind = json.loads(f.read_text(encoding="utf8"))["clock"] if f.exists() else "new york"
        t = pd.to_datetime(list(seconds), unit="s")
        if kind == "new york":
            return t - pd.Timedelta(hours=7)
        return t.tz_localize("Europe/Athens", ambiguous="NaT", nonexistent="NaT").tz_convert("America/New_York").tz_localize(None)

    def bars(self, symbol, now, days=35, resolution=None):
        r = self._check(self.a.copy_rates_from_pos(symbol, self.a.TIMEFRAME_M30, 0, days * 48), "price history")
        d = pd.DataFrame({"open": [float(x["open"]) for x in r], "close": [float(x["close"]) for x in r]}, self._ny(int(x["time"]) for x in r))
        return d[d.index.notna()].sort_index()

    def daily(self, symbol, days=200):
        """Daily closes, oldest first, without today's unfinished bar."""
        r = self._check(self.a.copy_rates_from_pos(symbol, self.a.TIMEFRAME_D1, 1, days), "daily prices")
        return [float(x["close"]) for x in r]

    def positions(self, symbol=None):
        """Other positions are shown too, so the session can refuse to trade around them."""
        return [{"id": str(p.ticket), "epic": p.symbol, "size": p.volume * (1 if p.type == self.a.POSITION_TYPE_BUY else -1), "level": float(p.price_open), "mine": p.magic == MAGIC, "hold": p.magic == HOLD, "stop": float(p.sl), "value": self._values.get(p.symbol)}
                for p in self._check(self.a.positions_get(), "the positions") if symbol in (None, p.symbol)]

    def set_stop(self, ticket, symbol, level):
        r = self.a.order_send({"action": self.a.TRADE_ACTION_SLTP, "symbol": symbol, "position": int(ticket), "sl": round(level, self.a.symbol_info(symbol).digits), "tp": 0.0})
        if r is None or r.retcode not in DONE:
            raise BrokerError(f"stop not moved: {getattr(r, 'retcode', self.a.last_error())} {getattr(r, 'comment', '')}")

    def _send(self, symbol, buy, volume, **extra):
        i, t = self.a.symbol_info(symbol), self._check(self.a.symbol_info_tick(symbol), f"a price for {symbol}")
        fill = self.a.ORDER_FILLING_FOK if i.filling_mode & 1 else self.a.ORDER_FILLING_IOC if i.filling_mode & 2 else self.a.ORDER_FILLING_RETURN
        price = t.ask if buy else t.bid
        if "stop_distance" in extra:
            extra["sl"] = round(price - extra.pop("stop_distance") * (1 if buy else -1), i.digits)
        r = self.a.order_send({"action": self.a.TRADE_ACTION_DEAL, "symbol": symbol, "volume": float(volume), "type": self.a.ORDER_TYPE_BUY if buy else self.a.ORDER_TYPE_SELL, "price": price,
                               "deviation": 100, "magic": extra.pop("magic", MAGIC), "comment": "cfd-bot", "type_time": self.a.ORDER_TIME_GTC, "type_filling": fill, **extra})
        if r is None or r.retcode not in DONE:
            raise BrokerError(f"order not accepted: {getattr(r, 'retcode', self.a.last_error())} {getattr(r, 'comment', '')}")
        return r

    def open(self, symbol, size, stop_distance):
        problem = None
        try:
            self._send(symbol, size > 0, abs(size), stop_distance=stop_distance)
        except BrokerError as e:                                 # a reply can get lost although the order went through, so look
            problem = e
        got = [p for p in self.positions(symbol) if p["mine"]]
        if len(got) != 1:
            raise problem or BrokerError(f"expected one position after the order, found {len(got)}")
        return got[0]["id"], got[0]["level"]

    def buy_to_hold(self, symbol, volume, stop_distance):
        return float(self._send(symbol, True, volume, stop_distance=stop_distance, magic=HOLD).price)

    def close(self, ticket, part=None):
        p = [x for x in self.positions() if x["id"] == str(ticket)]
        if not p:
            raise BrokerError(f"position {ticket} is not there")
        try:
            price = float(self._send(p[0]["epic"], p[0]["size"] < 0, min(part or 1e9, abs(p[0]["size"])), position=int(ticket), magic=HOLD if p[0]["hold"] else MAGIC).price)
        except BrokerError:                                      # the same here: if it is gone, it closed
            if any(x["id"] == str(ticket) for x in self.positions()):
                raise
            t = self._check(self.a.symbol_info_tick(p[0]["epic"]), "a price")
            price = float(t.bid if p[0]["size"] > 0 else t.ask)
        if part is None and any(x["id"] == str(ticket) for x in self.positions()):
            raise BrokerError("the position is still open after the closing order")
        return price
