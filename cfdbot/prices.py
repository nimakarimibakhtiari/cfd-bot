"""Daily closes live in state/prices.csv: first column date, then one column per market."""
import time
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


# Free prices for the pretend account. Unofficial and for personal use. Commodity contracts are not adjusted when they roll, which
# overstates some markets (natural gas most of all), so use IG's prices for anything beyond paper trading. A leading 1/ means inverted.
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


def from_yahoo(markets, get=web.get, pause=0.5, now=None):
    """Two years of closes per market. Today's bar is left out until 22:00 UTC, because until then it is still moving."""
    now, got, failed = pd.Timestamp(now or journal.now()), {}, {}
    for m in markets:
        if m not in YAHOO:
            failed[m] = "not on Yahoo"
            continue
        sym = YAHOO[m]
        try:
            j = get("https://query1.finance.yahoo.com/v8/finance/chart/" + sym.removeprefix("1/"), params={"range": "2y", "interval": "1d"}, headers={"User-Agent": "Mozilla/5.0"}).json()
            s = parse_yahoo(j, sym.startswith("1/"))
            got[m] = s if now.hour >= 22 else s[s.index < now.tz_localize(None).normalize()]
        except Exception as e:
            failed[m] = f"{type(e).__name__}: {e}"[:120]
        time.sleep(pause)
    if got:
        merge(pd.DataFrame(got))
    return {"updated": len(got), "failed": failed}


# Carry: the price gap between two neighbouring contracts, as a yearly rate. Positive when the nearer one is dearer, so holding long is paid.
# market -> (contract code, exchange, months to use)
CONTRACTS = {"US500": ("ES", "CME", "HMUZ"), "USTECH": ("NQ", "CME", "HMUZ"), "EURUSD": ("6E", "CME", "HMUZ"), "GBPUSD": ("6B", "CME", "HMUZ"), "JPYUSD": ("6J", "CME", "HMUZ"), "AUDUSD": ("6A", "CME", "HMUZ"),
             "CADUSD": ("6C", "CME", "HMUZ"), "CHFUSD": ("6S", "CME", "HMUZ"), "NZDUSD": ("6N", "CME", "HMUZ"), "MXNUSD": ("6M", "CME", "HMUZ"), "GOLD": ("GC", "CMX", "GJMQZ"), "SILVER": ("SI", "CMX", "HKNUZ"),
             "COPPER": ("HG", "CMX", "HKNUZ"), "PLATINUM": ("PL", "NYM", "FJNV"), "USCRUDE": ("CL", "NYM", "FGHJKMNQUVXZ"), "NATGAS": ("NG", "NYM", "FGHJKMNQUVXZ"), "CORN": ("ZC", "CBT", "HKNUZ"), "WHEAT": ("ZW", "CBT", "HKNUZ"),
             "SOYBEANS": ("ZS", "CBT", "FHKNX"), "SUGAR": ("SB", "NYB", "HKNV"), "COCOA": ("CC", "NYB", "HKNUZ"), "COFFEE": ("KC", "NYB", "HKNUZ"), "US10Y": ("ZN", "CBT", "HMUZ"), "US30Y": ("ZB", "CBT", "HMUZ")}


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
            a, b = (parse_yahoo(get("https://query1.finance.yahoo.com/v8/finance/chart/" + x, params={"range": "6mo", "interval": "1d"}, headers={"User-Agent": "Mozilla/5.0"}).json()) for x in (near, far))
            c = ((a - b) / a / years).dropna()
            if len(c) < 20 or c.abs().median() > 2:
                raise ValueError("too few or implausible prices")
            got[m] = c if now.hour >= 22 else c[c.index < now.tz_localize(None).normalize()]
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
