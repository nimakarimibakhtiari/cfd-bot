"""What the funded bot does when MetaTrader, the firm or the computer lets it down."""
import json
import pandas as pd, pytest
from cfdbot import broker_mt5, config, daytrader as dt, funded, journal
from test_funded import B, DAY, Clock, fast, held, start


@pytest.fixture(autouse=True)
def said(monkeypatch):
    out = []; monkeypatch.setattr(journal, "tell", out.append); return out


def up(t="10:06", **k):
    f, c, x = start(t, **k); f.tick(f.open_ * 1.02); return f, c, x


def holding():
    f, c, x = start("10:20"); x.step(); c.set("15:56"); x.step(); assert len(held(f)) == 2; return f, c, x


def again(f, c): return funded.Funded({"funded": {}}, broker_mt5.MT5(f, c), c)


def test_a_refused_order_is_tried_again_a_minute_later():
    f, c, x = up(); f.refuse = 1; x.step(); assert not f.pos and not journal.halted()
    c.set("10:07"); assert x.step() == "long" and len(fast(f)) == 1


def test_orders_refused_all_day_leave_the_holdings_alone_and_tell_the_owner_once(said):
    f, c, x = holding(); c.set("10:06", "2027-01-07"); f.tick(f.open_ * 1.03); f.reject = True
    for t in ("10:06", "10:07", "10:08", "10:36", "10:37"): c.set(t, "2027-01-07"); x.step()
    assert not journal.halted() and len(held(f)) == 2 and sum("refused" in t for t in said) == 1


def test_an_order_that_went_through_but_was_reported_as_failed_is_kept():
    f, c, x = up(); f.silent = 1; assert x.step() == "long"; assert not journal.halted() and len(fast(f)) == 1 and x.s["deal"] == str(fast(f)[0].ticket)


def test_a_partly_filled_order_is_kept():
    f, c, x = up(); f.part = .5; assert x.step() == "long" and len(fast(f)) == 1 and not journal.halted()


def test_a_position_opened_just_before_a_power_cut_is_recognised():
    f, c, x = up(); x.step(); x.s["deal"] = None; x.save()       # the order went through, the note of it did not
    y = again(f, c); y.step(); assert y.s["deal"] == str(fast(f)[0].ticket) and len(fast(f)) == 1


def test_a_close_that_went_through_but_was_reported_as_failed_counts_as_closed():
    f, c, x = up(); x.step(); c.set("15:55"); f.silent = 1; x.step(); assert not fast(f) and x.s["deal"] is None and x.s["made"] != 0


def test_reconnects_after_metatrader_restarts():
    f, c, x = up(); f.lost = True; ts = iter(["10:07", "10:08", "16:10"]); dt.loop(x, lambda _: c.set(next(ts))); assert not f.lost and len([o for o in f.orders if o["symbol"] == "NDX100"]) >= 1


def test_half_an_hour_without_a_connection_does_not_end_the_day():
    f, c, x = start("10:20"); ts = iter(pd.date_range(f"{DAY} 10:20", f"{DAY} 16:10", freq="1min"))
    def sleep(_): t = next(ts); c.t = t.to_pydatetime().replace(tzinfo=dt.NY); f.down = t.hour == 11
    dt.loop(x, sleep); assert len(held(f)) == 2                   # still there to buy at 15:56


def test_a_holding_order_refused_once_is_tried_again_before_the_close():
    f, c, x = start("10:20"); x.step(); f.refuse = 1; c.set("15:56"); x.step(); c.set("15:57"); x.step(); assert len(held(f)) == 2


def test_a_holding_reported_as_failed_is_not_bought_twice_and_its_stop_is_remembered():
    f, c, x = start("10:20"); x.step(); f.silent = 1; c.set("15:56"); x.step(); c.set("15:57"); x.step()
    assert len(held(f)) == 2 and all(p.sl > 0 for p in held(f)) and all(m["in"] for m in x.s["hold"].values())


def test_a_damaged_notes_file_falls_back_to_the_copy_before_it():
    f, c, x = up(); x.step(); c.set("10:36"); x.step(); x.f.write_text("\0\0\0"); y = again(f, c); assert y.s["day"] == DAY and y.s["trade_days"] == [DAY]


def test_tells_the_owner_when_a_whole_day_passed_without_a_price(said):
    f, c, x = start("10:06"); f.stale = True
    for t in ("10:06", "12:06", "15:36", "16:05"): c.set(t); x.step()
    assert any("could not decide" in t for t in said)


def test_tells_the_owner_about_days_it_did_not_run(said):
    f, c, x = start("10:20"); x.step(); c.set("10:20", "2027-01-12"); x.step(); assert any("3 trading days" in t for t in said)      # 7, 8 and 11 January


def test_two_positions_of_its_own_are_cut_back_to_none():
    f, c, x = up(); x.step(); p = fast(f)[0]; q = type(p)(**{**vars(p), "ticket": 999}); f.pos[999] = q; c.set("10:20"); x.step(); assert not fast(f)


def test_a_position_without_a_stop_is_closed():
    f, c, x = up(); x.step(); fast(f)[0].sl = 0.0; c.set("10:20"); x.step(); assert not fast(f) and x.s["done"]


def test_tells_the_owner_once_a_day_when_metatrader_cannot_be_reached(said, monkeypatch):
    def gone(*a): raise broker_mt5.BrokerError("Could not reach MetaTrader 5")
    monkeypatch.setattr(broker_mt5, "MT5", gone)
    for _ in range(3):
        with pytest.raises(broker_mt5.BrokerError): funded.run({"funded": {}})
    assert len(said) == 1 and "Could not reach" in said[0]


def test_tells_the_owner_when_its_own_position_had_no_stop(said):
    f, c, x = up(); x.step(); fast(f)[0].sl = 0.0; c.set("10:20"); x.step(); assert any("closed" in t for t in said)


def test_notices_when_metatraders_own_algo_button_is_off():
    f, c, x = up(); f.button = False; assert not x.b.account()["can_trade"]
    with pytest.raises(RuntimeError, match="Algo Trading"): x.step()
    assert not f.pos


def test_waits_a_moment_for_the_first_price_of_a_market(monkeypatch):
    monkeypatch.setattr(broker_mt5, "PAUSE", 0); f, c, x = up(); f.loading = 3; assert x.b.market("NDX100")["bid"] > 0


def test_says_so_when_no_price_ever_comes(monkeypatch):
    monkeypatch.setattr(broker_mt5, "PAUSE", 0); f, c, x = up(); f.loading = 999
    with pytest.raises(broker_mt5.BrokerError, match="price"): x.b.market("NDX100")
