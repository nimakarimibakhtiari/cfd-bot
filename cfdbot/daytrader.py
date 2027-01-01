"""Runs the same-day method: once a day on free prices with pretend money, or through the session on a Capital.com account."""
import json, os, shutil, time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from . import config, journal, prices, sameday as s, web

NY = ZoneInfo("America/New_York")
# nyse.com/markets/hours-calendars, read 1 January 2027. Short days are skipped, as they were in the research. Add 2028 when it is published.
CLOSED = {"2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-11-26", "2027-12-24"}
CALENDAR_ENDS = "2027-12-31"
DEFAULTS = {"mode": "off", "epic": "US100", "leverage": 1.0, "daily_loss": 0.03, "max_loss_gbp": 50.0, "emergency_stop": 0.035}
MAX_LEVERAGE = 3.0
NEEDED_DEMO_DAYS, NEEDED_DEMO_TRADES = 10, 5


def settings(c):
    x = {**DEFAULTS, **c.get("sameday", {})}
    if x["mode"] not in ("off", "demo", "live"):
        raise RuntimeError("sameday.mode must be 'off', 'demo' or 'live'.")
    if not 0 < x["leverage"] <= MAX_LEVERAGE:
        raise RuntimeError(f"sameday.leverage must be above 0 and at most {MAX_LEVERAGE}. Higher settings lost money in testing when the edge was halved.")
    if not 0 < x["daily_loss"] <= 0.10 or not x["max_loss_gbp"] > 0 or not 0.01 <= x["emergency_stop"] <= 0.05:
        raise RuntimeError("sameday: daily_loss must be at most 0.10, max_loss_gbp above 0 and emergency_stop 0.01 to 0.05.")
    return x


def trading_day(d):
    if str(d) > CALENDAR_ENDS:
        raise RuntimeError("The list of US market holidays has run out. Add the new year to daytrader.py.")
    return d.weekday() < 5 and str(d) not in CLOSED


def table(bars, minutes):
    """Bars of any length in New York time -> one row per full day: open, close, and the price at each decision time."""
    b = bars[(bars.index.hour * 60 + bars.index.minute >= 570) & (bars.index.hour * 60 + bars.index.minute < 960)]
    k = b.index.hour * 60 + b.index.minute - 570
    c = pd.Series(b["close"].values, pd.MultiIndex.from_arrays([b.index.normalize(), k + minutes])).unstack()
    o = pd.Series(b["open"].values, pd.MultiIndex.from_arrays([b.index.normalize(), k])).unstack()
    return o.get(0), c


def history(o, c, today):
    """From days before today: (average move at each slot, yesterday's close, how big to trade)."""
    past = [d for d in c.index if d < pd.Timestamp(today) and str(d.date()) not in CLOSED and np.isfinite(o.get(d, np.nan)) and np.isfinite(c.loc[d].reindex(s.SLOTS + [390])).all()]
    if len(past) < s.LOOKBACK or (pd.Timestamp(today) - past[-1]).days > 5:
        return None, None, 0.0
    return s.usual([np.abs(c.loc[d, s.SLOTS].values / o[d] - 1) for d in past]), float(c.loc[past[-1], 390]), s.calm(c.loc[past, 390])


# ---------------------------------------------------------------- pretend money, free prices

SIDE_POINTS = {"cfd": 1.4, "future": 0.72}        # half of Capital.com's 1.8 point spread plus 0.5 slippage. Future: one tick plus $0.94
FX_FEE = 0.007                                    # Capital.com's conversion charge on dollar gains and losses in a pound account
LUCID = {"target": 3000, "max_loss": 2000, "best_day": 0.4, "win_day": 150, "cap": 2000}      # LucidFlex 50K, support.lucidtrading.com, 1 January 2027


def replay(o, c, day, late=5):
    """One finished day, filled five minutes after each decision. -> result in points, one-way trades, worst open loss, entry price."""
    usual, prev, big = history(o, c, day)
    d = pd.Timestamp(day)
    if usual is None or d not in c.index or not np.isfinite(c.loc[d].reindex([390])).all():
        return None
    row, pos, entry, pts, trades, low = c.loc[d].ffill(), 0, 0.0, 0.0, 0, 0.0
    marks = {k: j for j, k in enumerate(s.SLOTS)}
    for k in [x for x in row.index if x >= s.FIRST]:
        low = min(low, pts + pos * (row[k] - entry) if pos else pts)
        if k - late in marks or k == s.CLOSE:
            j = marks.get(k - late)
            want = 0 if k >= s.CLOSE or j is None else s.wanted(row[k - late], o[d], prev, usual[j])
            if want != pos:
                pts += pos * (row[k] - entry)
                trades += abs(want - pos)
                pos, entry = want, row[k]
        if k >= s.CLOSE:
            break
    return {"points": float(pts), "trades": int(trades), "worst": float(low), "price": float(o[d]), "size": round(big, 3)}


def paper_update(get=web.get, now=None):
    """Score every finished day not yet on file. Free prices go back 60 days, so a few missed days fill themselves in."""
    now = pd.Timestamp(now or journal.now()).tz_convert(NY)
    f = config.STATE / "sameday_paper.json"
    log = json.loads(f.read_text(encoding="utf8")) if f.exists() else {"started": str(now.date()), "days": {}}
    r = get("https://query1.finance.yahoo.com/v8/finance/chart/NQ=F", params={"range": "60d", "interval": "5m"}, headers={"User-Agent": "Mozilla/5.0"}).json()["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    b = pd.DataFrame({"open": q["open"], "close": q["close"]}, pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(NY).tz_localize(None), dtype=float).dropna()
    o, c = table(b, 5)
    for d in c.index:
        day = str(d.date())
        if day in log["days"] or day in CLOSED or (d.date() == now.date() and now.hour < 16):
            continue
        x = replay(o, c, day)
        if x:
            log["days"][day] = {**x, "seen_live": day >= log["started"]}
    log["days"] = dict(sorted(log["days"].items()))
    config.STATE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(log, indent=1), encoding="utf8")
    return paper_report(log)


def status():
    f = config.STATE / "sameday_paper.json"
    return {"mode": settings(config.load())["mode"], "pretend": paper_report(json.loads(f.read_text(encoding="utf8"))) if f.exists() else "run 'cfdbot sameday-paper' first"}


def paper_report(log, leverage=1.0):
    from . import funded

    def run(days):
        p = pd.Series({d: x["size"] * (x["points"] - x["trades"] * SIDE_POINTS["cfd"]) / x["price"] for d, x in days.items()}, dtype=float)
        p = (p - p.abs() * FX_FEE) * leverage
        e = (1 + p).cumprod()
        return {"days": len(p), "days_traded": int(sum(x["trades"] > 0 for x in days.values())), "change": round(float(e.iloc[-1] - 1), 4) if len(e) else 0.0, "worst_fall": round(float((e / e.cummax().clip(lower=1) - 1).min()), 4) if len(e) else 0.0}
    live = {d: x for d, x in log["days"].items() if x["seen_live"]}
    return {"started": log["started"], "since_start": run(live), "filled_in_from_before": run({d: x for d, x in log["days"].items() if not x["seen_live"]}), "pretend_lucid_50K_one_micro": lucid(live), "pretend_fundednext_15K_sameday_half": funded.pretend(live), "same_if_started_earlier": funded.pretend(log["days"]),
            "note": "Pretend money. It takes about 250 traded days before this says much about skill."}


def lucid(days, micros=1):
    """Would a LucidFlex 50K test have been passed? Counts touching the loss limit at any moment as a fail."""
    bal = peak = best = 0.0
    for d, x in days.items():
        floor = min(peak - LUCID["max_loss"], 100)
        cost = x["trades"] * SIDE_POINTS["future"]
        if bal + (x["worst"] - cost) * 2 * micros <= floor:
            return {"result": "failed", "on": d, "profit": round(bal)}
        gain = (x["points"] - cost) * 2 * micros
        bal, best = bal + gain, max(best, gain)
        peak = max(peak, bal)
        if bal >= LUCID["target"] and best <= LUCID["best_day"] * bal:
            return {"result": "passed", "on": d, "profit": round(bal)}
    return {"result": "still going", "profit": round(bal), "target": LUCID["target"], "room_before_fail": round(bal - min(peak - LUCID["max_loss"], 100))}


# ---------------------------------------------------------------- a Capital.com account

def notes(f, fresh):
    """The bot's notes. A power cut can leave the file empty, so there is always a copy of the one before."""
    for x in (f, f.with_suffix(".bak")) if f.exists() else ():
        try:
            return dict(json.loads(x.read_text(encoding="utf8")))
        except (ValueError, TypeError, OSError):
            continue
    return fresh


class Session:
    """One trading day on one account. step() is called about once a minute and decides everything from the clock, so a restart picks up where it was."""

    def __init__(self, cfg, broker, clock=None, hist=None):
        self.x, self.b = settings({"sameday": cfg}), broker
        self.now = clock or (lambda: datetime.now(NY))
        self.f = config.STATE / f"sameday_{broker.env}.json"
        self.s = notes(self.f, {"deal": None, "start_equity": None, "day": None})
        self.hist = hist

    def save(self):
        config.STATE.mkdir(parents=True, exist_ok=True)
        t = self.f.with_suffix(".tmp")
        with t.open("w", encoding="utf8") as h:
            h.write(json.dumps(self.s, indent=1))
            h.flush()
            os.fsync(h.fileno())
        if notes(self.f, None):
            shutil.copyfile(self.f, self.f.with_suffix(".bak"))
        t.replace(self.f)

    def log(self, kind, **k):
        journal.write(kind, broker=self.b.name, **k)

    def mine(self):
        """The bot's own open position, or None. Anything else in this market belongs to the owner, and the bot will not trade around it."""
        ps = self.b.positions(self.x["epic"])
        if [p for p in ps if p["id"] != self.s["deal"]]:
            raise RuntimeError(f"There is a position in {self.x['epic']} that the bot did not open. Close it or move it, because the two would mix.")
        if not ps and self.s["deal"]:
            self.log("sameday_gone", deal=self.s["deal"], note="closed at the broker, most likely the emergency stop")
            self.s.update(deal=None, done=True)                  # stopped out: no more trades today
            self.save()
        return ps[0] if ps else None

    def flatten(self, p, why):
        quote = self.b.market(self.x["epic"])
        level = self.b.close(p["id"])
        side = 1 if p["size"] > 0 else -1
        self.s["deal"] = None
        self.save()
        self.log("sameday_close", day=self.s["day"], size=p["size"], level=level, opened=p["level"], points=round(side * (level - p["level"]), 2), slip=round(side * ((quote["bid"] if side > 0 else quote["offer"]) - level), 2), why=why)

    def begin(self, now):
        a = self.b.account()
        if self.s["start_equity"] is None:
            self.s.update(start_equity=a["equity"], start_currency=a["currency"])
        self.s.update(day=str(now.date()), day_equity=a["equity"], slot=None, done=False)
        self.save()

    def step(self):
        now = self.now()
        k = now.hour * 60 + now.minute - 570
        p = self.mine()
        if journal.halted() or self.x["mode"] == "off":
            if p:
                self.flatten(p, "halted")
            return "halted"
        open_now = trading_day(now.date()) and 0 <= k < s.CLOSE
        if p and (not open_now or self.s["day"] != str(now.date())):
            self.flatten(p, "outside trading hours")
            p = None
        if not open_now:
            return "closed"
        if self.s["day"] != str(now.date()):
            self.begin(now)
        a = self.b.account()
        lost, lost_today = self.s["start_equity"] - a["equity"], 1 - a["equity"] / self.s["day_equity"]
        if lost >= self.x["max_loss_gbp"]:
            if p:
                self.flatten(p, "total loss limit")
            journal.halt(f"The same-day bot has lost {lost:.2f}, past its limit of {self.x['max_loss_gbp']}.")
            return "halted"
        if self.s["done"] or lost_today >= self.x["daily_loss"]:
            if p:
                self.flatten(p, "daily loss limit")
            self.s["done"] = True
            self.save()
            return "done for today"
        slot = (k // s.STEP) * s.STEP
        if slot not in s.SLOTS or slot == self.s["slot"] or k - slot > 5:      # only within five minutes of the half hour, and once
            return "waiting"
        m = self.b.market(self.x["epic"])
        if not m["open"] or not 0 < m["offer"] - m["bid"] < 0.0005 * m["bid"]:
            return "market shut or spread too wide"
        usual, prev, big, day_open = self.context(now)
        want = 0 if usual is None else s.wanted((m["bid"] + m["offer"]) / 2, day_open, prev, usual[s.SLOTS.index(slot)])
        have = 0 if p is None else 1 if p["size"] > 0 else -1
        if want != have:
            if p:
                self.flatten(p, "signal changed")
            if want:
                self.enter(want, m, a, lost, big)
        self.s["slot"] = slot
        self.save()
        self.log("sameday", day=self.s["day"], slot=slot, want=want, price=(m["bid"] + m["offer"]) / 2, equity=a["equity"], usual=None if usual is None else float(usual[s.SLOTS.index(slot)]))
        return "long" if want > 0 else "short" if want < 0 else "flat"

    def context(self, now):
        if self.hist is None or self.hist[0] != str(now.date()):
            o, c = table(self.b.bars(self.x["epic"], now), 30)
            usual, prev, big = history(o, c, now.date())
            day_open = o.get(pd.Timestamp(now.date()), np.nan)
            if usual is None or not np.isfinite(day_open):
                self.log("sameday_problem", note="not enough price history, so no trades")
                return None, None, 0.0, None
            self.hist = (str(now.date()), usual, prev, big, float(day_open))
        return self.hist[1:]

    def enter(self, want, m, a, lost, big):
        v = self.b.value_per_point(m["currency"], a["currency"], m["lot"])
        price = m["offer"] if want > 0 else m["bid"]
        room = self.x["max_loss_gbp"] - max(lost, 0)
        n = s.size(a["equity"], price, v, min(self.x["leverage"] * big, MAX_LEVERAGE), m["step"], m["smallest"], room, self.x["emergency_stop"])   # even a full stop-out stays inside the total limit
        if not n:
            self.log("sameday_problem", note="the smallest trade is too big for this account or the loss limit")
            return
        try:
            deal, level = self.b.open(self.x["epic"], want * n, price * self.x["emergency_stop"])
        except Exception as e:                                   # unsure whether it went through: look, close whatever is there, stop
            left = [p for p in self.b.positions(self.x["epic"])]
            for p in left:
                self.b.close(p["id"])
            journal.halt(f"Order problem on {self.b.name}: {e}. {len(left)} position(s) closed. Check the account by hand.")
            return
        self.s["deal"] = deal
        self.save()
        self.log("sameday_open", day=self.s["day"], size=want * n, level=level, slip=round(want * (level - price), 2), stop=round(price * self.x["emergency_stop"], 1), value_per_point=v)


def live_lock(c):
    """Live trading needs the owner's typed consent for exactly this loss limit and leverage."""
    f, x = config.STATE / "LIVE.json", settings(c)
    k = json.loads(f.read_text(encoding="utf8")) if f.exists() else {}
    if k.get("max_loss_gbp") != x["max_loss_gbp"] or k.get("leverage") != x["leverage"]:
        raise RuntimeError("Live trading is locked. Run 'cfdbot go-live' yourself to unlock it.")


def run_session(c, broker=None, sleep=time.sleep, clock=None):
    """Runs from before the US open until after the close, then ends."""
    x = settings(c)
    if x["mode"] == "off":
        return {"result": "off", "next": "Set mode = \"demo\" under [sameday] in config.toml."}
    if x["mode"] == "live":
        live_lock(c)
    if broker is None:
        from .broker_capital import Capital
        broker = Capital(x["mode"])
    return loop(Session(c.get("sameday", {}), broker, clock), sleep)


def loop(t, sleep=time.sleep):
    errors, last, broker = 0, None, t.b
    while True:
        try:
            last, errors = t.step(), 0
        except Exception as e:
            errors += 1
            if errors <= 5 or errors % 20 == 0:
                t.log("sameday_error", error=f"{type(e).__name__}: {e}"[:300])
            last = f"error: {e}"
            if errors == 5:
                journal.tell(f"The bot has failed five times in a row: {e}. It keeps trying until the US close. Check that MetaTrader is open and logged in, and look at any open trade yourself.")
            if hasattr(broker, "reconnect"):
                broker.reconnect()
        now = t.now()
        k = now.hour * 60 + now.minute - 570
        if (k >= s.CLOSE + 4 or not trading_day(now.date()) or last == "halted") and not t.s["deal"]:
            break
        sleep(20 if k % s.STEP >= s.STEP - 1 or t.s["deal"] else 45)
    if t.s["day"] == str(t.now().date()):
        try:
            equity = t.b.account()["equity"]
        except Exception:
            equity = None
        t.log("sameday_end", day=t.s["day"], equity=equity, errors=errors)
    return {"result": last, "broker": broker.name, "day": t.s["day"]}


def preflight(c):
    """What the demo record shows. 'must' items block live trading, 'know' items do not."""
    r = [x for x in journal.read() if x.get("broker") == "capital-demo"]
    ends = [x for x in r if x["kind"] == "sameday_end"]
    done = [x for x in r if x["kind"] == "sameday_close"]
    opens = [x for x in r if x["kind"] == "sameday_open"]
    clean = {x["day"] for x in ends if not x["errors"]}
    slips = [x["slip"] for x in opens + done if x.get("slip") is not None]
    f = config.STATE / "sameday_demo.json"
    start = json.loads(f.read_text(encoding="utf8")).get("start_equity") if f.exists() else None
    change = round(ends[-1]["equity"] / start - 1, 4) if ends and start else None
    must = {f"{NEEDED_DEMO_DAYS} demo days without errors": [len(clean), len(clean) >= NEEDED_DEMO_DAYS],
            f"{NEEDED_DEMO_TRADES} demo trades opened and closed": [len(done), len(done) >= NEEDED_DEMO_TRADES],
            "typical price slip under 3 points": [round(float(np.mean(slips)), 2) if slips else None, bool(slips) and float(np.mean(slips)) < 3],
            "not halted": [journal.halted() or "ok", not journal.halted()]}
    return {"ready": all(v[1] for v in must.values()), "must": must, "know": {"demo result so far": change, "demo days": len(clean), "days needed before the result means much": 250}}


def go_live(c, ask=input, show=print):
    """Only the owner can do this, at the keyboard. Nothing in the connector calls it."""
    x, p = settings(c), preflight(c)
    for k, (v, ok) in p["must"].items():
        show(("PASS  " if ok else "FAIL  ") + f"{k}: {v}")
    show(f"Demo result so far: {p['know']['demo result so far']}. About 250 days are needed before that says much.")
    if not p["ready"]:
        show("Live stays locked until every line says PASS.")
        return False
    show(f"Live would trade with {x['leverage']}x borrowing and stop for good after losing £{x['max_loss_gbp']:g}. A price gap can lose more than that. In testing about 1 year in 3 lost money.")
    want = f"I can lose £{x['max_loss_gbp']:g}"
    if ask(f"Type exactly: {want}\n> ").strip() != want:
        show("Not unlocked.")
        return False
    config.STATE.mkdir(parents=True, exist_ok=True)
    (config.STATE / "LIVE.json").write_text(json.dumps({"at": journal.now().isoformat(), "max_loss_gbp": x["max_loss_gbp"], "leverage": x["leverage"]}), encoding="utf8")
    show("Unlocked. Now set mode = \"live\" under [sameday] in config.toml.")
    return True
