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


# Free prices for the pretend account. Unofficial and for personal use. A leading 1/ means inverted. Yahoo's joined-up futures series
# (GC=F and so on) jump whenever the contract changes, and spot currencies leave out the interest that a dated contract earns or pays.
# So wherever a single contract is listed (CONTRACTS below) its own history is followed, and these symbols only fill in.
YAHOO = {"US500": "ES=F", "USTECH": "NQ=F", "GERMANY40": "^GDAXI", "FTSE100": "^FTSE", "JAPAN225": "^N225", "HONGKONG": "^HSI", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "AUDUSD": "AUDUSD=X",
         "NZDUSD": "NZDUSD=X", "JPYUSD": "1/JPY=X", "CADUSD": "1/CAD=X", "CHFUSD": "1/CHF=X", "MXNUSD": "1/MXN=X", "GOLD": "GC=F", "SILVER": "SI=F", "COPPER": "HG=F", "PLATINUM": "PL=F", "USCRUDE": "CL=F",
         "NATGAS": "NG=F", "CORN": "ZC=F", "WHEAT": "ZW=F", "SOYBEANS": "ZS=F", "SUGAR": "SB=F", "COCOA": "CC=F", "COFFEE": "KC=F", "US10Y": "ZN=F", "US30Y": "ZB=F", "US5Y": "ZF=F"}
# Yahoo has no European bond futures. A government bond fund with dividends added back, divided by a cash fund, moves almost the same way
# (monthly correlation with the future 0.92 to 0.99 over 2013 to March 2024).
FUNDS = {"BUND": "EXHD.DE/XEON.DE", "BOBL": "EXHC.DE/XEON.DE", "GILT": "IGLT.L/XSTR.L", "BTP": "IITB.MI/XEON.DE", "OAT": "IFRB.AS/XEON.DE",
         "GERMANY40": "^GDAXI/XEON.DE"}                                         # the DAX counts dividends, so taking off interest gives the future
YAHOO.update(FUNDS)


def parse_yahoo(j, invert=False, adjusted=False):
    r = j["chart"]["result"][0]
    zone = r["meta"]["exchangeTimezoneName"]
    day = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(zone).tz_localize(None).normalize()
    s = pd.Series(r["indicators"]["adjclose"][0]["adjclose"] if adjusted else r["indicators"]["quote"][0]["close"], day, dtype=float).dropna()
    s = s[~s.index.duplicated(keep="last") & (s != 0)]             # a zero is a missing price
    return 1 / s if invert else s


def fetch(symbol, get, span):
    def one(s, **kw):
        return parse_yahoo(get("https://query1.finance.yahoo.com/v8/finance/chart/" + s, params={"range": span, "interval": "1d"}, headers={"User-Agent": "Mozilla/5.0"}).json(), **kw)
    top, slash, bottom = symbol.partition("/")
    if not slash:
        return one(symbol)
    if top == "1":
        return one(bottom, invert=True)
    fund, cash = one(top, adjusted=True), one(bottom, adjusted=True)
    return (100 * fund / cash.reindex(cash.index.union(fund.index)).ffill(limit=5).reindex(fund.index)).dropna()


def finished(s, now):
    """Drop today's bar until 17:00 in New York, because until then it is still moving."""
    ny = now.tz_convert("America/New_York")
    return s if ny.hour >= 17 else s[s.index < ny.tz_localize(None).normalize()]


def sources():
    """Market -> [symbol its prices come from, date of the last contract change or null]."""
    f = config.STATE / "contracts.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


def dated(symbol):
    """True for one single futures contract, such as GCG27.CMX."""
    return symbol.endswith((".CME", ".CMX", ".NYM", ".CBT", ".NYB"))


def contracts():
    return {m: x[0] for m, x in sources().items()}


def join(old, new, since):
    """Keep the old history up to `since`, scaled so both contracts agree on that day, then follow the new one. The contract change itself is not a price move."""
    old = old.dropna()
    k = new[since] / old[since] if since in new.index and since in old.index else 1.0       # already joined: the scale is right
    return pd.concat([old[:since] * k, new[new.index > since]])


def from_yahoo(markets, get=web.get, pause=0.5, now=None):
    """Two years of closes per market. Futures markets follow one contract at a time and are joined properly when it changes.
    If the next contract is missing, the current one is kept. If that has ended too, Yahoo's joined-up series takes over, so a price never freezes."""
    now, got, failed, used = pd.Timestamp(now or journal.now()), {}, {}, sources()
    table = load(list(markets)) if path().exists() else pd.DataFrame(columns=list(markets))
    today = now.tz_convert("America/New_York").tz_localize(None).normalize()

    def closes(symbol):
        time.sleep(pause)
        return finished(fetch(symbol, get, "2y"), now)

    for m in markets:
        if m not in YAHOO:
            failed[m] = "not on Yahoo"
            continue
        try:
            if m not in CONTRACTS:
                got[m], used[m] = closes(YAHOO[m]), [YAHOO[m], None]
                continue
            nearest, (was, since), old = contract_pair(m, now.date())[0], used.get(m, [None, None]), table[m].dropna()
            following = bool(was) and dated(was) and len(old) > 0 or bool(since)
            error = None
            for sym in dict.fromkeys([nearest, was or nearest, YAHOO[m]]):
                try:
                    s = closes(sym)
                except Exception as e:
                    error = error or e
                    continue
                if not following:
                    got[m], used[m] = s, [sym, None]
                    if sym != YAHOO[m] and len(s) < 480:          # a newer contract: the joined-up series fills in the time before it
                        try:
                            before = closes(YAHOO[m])
                            both = before.index.intersection(s.index)
                            if not len(both) or before.index[0] >= s.index[0]:
                                raise ValueError("the joined-up series is no longer than the contract")
                            got[m], used[m] = join(before, s, both[0]), [sym, str(both[0].date())]
                        except Exception:
                            if len(s) < 340:                      # not enough history alone, so try the joined-up series by itself
                                del got[m], used[m]
                                continue
                    break
                if (today - s.index[-1]).days > 5 or (sym == YAHOO[m] != was and (today - old.index[-1]).days <= 3):
                    continue                                     # an ended contract, or just a hiccup: try again tomorrow
                if sym != was:
                    both = old.index.intersection(s.index)
                    if not len(both):
                        continue
                    since = str(both[-1].date())
                got[m], used[m] = join(old, s, pd.Timestamp(since)) if since else s, [sym, since]
                break
            else:
                raise error or RuntimeError("no usable contract")
        except Exception as e:
            failed[m] = f"{type(e).__name__}: {e}"[:120]
    if got:
        if path().exists():
            pd.read_csv(path(), index_col=0, parse_dates=True).drop(columns=[m for m in got if m in CONTRACTS or m in FUNDS], errors="ignore").to_csv(path())
        merge(pd.DataFrame(got))
        (config.STATE / "contracts.json").write_text(json.dumps(used, indent=1), encoding="utf8")
    return {"updated": len(got), "failed": failed}


# Carry: the price gap between two neighbouring contracts, as a yearly rate. Positive when the nearer one is dearer, so holding long is paid.
# market -> (contract code, exchange, months to use)
CONTRACTS = {"US500": ("ES", "CME", "HMUZ"), "USTECH": ("NQ", "CME", "HMUZ"), "JAPAN225": ("NIY", "CME", "HMUZ"), "EURUSD": ("6E", "CME", "HMUZ"), "GBPUSD": ("6B", "CME", "HMUZ"), "JPYUSD": ("6J", "CME", "HMUZ"), "AUDUSD": ("6A", "CME", "HMUZ"),
             "CADUSD": ("6C", "CME", "HMUZ"), "CHFUSD": ("6S", "CME", "HMUZ"), "NZDUSD": ("6N", "CME", "HMUZ"), "MXNUSD": ("6M", "CME", "HMUZ"), "GOLD": ("GC", "CMX", "GJMQZ"), "SILVER": ("SI", "CMX", "HKNUZ"),
             "COPPER": ("HG", "CMX", "HKNUZ"), "PLATINUM": ("PL", "NYM", "FJNV"), "USCRUDE": ("CL", "NYM", "FGHJKMNQUVXZ"), "NATGAS": ("NG", "NYM", "FGHJKMNQUVXZ"), "CORN": ("ZC", "CBT", "HKNUZ"), "WHEAT": ("ZW", "CBT", "HKNUZ"),
             "SOYBEANS": ("ZS", "CBT", "FHKNX"), "SUGAR": ("SB", "NYB", "HKNV"), "COCOA": ("CC", "NYB", "HKNUZ"), "COFFEE": ("KC", "NYB", "HKNUZ"), "US10Y": ("ZN", "CBT", "HMUZ"), "US30Y": ("ZB", "CBT", "HMUZ"), "US5Y": ("ZF", "CBT", "HMUZ")}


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
