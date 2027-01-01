import json, sys
from datetime import datetime
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).parent))
from fake_mt5 import FakeMT5
from cfdbot import broker_mt5, config, daytrader as dt, funded, journal

DAY = "2027-01-06"                                                # a Wednesday


class Clock:
    def __init__(x, t="10:06", day=DAY): x.set(t, day)
    def set(x, t, day=DAY): x.t = datetime.fromisoformat(f"{day} {t}").replace(tzinfo=dt.NY)
    def __call__(x): return x.t


def start(t="10:06", day=DAY, stage="phase1", rules="fundednext-2step", move=0.0008, **k):
    size = k.pop("size", 6000)
    for f in config.STATE.glob("funded_*.json"): f.unlink()
    (config.STATE / "HALT").unlink(missing_ok=True)
    f, c = FakeMT5(balance=float(size), **k), Clock(t, day)
    r = np.random.default_rng(1); ix = pd.date_range("2026-12-01 09:30", "2027-01-15 15:30", freq="30min"); ix = ix[(ix.dayofweek < 5) & (ix.hour * 60 + ix.minute >= 570) & (ix.hour < 16)]
    p = 25000 * np.exp(np.cumsum(r.normal(0, move, len(ix))))
    f.m30, f.clock = pd.DataFrame({"open": np.r_[25000, p[:-1]], "close": p}, ix), c
    x = funded.Funded({"funded": {"rules": rules, "stage": stage, "start_balance": size}}, broker_mt5.MT5(f, c), c)
    f.open_ = f.m30.loc[f"{day} 09:30", "open"]; f.price = f.open_
    return f, c, x


def test_finds_the_nasdaq_and_refuses_real_money():
    f, c, x = start(name="US100.cash"); assert x.x["epic"] == "US100.cash"
    with pytest.raises(broker_mt5.BrokerError, match="Could not find"): start(name="XAUUSD")
    with pytest.raises(broker_mt5.BrokerError, match="real-money"): broker_mt5.MT5(FakeMT5(mode=2))


def test_buys_above_the_line_with_a_stop_inside_the_daily_limit():
    f, c, x = start(); f.tick(f.open_ * 1.02)
    assert x.step() == "long" and len(f.pos) == 1
    p = list(f.pos.values())[0]; at_risk = (p.price_open - p.sl) * p.volume
    assert p.magic == broker_mt5.MAGIC and 0 < at_risk <= 0.04 * 6000 + 1 and p.volume * p.price_open <= 5.001 * 6000
    assert x.step() == "waiting" and len(f.orders) == 1             # one decision per half hour


def test_sells_below_then_turns_round_then_flat_at_the_end():
    f, c, x = start(); usual, prev, _, o = x.context(c()); f.tick(min(o, prev) * (1 - usual[0]) * 0.9995); assert x.step() == "short"
    c.set("11:06"); f.tick(max(o, prev) * (1 + usual[2]) * 1.0005); assert x.step() == "long" and len(f.pos) == 1
    c.set("15:55"); assert x.step() == "closed" and not f.pos
    assert x.s["closed_day"] == DAY and DAY in x.s["days"]


@pytest.mark.parametrize("stage,most", [("phase1", .04), ("phase2", .04), ("funded", .024)])
def test_a_crash_costs_less_than_the_firms_limit_and_ends_the_day(stage, most):
    f, c, x = start(stage=stage); f.tick(f.open_ * 1.02); assert x.step() == "long"
    f.tick(f.open_ * 0.90); assert not f.pos and f.stopped == 1     # the stop at the broker does the work, even if this computer is off
    assert 0 < 1 - f.balance / 6000 <= most + .0005
    c.set("11:06"); f.tick(f.open_ * 0.95); assert x.step() == "done for today" and not f.pos


def test_near_the_ten_percent_line_it_risks_only_part_of_what_is_left():
    f, c, x = start(); f.balance = 6000 * 0.915; f.tick(f.open_ * 1.02); x.step()
    at_risk = sum((p.price_open - p.sl) * p.volume for p in f.pos.values()); assert at_risk <= 0.8 * 0.015 * 6000 + 1


def test_no_orders_near_big_news_or_late_on_friday():
    for t in ("10:00", "10:03", "10:05", "10:31", "10:35"):
        f, c, x = start(t); f.tick(f.open_ * 1.02); assert x.step() == "waiting" and not f.orders
    f, c, x = start("15:06", "2027-01-08"); f.tick(f.open_ * 1.03); x.step(); assert not f.orders
    f, c, x = start("14:36", "2027-01-08"); f.tick(f.open_ * 1.03); assert x.step() == "long"


def test_stops_for_good_when_the_target_is_reached_but_only_after_enough_days():
    f, c, x = start("15:56"); x.s.update(day=DAY, day_equity=6400.0, days={f"2027-01-0{d}": 10.0 for d in (1, 2)}); f.balance = 6500.0
    assert x.step() == "closed" and "finished" not in x.s           # 8% reached, three days traded, five needed
    f, c, x = start("15:56"); x.s.update(day=DAY, day_equity=6400.0, days={f"2026-12-2{d}": 10.0 for d in (1, 2, 3, 4)}); f.balance = 6500.0
    x.step(); assert "PASSED" in x.s["finished"]
    c.set("10:06", "2027-01-07"); f.tick(f.open_ * 1.03); assert x.step() == "finished" and not f.orders


def test_closes_the_moment_the_target_is_reached_if_enough_days_are_traded():
    for days, want in ((4, "finished"), (2, "waiting")):
        f, c, x = start(); f.balance = 6400.0; x.s["days"] = {f"2026-12-2{d}": 100.0 for d in range(1, days + 1)}; f.tick(f.open_ * 1.02); assert x.step() == "long"
        c.set("10:20"); f.tick(f.price * 1.009); assert f.account_info().equity > 6000 * 1.081 and x.step() == want
        assert bool(f.pos) == (want == "waiting") and ("PASSED" in x.s.get("finished", "")) == (want == "finished")
        if want == "finished": c.set("11:06"); assert x.step() == "finished" and not f.pos and f.balance >= 6480
    f, c, x = start(stage="funded"); f.balance = 6600.0; x.s["days"] = {f"2026-12-2{d}": 150.0 for d in range(1, 6)}; f.tick(f.open_ * 1.02); x.step(); c.set("10:20"); f.tick(f.price * 1.009); assert x.step() == "waiting" and f.pos


def test_a_nearly_lost_account_trades_smaller_then_is_called_spent():
    f, c, x = start(); f.balance = 5400 + 45.0; f.tick(f.open_ * 1.02); assert x.step() == "long"
    p = list(f.pos.values())[0]; assert p.price_open - p.sl >= 0.0039 * p.price_open and (p.price_open - p.sl) * p.volume <= 0.8 * 45 + 1
    f.tick(f.open_ * 0.99); assert not f.pos and f.balance > 5400
    c.set("15:56"); x.step(); assert "SPENT" in x.s["finished"]
    c.set("10:06", "2027-01-07"); assert x.step() == "finished" and len(f.orders) == 1


def test_says_when_a_payout_can_be_asked_for():
    f, c, x = start("15:56", stage="funded"); x.s.update(day=DAY, day_equity=6150.0, days={"2026-12-10": 50.0}); f.balance = 6200.0; x.step()
    assert "payout" in (config.STATE / "journal.jsonl").read_text().splitlines()[-1]


def test_best_day_rule_counts_losing_days():
    f, c, x = start(rules="ftmo-1step", size=10000); x.s["days"] = {"a": 600.0, "b": -100.0, "c": 500.0}
    assert not x.even(11000) and x.even(11250)


def test_leaves_the_owners_trades_alone_and_halts_on_a_refused_order():
    from types import SimpleNamespace as N
    f, c, x = start(); f.pos[7] = N(ticket=7, symbol="NDX100", volume=1.0, type=0, price_open=f.price, sl=0.0, magic=0)
    with pytest.raises(RuntimeError, match="did not open"): x.step()
    f, c, x = start(); f.tick(f.open_ * 1.02); f.reject = True; x.step(); assert journal.halted() and not f.pos
    (config.STATE / "HALT").unlink(missing_ok=True)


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


def test_whole_day_runs_and_ends_flat():
    f, c, x = start("09:20"); ts = iter(pd.date_range(f"{DAY} 09:20", f"{DAY} 16:10", freq="1min")); r = np.random.default_rng(4)
    def sleep(_): c.t = next(ts).to_pydatetime().replace(tzinfo=dt.NY); f.tick(f.price * (1 + r.normal(.00005, .0006)))
    out = funded.run({"funded": {}}, broker=broker_mt5.MT5(f, c), clock=c, sleep=sleep); assert not f.pos and out["result"] in ("closed", "finished")


def test_check_never_trades_and_pretend_scores():
    f, c, x = start(); q = funded.check({"funded": {}}, broker_mt5.MT5(f, c)); assert q["ready"] and not f.orders and q["lots_next_trade"] > 0
    d = {f"2027-02-{i:02d}": {"points": 300.0, "trades": 2, "worst": -20.0, "price": 25000.0, "size": 1.0} for i in range(1, 29)}
    p = funded.pretend(d); assert "passed_phase1" in p and "passed_phase2" in p and p["lost_tests"] == 0
    d = {k: {**v, "points": -400.0, "worst": -450.0} for k, v in d.items()}; assert funded.pretend(d)["lost_tests"] >= 1


def test_server_clock_is_told_apart_from_new_york_time():
    f, c, x = start(); b = x.b.bars("NDX100", c()); assert str(b.index[-1]) == f"{DAY} 10:00:00"
