"""Two methods on one prop-firm account, kept inside the firm's rules with room to spare:
1. the same-day Nasdaq method, always out before the US close;
2. holding the S&P 500 and gold for weeks, on accounts that charge no overnight fee (HOLD below).

Rules read on 1 January 2027 from fundednext.com, help.fundednext.com, support.fintokei.com and ftmo.com. They change, so read the firm's own page again on the day you pay.
FundedNext calls it gambling to put all or nearly all of the daily limit on one trade, and both firms want the same trading in the test and after it.
So with the two-method rules a trade never risks more than 1.2% of the account, and the size never changes between stages."""
import sys
from datetime import date, timedelta
import numpy as np
from . import config, daytrader, journal, sameday as s
from .daytrader import Session, trading_day

# targets by stage. total: most the account may fall, as a share of the start. trails: the floor follows the best end-of-day balance.
# size: same-day position as a multiple of the account on a normal day. hold: yearly risk of the S&P and gold holdings together. trade: most one same-day session may lose.
TWO = {"size": {"phase1": 1.5, "phase2": 1.5, "funded": 1.5}, "hold": 0.10, "trade": 0.012}
RULES = {
    "fundednext-swapfree": {"targets": {"phase1": 0.08, "phase2": 0.05}, "day": 0.05, "total": 0.10, "trails": False, "best_day": None, "min_days": 5, "first_pay": 21, "next_pay": 14, "split": 0.8, **TWO},
    "fintokei-swing": {"targets": {"phase1": 0.08, "phase2": 0.06}, "day": 0.05, "total": 0.10, "trails": False, "best_day": None, "min_days": 3, "first_pay": 14, "next_pay": 14, "split": 0.8, **TWO},
    "ftmo-2step": {"targets": {"phase1": 0.10, "phase2": 0.05}, "day": 0.05, "total": 0.10, "trails": False, "best_day": None, "min_days": 4, "first_pay": 14, "next_pay": 14, "split": 0.8,
                   "size": {"phase1": 1.5, "phase2": 1.5, "funded": 1.5}, "hold": 0, "trade": 0.012},
    "ftmo-1step": {"targets": {"phase1": 0.10}, "day": 0.03, "total": 0.10, "trails": True, "best_day": 0.5, "min_days": 1, "first_pay": 14, "next_pay": 14, "split": 0.9,
                   "size": {"phase1": 1.5, "funded": 1.5}, "hold": 0, "trade": 0.012}}
HOLD = {"S&P 500": ("SPX500", "US500.cash", "US500", "SPX500.cash", "SP500", "US500Cash"), "gold": ("XAUUSD", "GOLD", "XAUUSD.cash", "XAUUSD.r")}
HOLD_STOP = 0.008                                # each holding is closed after losing this share of the account from its entry. All stops together: 2.8%
ALL_STOPS = 0.028
SAFETY = 0.8                                     # stop at 80% of every limit
LARGEST = 3.0                                    # the same-day trade is never more than three times the account, however calm the market
LATE = 6                                         # minutes after the half hour. FundedNext counts only part of any profit made within 5 minutes of big news
WAIT = 3                                         # minutes between a signal and the trade. The price that sets off a signal is often a brief spike; better on 8 of 9 sets of prices
SPENT = 0.005                                    # with less than this share of the account left above the limit, the account is as good as lost
NEAREST = 0.004                                  # the stop is never closer than this share of the price; the position shrinks instead
CUSHION = 0.001                                  # past the target by this share of the account before closing, to cover the cost of getting out
FRIDAY = 330                                     # from 15:00 New York on a Friday: hold or close, never open
NAMES = ("NDX100", "US100.cash", "US100", "NAS100", "USTEC", "NAS100.cash", "USTECH100")
DEFAULTS = {"rules": "fundednext-swapfree", "stage": "phase1", "symbol": "auto", "start_balance": 15000}


def options(c):
    x = {**DEFAULTS, **c.get("funded", {})}
    if x["rules"] not in RULES:
        raise RuntimeError(f"[funded] rules must be one of {', '.join(RULES)}.")
    if x["stage"] not in RULES[x["rules"]]["size"] or not x["start_balance"] > 0:
        raise RuntimeError(f"[funded] stage must be one of {', '.join(RULES[x['rules']]['size'])}, and start_balance the size of the account.")
    return x


def hold_size(closes, risk):
    """Share of the account to hold in one of two markets: less when it has been jumpy. As tested in research/swapfree_accounts.py."""
    c = np.asarray(closes, float)
    if len(c) < 60 or not (np.isfinite(c) & (c > 0)).all():
        return 0.0
    r, a = c[1:] / c[:-1] - 1, 2 / 36
    w = (1 - a) ** np.arange(len(r))[::-1]
    m = (w * r).sum() / w.sum()
    sd = ((w * (r - m) ** 2).sum() / w.sum() / (1 - (w ** 2).sum() / w.sum() ** 2)) ** .5
    return float(min(risk / 2 ** .5 / max(sd * 16, .06), 1.5))


class Funded(Session):
    def __init__(self, c, broker, clock=None):
        self.o = options(c)
        self.r = RULES[self.o["rules"]]
        name = broker.find(NAMES) if self.o["symbol"] == "auto" else self.o["symbol"]
        super().__init__({"mode": "demo", "epic": name}, broker, clock)
        self.keep = {k: broker.find(v) for k, v in HOLD.items()} if self.r["hold"] else {}
        self.f = config.STATE / f"funded_{broker.login}.json"     # a new login (after passing or a payout) starts a fresh record
        self.s = daytrader.notes(self.f, {"deal": None, "day": None, "high": self.o["start_balance"], "days": {}, "made": 0.0, "hold": {}})

    def mine(self):
        """Its own position carries its own mark, so one that is missing from the notes (power cut, late reply) is picked up again. Two, or one without a stop, are closed."""
        own = [p for p in self.b.positions(self.x["epic"]) if p["mine"]]
        if len(own) > 1 or own and not own[0]["stop"]:
            for p in own:
                self.b.close(p["id"])
            self.s.update(deal=None, done=True)
            self.save()
            journal.tell(f"The bot closed {len(own)} Nasdaq position(s) of its own, because there was more than one or the stop was missing. It trades again tomorrow.")
        elif own and own[0]["id"] != self.s["deal"]:
            self.s["deal"] = own[0]["id"]
            self.save()
            self.log("sameday_found", deal=own[0]["id"], size=own[0]["size"])
        return super().mine()

    # ------------------------------------------------ limits
    def left(self, equity):
        """Money above the firm's own total loss line. Give it worth(), because closed losses count even while open gains hide them."""
        b = self.o["start_balance"]
        return equity - ((self.s["high"] if self.r["trails"] else b) - self.r["total"] * b)

    @staticmethod
    def worth(a):
        return min(a["balance"], a["equity"])

    def shrink(self, equity):
        """1 normally. Smaller near the loss line, so that every stop hit at once still leaves a fifth of what is left."""
        return max(0.0, min(1.0, SAFETY * self.left(equity) / (ALL_STOPS * self.o["start_balance"])))

    def today(self, p=None, m=None):
        """What the same-day method has made or lost since this morning, open trade included."""
        return self.s["made"] + (p["size"] * self.b.value_per_point() * ((m["bid"] if p["size"] > 0 else m["offer"]) - p["level"]) if p else 0.0)

    def even(self, equity):
        """FTMO's 1-Step only: the best day may be at most half of the net profit."""
        d = list(self.s["days"].values()) + [equity - self.s.get("day_equity", equity)]
        return not self.r["best_day"] or max(d) <= self.r["best_day"] * (equity - self.o["start_balance"]) + 1e-9

    def traded(self):
        """Days on which an order was placed. Days spent only holding do not count towards the firm's minimum."""
        return len(set(self.s.get("trade_days", [])))

    def note_trade(self):
        self.s["trade_days"] = sorted(set(self.s.get("trade_days", [])) | {self.s["day"]})

    def at_target(self, equity):
        """A test only needs the target once, so take it the moment it is there. In simulation this raised the chance of finishing ahead in every period."""
        o = self.o
        return o["stage"] != "funded" and equity >= o["start_balance"] * (1 + self.r["targets"][o["stage"]] + CUSHION) and self.traded() >= self.r["min_days"] and self.even(equity)

    # ------------------------------------------------ closing
    def flatten(self, p, why):
        before = self.b.account()["balance"]
        super().flatten(p, why)
        self.s["made"] += self.b.account()["balance"] - before
        self.save()

    def holdings(self, name=None):
        return [x for x in self.b.positions() if x["hold"] and (name is None or x["epic"] == self.keep[name])]

    def close_all(self, why):
        p = self.mine()
        if p:
            self.flatten(p, why)
        for x in self.holdings():
            level = self.b.close(x["id"])
            self.log("hold_close", market=x["epic"], size=x["size"], level=level, opened=x["level"], why=why)
        self.s["hold"] = {}
        self.s["done"] = True
        self.save()

    def finish_day(self, equity):
        """After the close: write down the day, and see whether the account passed, is spent, or can be paid out."""
        if self.s["day"] in (None, self.s.get("closed_day")):
            return
        b, day = self.o["start_balance"], self.s["day"]
        self.s["days"][day] = round(equity - self.s["day_equity"], 2)
        self.s["high"], self.s["closed_day"] = max(self.s["high"], equity), day
        if not self.s.get("decided") and not self.s["done"]:
            journal.tell(f"The bot could not decide anything on {day}: it was started too late, or MetaTrader gave it no live prices or too little history. Check that this computer's clock is right and run '1 check funded account'.")
        gain, note, worth = equity / b - 1, None, self.worth(self.b.account())
        if self.left(worth) < SPENT * b and self.left(equity) < 2 * SPENT * b:
            note = self.s["finished"] = "THIS ACCOUNT IS SPENT: almost nothing is left above the firm's loss limit, so the bot has stopped. Decide whether to buy another test or stop here."
        elif self.o["stage"] != "funded" and gain >= self.r["targets"][self.o["stage"]] and self.traded() >= self.r["min_days"] and self.even(equity) and not self.holdings():
            note = self.s["finished"] = "PASSED this stage. Nothing more is traded on this account. Look at the firm's dashboard for the next login."
        elif self.o["stage"] == "funded" and gain > 0.01 and self.even(equity) and self.pay_due(day):
            self.close_all("so a payout can be asked for")
            self.s.update(paused=day, paused_at=self.b.account()["balance"])
            note = f"The account is up {100 * gain:.1f}% and everything is closed. Ask for the payout on the firm's dashboard now. The bot waits up to 3 trading days, or until the money has left the account."
        self.save()
        if note:
            journal.tell(note)
        self.log("funded_day", day=day, equity=equity, change=self.s["days"][day], gain=round(gain, 4), traded_days=self.traded(), note=note)

    def pay_due(self, day):
        since = self.s.get("paid_on") or min(self.s["days"], default=day)
        return (date.fromisoformat(day) - date.fromisoformat(since)).days >= (self.r["next_pay"] if self.s.get("paid_on") else self.r["first_pay"])

    def waiting_for_payout(self, balance, day):
        """True while the owner may still be asking for the money."""
        if not self.s.get("paused"):
            return False
        gone = balance < self.s["paused_at"] - 1
        d0, d1 = date.fromisoformat(self.s["paused"]), date.fromisoformat(day)
        waited = sum(trading_day(d0 + timedelta(days=i)) for i in range(1, (d1 - d0).days))
        if gone or waited >= 3:
            self.s.update(paused=None, paid_on=day if gone else self.s.get("paid_on"), high=max(balance, self.o["start_balance"]), days={} if gone else self.s["days"])
            self.save()
            return False
        return True

    def missed_days(self, today):
        """Tell the owner when the bot did not run, for example because the computer was off."""
        if self.s["day"]:
            d0 = date.fromisoformat(self.s["day"])
            n = sum(trading_day(d0 + timedelta(days=i)) for i in range(1, (today - d0).days))
            if n:
                journal.tell(f"The bot did not run on {n} trading day{'s' * (n > 1)} since {d0}. The stops stayed with the broker, but nothing was traded. This computer must be on, and logged in to Windows and MetaTrader, from 1:15pm to 9pm UK time.")

    # ------------------------------------------------ the day
    def step(self):
        now = self.now()
        k = now.hour * 60 + now.minute - 570
        open_day = trading_day(now.date())
        p = self.mine()
        if journal.halted():
            if p or self.holdings():
                self.close_all("halted")
            return "halted"
        in_hours = open_day and 0 <= k < s.CLOSE
        if p and (not in_hours or self.s["day"] != str(now.date())):
            self.flatten(p, "outside trading hours")
            p = None
        a = self.b.account()
        if self.s.get("finished"):
            return "finished"
        if not in_hours:
            if open_day and s.CLOSE < k < s.CLOSE + 5 and self.keep and self.s["day"] == str(now.date()) and not self.s.get("held") and not self.s["done_all"] and a["can_trade"]:
                self.s["held"] = self.look_after_holdings(self.bank_gains(a))      # once, but again a minute later if anything went wrong
                self.save()
            if k >= s.CLOSE + 4 or self.s["day"] != str(now.date()) or self.s.get("held") or not self.keep:
                self.finish_day(self.b.account()["equity"])
            return "closed"
        if not a["can_trade"]:
            raise RuntimeError("Automatic trading is switched off in MetaTrader. Turn on the Algo Trading button.")
        if self.s["day"] != str(now.date()):
            self.missed_days(now.date())
            self.finish_day(a["equity"])
            if self.s.get("finished"):
                return "finished"
            if not self.s["days"] and not 0.85 < a["equity"] / self.o["start_balance"] < 1.5:
                raise RuntimeError(f"The balance does not fit start_balance = {self.o['start_balance']} in config.toml.")
            if self.waiting_for_payout(a["balance"], str(now.date())):
                self.s.update(day=str(now.date()), day_equity=a["equity"], closed_day=str(now.date()), done=True, done_all=True, slot=None, made=0.0, held=True)
                self.save()
                return "waiting for payout"
            self.s.update(day=str(now.date()), day_equity=a["equity"], slot=None, done=False, done_all=False, made=0.0, held=False, decided=False, refused=0, plan=None)
            self.save()
        if self.s["done_all"]:
            return "done for today"
        if self.at_target(a["equity"]) and (p or self.holdings()):
            self.close_all("target reached")
            self.s["done_all"] = True
            self.finish_day(self.b.account()["equity"])
            return "finished" if self.s.get("finished") else "done for today"
        b = self.o["start_balance"]
        if self.s["day_equity"] - a["equity"] >= SAFETY * self.r["day"] * b or self.left(self.worth(a)) <= 0.001 * b:      # only a gap through the stops can get here
            self.close_all("safety limit")
            self.s["done_all"] = True
            self.save()
            return "done for today"
        m = self.b.market(self.x["epic"])
        cap = self.r["trade"] * b * self.shrink(self.worth(a))
        if self.s["done"] or self.today(p, m) <= -cap:
            if p:
                self.flatten(p, "the day's allowance is used up")
            self.s["done"] = True
            self.save()
            return "done for today"
        have = 0 if p is None else 1 if p["size"] > 0 else -1
        plan = self.s.get("plan")
        if not plan:
            slot = ((k - LATE) // s.STEP) * s.STEP
            if slot not in s.SLOTS or slot == self.s["slot"] or k - LATE - slot > 4:
                return "waiting"
            if not m["open"] or not 0 < m["offer"] - m["bid"] < 0.0005 * m["bid"]:
                return "market shut, old prices or spread too wide"
            usual, prev, big, day_open = self.context(now)
            m = self.b.market(self.x["epic"])
            want = 0 if usual is None else s.wanted((m["bid"] + m["offer"]) / 2, day_open, prev, usual[s.SLOTS.index(slot)])
            plan = {"want": want, "at": k + (WAIT if want != have else 0), "big": big, "open": not (now.weekday() == 4 and slot >= FRIDAY)}
            self.s.update(slot=slot, plan=plan, decided=self.s.get("decided") or usual is not None)
            self.save()
            self.log("funded", day=self.s["day"], slot=slot, want=want, price=(m["bid"] + m["offer"]) / 2, equity=a["equity"], left=round(self.left(self.worth(a)), 2))
        if k < plan["at"]:
            return "waiting to trade"
        want = plan["want"]
        if want != have:
            if not m["open"] or not 0 < m["offer"] - m["bid"] < 0.0005 * m["bid"] and k - plan["at"] <= 4:
                return "market shut, old prices or spread too wide"
            if p:
                self.flatten(p, "signal changed")
            if want and plan["open"] and k - plan["at"] <= 4:    # older than that, a signal only gets the bot out
                if self.put_on(want, m, cap + self.s["made"], self.shrink(self.worth(a)) * plan["big"]) is False:
                    return "order refused"                       # the next step tries again
        self.s["plan"] = None
        self.save()
        return "long" if want > 0 else "short" if want < 0 else "flat"

    def put_on(self, want, m, room, big):
        v = self.b.value_per_point()
        price = m["offer"] if want > 0 else m["bid"]
        n = s.size(self.o["start_balance"], price, v, min(self.r["size"][self.o["stage"]] * big, LARGEST), m["step"], m["smallest"]) if big > 0 and room > 0 else 0
        n = s.size(1, 1, 1, min(n, room / (v * NEAREST * price)), m["step"], m["smallest"]) if n else 0
        if not n:
            self.log("sameday_problem", note="no trade: too little room left today, or the smallest size is too big")
            return
        stop = min(room / (n * v), 0.05 * price)                  # the stop sits where the day's allowance runs out
        try:
            deal, level = self.b.open(self.x["epic"], want * n, stop)
        except Exception as e:                                   # nothing was opened, or mine() finds it in the next step
            self.s["refused"] = self.s.get("refused", 0) + 1
            self.save()
            self.log("sameday_problem", note=f"order refused: {e}"[:300])
            if self.s["refused"] == 3:
                journal.tell(f"MetaTrader has refused three orders today: {e}. The bot keeps trying. Check the firm's dashboard for a message.")
            return False
        self.s["deal"] = deal
        self.note_trade()
        self.save()
        self.log("sameday_open", day=self.s["day"], size=want * n, level=level, slip=round(want * (level - price), 2), stop=round(stop, 1))

    def bank_gains(self, a):
        """Closed losses can take the balance to the loss line while open gains keep the account looking healthy. Close the winners then, so the gains count; they are bought back at once."""
        b = self.o["start_balance"]
        if self.left(a["balance"]) < ALL_STOPS / SAFETY * b and a["equity"] - a["balance"] > 0.01 * b:
            for x in self.holdings():
                if self.b.market(x["epic"])["bid"] > x["level"]:
                    self.b.close(x["id"])
                    self.log("hold_close", market=x["epic"], size=x["size"], opened=x["level"], why="to bank the gain")
            for name in self.keep:
                if not self.holdings(name) and name in self.s["hold"]:
                    self.s["hold"][name]["in"] = False
            a = self.b.account()
        return self.worth(a)

    def look_after_holdings(self, equity):
        """Once a day, just before the US close. Buys, resizes when a quarter off, and waits for a 20-day high after a stop. True when all went well."""
        b, q, ok = self.o["start_balance"], self.shrink(equity), True
        for name, epic in self.keep.items():
            try:
                m, c, h = self.b.market(epic), self.b.daily(epic), self.holdings(name)
                mem = self.s["hold"].setdefault(name, {"in": False, "out": False})
                if mem["in"] and not h:
                    mem.update({"in": False, "out": True})         # the stop did its job
                    self.log("hold_stopped", market=epic)
                if not m["open"] or not 0 < m["offer"] - m["bid"] < 0.001 * m["bid"]:
                    self.log("sameday_problem", note=f"{epic}: no live price, so the holding was left as it is")
                    ok = False
                    continue
                v, price = self.b.value_per_point(), m["offer"]
                if mem["out"] and m["bid"] >= max(c[-19:]):
                    mem["out"] = False
                n = 0.0 if mem["out"] else s.size(b, price, v, hold_size(c, self.r["hold"]) * q, m["step"], m["smallest"]) if q > 0 else 0.0
                have = sum(x["size"] for x in h)
                if n and (not have or abs(n / have - 1) > .25):
                    if n > have:
                        self.b.buy_to_hold(epic, round(n - have, 8), HOLD_STOP * b * q / (n * v))
                        self.note_trade()
                    else:
                        cut = round(have - n, 8)
                        for x in h:
                            part = min(cut, x["size"])
                            if part > 0:
                                self.b.close(x["id"], part)
                                cut = round(cut - part, 8)
                    h = self.holdings(name)
                    self.log("hold_size", market=epic, was=have, now=sum(x["size"] for x in h))
                if h:
                    have = sum(x["size"] for x in h)
                    entry = sum(x["size"] * x["level"] for x in h) / have
                    stop = entry - HOLD_STOP * b * q / (have * v)
                    for x in h:
                        if stop < m["bid"] and abs(x["stop"] / stop - 1) > .0005:
                            self.b.set_stop(x["id"], epic, stop)
                mem["in"] = bool(h)
            except Exception as e:
                ok = False
                self.log("sameday_error", error=f"{epic}: {type(e).__name__}: {e}"[:300])
                h = self.holdings(name)
                for x in h:
                    if not x["stop"]:
                        self.b.close(x["id"])                       # never leave a holding without a stop
                self.s["hold"].setdefault(name, {"out": False})["in"] = any(x["stop"] for x in h)
        return ok


def connect():
    from . import broker_mt5
    return broker_mt5.MT5()


def run(c, broker=None, **kw):
    if broker is None:
        try:
            broker = connect()
        except Exception as e:                                   # Windows starts this again every ten minutes, so say it once a day
            f, today = config.STATE / "could_not_start.txt", str(date.today())
            if not f.exists() or f.read_text(encoding="utf8") != today:
                config.STATE.mkdir(parents=True, exist_ok=True)
                f.write_text(today, encoding="utf8")
                journal.tell(f"The funded-account bot could not start: {e} It tries again every ten minutes until 9pm.")
            raise
        if sys.platform == "win32":                              # no sleep while the bot runs. Windows forgets this when the program ends
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    return daytrader.loop(Funded(c, broker, kw.pop("clock", None)), **kw)


def check(c, broker=None):
    """Looks, and never trades: is everything ready?"""
    broker = broker or connect()
    t = Funded(c, broker)
    b, a, m = t.o["start_balance"], broker.account(), broker.market(t.x["epic"])
    v, mid = broker.value_per_point(), (m["bid"] + m["offer"]) / 2
    usual, prev, big = daytrader.history(*daytrader.table(broker.bars(t.x["epic"], t.now()), 30), t.now().date())
    n = s.size(b, mid, v, min(t.r["size"][t.o["stage"]] * big, LARGEST), m["step"], m["smallest"]) if usual is not None else 0
    ok = {"account is simulated": True, "automatic trading is on": a["can_trade"], "balance fits start_balance": 0.85 < a["balance"] / b < 1.5, "price history is enough": usual is not None, "prices are live": m["open"],
          "spread is normal": 0 < m["offer"] - m["bid"] < 0.0005 * mid, "no other Nasdaq position": not [p for p in broker.positions(t.x["epic"]) if not p["mine"]], "a Nasdaq trade can be sized": n > 0}
    plan = {t.x["epic"]: round(n * mid * v / b, 2)}
    for name, epic in t.keep.items():
        k = broker.market(epic)
        z = s.size(b, k["offer"], broker.value_per_point(), hold_size(broker.daily(epic), t.r["hold"]), k["step"], k["smallest"])
        ok[f"{name} can be sized"], plan[epic] = z > 0, round(z * k["offer"] * broker.value_per_point() / b, 2)
    return {"ready": all(ok.values()), "checks": ok, "rules": t.o["rules"], "stage": t.o["stage"], "balance": a["balance"], "currency": a["currency"], "nasdaq_spread_points": round(m["offer"] - m["bid"], 2), "position_as_multiple_of_account": plan,
            "note": "Prices only count as live while the market is open." if not m["open"] else None}


def pretend(days, size=15000, rules="fundednext-swapfree"):
    """The same-day half only. What a test bought on the first of these days would look like now, scored on free prices. Nothing is traded."""
    r, stages = RULES[rules], list(RULES[rules]["size"])
    out, i, bal, high, n, since, best, paid = {"lost_tests": 0}, 0, 1.0, 1.0, 0, 0, 0.0, 0.0
    for d, x in days.items():
        stage = stages[i]
        q = min(r["size"][stage] * x["size"], LARGEST) / x["price"]
        cost = x["trades"] * daytrader.SIDE_POINTS["cfd"]
        floor = (high if r["trails"] else 1) - r["total"]
        stop = r["trade"] * max(0.1, min(1, SAFETY * (bal - floor) / ALL_STOPS))
        g = -stop if q * (x["worst"] - cost) <= -stop else q * (x["points"] - cost)
        bal, n, since, best = bal + g, n + (x["trades"] > 0), since + 1, max(best, g)
        high = max(high, bal)
        even = not r["best_day"] or best <= r["best_day"] * (bal - 1)
        if bal <= floor:
            i, out["lost_tests"] = 0, out["lost_tests"] + 1
        elif stage != "funded" and bal >= 1 + r["targets"][stage] and n >= r["min_days"] and even:
            i += 1
            out[f"passed_{stage}"] = d
        elif stage == "funded" and since >= (r["next_pay"] if paid else r["first_pay"]) * 5 // 7 and bal > 1.01 and even:
            paid += r["split"] * (bal - 1) * size
        else:
            continue
        bal, high, n, since, best = 1.0, 1.0, 0, 0, 0.0
    return {**out, "stage": stages[i], "account_now": round(bal * size, 2), "paid_out": round(paid, 2), "size": size, "rules": rules}
