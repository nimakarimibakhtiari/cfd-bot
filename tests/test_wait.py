"""The bot decides 6 minutes past the half hour and trades 3 minutes later, because the price that sets off a signal is often a brief spike."""
import pytest
from cfdbot import broker_mt5, daytrader as dt, funded, journal
from test_funded import B, DAY, fast, start


@pytest.fixture(autouse=True)
def three(monkeypatch): monkeypatch.setattr(funded, "WAIT", 3)


def go(f, c, x, *times):
    for t in times: c.set(t); out = x.step()
    return out


def edge(x, c, slot):
    """The price at which the signal starts, so a test can step just in and out without touching the stop."""
    usual, prev, _, open_ = x.context(c()); return max(open_, prev) * (1 + usual[funded.s.SLOTS.index(slot)])


def test_trades_three_minutes_after_the_signal_and_not_before():
    f, c, x = start(); f.tick(f.open_ * 1.02); go(f, c, x, "10:06", "10:07", "10:08"); assert not f.pos
    assert go(f, c, x, "10:09") == "long" and len(fast(f)) == 1


def test_trades_even_when_the_price_has_come_back_a_little():
    f, c, x = start(); f.tick(f.open_ * 1.02); go(f, c, x, "10:06"); f.tick(f.open_ * 1.001); go(f, c, x, "10:09"); assert len(fast(f)) == 1


def test_gets_out_three_minutes_after_the_signal_ends():
    f, c, x = start(); f.tick(edge(x, c, 30) * 1.0005); go(f, c, x, "10:06", "10:09"); c.set("10:36"); f.tick(min(edge(x, c, 60) * 0.9995, f.price * 1.002)); go(f, c, x, "10:36", "10:38"); assert fast(f)
    go(f, c, x, "10:39"); assert not fast(f) and not x.s["done"]


def test_the_stop_still_works_while_it_waits():
    f, c, x = start(); f.tick(edge(x, c, 30) * 1.0005); go(f, c, x, "10:06", "10:09"); c.set("10:36"); f.tick(min(edge(x, c, 60) * 0.9995, f.price * 1.002)); go(f, c, x, "10:36"); f.tick(fast(f)[0].sl - 50); go(f, c, x, "10:37", "10:39"); assert not fast(f) and x.s["done"]


def test_a_signal_is_remembered_after_a_restart():
    f, c, x = start(); f.tick(f.open_ * 1.02); go(f, c, x, "10:06"); y = funded.Funded({"funded": {}}, broker_mt5.MT5(f, c), c); go(f, c, y, "10:09"); assert len(fast(f)) == 1


def test_an_old_signal_opens_nothing_but_still_gets_out():
    f, c, x = start(); f.tick(f.open_ * 1.02); go(f, c, x, "10:06", "10:20"); assert not f.pos                # the computer was off at 10:09
    c.set("10:36"); f.tick(edge(x, c, 60) * 1.0005); go(f, c, x, "10:36", "10:39"); assert fast(f); c.set("11:06"); f.tick(min(edge(x, c, 90) * 0.9995, f.price * 1.002)); go(f, c, x, "11:06", "11:25"); assert not fast(f) and not x.s["done"]


def test_nothing_is_carried_over_to_the_next_day():
    f, c, x = start(); f.tick(f.open_ * 1.02); go(f, c, x, "10:06"); c.set("09:45", "2027-01-07"); x.step(); assert not f.pos


def test_opens_nothing_late_on_a_friday():
    f, c, x = start(day="2027-01-08"); f.tick(f.open_ * 1.03)
    for t in ("15:06", "15:09", "15:10"): c.set(t, "2027-01-08"); x.step()
    assert not fast(f)


def test_a_refused_order_is_tried_again():
    f, c, x = start(); f.tick(f.open_ * 1.02); go(f, c, x, "10:06"); f.refuse = 1; go(f, c, x, "10:09"); assert not fast(f); go(f, c, x, "10:10"); assert len(fast(f)) == 1
