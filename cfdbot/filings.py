"""Who really holds what, from official records.
  fund_moves          : SEC Form 13F. US-listed long holdings, up to 45 days after the quarter ends. No shorts, no cash.
  politician_trades   : every trade reported by US senators, representatives and senior White House or cabinet officials.
  uk_politicians      : shareholdings registered by MPs and peers. The UK has no trade reports, only registers of larger holdings.
  speculator_positions: CFTC weekly report on futures. Tuesday's positions, published on Friday."""
import json, re, time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from . import config, web

# name -> (SEC id, word that must appear in the SEC's own name for it)
FUNDS = {"berkshire": (1067983, "berkshire"), "bridgewater": (1350694, "bridgewater"), "renaissance": (1037389, "renaissance"), "citadel": (1423053, "citadel"),
         "pershing square": (1336528, "pershing"), "scion": (1649339, "scion"), "soros": (1029160, "soros"), "tiger global": (1167483, "tiger"), "appaloosa": (1656456, "appaloosa"),
         "duquesne": (1536411, "duquesne"), "two sigma": (1179392, "two sigma"), "de shaw": (1009207, "shaw"), "millennium": (1273087, "millennium"), "point72": (1603466, "point72"), "aqr": (1167557, "aqr")}
US_TRADES = "https://raw.githubusercontent.com/kadoa-org/congress-trading-monitor/main/public/data/trades.json"
UK_MPS = "https://interests-api.parliament.uk/api/v1/Interests"
UK_LORDS = "https://members-api.parliament.uk/api/LordsInterests/Register"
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


def politician_trades(search="", days=90, get=web.get, limit=200):
    """The newest 5,000 US reports (about three months) from the House Clerk, the Senate and the Office of Government Ethics, through Kadoa's open dataset."""
    since, rows, buyers = (date.today() - timedelta(days=days)).isoformat(), [], {}
    for t in get(US_TRADES).json():
        public, buy = t.get("public_date") or t.get("filing_date") or "", str(t.get("transaction_type", "")).startswith("Purchase")
        if public < since:
            continue
        if buy and t.get("ticker") and t.get("asset_class") == "stock" and t.get("branch") == "congress" and public >= (date.today() - timedelta(days=30)).isoformat():
            buyers.setdefault(t["ticker"], set()).add(t["filer_name"])
        if search.lower() in f"{t.get('ticker')} {t.get('filer_name')} {t.get('asset_name')} {t.get('office')} {t.get('agency')}".lower():
            rows.append({"id": t["id"], "public": public, "traded": t.get("transaction_date"), "who": t.get("filer_name"), "office": t.get("office") or t.get("agency"), "ticker": t.get("ticker"),
                         "asset": str(t.get("asset_name"))[:80], "type": t.get("transaction_type"), "amount": t.get("amount_range_label"), "late": bool(t.get("is_late")), "source": t.get("doc_url")})
    rows.sort(key=lambda r: r["public"], reverse=True)
    return {"found": len(rows), "trades": rows[:limit], "bought_by_3_or_more_members_in_30_days": {k: sorted(v) for k, v in sorted(buyers.items(), key=lambda x: -len(x[1])) if len(v) >= 3},
            "warning": "Reports come up to 45 days after the trade. In our 2013-2026 test, buying what Congress bought once it was public made 8.2% a year against 11.2% for the S&P 500."}


def uk_politicians(search="", days=None, get=web.get, limit=200):
    """Shareholdings on the registers of MPs and peers. With days, only entries added or changed in that time."""
    rows, since = [], (date.today() - timedelta(days=days)).isoformat() if days else ""
    skip, total = 0, 1
    while skip < total:
        j = get(UK_MPS, params={"CategoryId": 8, "Take": 20, "Skip": skip, "SortOrder": "PublishingDateDescending"}).json()
        for x in j["items"]:
            f = {k["name"]: k.get("value") for k in x["fields"]}
            rows.append({"id": f"mp-{x['id']}-{max([x['publishedDate'], *x['updatedDates']])}", "house": "Commons", "who": x["member"]["nameDisplayAs"], "holding": f.get("OrganisationName") or x["summary"], "changed": max([x["publishedDate"], *x["updatedDates"]]),
                         "ended": f.get("EndDate"), "size": f.get("ShareholdingThreshold")})
        total, skip = j["totalResults"], skip + 20
    skip, total = 0, 1
    while skip < total:
        j = get(UK_LORDS, params={"page": skip // 20}).json()
        for x in j["items"]:
            for c in x["value"].get("interestCategories") or []:
                for i in c["interests"] if "shareholding" in c["name"].lower() else []:
                    day = str(i.get("lastAmendedWhen") or i.get("createdWhen") or "")[:10]
                    rows.append({"id": f"lord-{i['id']}-{day}", "house": "Lords", "who": x["value"]["member"]["nameDisplayAs"], "holding": i["interest"].strip()[:150], "changed": day, "ended": "ceased" if "interest ceased" in i["interest"] else None, "size": c["name"]})
        total, skip = j["totalResults"], skip + 20
    rows = [r for r in rows if r["changed"] >= since and search.lower() in f"{r['who']} {r['holding']}".lower()]
    rows.sort(key=lambda r: r["changed"], reverse=True)
    return {"found": len(rows), "holdings": rows[:limit], "warning": "These are registers of larger holdings, not trades. MPs have 28 days to report a change. Prices and exact dates are not given."}


def politician_watch(get=web.get):
    """Everything new since the last check, from the US and both UK houses. The first check shows the last seven days."""
    f = config.STATE / "politicians.json"
    old = set(json.loads(f.read_text(encoding="utf8"))) if f.exists() else None
    out, seen, week = {}, set(old or ()), (date.today() - timedelta(days=7)).isoformat()
    for name, load, key, when in (("us_trades", lambda: politician_trades(days=60, get=get, limit=None), "trades", "public"), ("uk_holdings", lambda: uk_politicians(days=60, get=get, limit=None), "holdings", "changed")):
        try:
            r = load()
        except Exception as e:
            out[name] = {"error": f"{type(e).__name__}: {e}"[:150]}
            continue
        new = [x for x in r[key] if (x["id"] not in old if old is not None else x[when] >= week)]
        seen |= {x["id"] for x in r[key]}
        out[name] = {"new": len(new), "items": new[:100], "warning": r["warning"], **({k: r[k] for k in r if k.startswith("bought_by")})}
    config.STATE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(sorted(seen)), encoding="utf8")
    return out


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
