from types import SimpleNamespace as N
import pandas as pd
from cfdbot import alerts, journal


def test_option_codes():
    assert alerts.code("SPY", "728C-12/31", "2026-12-31") == "SPY261231C00728000" and alerts.code("META", "632.5P-1/8", "2026-12-30") == "META270108P00632500"
    assert alerts.code("X", "odd", "2026-12-31") is None and alerts.code("IWM", "262C-12/31", "2026-12-28") == "IWM261231C00262000"


def test_follower_pays_the_worse_price_and_can_lose_on_their_winner():
    b = [dict(high=h, low=l, close=c) for h, l, c in ((1.0, .9, .95), (1.3, 1.1, 1.2), (1.5, 1.3, 1.4), (1.2, .8, .9), (.5, .4, .4))]
    assert abs(alerts.follow(b, .95, 1.45) - ((.8 - .02) / (1.3 + .02) - 1)) < 1e-9
    assert alerts.follow(b, 9.0, 10.0) is None and abs(alerts.follow(b, .95, 5.0) - (.38 / 1.32 - 1)) < 1e-9


def test_update_scores_once_and_ignores_repeats(monkeypatch):
    monkeypatch.setattr(journal, "now", lambda: pd.Timestamp("2026-12-31 22:30", tz="UTC"))
    text = "date_et,ticker,contract,entry,exit,realized_pct,result,tracker_message_id\n2026-12-31,SPY,728C-12/31,1.0,1.5,50,WIN,\n2026-12-30,SPY,728C-12/31,1.0,1.5,50,WIN,\n2026-08-12,SPY,700C-8/12,1.0,1.5,50,WIN,\n"
    ts = [int(t.timestamp()) for t in pd.date_range("2026-12-31 09:30", periods=5, freq="5min", tz="America/New_York")]; calls = []
    def get(url, **k):
        calls.append(url)
        return N(text=text) if "track-record" in url else N(json=lambda: {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [{"high": [1, 1.1, 1.6, 1.5, 1.2], "low": [.9, 1, 1.4, 1.3, 1], "close": [1, 1, 1.5, 1.4, 1.1], "open": [1] * 5, "volume": [1] * 5}]}}]}})
    r = alerts.update(get); assert r["scored"] == 1 and r["their_average"] == .5 and r["follower_average"] < .2 and "too few" in r["verdict"]
    n = len(calls); alerts.update(get); assert len(calls) == n + 1
