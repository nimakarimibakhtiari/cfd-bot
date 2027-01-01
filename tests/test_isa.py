from datetime import datetime
import pytest
from cfdbot import config, isa, journal
from fake_t212 import FakeT212, LIST

QUOTES = {"VUAG.L": ("GBP", 100.), "SGLN.L": ("GBp", 6000.)}


def up(monkeypatch, cash=300., mode="practice", use=300, **k):
    monkeypatch.setattr(isa, "PAUSE", 0); monkeypatch.setattr(isa, "quote", lambda s: QUOTES[s]); monkeypatch.setattr(isa, "risk", lambda s: .01)
    for m in ("PRACTICE", "LIVE"):
        for z in ("KEY", "SECRET"): monkeypatch.setenv(f"T212_{m}_{z}", f"{m}-{z}")
    f = FakeT212(cash); c = {"isa": {"mode": mode, "use_gbp": use}}
    return f, lambda day=datetime(2027, 1, 4, 10): isa.run(c, f, day)


def unlock(monkeypatch, answer="I can lose £300", use=300):
    f, go = up(monkeypatch); go(); return isa.unlock({"isa": {"mode": "live", "use_gbp": use}}, lambda _: answer, print)


def worth(f): return {t: round(q * f.price[t]) for t, q in f.own.items()}


def test_first_run_buys_half_and_half(monkeypatch):
    f, go = up(monkeypatch); go(); assert worth(f)["VUAGl_EQ"] == pytest.approx(150, abs=2) and worth(f)["SGLNl_EQ"] == pytest.approx(150, abs=2) and f.cash >= 0


def test_uses_only_what_the_owner_allowed(monkeypatch):
    f, go = up(monkeypatch, cash=50000.); go(); assert sum(worth(f).values()) <= 300 and f.cash > 49690


def test_second_run_the_same_month_does_nothing(monkeypatch):
    f, go = up(monkeypatch); go(); n = len(f.sent); go(datetime(2027, 1, 5, 10)); assert len(f.sent) == n


def test_puts_it_back_to_halves_in_a_new_month_selling_first(monkeypatch):
    f, go = up(monkeypatch); go(); n = len(f.sent); f.price["SGLNl_EQ"] = 90.; go(datetime(2027, 2, 1, 10)); a, b = f.sent[n:]
    assert a[0] == "SGLNl_EQ" and a[1] < 0 < b[1]; w = worth(f); assert abs(w["VUAGl_EQ"] - w["SGLNl_EQ"]) <= 4


def test_leaves_small_differences_alone(monkeypatch):
    f, go = up(monkeypatch); go(); n = len(f.sent); f.price["SGLNl_EQ"] = 61.; go(datetime(2027, 2, 1, 10)); assert len(f.sent) == n


def test_never_touches_anything_else_the_owner_holds(monkeypatch):
    f, go = up(monkeypatch); f.own["AAPL_US_EQ"] = 3.; go(); go(datetime(2027, 2, 1, 10)); assert f.own["AAPL_US_EQ"] == 3. and all(t != "AAPL_US_EQ" for t, _ in f.sent)


def test_new_money_is_added_once(monkeypatch):
    f, go = up(monkeypatch, cash=1000.); go(); isa.run({"isa": {"mode": "practice", "use_gbp": 500}}, f, datetime(2027, 1, 6, 10)); assert sum(worth(f).values()) == pytest.approx(500, abs=4)
    n = len(f.sent); isa.run({"isa": {"mode": "practice", "use_gbp": 500}}, f, datetime(2027, 1, 7, 10)); assert len(f.sent) == n


def test_gains_are_not_sold_off_to_get_back_to_the_starting_sum(monkeypatch):
    f, go = up(monkeypatch); go(); f.price["VUAGl_EQ"], f.price["SGLNl_EQ"] = 150., 90.; n = len(f.sent); go(datetime(2027, 2, 1, 10)); assert len(f.sent) == n


def test_a_lost_answer_is_never_sent_twice(monkeypatch):
    f, go = up(monkeypatch); f.lost = True; r = go(); assert "error" in r["result"]; f.lost = False; go(datetime(2027, 1, 4, 11)); assert len(f.sent) == 1                       # not again the same day
    go(datetime(2027, 1, 5, 10)); assert sum(worth(f).values()) <= 300 and worth(f)["VUAGl_EQ"] == pytest.approx(150, abs=3) and worth(f)["SGLNl_EQ"] == pytest.approx(150, abs=3)


def test_waits_for_orders_that_are_still_open(monkeypatch):
    f, go = up(monkeypatch, cash=1000.); f.shut = True; go(); n = len(f.sent); go(datetime(2027, 1, 5, 10)); assert len(f.sent) == n
    for o in f.queue: f.fill(*o)
    f.queue, f.shut = [], False; go(datetime(2027, 1, 6, 10)); assert sum(worth(f).values()) <= 300 and sum(worth(f).values()) == pytest.approx(300, abs=4)


def test_a_price_in_the_wrong_units_stops_everything(monkeypatch):
    f, go = up(monkeypatch); monkeypatch.setattr(isa, "quote", lambda s: ("GBP", 6000.) if s == "SGLN.L" else QUOTES[s]); assert "error" in go()["result"] and not f.sent


@pytest.mark.parametrize("bad", ["fund missing", "not pounds"])
def test_stops_when_the_account_is_not_what_it_expects(monkeypatch, bad):
    f, go = up(monkeypatch)
    if bad == "fund missing": f.list = LIST[3:]
    else: f.currency = "EUR"
    assert "error" in go()["result"] and not f.sent


def test_real_money_is_locked_until_the_owner_types_the_line(monkeypatch):
    f, go = up(monkeypatch, mode="live"); assert "locked" in go()["result"] and not f.urls
    assert not unlock(monkeypatch, "yes") and "locked" in go()["result"] and not f.urls
    assert unlock(monkeypatch); go(); assert f.sent and all(u.startswith("https://live.trading212.com/") for u in f.urls)


def test_real_money_needs_a_practice_run_first(monkeypatch):
    up(monkeypatch); assert not isa.unlock({"isa": {"mode": "live", "use_gbp": 300}}, lambda _: "I can lose £300", print)


def test_raising_the_amount_locks_real_money_again(monkeypatch):
    f, go = up(monkeypatch, mode="live", use=5000); unlock(monkeypatch); assert "locked" in go()["result"] and not f.urls


def test_practice_and_real_money_keep_separate_notes(monkeypatch):
    f, go = up(monkeypatch); go(); assert all(u.startswith("https://demo.trading212.com/") for u in f.urls)
    unlock(monkeypatch); g, live = up(monkeypatch, mode="live"); live(datetime(2027, 1, 5, 10)); assert sum(worth(g).values()) == pytest.approx(300, abs=4)


def test_does_nothing_at_the_weekend_or_at_night(monkeypatch):
    f, go = up(monkeypatch); go(datetime(2027, 1, 3, 10)); go(datetime(2027, 1, 4, 7)); go(datetime(2027, 1, 4, 17)); assert not f.urls


def test_off_and_halted_do_nothing(monkeypatch):
    f, go = up(monkeypatch, mode="off"); go(); f2, go2 = up(monkeypatch); monkeypatch.setattr(journal, "tell", lambda t: None); journal.halt("test"); go2(); assert not f.urls and not f2.urls


def test_a_refused_order_is_reported_and_not_counted_as_done(monkeypatch):
    f, go = up(monkeypatch); f.refuse = True; assert "error" in go()["result"]; f.refuse = False; go(datetime(2027, 1, 5, 10)); assert sum(worth(f).values()) == pytest.approx(300, abs=4)


def test_check_never_trades_and_hides_the_keys(monkeypatch):
    f, go = up(monkeypatch); r = isa.check({"isa": {"mode": "practice", "use_gbp": 300}}, f); assert r["ready"] and not f.sent and "PRACTICE-KEY" not in str(r)


def test_two_years_of_random_trouble_never_spends_more_than_allowed(monkeypatch):
    import random
    r = random.Random(5); monkeypatch.setattr(journal, "tell", lambda t: None); days = [d.to_pydatetime() for d in __import__("pandas").bdate_range("2027-01-04", periods=500) + __import__("pandas").Timedelta(hours=10)]
    for life in range(6):
        for m in ("practice", "live"): (config.STATE / f"isa_{m}.json").unlink(missing_ok=True)
        f, go = up(monkeypatch, cash=2000.); paid = 2000.
        for d in days:
            for t, s in (("VUAGl_EQ", .012), ("SGLNl_EQ", .011)): f.price[t] *= 1 + r.gauss(.0004, s)
            monkeypatch.setattr(isa, "quote", lambda s: ("GBP", f.price["VUAGl_EQ"] * r.uniform(.99, 1.01)) if s == "VUAG.L" else ("GBp", 100 * f.price["SGLNl_EQ"]))
            f.lost, f.refuse, f.shut = r.random() < .1, r.random() < .1, r.random() < .1; go(d)
            if r.random() < .7:
                for o in f.queue: f.fill(*o)
                f.queue = []
            assert f.cash > 2000 - 300 * 1.04 and set(f.own) <= {"VUAGl_EQ", "SGLNl_EQ"}, (life, d, f.cash)
        f.lost = f.refuse = f.shut = False; w = list(worth(f).values()); assert len(w) == 2 and sum(w) > 100 and abs(w[0] - w[1]) < .3 * sum(w)


def test_its_files_stay_apart_on_windows_where_capitals_do_not_count(monkeypatch):
    unlock(monkeypatch); f, go = up(monkeypatch, mode="live"); go(datetime(2027, 1, 5, 10)); names = [x.name.lower() for x in config.STATE.iterdir()]; assert f.sent and len(names) == len(set(names))


def test_weekly_top_ups_are_invested_as_they_arrive(monkeypatch):
    f, go = up(monkeypatch, cash=300., use=10000); day = datetime(2027, 1, 4, 10); paid = 300.
    from datetime import timedelta
    for w in range(30):
        go(day + timedelta(weeks=w)); go(day + timedelta(weeks=w, days=1)); f.cash += 50; paid += 50
    w = list(worth(f).values()); assert sum(w) > paid - 50 - .03 * paid and f.cash < 50 + .03 * paid and abs(w[0] - w[1]) < .04 * sum(w)


def test_picks_the_london_line_when_a_fund_is_listed_twice_in_pounds(monkeypatch):
    f, go = up(monkeypatch); f.list = [dict(LIST[0], ticker="0XYZ_EQ", shortName="0XYZ")] + LIST; go(); assert set(f.own) == {"VUAGl_EQ", "SGLNl_EQ"}


def test_keys_are_saved_without_touching_the_rest_of_the_file():
    e = config.HOME / ".env"; e.write_text("XAI_API_KEY=abc\nT212_PRACTICE_KEY=\nT212_PRACTICE_SECRET=old\n# note\n", encoding="utf8")
    a = iter(["  k1 ", "s1"]); said = []; assert isa.save_keys("practice", lambda q: next(a), said.append)
    assert e.read_text(encoding="utf8").splitlines() == ["XAI_API_KEY=abc", "T212_PRACTICE_KEY=k1", "T212_PRACTICE_SECRET=s1", "# note"] and "k1" not in str(said) and "s1" not in str(said)


def test_keys_go_in_even_without_a_file_and_an_empty_answer_changes_nothing():
    e = config.HOME / ".env"; assert not isa.save_keys("live", lambda q: "", print) and not e.exists()
    a = iter(["k", "s"]); assert isa.save_keys("live", lambda q: next(a), print) and e.read_text(encoding="utf8").split() == ["T212_LIVE_KEY=k", "T212_LIVE_SECRET=s"]


def test_the_calmer_fund_gets_the_bigger_share(monkeypatch):
    f, go = up(monkeypatch); monkeypatch.setattr(isa, "risk", lambda s: .01 if s == "VUAG.L" else .015); go(); w = worth(f); assert w["VUAGl_EQ"] == pytest.approx(178, abs=3) and w["SGLNl_EQ"] == pytest.approx(119, abs=3)


def test_no_fund_ever_gets_more_than_three_quarters(monkeypatch):
    f, go = up(monkeypatch); monkeypatch.setattr(isa, "risk", lambda s: .001 if s == "VUAG.L" else .05); go(); w = worth(f); assert w["VUAGl_EQ"] == pytest.approx(223, abs=3)


def test_half_and_half_when_past_prices_are_missing(monkeypatch):
    f, go = up(monkeypatch)
    def broken(s): raise RuntimeError("no prices")
    monkeypatch.setattr(isa, "risk", broken); r = go(); w = worth(f); assert "error" not in r["result"] and abs(w["VUAGl_EQ"] - w["SGLNl_EQ"]) <= 3


@pytest.mark.parametrize("bad", ["short", "jump", "old"])
def test_risk_refuses_bad_price_histories(monkeypatch, bad):
    import numpy as np, pandas as pd
    monkeypatch.undo(); today = pd.Timestamp.today().normalize(); x = pd.Series(100 * np.cumprod(1 + np.random.default_rng(0).normal(0, .01, 90)), pd.bdate_range(end=today, periods=90)); assert isa.risk("X", lambda s: x) == pytest.approx(x[x.index < today].pct_change().iloc[-60:].std())
    y = {"short": x.iloc[-40:], "jump": x.where(x.index != x.index[-20], x / 100), "old": x.set_axis(x.index - pd.Timedelta(days=30))}[bad]
    with pytest.raises(RuntimeError): isa.risk("X", lambda s: y)


def test_unlocking_switches_only_its_own_setting_to_live():
    before = (config.HOME / "config.toml").read_text(encoding="utf8"); isa.switch("live"); after = (config.HOME / "config.toml").read_text(encoding="utf8")
    c = config.load(); assert c["isa"]["mode"] == "live" and c["sameday"]["mode"] == "off" and c["bot"]["mode"] == "paper" and len([1 for a, b in zip(before.splitlines(), after.splitlines()) if a != b]) == 1
