import json
import numpy as np, pandas as pd, pytest
from cfdbot import app, config, journal, prices, backtest
from cfdbot.risk import Rails, account_state, bad_markets, cap, core_holding, next_positions, reduce_only
from cfdbot.strategy import targets
from cfdbot.broker_paper import Paper

R = Rails()


def cls():
    return config.classes(config.load())


def test_no_lookahead(close):
    full = targets(close, cls())[0]
    for cut in (450, 600, 699):
        assert np.allclose(targets(close.iloc[:cut + 1], cls())[0].iloc[-1], full.iloc[cut], atol=1e-10)


def test_carry_only_halves_trades_it_disagrees_with(close):
    base = targets(close, cls())[0]
    c = pd.DataFrame(0.05, close.index, close.columns)
    c["GOLD"] = np.nan
    t = targets(close, cls(), carry=c)[0].iloc[-1]
    for m in close:
        b = base[m].iloc[-1]
        assert t[m] == pytest.approx(b if b >= 0 or m == "GOLD" else b / 2)
    old = targets(close, cls(), carry=c.iloc[:-30])[0].iloc[-1]                 # carry that has gone stale is ignored
    assert np.allclose(old, base.iloc[-1])
    for cut in (500, 699):                                                    # and it never looks ahead
        assert np.allclose(targets(close.iloc[:cut + 1], cls(), carry=c)[0].iloc[-1], targets(close, cls(), carry=c)[0].iloc[cut])


def test_follows_trends():
    ix = pd.bdate_range("2022-01-03", periods=600)
    r = np.random.default_rng(1).normal(0, 0.008, (600, 2))
    p = pd.DataFrame(100 * np.exp(np.cumsum(r + [0.002, -0.002], axis=0)), ix, ["A", "B"])
    t = targets(p, {"A": "idx", "B": "fx"})[0].iloc[-1]
    assert t.A > 0 > t.B


def test_rails():
    w = cap(np.array([2.0, -2.0, 0.3, 0.3, 0.3, 0.3, np.nan]), R)
    assert np.abs(w).sum() <= 1.75 + 1e-9 and np.abs(w).max() <= 0.35 + 1e-9
    assert account_state(100, 100, 100, R) == "ok"
    assert account_state(96.9, 100, 100, R) == "reduce_only"
    assert account_state(85, 100, 86, R) == "halt"
    assert account_state(float("nan"), 100, 100, R) == account_state(-5, 100, 100, R) == "halt"
    assert list(reduce_only([0.5, -0.1, 0.1], [0.2, 0.2, 0.2])) == [0.2, 0.0, 0.1]


def test_core_holding_and_minimum_trade():
    ms, unit = ["US500", "GOLD"], np.array([0.05, 0.05])
    core = core_holding(ms, [True, True], R)
    n = next_positions([0.0, 0.0], [0.0, 0.0], unit, R, core)
    assert list(n) == [0.15, 0.0]                                              # no trend signal: just the core
    assert next_positions([-0.3, 0.0], n, unit, R, core)[0] < 0                # a strong down-trend outweighs it
    assert next_positions([0.0, 0.056], [0.15, 0.04], unit, R, core)[1] == 0.04    # 0.6% change: skipped
    assert next_positions([0.0, 0.0], [0.15, 0.004], unit, R, core)[1] == 0    # closing is never skipped
    assert not core_holding(ms, [False, True], R).any()
    assert np.abs(next_positions([9, 9], [0, 0], unit, R, core)).sum() <= 1.75 + 1e-9


def test_risk_level_scales_everything_but_the_loss_limits():
    hot, unit = Rails(risk_level=1.5), np.array([0.05, 0.05])
    a = next_positions([0.1, -0.2], [0, 0], unit, R, core_holding(["US500", "GOLD"], [1, 1], R))
    b = next_positions([0.1, -0.2], [0, 0], unit, hot, core_holding(["US500", "GOLD"], [1, 1], hot))
    assert np.allclose(b, 1.5 * a) and hot.max_gross == 2.625 and hot.max_drawdown == R.max_drawdown and hot.daily_loss == R.daily_loss
    for bad in (0, 3):
        with pytest.raises(ValueError): Rails(risk_level=bad)


def test_expiry_warning(home):
    f = home / "config.toml"
    f.write_text(f.read_text().replace("[markets.GOLD]", '[markets.GOLD]\nexpiry_date = "2027-03-19"'))
    c = config.load()
    assert app.expiring(c, "2027-01-01") == {} and app.expiring(c, "2027-03-12") == {"GOLD": 7}


def test_bad_data_is_spotted(close):
    c = close.iloc[:, :3].copy()
    c.iloc[-1, 0] *= 1.5
    c.iloc[-10:, 1] = np.nan
    assert set(bad_markets(c, c.index[-1], R)) == {c.columns[0], c.columns[1]}


def day(close, n, **k):
    prices.path().unlink(missing_ok=True)
    prices.merge(close.iloc[:n])
    return app.run_day(config.load(), today=close.index[n - 1], **k)


def test_paper_day_and_repeat(close):
    a = day(close, 600)
    assert a["result"] == "ok" and a["orders"] and a["exposure"] <= 1.75 + 1e-6
    assert day(close, 600)["result"] == "already done"
    b = day(close, 601)
    assert b["result"] == "ok" and len(b["orders"]) < 0.6 * len(a["orders"])     # the band stops needless trading
    assert app.scoreboard()["days"] == 2


def test_paper_matches_backtest(close):
    c = close.iloc[:480]
    w = backtest.run(c, cls())[1]
    for n in range(471, 480):
        day(close, n)
    p = Paper(cls()).weights()
    # the backtest has traded since day 330 and paper since day 471, so bands differ slightly, but not by more than a band
    u = targets(c, cls())[1]["unit_size"].iloc[-2]
    assert all(abs(p.get(m, 0) - w[m].iloc[-1]) <= 0.45 * u[m] + 0.02 for m in c)


def test_stale_prices_stop_trading(close):
    prices.merge(close.iloc[:600])
    r = app.run_day(config.load(), today=close.index[599] + pd.Timedelta(days=30))
    assert not r["orders"] and len(r["skipped"]) == len(config.load()["markets"])


def test_missing_prices_is_a_safe_error():
    assert app.run_day(config.load())["result"] == "no trades: error"


def test_drawdown_closes_everything_and_halts(close):
    day(close, 600)
    f = config.STATE / "paper.json"
    s = json.loads(f.read_text()); s["peak"] = s["cash"] * 1.3; f.write_text(json.dumps(s))
    r = day(close, 601)
    assert r["result"] == "halt" and r["exposure"] == 0 and not Paper(cls()).s["pos"]
    assert journal.halted() and day(close, 602)["result"] == "halted"


def test_order_problem_halts(close):
    class Broken(Paper):
        def set_position(self, *a): raise RuntimeError("no answer")
    r = day(close, 600, broker=Broken(cls()))
    assert len(r["orders"]) == 1 and journal.halted()


def test_no_real_money_mode(home):
    f = home / "config.toml"
    f.write_text(f.read_text().replace('mode = "paper"', 'mode = "live"'))
    with pytest.raises(RuntimeError): config.load()


def test_packaging_file_is_complete():
    import tomllib
    from pathlib import Path
    p = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf8"))
    assert p["project"]["version"] and set(p["project"]["scripts"]) == {"cfdbot", "cfdbot-mcp"} and p["tool"]["setuptools"]["package-data"]["cfdbot"]
