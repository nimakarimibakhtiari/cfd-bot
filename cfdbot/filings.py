"""Who really holds what, from official records.
  fund_moves          : SEC Form 13F. US-listed long holdings, up to 45 days after the quarter ends. No shorts, no cash.
  politician_trades   : US House disclosures (community dataset built from the Clerk's filings).
  speculator_positions: CFTC weekly report on futures. Tuesday's positions, published on Friday."""
import re, time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from . import config, web

# name -> (SEC id, word that must appear in the SEC's own name for it)
FUNDS = {"berkshire": (1067983, "berkshire"), "bridgewater": (1350694, "bridgewater"), "renaissance": (1037389, "renaissance"), "citadel": (1423053, "citadel"),
         "pershing square": (1336528, "pershing"), "scion": (1649339, "scion"), "soros": (1029160, "soros"), "tiger global": (1167483, "tiger"), "appaloosa": (1656456, "appaloosa"),
         "duquesne": (1536411, "duquesne"), "two sigma": (1179392, "two sigma"), "de shaw": (1009207, "shaw"), "millennium": (1273087, "millennium"), "point72": (1603466, "point72"), "aqr": (1167557, "aqr")}
HOUSE = "https://raw.githubusercontent.com/TattooedHead/house-stock-watcher-data/main/data/all_transactions.json"
CFTC = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
CONTRACTS = {"GOLD": "GOLD - COMMODITY EXCHANGE INC.", "SILVER": "SILVER - COMMODITY EXCHANGE INC.", "EURUSD": "EURO FX - CHICAGO MERCANTILE EXCHANGE", "GBPUSD": "BRITISH POUND - CHICAGO MERCANTILE EXCHANGE",
             "JPYUSD": "JAPANESE YEN - CHICAGO MERCANTILE EXCHANGE", "AUDUSD": "AUSTRALIAN DOLLAR - CHICAGO MERCANTILE EXCHANGE", "CADUSD": "CANADIAN DOLLAR - CHICAGO MERCANTILE EXCHANGE",
             "CHFUSD": "SWISS FRANC - CHICAGO MERCANTILE EXCHANGE", "PLATINUM": "PLATINUM - NEW YORK MERCANTILE EXCHANGE", "US10Y": "UST 10Y NOTE - CHICAGO BOARD OF TRADE"}


def _sec(url, get):
    time.sleep(0.15)                                             # the SEC allows 10 requests a second
    return get(url, headers={"User-Agent": "cfd-bot personal research " + config.secret("SEC_CONTACT")})


def parse_13f(xml):
    out = {}
    for e in ET.fromstring(xml).iter():
        if e.tag.split("}")[-1] == "infoTable":
            v = {x.tag.split("}")[-1]: (x.text or "").strip() for x in e.iter()}
            k = (v["cusip"].upper(), v.get("putCall", "").upper())
            o = out.setdefault(k, {"issuer": v["nameOfIssuer"], "option": v.get("putCall") or None, "shares": 0, "value_usd": 0})
            o["shares"] += int(float(v["sshPrnamt"]))
            o["value_usd"] += int(float(v["value"]))
    per_share = sorted(o["value_usd"] / o["shares"] for o in out.values() if o["shares"] and not o["option"])
    if per_share and per_share[len(per_share) // 2] < 1:         # some funds still report in thousands of dollars, the pre-2023 way
        for o in out.values():
            o["value_usd"] *= 1000
    return out


def compare(new, old):
    rows = []
    for k in new.keys() | old.keys():
        a, b = new.get(k), old.get(k)
        n, o = (a or {"shares": 0})["shares"], (b or {"shares": 0})["shares"]
        move = "new" if not o else "sold out" if not n else "added" if n > o * 1.02 else "cut" if n < o * 0.98 else None
        if move:
            rows.append({"issuer": (a or b)["issuer"], "option": (a or b)["option"], "move": move, "shares_before": o, "shares_now": n, "value_usd": (a or b)["value_usd"]})
    return sorted(rows, key=lambda r: -r["value_usd"])


def fund_moves(fund, top=25, get=web.get):
    key = fund.lower().strip()
    if key not in FUNDS:
        raise ValueError("Unknown fund. Known: " + ", ".join(FUNDS))
    cik, word = FUNDS[key]
    s = _sec(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", get).json()
    if word not in s["name"].lower():
        raise RuntimeError(f"SEC id {cik} belongs to {s['name']}, not {fund}. Fix FUNDS in filings.py.")
    r = s["filings"]["recent"]
    f = [dict(acc=a, filed=d, period=p) for a, t, d, p in zip(r["accessionNumber"], r["form"], r["filingDate"], r["reportDate"]) if t == "13F-HR"][:2]
    if len(f) < 2:
        raise RuntimeError("Fewer than two 13F filings found.")
    tables = []
    for x in f:
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{x['acc'].replace('-', '')}/"
        names = [i["name"] for i in _sec(base + "index.json", get).json()["directory"]["item"]]
        xml = [n for n in names if n.lower().endswith(".xml") and "primary_doc" not in n.lower()]
        if not xml:
            raise RuntimeError("No holdings table in " + x["acc"])
        tables.append(parse_13f(_sec(base + xml[0], get).content))
    old = (date.today() - date.fromisoformat(f[0]["period"])).days
    late = f"NO RECENT FILING: the latest is for {f[0]['period']}, {old} days ago. This fund may have stopped filing or changed its filing name. " if old > 140 else ""
    return {"fund": s["name"], "quarter_end": f[0]["period"], "filed": f[0]["filed"], "days_old": old, "holdings": len(tables[0]),
            "moves": compare(*tables)[:top], "warning": late + "Old news by design: positions are as of quarter end, long US-listed holdings only. They may already be sold or hedged."}


def politician_trades(search="", days=90, get=web.get):
    rows, since = [], datetime.now() - timedelta(days=days)
    for t in get(HOUSE).json():
        try:
            d = datetime.strptime(t["disclosure_date"], "%m/%d/%Y")
        except (ValueError, TypeError):
            continue
        if d >= since and search.lower() in f"{t['ticker']} {t['representative']} {t['asset_description']}".lower():
            rows.append({k: t[k] for k in ("disclosure_date", "transaction_date", "representative", "ticker", "type", "amount", "source_url")} | {"_d": d})
    rows.sort(key=lambda r: r.pop("_d"), reverse=True)
    return {"trades": rows[:100], "warning": "In our 2014-2018 test, buying after disclosure had no statistically reliable edge."}


def speculator_positions(market, weeks=156, get=web.get):
    m = market.upper()
    if m not in CONTRACTS:
        raise ValueError("Known markets: " + ", ".join(CONTRACTS))
    r = get(CFTC, params={"$where": f"market_and_exchange_names='{CONTRACTS[m]}'", "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": weeks}).json()
    net = [(x["report_date_as_yyyy_mm_dd"][:10], (float(x["noncomm_positions_long_all"]) - float(x["noncomm_positions_short_all"])) / float(x["open_interest_all"])) for x in r]
    if len(net) < 20:
        raise RuntimeError("Too little history returned.")
    v = sorted(n for _, n in net)
    return {"market": m, "as_of": net[0][0], "net_share_of_open_interest": round(net[0][1], 3), "four_weeks_ago": round(net[4][1], 3), "percentile_vs_history": round(sum(x <= net[0][1] for x in v) / len(v), 2), "weeks": len(v),
            "warning": "In our tests since 1988, copying big speculators lost money after costs. A very high or low percentile means a crowded trade, not a tip."}
