"""The same-day method on a prop firm's account, kept inside that firm's rules with room to spare.

Rules read on 1 January 2027 from fundednext.com/cfds/stellar-2-step, help.fundednext.com/en/articles/17255124 and ftmo.com/en/trading-objectives.
They change, so read the firm's own page again on the day you pay."""
import json
from datetime import date
from . import config, daytrader, journal, sameday as s
from .daytrader import Session, trading_day

# targets by stage. total: most the account may fall, as a share of the start. trails: the floor follows the best end-of-day balance.
# risk: most that may be at stake at any moment once funded. size: position as a multiple of the account on a normal day, picked on 2005-2020 only.
RULES = {
    "fundednext-2step": {"targets": {"phase1": 0.08, "phase2": 0.05}, "day": 0.05, "total": 0.10, "trails": False, "best_day": None, "min_days": 5, "risk": 0.03, "first_pay": 21, "next_pay": 14, "split": 0.8,
                         "size": {"phase1": 2.5, "phase2": 2.5, "funded": 1.5}},
    "ftmo-2step": {"targets": {"phase1": 0.10, "phase2": 0.05}, "day": 0.05, "total": 0.10, "trails": False, "best_day": None, "min_days": 4, "risk": None, "first_pay": 14, "next_pay": 14, "split": 0.8,
                   "size": {"phase1": 2.5, "phase2": 2.5, "funded": 1.5}},
    "ftmo-1step": {"targets": {"phase1": 0.10}, "day": 0.03, "total": 0.10, "trails": True, "best_day": 0.5, "min_days": 1, "risk": None, "first_pay": 14, "next_pay": 14, "split": 0.9,
                   "size": {"phase1": 2.0, "funded": 1.5}}}
SAFETY = 0.8                                     # stop at 80% of every limit
LARGEST = 5.0                                    # never more than five times the account, however calm the market
LATE = 6                                         # minutes after the half hour. FundedNext counts only part of any profit made within 5 minutes of big news
SPENT = 0.005                                    # with less than this share of the account left above the limit, the account is as good as lost
NEAREST = 0.004                                  # the stop is never closer than this share of the price; the position shrinks instead
CUSHION = 0.001                                  # past the target by this share of the account before closing, to cover the cost of getting out
FRIDAY = 330                                     # from 15:00 New York on a Friday: hold or close, never open
NAMES = ("NDX100", "US100.cash", "US100", "NAS100", "USTEC", "NAS100.cash", "USTECH100")
DEFAULTS = {"rules": "fundednext-2step", "stage": "phase1", "symbol": "auto", "start_balance": 6000}


def options(c):
    x = {**DEFAULTS, **c.get("funded", {})}
    if x["rules"] not in RULES:
        raise RuntimeError(f"[funded] rules must be one of {', '.join(RULES)}.")
    if x["stage"] not in RULES[x["rules"]]["size"] or not x["start_balance"] > 0:
        raise RuntimeError(f"[funded] stage must be one of {', '.join(RULES[x['rules']]['size'])}, and start_balance the size of the account.")
    return x


class Funded(Session):
    def __init__(self, c, broker, clock=None):
        self.o = options(c)
        self.r = RULES[self.o["rules"]]
        name = broker.find(NAMES) if self.o["symbol"] == "auto" else self.o["symbol"]
        super().__init__({"mode": "demo", "epic": name}, broker, clock)
        self.f = config.STATE / f"funded_{broker.login}.json"     # a new login (after passing or a payout) starts a fresh record
        self.s = json.loads(self.f.read_text(encoding="utf8")) if self.f.exists() else {"deal": None, "day": None, "high": self.o["start_balance"], "days": {}}

    def limits(self, equity):
        """-> money that may still be lost today, and in total, at the firm's own lines."""
        b = self.o["start_balance"]
        return self.r["day"] * b - (self.s["day_equity"] - equity), equity - ((self.s["high"] if self.r["trails"] else b) - self.r["total"] * b)

    def room(self, equity):
        """What the bot lets itself lose from here: 80% of whichever limit is nearest."""
        b = self.o["start_balance"]
        today, total = self.limits(equity)
        r = min(today - (1 - SAFETY) * self.r["day"] * b, SAFETY * total)
        if self.o["stage"] == "funded" and self.r["risk"]:
            r = min(r, SAFETY * self.r["risk"] * b - (self.s["day_equity"] - equity))
        return r, today, total

    def even(self, balance):
        """FTMO's 1-Step only: the best day may be at most half of the net profit."""
        d = [v for v in self.s["days"].values()]
        return not self.r["best_day"] or bool(d) and max(d) <= self.r["best_day"] * (balance - self.o["start_balance"]) + 1e-9

    def at_target(self, equity):
        """A test only needs the target once, so take it the moment it is there. In simulation this raised the chance of finishing ahead in every period."""
        o, b = self.o, self.o["start_balance"]
        if o["stage"] == "funded" or equity < b * (1 + self.r["targets"][o["stage"]] + CUSHION):
            return False
        traded = sum(v != 0 for d, v in self.s["days"].items() if d != self.s["day"]) + 1
        return traded >= self.r["min_days"] and (not self.r["best_day"] or max([*self.s["days"].values(), equity - self.s["day_equity"]]) <= self.r["best_day"] * (equity - b))

    def finish_day(self, balance):
        """Once flat: write down the day and check for the target or a payout."""
        if self.s["day"] in (None, self.s.get("closed_day")):
            return
        self.s["days"][self.s["day"]] = round(balance - self.s["day_equity"], 2)
        self.s["high"], self.s["closed_day"] = max(self.s["high"], balance), self.s["day"]
        gain, traded, note = balance / self.o["start_balance"] - 1, sum(v != 0 for v in self.s["days"].values()), None
        if self.limits(balance)[1] < SPENT * self.o["start_balance"]:
            note = self.s["finished"] = "THIS ACCOUNT IS SPENT: almost nothing is left above the firm's loss limit, so the bot has stopped. Decide whether to buy another test or stop here."
        elif self.o["stage"] != "funded":
            if gain >= self.r["targets"][self.o["stage"]] and traded >= self.r["min_days"] and self.even(balance):
                note = self.s["finished"] = "PASSED this stage. Nothing more is traded on this account. Look at the firm's dashboard for the next login."
        elif gain > 0.01 and self.even(balance) and (date.fromisoformat(self.s["day"]) - date.fromisoformat(min(self.s["days"]))).days >= self.r["first_pay"]:
            note = f"The account is up {100 * gain:.1f}%. Ask for the payout on the firm's dashboard now, while nothing is open."
        self.save()
        self.log("funded_day", day=self.s["day"], balance=balance, change=self.s["days"][self.s["day"]], gain=round(gain, 4), traded_days=traded, note=note)

    def step(self):
        now = self.now()
        k = now.hour * 60 + now.minute - 570
        p = self.mine()
        if journal.halted():
            if p:
                self.flatten(p, "halted")
            return "halted"
        in_hours = trading_day(now.date()) and 0 <= k < s.CLOSE
        if p and (not in_hours or self.s["day"] != str(now.date())):
            self.flatten(p, "outside trading hours")
            p = None
        a = self.b.account()
        if not in_hours:
            self.finish_day(a["balance"])
            return "closed"
        if self.s.get("finished"):
            return "finished"
        if not a["can_trade"]:
            raise RuntimeError("Automatic trading is switched off in MetaTrader. Turn on the Algo Trading button.")
        if self.s["day"] != str(now.date()):
            self.finish_day(a["balance"])
            if self.s.get("finished"):
                return "finished"
            if not 0.85 < a["balance"] / self.o["start_balance"] < 1.5:
                raise RuntimeError(f"The balance does not fit start_balance = {self.o['start_balance']} in config.toml.")
            self.s.update(day=str(now.date()), day_equity=a["balance"], slot=None, done=False)
            self.save()
        room, today, total = self.room(a["equity"])
        if self.s["done"] or room <= 0:
            if p:
                self.flatten(p, "safety limit")
            self.s["done"] = True
            self.save()
            return "done for today"
        if p and self.at_target(a["equity"]):
            self.flatten(p, "target reached")
            self.s["done"] = True
            self.finish_day(self.b.account()["balance"])
            self.save()
            return "finished" if self.s.get("finished") else "done for today"
        slot = ((k - LATE) // s.STEP) * s.STEP
        if slot not in s.SLOTS or slot == self.s["slot"] or k - LATE - slot > 4:
            return "waiting"
        m = self.b.market(self.x["epic"])
        if not m["open"] or not 0 < m["offer"] - m["bid"] < 0.0005 * m["bid"]:
            return "market shut, old prices or spread too wide"
        usual, prev, big, day_open = self.context(now)
        want = 0 if usual is None else s.wanted((m["bid"] + m["offer"]) / 2, day_open, prev, usual[s.SLOTS.index(slot)])
        have = 0 if p is None else 1 if p["size"] > 0 else -1
        if want != have:
            if p:
                self.flatten(p, "signal changed")
            if want and not (now.weekday() == 4 and slot >= FRIDAY):
                self.put_on(want, m, a, room, big)
        self.s["slot"] = slot
        self.save()
        self.log("funded", day=self.s["day"], slot=slot, want=want, price=(m["bid"] + m["offer"]) / 2, equity=a["equity"], room_today=round(today, 2), room_total=round(total, 2))
        return "long" if want > 0 else "short" if want < 0 else "flat"

    def put_on(self, want, m, a, room, big):
        v = self.b.value_per_point()
        price = m["offer"] if want > 0 else m["bid"]
        n = s.size(self.o["start_balance"], price, v, min(self.r["size"][self.o["stage"]] * big, LARGEST), m["step"], m["smallest"])
        n = s.size(1, 1, 1, min(n, room / (v * NEAREST * price)), m["step"], m["smallest"])
        stop = min(room / (n * v), 0.05 * price) if n else 0      # the stop sits where the day's allowance runs out
        if not n:
            self.log("sameday_problem", note="no trade: too little room left today, or the smallest size is too big")
            return
        try:
            deal, level = self.b.open(self.x["epic"], want * n, stop)
        except Exception as e:
            left = [p for p in self.b.positions(self.x["epic"]) if p.get("mine")]
            for p in left:
                self.b.close(p["id"])
            journal.halt(f"Order problem: {e}. {len(left)} position(s) closed. Check the account by hand.")
            return
        self.s["deal"] = deal
        self.save()
        self.log("sameday_open", day=self.s["day"], size=want * n, level=level, slip=round(want * (level - price), 2), stop=round(stop, 1))


def run(c, broker=None, **kw):
    if broker is None:
        from .broker_mt5 import MT5
        broker = MT5()
    return daytrader.loop(Funded(c, broker, kw.pop("clock", None)), **kw)


def check(c, broker=None):
    """Looks, and never trades: is everything ready?"""
    if broker is None:
        from .broker_mt5 import MT5
        broker = MT5()
    t = Funded(c, broker)
    a, m = broker.account(), broker.market(t.x["epic"])
    usual, prev, big, _ = (*daytrader.history(*daytrader.table(broker.bars(t.x["epic"], t.now()), 30), t.now().date()), None)
    v, mid = broker.value_per_point(), (m["bid"] + m["offer"]) / 2
    n = s.size(t.o["start_balance"], mid, v, min(t.r["size"][t.o["stage"]] * big, LARGEST), m["step"], m["smallest"]) if usual is not None else 0
    ok = {"account is simulated": True, "automatic trading is on": a["can_trade"], "balance fits start_balance": 0.85 < a["balance"] / t.o["start_balance"] < 1.5,
          "price history is enough": usual is not None, "prices are live": m["open"], "spread is normal": 0 < m["offer"] - m["bid"] < 0.0005 * mid, "no other position in this market": not broker.positions(t.x["epic"]), "a position can be sized": n > 0}
    return {"ready": all(ok.values()), "checks": ok, "stage": t.o["stage"], "balance": a["balance"], "currency": a["currency"], "spread_points": round(m["offer"] - m["bid"], 2), "value_of_a_point_per_lot": round(v, 4),
            "lots_next_trade": n, "position_times_account": round(n * mid * v / t.o["start_balance"], 2), "note": "Prices only count as live while the market is open." if not m["open"] else None}


def pretend(days, size=6000, rules="fundednext-2step"):
    """What a test bought on the first of these days would look like now, scored on free prices. Nothing is traded."""
    r, stages = RULES[rules], list(RULES[rules]["size"])
    out, i, bal, high, n, since, best, paid = {"lost_tests": 0}, 0, 1.0, 1.0, 0, 0, 0.0, 0.0
    for d, x in days.items():
        stage = stages[i]
        q = min(r["size"][stage] * x["size"], LARGEST) / x["price"]
        cost = x["trades"] * daytrader.SIDE_POINTS["cfd"]
        floor = (high if r["trails"] else 1) - r["total"]
        stop = min(SAFETY * (min(r["day"], r["risk"] or 1) if stage == "funded" else r["day"]), max(SAFETY * (bal - floor), 0.002))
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
