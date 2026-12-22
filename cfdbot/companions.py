"""Two things to hold beside the bot, not in it. This only reports. It never trades.
  index fund : hold, unless US unemployment is rising and the S&P 500 is falling. Crash insurance that costs return in most decades.
  bitcoin    : the bot's own trend score, long only, at most 10% of the account."""
import pandas as pd
from . import journal, prices, web
from .strategy import raw_signals

JOBS = "https://api.bls.gov/publicAPI/v1/timeseries/data/LNS14000000"


def index_fund(get=web.get, now=None):
    now = pd.Timestamp(now or journal.now())
    rows = get(JOBS).json()["Results"]["series"][0]["data"]
    u = pd.Series({pd.Period(r["year"] + "-" + r["period"][1:], "M"): float(r["value"]) for r in rows if r["value"] != "-" and r["period"] != "M13"}).sort_index()
    s = prices.finished(prices.fetch("^GSPC", get, "2y"), now).resample("ME").last()
    if (now.tz_localize(None).to_period("M") - u.index[-1]).n > 3 or len(s) < 10:
        raise RuntimeError("Jobs or share prices are out of date, so there is no reading.")
    jobs_bad, price_bad = bool(u.iloc[-1] > u.iloc[-12:].mean()), bool(s.iloc[-1] < s.iloc[-10:].mean())
    return {"reading": "step out" if jobs_bad and price_bad else "hold", "unemployment": u.iloc[-1], "its_12_month_average": round(u.iloc[-12:].mean(), 2), "jobs_month": str(u.index[-1]),
            "sp500": round(s.iloc[-1], 1), "its_10_month_average": round(s.iloc[-10:].mean(), 1), "check": "once a month, at month end"}


def bitcoin(get=web.get, now=None):
    c = prices.finished(prices.fetch("BTC-USD", get, "2y"), pd.Timestamp(now or journal.now())).to_frame("BTC")
    sig, _, vol, ok = raw_signals(c)
    if not ok.BTC.iloc[-1]:
        raise RuntimeError("Bitcoin needs 330 days of prices.")
    trend, v = float(sig["trend"].BTC.iloc[-1]), float(vol.BTC.iloc[-1]) * 365 ** 0.5
    return {"trend": round(trend, 2), "hold_pct_of_account": round(100 * 0.4 * min(0.25, max(0.0, trend) * 0.10 / v), 1), "most_allowed_pct": 10, "volatility_pct": round(100 * v)}


def check(get=web.get, now=None):
    out = {}
    for f in (index_fund, bitcoin):
        try:
            out[f.__name__] = f(get, now)
        except Exception as e:
            out[f.__name__] = {"error": f"{type(e).__name__}: {e}"[:150]}
    return out
