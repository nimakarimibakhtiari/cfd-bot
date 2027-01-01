"""Would following AlgoXFlow's option alerts have paid? Scores their public log against real option prices, for someone who is a few minutes late.

Their log gives a date, an entry and an exit, but no times. So this takes the first five-minute bar that touched their entry, buys at the worst price of the
NEXT bar, waits for their exit price to trade, and sells at the worst price of the bar after that. If the exit never trades again, it sells at the close.
It only works on the day, because free prices for an option vanish soon after it expires."""
import csv, io, json, re
import pandas as pd
from . import config, journal, web

LOG = "https://algoxflow.com/api/track-record.csv"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"
FEE = 0.02                                       # dollars a share each way, about $2 a contract for commission and half the spread


def code(ticker, contract, day):
    """'728C-12/31' -> SPY261231C00728000. A month earlier than the trade means next year."""
    m = re.fullmatch(r"([\d.]+)([CP])-(\d+)/(\d+)", contract)
    if not m:
        return None
    y = int(day[:4]) + (int(m[3]) < int(day[5:7]) - 6)
    return f"{ticker}{y % 100:02d}{int(m[3]):02d}{int(m[4]):02d}{m[2]}{round(float(m[1]) * 1000):08d}"


def follow(bars, entry, exit_):
    """-> share gained or lost by someone one bar behind, or None when their entry price never traded."""
    hit = [i for i, b in enumerate(bars[:-1]) if b["low"] <= entry <= b["high"]]
    if not hit:
        return None
    i = hit[0] + 1
    paid = bars[i]["high"] + FEE
    out = next((j for j in range(i, len(bars) - 1) if bars[j]["low"] <= exit_ <= bars[j]["high"]), None)
    got = max((bars[out + 1]["low"] if out is not None else bars[-1]["close"]) - FEE, 0)
    return got / paid - 1


def update(get=web.get):
    f = config.STATE / "alerts.json"
    seen = json.loads(f.read_text(encoding="utf8")) if f.exists() else {}
    h = {"User-Agent": "Mozilla/5.0"}
    rows = [r for r in csv.DictReader(io.StringIO(get(LOG, headers=h).text)) if r["entry"] and r["exit"]]
    since = str((journal.now() - pd.Timedelta(days=5)).date())
    for r in rows:
        k = "|".join(r[x] for x in ("ticker", "contract", "entry", "exit"))
        if r["date_et"] < since or k in seen or not (c := code(r["ticker"], r["contract"], r["date_et"])):
            continue
        try:
            q = get(CHART + c, params={"range": "5d", "interval": "5m"}, headers=h).json()["chart"]["result"][0]
            b = pd.DataFrame(q["indicators"]["quote"][0], pd.to_datetime(q["timestamp"], unit="s", utc=True).tz_convert("America/New_York"))[["high", "low", "close"]].dropna()
            b = b[b.index.strftime("%Y-%m-%d") == r["date_et"]]
        except Exception:
            b = pd.DataFrame()
        x = follow(b.to_dict("records"), float(r["entry"]), float(r["exit"])) if len(b) > 3 else None
        seen[k] = {"day": r["date_et"], "theirs": round(float(r["exit"]) / float(r["entry"]) - 1, 3), "follower": None if x is None else round(x, 3)}
    config.STATE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(seen, indent=1), encoding="utf8")
    return report(seen)


def report(seen):
    s = [v for v in seen.values() if v["follower"] is not None]
    if not s:
        return {"scored": 0, "no_price": len(seen), "note": "Nothing scored yet."}
    a, b = pd.Series([v["theirs"] for v in s]), pd.Series([v["follower"] for v in s])
    t = float(b.mean() / b.std() * len(b) ** 0.5) if len(b) > 2 and b.std() else 0.0
    return {"scored": len(s), "no_price": len(seen) - len(s), "their_average": round(a.mean(), 3), "follower_average": round(b.mean(), 3), "follower_won": round(float((b > 0).mean()), 2), "strength": round(t, 2),
            "verdict": "too few to judge (wants 100)" if len(s) < 100 else "a late follower made money" if t > 2.5 else "no clear gain for a late follower"}
