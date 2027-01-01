import json
from datetime import datetime, timedelta
import numpy as np, pandas as pd, pytest
from cfdbot import config, daytrader as dt, journal, sameday as s
from cfdbot.broker_capital import Capital, HOSTS

DAY = "2027-01-06"                                                # a Wednesday


class Reply:
    def __init__(x, body, code=200, headers=None): x.body, x.status_code, x.headers = body, code, headers or {}
    def json(x): return x.body


class FakeCapital:
    """Keeps an account the way Capital.com does: trades fill at bid or offer, each gets a stop, and balance leaves out open profit."""
    def __init__(x, balance=1000.0, move=0.0008):
        x.price, x.cash, x.pos, x.n, x.orders, x.calls, x.fail, x.shut, x.expired = 25000.0, balance, {}, 0, [], [], None, False, False
        r = np.random.default_rng(1); ix = pd.date_range("2026-12-01 09:30", f"{DAY} 15:30", freq="30min"); ix = ix[(ix.dayofweek < 5) & (ix.hour * 60 + ix.minute >= 570) & (ix.hour < 16)]
        p = 25000 * np.exp(np.cumsum(r.normal(0, move, len(ix)))); x.hist = pd.DataFrame({"o": np.r_[25000, p[:-1]], "c": p}, ix)
    def bid(x): return x.price - 0.9
    def offer(x): return x.price + 0.9
    def post(x, url, json=None, headers=None, **k):
        x.host = url.split("/api")[0]; x.key = headers["X-CAP-API-KEY"]; x.expired = False
        return Reply({}, 200, {"CST": "c", "X-SECURITY-TOKEN": "t"})
    def pnl(x, p): return p["size"] * ((x.bid() if p["size"] > 0 else x.offer()) - p["level"]) / 1.25
    def request(x, verb, url, json=None, params=None, headers=None, **k):
        p = url.split("/api/v1")[1]; x.calls.append((verb, p))
        if x.expired: return Reply({"errorCode": "error.invalid.session.token"}, 401)
        if x.fail and x.fail(verb, p): return Reply({"errorCode": "boom"}, 500)
        if p == "/accounts": return Reply({"accounts": [{"preferred": True, "currency": "GBP", "balance": {"balance": x.cash, "profitLoss": sum(map(x.pnl, x.pos.values()))}}]})
        if p == "/markets/GBPUSD": return Reply(x.mk(1.2499, 1.2501, "USD"))
        if p == "/markets/US100": return Reply(x.mk(x.bid(), x.offer(), "USD"))
        if p == "/prices/US100":
            a, b = pd.Timestamp(params["from"]), pd.Timestamp(params["to"]); u = x.hist.index.tz_localize("America/New_York").tz_convert("UTC").tz_localize(None); q = x.hist[(u >= a) & (u <= b)]; u = u[(u >= a) & (u <= b)]
            assert len(q) <= 1000
            side = lambda v: {"bid": v - 1, "ask": v + 1}
            return Reply({"prices": [{"snapshotTimeUTC": t.isoformat(), "openPrice": side(o), "closePrice": side(c)} for t, o, c in zip(u, q.o, q.c)]})
        if p == "/positions" and verb == "GET": return Reply({"positions": [{"market": {"epic": v["epic"]}, "position": {"dealId": i, "direction": "BUY" if v["size"] > 0 else "SELL", "size": abs(v["size"]), "level": v["level"]}} for i, v in x.pos.items()]})
        if p == "/positions" and verb == "POST":
            x.orders.append(json); x.n += 1; i = f"D{x.n}"; up = json["direction"] == "BUY"; lv = x.offer() if up else x.bid()
            assert json["stopDistance"] > 0 and abs(json["size"] / 0.001 - round(json["size"] / 0.001)) < 1e-6
            x.pos[i] = {"epic": json["epic"], "size": json["size"] if up else -json["size"], "level": lv, "stop": lv - json["stopDistance"] * (1 if up else -1)}
            return Reply({"dealReference": "o_" + i})
        if verb == "DELETE":
            i = p.rsplit("/", 1)[1]; v = x.pos.pop(i); x.cash += x.pnl(v); x.last = x.bid() if v["size"] > 0 else x.offer(); return Reply({"dealReference": "p_" + i})
        if p.startswith("/confirms/o_"): i = p[12:]; return Reply({"dealStatus": "ACCEPTED", "dealId": "P" + i, "affectedDeals": [{"dealId": i, "status": "OPENED"}], "level": x.pos[i]["level"]})
        if p.startswith("/confirms/p_"): return Reply({"dealStatus": "ACCEPTED", "dealId": p[12:], "level": x.last})
        raise AssertionError((verb, p))
    def mk(x, b, o, cur): return {"instrument": {"currency": cur, "lotSize": 1}, "dealingRules": {"minDealSize": {"value": 0.001}, "minSizeIncrement": {"value": 0.001}}, "snapshot": {"bid": b, "offer": o, "marketStatus": "CLOSED" if x.shut else "TRADEABLE"}}
    def move(x, to):
        x.price = to
        for i, v in list(x.pos.items()):
            if (x.bid() <= v["stop"]) if v["size"] > 0 else (x.offer() >= v["stop"]): v = x.pos.pop(i); x.cash += x.pnl(v)


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for e in ("DEMO", "LIVE"):
        for k in ("API_KEY", "EMAIL", "API_PASSWORD"): monkeypatch.setenv(f"CAPITAL_{e}_{k}", f"{e}-{k}")


class Clock:
    def __init__(x, t="10:00", day=DAY): x.set(t, day)
    def set(x, t, day=DAY): x.t = datetime.fromisoformat(f"{day} {t}").replace(tzinfo=dt.NY)
    def __call__(x): return x.t


def start(f=None, t="10:00", **cfg):
    (config.STATE / "sameday_demo.json").unlink(missing_ok=True)
    f, c = f or FakeCapital(), Clock(t); x = dt.Session({"mode": "demo", **cfg}, Capital("demo", f, pause=0), c)
    return f, c, x


def levels(f):
    d = f.hist[:f"{DAY} 09:30"]; return f.hist.loc[f"{DAY} 09:30", "o"], f.hist.c[:"2027-01-05"].iloc[-1]


def test_signal_lines_and_bad_numbers():
    assert s.wanted(102, 100, 100, .01) == 1 and s.wanted(98, 100, 100, .01) == -1 and s.wanted(100.5, 100, 100, .01) == 0
    assert s.wanted(101.5, 100, 101, .01) == 0                    # yesterday closed higher, so the upper line is higher
    for bad in (None, float("nan"), 0, -5, 200): assert s.wanted(bad, 100, 100, .01) == 0
    assert s.usual(np.ones((13, 12))) is None and s.usual(np.full((20, 12), .01)) == pytest.approx(.01)


def test_trades_smaller_in_wild_markets():
    c = lambda sd: 100 * np.cumprod(1 + sd * np.array([1, -1] * 10)); assert s.calm(c(.0107)) == pytest.approx(.97, abs=.05) and s.calm(c(.0214)) == pytest.approx(.5, abs=.03) and s.calm(c(.001)) == 2
    assert s.calm(c(.01)[:10]) == 0 and s.calm([100] * 20) == 0


def test_size_rounds_down_and_respects_the_loss_left():
    assert s.size(1000, 25000, .8, 1, .001, .001) == .05
    assert s.size(1000, 25000, .8, 1, .001, .001, risk_left=17.5, stop=.035) == .025
    assert s.size(10, 25000, .8, 1, .001, .001) == 0 and s.size(1000, 25000, .8, 1, .001, .001, risk_left=-5, stop=.035) == 0


def test_a_whole_day_opens_flips_and_ends_flat():
    f, c, x = start(daily_loss=.1); o, prev = levels(f)
    f.move(max(o, prev) * 1.012); assert x.step() == "long"
    assert len(f.pos) == 1 and f.orders[0]["direction"] == "BUY" and f.orders[0]["epic"] == "US100"
    assert f.orders[0]["size"] * f.price * .8 <= 2000             # these quiet test days double the size at most
    assert x.step() == "waiting" and len(f.orders) == 1           # the same half hour is only traded once
    c.set("10:31"); f.move(min(o, prev) * .988); assert x.step() == "short" and [v["size"] < 0 for v in f.pos.values()] == [True]
    c.set("11:00"); f.move((o + prev) / 2); assert x.step() == "flat" and not f.pos
    c.set("11:30"); f.move(max(o, prev) * 1.012); assert x.step() == "long"
    c.set("15:56"); x.step(); assert not f.pos
    assert {r["kind"] for r in journal.read()} >= {"sameday_open", "sameday_close", "sameday"}


def test_never_holds_overnight_even_after_a_crash():
    f, c, x = start(); o, prev = levels(f); f.move(max(o, prev) * 1.03); x.step(); assert f.pos
    for when, day in (("16:30", DAY), ("08:00", "2027-01-07"), ("10:00", "2027-01-18")):
        g, k, y = f, Clock(when, day), None
        y = dt.Session({"mode": "demo"}, Capital("demo", f, pause=0), k); assert y.step() == "closed" and not f.pos
        c.set("10:01"); x.s.update(slot=None, deal=None, day=DAY); f.move(max(o, prev) * 1.03); x.step()


def test_daily_and_total_loss_limits():
    f, c, x = start(leverage=3, max_loss_gbp=500); o, prev = levels(f); f.move(max(o, prev) * 1.03); x.step(); f.move(f.price * .985); c.set("10:05")
    assert x.step() == "done for today" and not f.pos and not journal.halted()
    c.set("10:30"); f.move(max(o, prev) * 1.03); assert x.step() == "done for today" and not f.pos
    f.cash = 400; c.set("10:00", "2027-01-07"); assert x.step() == "halted" and journal.halted()


def test_a_full_stop_out_cannot_pass_the_total_limit():
    f, c, x = start(max_loss_gbp=20); o, prev = levels(f); f.move(max(o, prev) * 1.03); x.step(); f.move(f.price * .9649)
    assert not f.pos and 1000 - f.cash <= 20 + 1.5                # the spread can add a little, a gap could add more
    c.set("10:30"); assert x.step() in ("done for today", "halted") and not f.pos


def test_stopped_out_means_no_more_trades_that_day():
    f, c, x = start(max_loss_gbp=500); o, prev = levels(f); f.move(max(o, prev) * 1.03); x.step(); f.move(f.price * .96); assert not f.pos
    c.set("10:30"); f.move(max(o, prev) * 1.03); assert x.step() == "done for today" and len(f.orders) == 1
    c.set("10:00", "2027-01-07"); x.step(); assert x.s["done"] is False


def test_will_not_touch_or_trade_around_your_own_position():
    f, c, x = start(); f.pos["MINE"] = {"epic": "US100", "size": 1.0, "level": 25000, "stop": 0}
    with pytest.raises(RuntimeError): x.step()
    assert "MINE" in f.pos and not f.orders
    f.pos["MINE"]["epic"] = "GOLD"; x.step(); assert "MINE" in f.pos


def test_unsure_order_closes_up_and_halts():
    f, c, x = start(); o, prev = levels(f); f.move(max(o, prev) * 1.03); f.fail = lambda v, p: p.startswith("/confirms/o_")
    x.step(); assert journal.halted() and not f.pos and len(f.orders) == 1


def test_expired_login_wide_spread_and_closed_market():
    f, c, x = start(); f.expired = True; x.step(); assert not f.expired
    f, c, x = start(); f.shut = True; assert "shut" in x.step() and not f.orders
    f, c, x = start(); f.bid, f.offer = lambda: 24900, lambda: 25100; assert "wide" in x.step()


def test_late_start_does_not_trade_an_old_signal():
    f, c, x = start(t="10:12"); o, prev = levels(f); f.move(max(o, prev) * 1.03); assert x.step() == "waiting" and not f.orders


def test_live_is_locked_until_the_owner_types_it():
    c = {"sameday": {"mode": "live"}}
    with pytest.raises(RuntimeError, match="locked"): dt.run_session(c, broker=None)
    assert dt.go_live(c, ask=lambda q: "I can lose £50", show=lambda t: None) is False      # no demo record yet
    for i in range(10):
        d = str((datetime(2027, 1, 4) + timedelta(days=i)).date()); journal.write("sameday_open", broker="capital-demo", day=d, slip=.5); journal.write("sameday_close", broker="capital-demo", day=d, slip=.4); journal.write("sameday_end", broker="capital-demo", day=d, equity=1000, errors=0)
    assert dt.go_live(c, ask=lambda q: "yes", show=lambda t: None) is False
    with pytest.raises(RuntimeError): dt.live_lock(c)
    assert dt.go_live(c, ask=lambda q: "I can lose £50", show=lambda t: None) is True; dt.live_lock(c)
    with pytest.raises(RuntimeError): dt.live_lock({"sameday": {"mode": "live", "max_loss_gbp": 500}})       # a bigger limit needs typing again
    with pytest.raises(RuntimeError): dt.live_lock({"sameday": {"mode": "live", "leverage": 3}})


def test_demo_never_reaches_the_live_server():
    f = FakeCapital(); Capital("demo", f, pause=0); assert f.host == HOSTS["demo"] and f.key == "DEMO-API_KEY"
    with pytest.raises(RuntimeError): dt.settings({"sameday": {"mode": "real"}})
    with pytest.raises(RuntimeError): dt.settings({"sameday": {"leverage": 10}})


def test_full_session_loop_runs_and_finishes():
    f, c = FakeCapital(), Clock("09:20"); o, prev = levels(f); r = np.random.default_rng(3); f.move(o)
    def sleep(n): c.t += timedelta(seconds=n * 3); f.move(f.price * float(np.exp(r.normal(0, .0006))))
    out = dt.run_session({"sameday": {"mode": "demo"}}, Capital("demo", f, pause=0), sleep, c)
    assert out["day"] == DAY and not f.pos and journal.read("sameday_end")[-1]["errors"] == 0


def test_pretend_money_matches_the_rules_and_tracks_lucid():
    f = FakeCapital(move=.003); five = f.hist.rename(columns={"o": "open", "c": "close"}).resample("5min").ffill(); five = five[(five.index.hour * 60 + five.index.minute >= 570) & (five.index.hour < 16)]
    o, c = dt.table(five, 5); got = [dt.replay(o, c, str(d.date())) for d in c.index]; assert got[0] is None and any(x and x["trades"] for x in got)
    up = {f"d{i}": {"points": 300, "trades": 2, "worst": 0, "price": 25000, "size": 1} for i in range(9)}; r = dt.lucid(up); assert r["result"] == "passed" and r["on"] == "d5"
    assert dt.lucid({"a": {"points": 50, "trades": 2, "worst": -1100, "price": 25000, "size": 1}})["result"] == "failed"
    assert dt.lucid({"a": {"points": 2000, "trades": 2, "worst": 0, "price": 25000, "size": 1}})["result"] == "still going"     # one big day breaks the 40% rule
