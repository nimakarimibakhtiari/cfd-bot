import json, sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as N
import numpy as np, pandas as pd, pytest
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1] / "research")]
from fake_mt5 import FakeMT5
from cfdbot import broker_mt5, config, daytrader as dt, funded, journal

DAY, B = "2027-01-06", 15000                                      # a Wednesday


class Clock:
    def __init__(x, t="10:06", day=DAY): x.set(t, day)
    def set(x, t, day=DAY): x.t = datetime.fromisoformat(f"{day} {t}").replace(tzinfo=dt.NY)
    def __call__(x): return x.t


def start(t="10:06", day=DAY, stage="phase1", rules="fundednext-swapfree", move=0.0008, **k):
    size = k.pop("size", B)
    for f in config.STATE.glob("funded_*.json"): f.unlink()
    (config.STATE / "HALT").unlink(missing_ok=True)
    f, c = FakeMT5(balance=float(size), **k), Clock(t, day)
    r = np.random.default_rng(1); ix = pd.date_range("2026-12-01 09:30", "2027-01-15 15:30", freq="30min"); ix = ix[(ix.dayofweek < 5) & (ix.hour * 60 + ix.minute >= 570) & (ix.hour < 16)]
    p = 25000 * np.exp(np.cumsum(r.normal(0, move, len(ix))))
    f.m30, f.clock = pd.DataFrame({"open": np.r_[25000, p[:-1]], "close": p}, ix), c
    for s in f.more: f.more[s][0] = float(f.d1[s][-1])
    x = funded.Funded({"funded": {"rules": rules, "stage": stage, "start_balance": size}}, broker_mt5.MT5(f, c), c)
    f.open_ = f.m30.loc[f"{day} 09:30", "open"]; f.price = f.open_
    return f, c, x


held = lambda f: [p for p in f.pos.values() if p.magic == broker_mt5.HOLD]
fast = lambda f: [p for p in f.pos.values() if p.magic == broker_mt5.MAGIC]


def test_finds_the_markets_and_refuses_real_money():
    f, c, x = start(name="US100.cash"); assert x.x["epic"] == "US100.cash" and x.keep == {"S&P 500": "SPX500", "gold": "XAUUSD"}
    with pytest.raises(broker_mt5.BrokerError, match="Could not find"): start(name="EURGBP")
    with pytest.raises(broker_mt5.BrokerError, match="real-money"): broker_mt5.MT5(FakeMT5(mode=2))


def test_no_trade_risks_anything_near_the_daily_limit():
    f, c, x = start(); f.tick(f.open_ * 1.02); assert x.step() == "long"
    p = fast(f)[0]; risk = (p.price_open - p.sl) * p.volume; assert 0 < risk <= 0.0121 * B and p.volume * p.price_open <= 3.001 * B
    assert x.step() == "waiting" and len(f.orders) == 1           # one decision per half hour


@pytest.mark.parametrize("stage", ["phase1", "phase2", "funded"])
def test_size_is_the_same_in_every_stage_and_all_stops_together_stay_under_three_percent(stage):
    f, c, x = start(stage=stage); f.tick(f.open_ * 1.02); x.step(); v = fast(f)[0].volume
    risk = (fast(f)[0].price_open - fast(f)[0].sl) * v
    c.set("15:55"); x.step(); c.set("15:56"); x.step(); h = held(f); assert len(h) == 2 and not fast(f)
    risk += sum((p.price_open - p.sl) * p.volume * f.q(p.symbol)[2] for p in h); assert risk <= 0.0285 * B
    f0, c0, x0 = start(); f0.tick(f0.open_ * 1.02); x0.step(); assert fast(f0)[0].volume == v


def test_sells_below_then_turns_round_then_flat_at_the_end():
    f, c, x = start(); usual, prev, _, o = x.context(c()); f.tick(min(o, prev) * (1 - usual[0]) * 0.9995); assert x.step() == "short"
    c.set("11:06"); q = fast(f)[0]; q.sl = 1e9; f.tick(max(o, prev) * (1 + usual[2]) * 1.0005); r = x.step(); assert r in ("long", "done for today") and len(fast(f)) == (r == "long")
    c.set("15:55"); assert x.step() == "closed" and not fast(f)


def test_a_crash_costs_what_the_stop_says_and_ends_the_same_day_half():
    f, c, x = start(); f.tick(f.open_ * 1.02); x.step(); f.tick(f.open_ * 0.90); assert not f.pos and f.stopped == 1
    assert 0 < 1 - f.balance / B <= 0.0125
    c.set("11:06"); f.tick(f.open_ * 0.95); assert x.step() == "done for today" and not f.pos


def test_a_gap_through_every_stop_closes_everything():
    f, c, x = start("15:56"); x.step(); x.s.update(day=DAY, day_equity=f.balance, done=False, done_all=False, made=0.0, slot=None); x.step(); c.set("10:06", "2027-01-07"); f.open_ = f.price
    c2 = held(f) or (c.set("15:56"), x.step()); f2, c, x = start(); c.set("10:20"); x.step(); c.set("15:56"); x.step(); assert len(held(f2)) == 2
    c.set("10:20", "2027-01-07"); x.step(); [setattr(p, "sl", 0.01) for p in held(f2)]; f2.more["XAUUSD"][0] *= .7; f2.more["SPX500"][0] *= .7; c.set("10:21", "2027-01-07"); assert x.step() == "done for today" and not f2.pos


def test_holdings_wait_for_a_twenty_day_high_after_a_stop():
    f, c, x = start("10:20"); x.step(); c.set("15:56"); x.step(); p = [q for q in held(f) if q.symbol == "SPX500"][0]; low = p.sl - 5
    f.tick(low, name="SPX500"); assert len(held(f)) == 1
    for d in (7, 8): c.set("10:20", f"2027-01-{d:02d}"); x.step(); c.set("15:56", f"2027-01-{d:02d}"); x.step(); assert [q.symbol for q in held(f)] == ["XAUUSD"]
    f.tick(float(max(f.d1["SPX500"][-19:]) * 1.001), name="SPX500"); c.set("10:20", "2027-01-11"); x.step(); c.set("15:56", "2027-01-11"); x.step(); assert len(held(f)) == 2


def test_live_holding_code_matches_the_research():
    """The same made-up prices through the research function and through the bot, day by day."""
    from swapfree_accounts import hold
    r = np.random.default_rng(7); n = 520; ix = pd.bdate_range("2024-01-01", periods=n); C = pd.DataFrame({"SPX500": 5000 * np.exp(np.cumsum(r.normal(.0004, .010, n))), "XAUUSD": 2500 * np.exp(np.cumsum(r.normal(.0004, .010, n)))}, ix); O, L = C.shift(1).fillna(C), np.minimum(C, C.shift(1).fillna(C)) * .997
    want = hold((C, C, L, O), list(C), .10, .00005)["y"]; f, c, x = start("15:56", size=1_000_000); f.balance = 1e6; f.more["SPX500"][1] = f.more["XAUUSD"][1] = .2
    x.s.update(held=False, done_all=False, made=0.0, day=DAY); got = []
    for i in range(1, n):
        b = f.balance = 1e6 if not f.pos else f.balance; e0 = f.account_info().equity
        for s in C: f.tick(C[s].iloc[i], L[s].iloc[i], name=s); f.d1[s] = C[s].values[max(0, i - 200):i]
        x.look_after_holdings(1e6); got.append((f.account_info().equity - e0) / 1e6)
    g, w = pd.Series(got, ix[1:])[150:], want.reindex(ix[1:])[150:]; assert g.corr(w) > .97 and abs(g.sum() - w.sum()) < .02 and f.stopped >= 3


def test_only_days_with_an_order_count_as_trading_days():
    f, c, x = start("10:20"); x.step(); c.set("15:56"); x.step(); c.set("15:59"); x.step(); assert x.traded() == 1
    c.set("10:20", "2027-01-07"); x.step(); c.set("15:56", "2027-01-07"); x.step(); c.set("15:59", "2027-01-07"); x.step(); assert x.traded() == 1 and len(x.s["days"]) == 2


def test_no_orders_near_big_news_or_late_on_friday():
    for t in ("10:00", "10:03", "10:05", "10:31", "10:35"):
        f, c, x = start(t); f.tick(f.open_ * 1.02); assert x.step() == "waiting" and not f.orders
    f, c, x = start("15:06", "2027-01-08"); f.tick(f.open_ * 1.03); x.step(); assert not f.orders
    f, c, x = start("14:36", "2027-01-08"); f.tick(f.open_ * 1.03); assert x.step() == "long"


def test_closes_everything_the_moment_the_target_is_reached_if_enough_days_are_traded():
    for days, want in ((4, "finished"), (2, "waiting")):
        f, c, x = start("10:20"); x.step(); c.set("15:56"); x.step(); assert len(held(f)) == 2
        x.s["trade_days"] = [f"2026-12-2{d}" for d in range(1, days + 1)] + [DAY]; c.set("10:20", "2027-01-07"); f.balance += .083 * B; r = x.step()
        assert r == want and bool(f.pos) == (want == "waiting") and ("PASSED" in x.s.get("finished", "")) == (want == "finished")
    f, c, x = start("10:20", stage="funded"); x.step(); c.set("15:56"); x.step(); x.s["trade_days"] = list("abcdef"); f.balance += .2 * B; c.set("10:20", "2027-01-07"); x.step(); assert f.pos


def test_payout_closes_everything_waits_then_carries_on_when_the_money_has_gone():
    f, c, x = start("10:20", stage="funded"); x.step(); c.set("15:56"); x.step(); assert len(held(f)) == 2
    x.s["days"] = {"2026-12-10": 50.0}; f.balance += .05 * B; c.set("15:59"); x.step(); x.s["closed_day"] = None; x.finish_day(f.account_info().equity); assert not f.pos and x.s["paused"] == DAY
    c.set("10:06", "2027-01-07"); f.tick(f.price * 1.02); assert x.step() == "waiting for payout" and not f.pos
    f.balance = float(B); c.set("10:20", "2027-01-08"); assert x.step() == "waiting" and x.s["paid_on"] == "2027-01-08" and not x.s["paused"]


def test_a_nearly_lost_account_trades_smaller_then_is_called_spent():
    f, c, x = start(); f.balance = .90 * B + 300; f.tick(f.open_ * 1.02); assert x.step() == "long"
    p = fast(f)[0]; assert p.price_open - p.sl >= 0.0039 * p.price_open and (p.price_open - p.sl) * p.volume <= 0.012 / .028 * .8 * 300 + 1
    f.balance = .90 * B + 60; c.set("15:56"); x.step(); c.set("15:59"); x.step(); assert "SPENT" in x.s["finished"]
    c.set("10:06", "2027-01-07"); assert x.step() == "finished"


def test_best_day_rule_counts_losing_days():
    f, c, x = start(rules="ftmo-1step", size=10000); x.s["days"] = {"a": 600.0, "b": -100.0, "c": 500.0}; assert not x.keep
    assert not x.even(11000) and x.even(11250)


def test_leaves_the_owners_trades_alone_and_halts_on_a_refused_order():
    f, c, x = start(); f.pos[7] = N(ticket=7, symbol="NDX100", volume=1.0, type=0, price_open=f.price, sl=0.0, magic=0)
    with pytest.raises(RuntimeError, match="did not open"): x.step()
    f, c, x = start("10:20"); x.step(); f.pos[8] = N(ticket=8, symbol="XAUUSD", volume=0.05, type=0, price_open=4000.0, sl=0.0, magic=0); c.set("15:56"); x.step(); assert f.pos[8].volume == .05 and f.pos[8].sl == 0.0 and len(held(f)) == 2
    f, c, x = start(); f.tick(f.open_ * 1.02); f.reject = True; x.step(); assert journal.halted() and not f.pos
    (config.STATE / "HALT").unlink(missing_ok=True)


def test_halt_closes_the_holdings_too():
    f, c, x = start("10:20"); x.step(); c.set("15:56"); x.step(); assert len(held(f)) == 2
    (config.STATE / "HALT").write_text("by hand"); x.step(); assert not f.pos; (config.STATE / "HALT").unlink()


def test_old_prices_wide_spread_and_switched_off_trading():
    f, c, x = start(); f.stale = True; assert "old prices" in x.step()
    f, c, x = start(spread=40.0); assert "spread" in x.step()
    f, c, x = start(); f.algo = False
    with pytest.raises(RuntimeError, match="Algo Trading"): x.step()
    f, c, x = start(); f.balance = 50000.0
    with pytest.raises(RuntimeError, match="does not fit"): x.step()


def test_a_restart_carries_on_with_the_same_position():
    f, c, x = start(); f.tick(f.open_ * 1.02); x.step(); y = funded.Funded({"funded": {}}, broker_mt5.MT5(f, c), c)
    assert y.s["deal"] == x.s["deal"] and y.step() == "waiting" and len(f.pos) == 1


def test_whole_day_runs_and_leaves_only_the_holdings():
    f, c, x = start("09:20"); ts = iter(pd.date_range(f"{DAY} 09:20", f"{DAY} 16:10", freq="1min")); r = np.random.default_rng(4)
    def sleep(_): c.t = next(ts).to_pydatetime().replace(tzinfo=dt.NY); f.tick(f.price * (1 + r.normal(.00005, .0006)))
    out = funded.run({"funded": {}}, broker=broker_mt5.MT5(f, c), clock=c, sleep=sleep); assert out["result"] == "closed" and not fast(f) and len(held(f)) == 2 and all(p.sl > 0 for p in f.pos.values())
    assert DAY in json.loads(next(config.STATE.glob("funded_*.json")).read_text())["days"]


def test_check_never_trades_and_pretend_scores():
    f, c, x = start(); q = funded.check({"funded": {}}, broker_mt5.MT5(f, c)); assert q["ready"] and not f.orders and set(q["position_as_multiple_of_account"]) == {"NDX100", "SPX500", "XAUUSD"}
    d = {f"2027-02-{i:02d}": {"points": 300.0, "trades": 2, "worst": -20.0, "price": 25000.0, "size": 1.0} for i in range(1, 29)}
    p = funded.pretend(d); assert "passed_phase1" in p and p["lost_tests"] == 0
    d = {f"{y}-{i:03d}": {"points": -400.0, "trades": 2, "worst": -450.0, "price": 25000.0, "size": 1.0} for y in (1, 2) for i in range(60)}; assert funded.pretend(d)["account_now"] < .93 * B


def test_server_clock_is_told_apart_from_new_york_time():
    f, c, x = start(); b = x.b.bars("NDX100", c()); assert str(b.index[-1]) == f"{DAY} 10:00:00"


def test_tells_the_owner_about_payouts_spent_accounts_and_repeated_faults(monkeypatch):
    said = []; monkeypatch.setattr(journal, "tell", said.append)
    f, c, x = start("10:20", stage="funded"); x.step(); x.s["days"] = {"2026-12-10": 50.0}; f.balance += .05 * B; x.finish_day(f.account_info().equity); assert "payout" in said[-1]
    f, c, x = start("10:20"); x.step(); f.balance = .90 * B + 60; x.finish_day(f.balance); assert "SPENT" in said[-1]
    f, c, x = start(); f.algo = False; n = iter(range(20)); ticks = lambda _: c.set(f"10:{10 + next(n)}"); out = dt.loop(x, ticks); assert "five times" in said[-1] and "error" in out["result"]


def test_closed_losses_count_even_when_open_gains_hide_them():
    f, c, x = start("10:20"); x.step(); c.set("15:56"); x.step(); assert len(held(f)) == 2
    for p in held(f): p.price_open *= .8                          # a big open gain, and closed losses nearly as big
    gain = f.account_info().equity - f.balance; f.balance = .905 * B; x.s["days"] = {"2027-01-05": 1.0}; c.set("10:06", "2027-01-07"); f.tick(f.open_ * 1.03); assert x.step() in ("long", "flat")      # no crash
    for p in fast(f): assert (p.price_open - p.sl) * p.volume <= .012 / .028 * .8 * .005 * B + 1
    c.set("15:55", "2027-01-07"); x.step(); c.set("15:56", "2027-01-07"); x.step(); a = f.account_info(); assert a.balance > .905 * B + .9 * gain and len(held(f)) == 2 and "finished" not in x.s


def test_an_account_can_start_only_at_the_right_size_but_may_drift_later():
    f, c, x = start(); f.balance = 1.6 * B; x.s["days"] = {"2027-01-05": 1.0}; x.step()
