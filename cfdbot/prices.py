"""Daily closes live in state/prices.csv: first column date, then one column per market."""
import json, time
import pandas as pd
from . import config, journal, web


def path():
    return config.STATE / "prices.csv"


def load(markets):
    if not path().exists():
        raise RuntimeError("No prices yet. Run 'cfdbot backfill' (IG demo) or 'cfdbot import FILE.csv'.")
    d = pd.read_csv(path(), index_col=0, parse_dates=True).sort_index()
    d = d[~d.index.duplicated(keep="last")]
    return d[d.index.dayofweek < 5].reindex(columns=markets).apply(pd.to_numeric, errors="coerce")


def merge(new):
    """New prices win over old ones for the same day."""
    config.STATE.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(path(), index_col=0, parse_dates=True) if path().exists() else pd.DataFrame()
    d = new.combine_first(old).sort_index()
    d.index.name = "date"
    tmp = path().with_suffix(".tmp")
    d.to_csv(tmp)
    tmp.replace(path())
    return d


# Free prices for the pretend account. Unofficial and for personal use. A leading 1/ means inverted. Yahoo's joined-up commodity series
# (GC=F and so on) jump whenever the contract changes, so for commodities the history of one single contract is used instead.
YAHOO = {"US500": "ES=F", "USTECH": "NQ=F", "GERMANY40": "^GDAXI", "FTSE100": "^FTSE", "JAPAN225": "^N225", "HONGKONG": "^HSI", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "AUDUSD": "AUDUSD=X",
         "NZDUSD": "NZDUSD=X", "JPYUSD": "1/JPY=X", "CADUSD": "1/CAD=X", "CHFUSD": "1/CHF=X", "MXNUSD": "1/MXN=X", "GOLD": "GC=F", "SILVER": "SI=F", "COPPER": "HG=F", "PLATINUM": "PL=F", "USCRUDE": "CL=F",
         "NATGAS": "NG=F", "CORN": "ZC=F", "WHEAT": "ZW=F", "SOYBEANS": "ZS=F", "SUGAR": "SB=F", "COCOA": "CC=F", "COFFEE": "KC=F", "US10Y": "ZN=F", "US30Y": "ZB=F"}


def parse_yahoo(j, invert=False):
    r = j["chart"]["result"][0]
    zone = r["meta"]["exchangeTimezoneName"]
    day = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(zone).tz_localize(None).normalize()
    s = pd.Series(r["indicators"]["quote"][0]["close"], day, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last")]
    return 1 / s if invert else s


def fetch(symbol, get, span):
    return parse_yahoo(get("https://query1.finance.yahoo.com/v8/finance/chart/" + symbol.removeprefix("1/"), params={"range": span, "interval": "1d"},
                           headers={"User-Agent": "Mozilla/5.0"}).json(), symbol.startswith("1/"))


def finished(s, now):
    """Drop today's bar until 17:00 in New York, because until then it is still moving."""
    ny = now.tz_convert("America/New_York")
    return s if ny.hour >= 17 else s[s.index < ny.tz_localize(None).normalize()]


def sources():
    """Market -> [symbol its prices come from, date of the last contract change or null]."""
    f = config.STATE / "contracts.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


def contracts():
    return {m: x[0] for m, x in sources().items()}


def join(old, new, since):
    """Keep the old history up to `since`, scaled so both contracts agree on that day, then follow the new one. The contract change itself is not a price move."""
    old = old.dropna()
    return pd.concat([old[:since] * (new[since] / old[since]), new[new.index > since]])


def from_yahoo(markets, get=web.get, pause=0.5, now=None):
    """Two years of closes per market. Commodities follow one contract at a time and are joined properly when it changes."""
    now, got, failed, used = pd.Timestamp(now or journal.now()), {}, {}, sources()
    table = load(list(markets)) if path().exists() else pd.DataFrame(columns=list(markets))
    for m in markets:
        if m not in YAHOO:
            failed[m] = "not on Yahoo"
            continue
        try:
            s, sym, (was, since) = None, YAHOO[m], used.get(m, [None, None])
            following = bool(was) and "=" not in was and m in COMMODITIES and table[m].notna().any()
            if m in COMMODITIES:
                sym = contract_pair(m, now.date())[0]
                try:
                    s = finished(fetch(sym, get, "2y"), now)
                except Exception:
                    if following:                                # a hiccup: keep the history and try again tomorrow
                        raise
                time.sleep(pause)
            if following and sym != was:
                both = table[m].dropna().index.intersection(s.index)
                since = str(both[-1].date()) if len(both) else None
            if following and since and pd.Timestamp(since) in s.index:
                s = join(table[m], s, pd.Timestamp(since))
            elif s is None or len(s) < 340:                      # too new, or missing: use Yahoo's joined-up series for now
                sym, since, s = YAHOO[m], None, finished(fetch(YAHOO[m], get, "2y"), now)
            else:
                since = None
            got[m], used[m] = s, [sym, since]
        except Exception as e:
            failed[m] = f"{type(e).__name__}: {e}"[:120]
        time.sleep(pause)
    if got:
        if path().exists():
            pd.read_csv(path(), index_col=0, parse_dates=True).drop(columns=[m for m in got if m in COMMODITIES], errors="ignore").to_csv(path())
        merge(pd.DataFrame(got))
        (config.STATE / "contracts.json").write_text(json.dumps(used, indent=1), encoding="utf8")
    return {"updated": len(got), "failed": failed}


# Carry: the price gap between two neighbouring contracts, as a yearly rate. Positive when the nearer one is dearer, so holding long is paid.
# market -> (contract code, exchange, months to use)
CONTRACTS = {"US500": ("ES", "CME", "HMUZ"), "USTECH": ("NQ", "CME", "HMUZ"), "EURUSD": ("6E", "CME", "HMUZ"), "GBPUSD": ("6B", "CME", "HMUZ"), "JPYUSD": ("6J", "CME", "HMUZ"), "AUDUSD": ("6A", "CME", "HMUZ"),
             "CADUSD": ("6C", "CME", "HMUZ"), "CHFUSD": ("6S", "CME", "HMUZ"), "NZDUSD": ("6N", "CME", "HMUZ"), "MXNUSD": ("6M", "CME", "HMUZ"), "GOLD": ("GC", "CMX", "GJMQZ"), "SILVER": ("SI", "CMX", "HKNUZ"),
             "COPPER": ("HG", "CMX", "HKNUZ"), "PLATINUM": ("PL", "NYM", "FJNV"), "USCRUDE": ("CL", "NYM", "FGHJKMNQUVXZ"), "NATGAS": ("NG", "NYM", "FGHJKMNQUVXZ"), "CORN": ("ZC", "CBT", "HKNUZ"), "WHEAT": ("ZW", "CBT", "HKNUZ"),
             "SOYBEANS": ("ZS", "CBT", "FHKNX"), "SUGAR": ("SB", "NYB", "HKNV"), "COCOA": ("CC", "NYB", "HKNUZ"), "COFFEE": ("KC", "NYB", "HKNUZ"), "US10Y": ("ZN", "CBT", "HMUZ"), "US30Y": ("ZB", "CBT", "HMUZ")}
COMMODITIES = {"GOLD", "SILVER", "COPPER", "PLATINUM", "USCRUDE", "NATGAS", "CORN", "WHEAT", "SOYBEANS", "SUGAR", "COCOA", "COFFEE"}


def contract_pair(market, today):
    """The first two listed contracts whose delivery month starts at least 30 days from now -> symbols and the gap in years."""
    code, exchange, months = CONTRACTS[market]
    out, first = [], pd.Timestamp(today) + pd.Timedelta(days=30)
    for k in range(30):
        d = pd.Timestamp(today).to_period("M").to_timestamp() + pd.DateOffset(months=k)
        letter = "FGHJKMNQUVXZ"[d.month - 1]
        if letter in months and d >= first:
            out.append((f"{code}{letter}{d.year % 100:02d}.{exchange}", d))
        if len(out) == 2:
            return out[0][0], out[1][0], ((out[1][1].year - out[0][1].year) * 12 + out[1][1].month - out[0][1].month) / 12


def carry_path():
    return config.STATE / "carry.csv"


def load_carry():
    return pd.read_csv(carry_path(), index_col=0, parse_dates=True).sort_index() if carry_path().exists() else None


def carry_from_yahoo(markets, get=web.get, pause=0.5, now=None):
    now, got, failed = pd.Timestamp(now or journal.now()), {}, {}
    for m in markets:
        if m not in CONTRACTS:
            continue
        near, far, years = contract_pair(m, now.date())
        try:
            a, b = fetch(near, get, "6mo"), fetch(far, get, "6mo")
            gap = ((a - b) / a).dropna()                         # winter gas can really be 30% dearer than spring gas
            if len(gap) < 20 or gap.abs().median() > 0.5:
                raise ValueError("too few or implausible prices")
            got[m] = finished(gap / years, now)
        except Exception as e:
            failed[m] = f"{type(e).__name__}: {e}"[:120]
        time.sleep(pause)
    if got:
        config.STATE.mkdir(parents=True, exist_ok=True)
        old, new = load_carry(), pd.DataFrame(got)
        new = new if old is None else new.combine_first(old)
        new.index.name = "date"
        new.sort_index().to_csv(carry_path())
    return {"carry_updated": len(got), "carry_failed": failed}
