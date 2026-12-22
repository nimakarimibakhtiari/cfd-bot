import asyncio, json
from datetime import timedelta
import numpy as np, pandas as pd, pytest
from cfdbot import app, config, filings, journal, news, prices
from cfdbot.broker_ig import IGDemo

M = {"GOLD": {"class": "metal", "epic": "G", "expiry": "MAR-27", "gbp_per_point": 1.0}, "JPYUSD": {"class": "fx", "epic": "J", "expiry": "MAR-27", "gbp_per_point": 1.0, "invert": True}}


class Reply:
    def __init__(s, body, code=200, headers=None): s.body, s.status_code, s.headers, s.content, s.text = body, code, headers or {}, body, str(body)
    def json(s): return s.body


class FakeIG:
    """Keeps positions the way IG does, so orders can be checked by their effect."""
    def __init__(s, status="ACCEPTED"): s.headers, s.pos, s.n, s.log, s.status = {}, {}, 0, [], status
    def post(s, url, **k): return Reply({}, 200, {"CST": "c", "X-SECURITY-TOKEN": "t"})
    def request(s, verb, url, json=None, params=None, headers=None, **k):
        p = url.split("/gateway/deal")[-1] if "/gateway" in url else url.split(":", 2)[-1].split("/", 1)[-1]
        p = "/" + p.lstrip("/")
        if p == "/accounts": return Reply({"accounts": [{"preferred": True, "balance": {"balance": 10000, "profitLoss": 0}}]})
        if p == "/positions": return Reply({"positions": [{"market": {"epic": e, "expiry": "-"}, "position": {"dealId": i, "direction": d, "size": z}} for i, (e, d, z) in s.pos.items()]})
        if p.startswith("/markets/"): return Reply({"dealingRules": {"minDealSize": {"value": 0.1}}})
        if p.startswith("/confirms"): return Reply({"dealStatus": s.status, "reason": "x"})
        if p.startswith("/prices"): return Reply({"prices": [{"snapshotTime": "2026/12/18 00:00:00", "closePrice": {"bid": 149.0, "ask": 151.0}}]})
        assert p == "/positions/otc" and verb == "POST"
        s.log.append((headers.get("_method", "POST"), json))
        if headers.get("_method") == "DELETE":
            e, d, z = s.pos[json["dealId"]]
            assert json["direction"] != d and json["size"] <= z
            z = round(z - json["size"], 2)
            if z: s.pos[json["dealId"]] = (e, d, z)
            else: del s.pos[json["dealId"]]
        else:
            assert json["stopDistance"] > 0 and json["forceOpen"] is True
            s.n += 1; s.pos[f"D{s.n}"] = (json["epic"], json["direction"], json["size"])
        return Reply({"dealReference": "r"})


def ig(fake):
    b = IGDemo(M, http=fake, pause=0)
    b.mark({"GOLD": 2000.0, "JPYUSD": 1 / 150}, "2026-12-21")
    return b


def test_ig_grow_shrink_flip_flat():
    f = FakeIG(); b = ig(f)
    for w in (0.2, 0.3, 0.1, -0.2, 0.0):
        assert b.set_position("GOLD", w, 2000.0, 0.15)["status"] in ("filled",)
        assert b.weights().get("GOLD", 0) == pytest.approx(w, abs=0.0021)


def test_ig_inverted_pair_goes_the_right_way():
    f = FakeIG(); b = ig(f)
    b.set_position("JPYUSD", 0.3, 1 / 150, 0.1)                       # long yen = SELL USD/JPY
    assert f.log[-1][1]["direction"] == "SELL" and b.weights()["JPYUSD"] == pytest.approx(0.3, abs=0.02)
    assert b.history("JPYUSD", 1).iloc[0] == pytest.approx(1 / 150)


def test_ig_too_small_is_skipped_and_rejection_reported():
    b = ig(FakeIG())
    assert b.set_position("GOLD", 0.01, 2000.0, 0.15)["detail"][0][0] == "SKIPPED"
    assert ig(FakeIG("REJECTED")).set_position("GOLD", 0.2, 2000.0, 0.15)["status"] == "problem"


def test_ig_refuses_live_server():
    with pytest.raises(RuntimeError): IGDemo(M, host="https://api.ig.com/gateway/deal", http=FakeIG())


def test_ig_leaves_unknown_positions_alone():
    f = FakeIG(); f.pos["MINE"] = ("OTHER", "BUY", 1.0)
    assert ig(f).weights() == {}


GOOD = '{"tension":85,"stories":[{"headline":"h","market":"oil","direction":1,"confidence":0.7,"sources":["u"]},{"headline":"no source","market":"oil","direction":1,"confidence":0.7,"sources":[]}]}'


def test_news_can_only_cut():
    assert news.multiplier(None) == 0.5
    r = news.read_now(lambda p: "```json\n" + GOOD + "\n```")
    assert r["ok"] and len(r["stories"]) == 1 and news.multiplier(r) == 0.5
    assert news.multiplier(news.read_now(lambda p: '{"tension":0}')) == 1.0
    for bad in ("sorry", '{"tension":900}', '{"tension":"BUY"}'):
        assert news.multiplier(news.read_now(lambda p: bad)) == 0.5
    r["at"], r["tension"] = (journal.now() - timedelta(hours=40)).isoformat(), 10
    assert news.multiplier(r) == 0.5


def test_grok_request_and_key_never_logged():
    seen = {}
    def post(url, body, headers): seen.update(body); return Reply({"output": [{"type": "message", "content": [{"text": GOOD}]}]})
    assert news.grok("q", ["@a"], 1, post) == GOOD
    assert "to_date" not in seen["tools"][0] and seen["tools"][0]["allowed_x_handles"] == ["a"]
    def boom(p): raise RuntimeError("TEST-XAI_API_KEY")
    news.read_now(boom)
    assert "TEST-XAI" not in (config.STATE / "journal.jsonl").read_text()


def table(rows):
    return ('<informationTable xmlns="http://x">' + "".join(f"<infoTable><nameOfIssuer>{n}</nameOfIssuer><cusip>{c}</cusip><value>{v}</value><shrsOrPrnAmt><sshPrnamt>{s}</sshPrnamt></shrsOrPrnAmt></infoTable>" for n, c, v, s in rows) + "</informationTable>").encode()


def test_fund_moves():
    new, old = table([("APPLE", "1", 900, 10), ("APPLE", "1", 900, 10), ("NEWCO", "2", 500, 5)]), table([("APPLE", "1", 900, 40), ("GONE", "3", 100, 1)])
    def get(url, headers=None, **k):
        assert "TEST-SEC_CONTACT" in headers["User-Agent"]
        if "submissions" in url: return Reply({"name": "BERKSHIRE HATHAWAY INC", "filings": {"recent": {"accessionNumber": ["1-1", "9-9", "2-2"], "form": ["13F-HR", "4", "13F-HR"], "filingDate": ["2026-11-14"] * 3, "reportDate": ["2026-09-30"] * 3}}})
        if url.endswith("index.json"): return Reply({"directory": {"item": [{"name": "primary_doc.xml"}, {"name": "t.xml"}]}})
        return Reply(new if "/11/" in url else old)
    r = filings.fund_moves("Berkshire", get=get)
    assert {m["issuer"]: m["move"] for m in r["moves"]} == {"APPLE": "cut", "NEWCO": "new", "GONE": "sold out"}
    with pytest.raises(RuntimeError): filings.fund_moves("citadel", get=get)          # wrong company behind the id


def test_speculators_and_politicians():
    rows = [{"report_date_as_yyyy_mm_dd": f"2026-12-{16 - i:02d}T00", "noncomm_positions_long_all": 100 - i, "noncomm_positions_short_all": 10, "open_interest_all": 200} for i in range(15)] * 2
    assert filings.speculator_positions("gold", get=lambda *a, **k: Reply(rows))["percentile_vs_history"] == 1.0
    day = journal.now().date().isoformat()
    t = {"id": "1", "public_date": day, "transaction_type": "Purchase", "ticker": "NVDA", "asset_class": "stock", "branch": "congress", "filer_name": "A"}
    rows = [t, {**t, "id": "2", "filer_name": "B"}, {**t, "id": "3", "filer_name": "C"}, {**t, "id": "4", "ticker": "X"}, {**t, "id": "5", "public_date": None}]
    r = filings.politician_trades("nvda", get=lambda u: Reply(rows))
    assert r["found"] == 3 and r["bought_by_3_or_more_members_in_30_days"] == {"NVDA": ["A", "B", "C"]}


def test_connector_over_the_real_protocol(close):
    from mcp import Client
    from cfdbot.mcp_server import server
    c = close.copy(); c.index = pd.bdate_range(end=journal.now().date(), periods=len(c)); prices.merge(c)
    async def go():
        async with Client(server) as s:
            names = {t.name for t in (await s.list_tools()).tools}
            assert names == {"bot_status", "todays_signals", "run_paper_day", "halt_trading", "market_news", "log_news", "update_prices", "trader_posts", "fund_moves", "politician_trades", "speculator_positions", "web_research", "scan_watchlist", "watchlist_status", "uk_politician_holdings", "politician_updates", "companion_readings"}
            assert not (await s.call_tool("run_paper_day", {})).is_error
            assert not (await s.call_tool("todays_signals", {"market": "gold"})).is_error
            assert not (await s.call_tool("halt_trading", {"reason": "test"})).is_error
            assert "halted" in str((await s.call_tool("run_paper_day", {})).content).lower()
    asyncio.run(go())
    assert journal.halted()


ROLL = {"GOLD": {"class": "metal", "gbp_per_point": 1.0, "contracts": [{"epic": "G1", "expiry": "MAR-27", "expiry_date": "2027-03-19"}, {"epic": "G2", "expiry": "JUN-27", "expiry_date": "2027-06-18"}]}}


def test_contracts_roll_by_themselves():
    from datetime import date
    f = FakeIG()
    def at(d, status="ACCEPTED"):
        f.status = status
        b = IGDemo(ROLL, http=f, pause=0, today=d); b.mark({"GOLD": 2000.0}, str(d)); return b
    b = at(date(2027, 3, 1)); b.set_position("GOLD", 0.2, 2000.0, 0.15)
    assert [p[0] for p in f.pos.values()] == ["G1"] and not b.needs_roll("GOLD")
    b = at(date(2027, 3, 15)); assert b.needs_roll("GOLD")
    b.set_position("GOLD", 0.2, 2000.0, 0.15)
    assert [p[0] for p in f.pos.values()] == ["G2"] and b.weights()["GOLD"] == pytest.approx(0.2, abs=0.0021)
    b = at(date(2027, 6, 15)); b.set_position("GOLD", 0.2, 2000.0, 0.15)
    assert not f.pos                                                                # nothing left to roll into: go flat, open nothing


def test_failed_roll_never_doubles_up():
    from datetime import date
    f = FakeIG(); f.pos["D"] = ("G1", "BUY", 1.0); f.status = "REJECTED"
    b = IGDemo(ROLL, http=f, pause=0, today=date(2027, 3, 16)); b.mark({"GOLD": 2000.0}, "x")
    assert b.set_position("GOLD", 0.2, 2000.0, 0.15)["status"] == "problem"
    assert all(k == "DELETE" for k, _ in f.log)                                     # no new position was opened


def test_yahoo_prices():
    ts = [int(pd.Timestamp(d, tz="America/New_York").timestamp()) for d in ("2026-12-18", "2026-12-21", "2026-12-22")]
    def get(url, params, headers):
        if "/NG" in url or "/6J" in url: raise RuntimeError("429")
        return Reply({"chart": {"result": [{"meta": {"exchangeTimezoneName": "America/New_York"}, "timestamp": ts, "indicators": {"quote": [{"close": [150.0, None, 160.0]}]}}]}})
    r = prices.from_yahoo(["GOLD", "JPYUSD", "NATGAS", "BUND"], get, 0, pd.Timestamp("2026-12-22 15:00", tz="UTC"))
    d = pd.read_csv(prices.path(), index_col=0)
    assert r["updated"] == 2 and set(r["failed"]) == {"NATGAS", "BUND"}
    assert list(d.index) == ["2026-12-18"] and d.GOLD.iloc[0] == 150 and d.JPYUSD.iloc[0] == pytest.approx(1 / 150)      # today's unfinished bar is left out
    prices.from_yahoo(["GOLD"], get, 0, pd.Timestamp("2026-12-22 22:30", tz="UTC"))
    assert pd.read_csv(prices.path(), index_col=0).GOLD.iloc[-1] == 160


def test_logged_reading_gets_the_same_checks():
    s = {"headline": "h", "market": "oil", "direction": -1, "confidence": 0.3, "sources": ["@Reuters"]}
    r = news.log_reading({"tension": 55, "stories": [s, {**s, "market": "TSLA"}]}, "claude reading X")
    assert r["source"] == "claude reading X" and len(r["stories"]) == 1 and news.multiplier(r) == 1.0
    with pytest.raises(ValueError): news.log_reading({"tension": 500}, "x")


def test_carry_from_contracts():
    assert prices.contract_pair("GOLD", "2026-12-22") == ("GCG27.CMX", "GCJ27.CMX", pytest.approx(2 / 12))
    assert prices.contract_pair("US500", "2026-12-22")[:2] == ("ESH27.CME", "ESM27.CME")
    assert prices.contract_pair("USCRUDE", "2026-12-22")[:2] == ("CLG27.NYM", "CLH27.NYM")
    days = pd.bdate_range("2026-11-02", "2026-12-21", tz="America/New_York")
    def get(url, params, headers):
        px = 82.0 if "CLG27" in url else 81.0
        return Reply({"chart": {"result": [{"meta": {"exchangeTimezoneName": "America/New_York"}, "timestamp": [int(d.timestamp()) for d in days], "indicators": {"quote": [{"close": [px] * len(days)}]}}]}})
    r = prices.carry_from_yahoo(["USCRUDE", "BUND"], get, 0, pd.Timestamp("2026-12-22 23:00", tz="UTC"))
    assert r == {"carry_updated": 1, "carry_failed": {}} and prices.load_carry().USCRUDE.iloc[-1] == pytest.approx(1 / 82 * 12)


def yahoo(days, px):
    return Reply({"chart": {"result": [{"meta": {"exchangeTimezoneName": "America/New_York"}, "timestamp": [int(d.timestamp()) for d in days], "indicators": {"quote": [{"close": list(px)}]}}]}})


def test_contracts_are_joined_and_a_change_is_not_a_gain():
    from cfdbot.broker_paper import Paper
    days = pd.bdate_range("2025-01-02", "2027-03-31", tz="America/New_York")
    base = np.linspace(100, 120, len(days)) * (1 + 0.01 * np.sin(np.arange(len(days))))
    level, down, b = {"GCG27": 1.0, "GCJ27": 1.5, "GCM27": 1.2}, set(), Paper({"GOLD": "metal"})
    def get(url, params, headers):
        code = url.rsplit("/", 1)[1].split(".")[0]
        if code in down or code not in level: raise RuntimeError("no answer")
        start = {"GCM27": 300}.get(code, 0)                                   # the third contract has a short history of its own
        end = (days <= pd.Timestamp(today[0], tz="America/New_York")).sum()
        return yahoo(days[start:end], base[start:end] * level[code])
    today = [None]
    def day(d):
        today[0] = d
        r = prices.from_yahoo(["GOLD"], get, 0, pd.Timestamp(d + " 23:00", tz="UTC"))
        c = prices.load(["GOLD"])
        b.mark({"GOLD": c.GOLD.iloc[-1]}, d, c, prices.contracts())
        return c, r
    truth = pd.Series(base, days.tz_localize(None))
    def same(c): return np.allclose(c.GOLD.pct_change().dropna(), truth[c.index].pct_change().dropna())
    c, _ = day("2026-12-23")
    assert prices.contracts()["GOLD"] == "GCG27.CMX" and same(c)
    b.set_position("GOLD", 0.3, c.GOLD.iloc[-1], .15)
    before = b.account()[0]
    c, _ = day("2027-01-04")
    assert prices.contracts()["GOLD"] == "GCJ27.CMX" and same(c) and c.GOLD.iloc[-1] == pytest.approx(truth["2027-01-04"] * 1.5)
    assert abs(b.account()[0] / before - 1 - 0.3 * (truth["2027-01-04"] / truth["2026-12-23"] - 1)) < 0.001   # the real move and the roll cost, not +50%
    down.add("GCJ27")
    _, r = day("2027-01-05")
    assert "GOLD" in r["failed"] and same(prices.load(["GOLD"]))                # one failed download leaves the history alone
    down.clear()
    day("2027-01-06"); c, _ = day("2027-03-08")
    assert prices.contracts()["GOLD"] == "GCM27.CMX" and same(c) and len(c) > 550
    c, _ = day("2027-03-09")
    assert same(c)


def test_todays_bar_waits_for_new_york():
    s = pd.Series([1.0, 2.0], pd.to_datetime(["2026-07-20", "2026-07-21"]))
    assert len(prices.finished(s, pd.Timestamp("2026-07-21 20:30", tz="UTC"))) == 1                       # 16:30 in New York
    assert len(prices.finished(s, pd.Timestamp("2026-07-21 21:30", tz="UTC"))) == 2                       # 22:30 in London in summer


def test_paper_day_with_missing_markets(close):
    c = close.iloc[:600].drop(columns=["BUND", "GILT"]); prices.merge(c)
    r = app.run_day(config.load(), today=c.index[-1])
    assert r["result"] == "ok" and set(r["skipped"]) == {"BUND", "GILT"} and r["orders"]


def test_perplexity_answer_and_sources(monkeypatch):
    from cfdbot import news
    monkeypatch.setenv("PERPLEXITY_API_KEY", "k")
    seen = {}
    def post(url, body, headers):
        seen.update(url=url, **body)
        return Reply({"output": [{"type": "search_results", "results": [{"id": 1, "title": "T", "url": "https://a.example", "snippet": "s"}]},
                                 {"type": "message", "content": [{"type": "output_text", "text": "Yes.", "annotations": []}]}]})
    r = news.research("Does it work?", post)
    assert r == {"answer": "Yes.", "sources": [{"title": "T", "url": "https://a.example", "date": None}]}
    assert seen["url"] == "https://api.perplexity.ai/v1/agent" and seen["tools"] == [{"type": "web_search"}]


def test_winter_gas_gap_is_kept_but_a_unit_error_is_not():
    days = pd.bdate_range("2026-08-03", "2026-12-21", tz="America/New_York")
    def get(scale): return lambda url, params, headers: yahoo(days, np.full(len(days), 3.24 if "NGG27" in url else 2.35 * scale))
    now = pd.Timestamp("2026-12-22 09:00", tz="UTC")
    assert prices.carry_from_yahoo(["NATGAS"], get(1), 0, now)["carry_updated"] == 1 and prices.load_carry().NATGAS.iloc[-1] > 3
    assert "NATGAS" in prices.carry_from_yahoo(["NATGAS"], get(100), 0, now)["carry_failed"]


def test_funds_reporting_in_thousands_and_funds_gone_quiet():
    t = table([("AMAZON", "1", 220, 1000), ("FOX", "2", 60, 1000)])
    assert {o["issuer"]: o["value_usd"] for o in filings.parse_13f(t).values()} == {"AMAZON": 220_000, "FOX": 60_000}
    def get(url, headers=None, **k):
        if "submissions" in url: return Reply({"name": "Scion Asset Management, LLC", "filings": {"recent": {"accessionNumber": ["1-1", "2-2"], "form": ["13F-HR"] * 2, "filingDate": ["2025-11-03"] * 2, "reportDate": ["2025-09-30"] * 2}}})
        return Reply({"directory": {"item": [{"name": "t.xml"}]}}) if url.endswith("index.json") else Reply(t)
    assert filings.fund_moves("scion", get=get)["warning"].startswith("NO RECENT FILING")


def test_a_missing_next_contract_never_freezes_the_price():
    days = pd.bdate_range("2025-01-02", "2027-04-30", tz="America/New_York")
    base = np.linspace(100, 120, len(days)) * (1 + 0.01 * np.sin(np.arange(len(days))))
    truth, today = pd.Series(base, days.tz_localize(None)), [None]
    def get(url, params, headers):                                            # the April contract never appears, and February ends on 25 January
        code = url.rsplit("/", 1)[1].split(".")[0]
        if code not in ("GCG27", "GC=F"): raise RuntimeError("no answer")
        stop = min(pd.Timestamp(today[0]), pd.Timestamp("2027-01-25")) if code == "GCG27" else pd.Timestamp(today[0])
        n = (days.tz_localize(None) <= stop).sum()
        return yahoo(days[:n], base[:n] * (1.0 if code == "GCG27" else 0.9))
    seen = []
    for d in pd.bdate_range("2026-12-21", "2027-02-12"):
        today[0] = d
        prices.from_yahoo(["GOLD"], get, 0, pd.Timestamp(f"{d.date()} 23:00", tz="UTC"))
        c = prices.load(["GOLD"]).GOLD.dropna()
        seen.append((d - c.index[-1]).days)
        assert np.allclose(c.pct_change().dropna(), truth[c.index].pct_change().dropna())
    assert prices.contracts()["GOLD"] == "GC=F" and max(seen) <= 6 and seen[-1] == 0


def test_connector_explains_a_missing_key(monkeypatch):
    monkeypatch.delenv("PERPLEXITY_API_KEY")
    from mcp.server.mcpserver.exceptions import ToolError
    from cfdbot import mcp_server
    with pytest.raises(ToolError, match="PERPLEXITY_API_KEY is not set"):
        mcp_server.web_research("x")


def test_politician_watch_shows_each_report_once():
    day = journal.now().date().isoformat()
    us = [{"id": str(i), "public_date": day, "filer_name": "A", "ticker": "T"} for i in range(250)]
    mp = {"id": 7, "publishedDate": day, "updatedDates": [], "summary": "s", "member": {"nameDisplayAs": "MP"}, "fields": [{"name": "OrganisationName", "value": "Shell"}]}
    lord = {"value": {"member": {"nameDisplayAs": "Lord"}, "interestCategories": [{"name": "Category 1: Employment", "interests": [{"id": 1, "interest": "no"}]}, {"name": "Category 2: Shareholdings etc. (b)", "interests": [{"id": 9, "interest": "BP plc (interest ceased 1 May 2026)", "createdWhen": day + "T00:00:00", "lastAmendedWhen": None}]}]}}
    def get(url, params=None):
        return Reply(us) if "kadoa" in url else Reply({"totalResults": 1, "items": [mp if "interests-api" in url else lord]})
    r = filings.politician_watch(get)
    assert r["us_trades"]["new"] == 250 and [x["holding"][:5] for x in r["uk_holdings"]["items"]] in (["Shell", "BP pl"], ["BP pl", "Shell"])
    us.append({**us[0], "id": "new"})
    r = filings.politician_watch(get)
    assert r["us_trades"]["new"] == 1 and r["uk_holdings"]["new"] == 0
    def broken(url, params=None):
        if "kadoa" in url: raise RuntimeError("down")
        return get(url, params)
    assert "error" in filings.politician_watch(broken)["us_trades"] and filings.politician_watch(get)["us_trades"]["new"] == 0


def test_watchlist_is_complete_and_stays_in_budget():
    from cfdbot import news
    w = news.watchlist()
    assert sum(len(v) for k, v in w.items() if k.startswith("people")) == sum(len(v) for k, v in w.items() if k.startswith("companies")) == 1000
    asked = []
    def ask(prompt, handles):
        asked.append(handles); return '{"tension":50,"stories":[{"headline":"h","market":"oil","direction":1,"confidence":0.5,"sources":["u"]}]}', 0.2
    core, rest = news.batches()
    r = news.scan_watchlist(ask)
    assert r["spent_today_usd"] <= 1.5 + 0.2 and asked[0] == core[0] and all(len(h) <= 20 for h in asked)
    n = len(asked)
    assert news.scan_watchlist(ask)["accounts_read"] == 0 and len(asked) == n        # nothing more today
    assert r["today"] == {"oil": 1.0}
    def nokey(*a): raise RuntimeError("XAI_API_KEY is not set")
    (config.STATE / "journal.jsonl").unlink()
    assert "XAI_API_KEY" in news.scan_watchlist(nokey)["problem"] and not journal.read("watch")


def test_watchlist_cannot_touch_trades_until_proven(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from cfdbot import news
    now = [datetime(2026, 1, 1, 22, tzinfo=timezone.utc)]
    monkeypatch.setattr(journal, "now", lambda: now[0])
    r, story = np.random.default_rng(0), lambda d: [{"market": "oil", "direction": d, "confidence": 1.0}]
    side = 1
    for i in range(130):
        journal.write("day", day=str(now[0].date()), moves={"USCRUDE": side * (0.004 + 0.01 * r.normal())})   # yesterday's view was a little right
        side = 1 if r.random() < 0.5 else -1
        journal.write("watch", ok=True, stories=story(side))
        if i == 60:
            assert news.watch_multiplier({"USCRUDE": -side}) == {"USCRUDE": 1.0}                                # right so far, but too few days
        now[0] += timedelta(days=1)
    assert news.watch_score()["proven"]
    journal.write("watch", ok=True, stories=story(1))
    assert news.watch_multiplier({"USCRUDE": -0.1, "GOLD": 0.1}) == {"USCRUDE": 0.5, "GOLD": 1.0} and news.watch_multiplier({"USCRUDE": 0.1}) == {"USCRUDE": 1.0}


def test_companions_read_jobs_prices_and_bitcoin():
    from cfdbot import companions
    now = pd.Timestamp("2026-12-22 23:00", tz="UTC")
    days, n = pd.date_range("2024-12-24", "2026-12-22", tz="America/New_York"), 729
    def get(jobs, slope):
        def g(url, params=None, headers=None):
            if "bls.gov" in url:
                m = pd.period_range("2024-01", "2026-11", freq="M")
                return Reply({"Results": {"series": [{"data": [{"year": str(x.year), "period": f"M{x.month:02d}", "value": "-" if i == 3 else str(4 + jobs * i / 35)} for i, x in enumerate(m)][::-1]}]}})
            return yahoo(days, 100 * np.exp(np.linspace(0, slope, n) + 0.02 * np.sin(np.arange(n))))
        return g
    reading = lambda j, s: companions.index_fund(get(j, s), now)["reading"]
    assert [reading(1, -0.3), reading(1, 0.3), reading(-1, -0.3)] == ["step out", "hold", "hold"]
    assert 0 < companions.bitcoin(get(1, 0.9), now)["hold_pct_of_account"] <= 10 and companions.bitcoin(get(1, -0.9), now)["hold_pct_of_account"] == 0
    assert "error" in companions.check(get(1, 0.3), pd.Timestamp("2027-06-01", tz="UTC"))["index_fund"]                 # old jobs data gives no reading


def test_gas_pays_a_holding_fee_and_others_pay_to_roll():
    from cfdbot.broker_paper import Paper
    b = Paper({"NATGAS": "energy", "GOLD": "metal"})
    b.mark({}, "2026-03-20")
    for m in ("NATGAS", "GOLD"):
        b.set_position(m, 0.5, 100.0, 0.2)
    cash = b.account()[0]
    b.mark({"NATGAS": 100.0, "GOLD": 100.0}, "2026-04-19", contracts={"NATGAS": "NGK26.NYM", "GOLD": "GC=F"})               # 30 nights, across a quarter end
    paid = cash - b.account()[0]
    assert paid == pytest.approx(5000 * 0.03 * 30 / 365 + 5000 * 2 * b.side("GOLD"), rel=0.01)


def test_european_bonds_come_from_a_fund_over_cash_and_pay_quarterly_rolls():
    days = pd.bdate_range("2025-01-01", periods=400, tz="Europe/Berlin")
    px = {"EXHD.DE": np.linspace(100, 110, 400), "XEON.DE": np.linspace(100, 105, 400)}

    class R:
        def __init__(self, s): self.s = s
        def json(self): return {"chart": {"result": [{"meta": {"exchangeTimezoneName": "Europe/Berlin"}, "timestamp": [int(d.timestamp()) for d in days],
                                                       "indicators": {"quote": [{"close": [1.0] * 400}], "adjclose": [{"adjclose": list(px[self.s])}]}}]}}
    now = pd.Timestamp("2027-01-05 23:00", tz="UTC")
    r = prices.from_yahoo(["BUND"], lambda url, **k: R(url.rsplit("/", 1)[1]), 0, now)
    assert r == {"updated": 1, "failed": {}}
    b = prices.load(["BUND"]).BUND
    assert b.iloc[-1] / b.iloc[0] == pytest.approx(1.10 / 1.05)
    from cfdbot.broker_paper import Paper
    p, names = Paper({"BUND": "bond"}), prices.contracts()
    p.mark({}, "2026-03-20", contracts=names)
    p.set_position("BUND", 0.3, 100.0, 0.05)
    cash = p.account()[0]
    p.mark({"BUND": 100.0}, "2026-04-02", contracts=names)
    assert cash - p.account()[0] == pytest.approx(3000 * 2 * p.side("BUND"), rel=0.01)


def test_a_new_contract_is_filled_in_from_the_joined_series_then_followed():
    days = pd.bdate_range("2025-01-02", "2026-12-23", tz="America/New_York")
    base, today = np.linspace(100, 110, len(days)), [None]
    def get(url, params, headers):
        code, n = url.rsplit("/", 1)[1], (days.tz_localize(None) <= today[0]).sum()
        if code == "ZN=F": return yahoo(days[:n], base[:n])
        if code == "ZNH27.CBT": return yahoo(days[400:n], base[400:n] * 1.02)
        raise RuntimeError("no answer")
    for d in ("2026-12-22", "2026-12-23"):
        today[0] = pd.Timestamp(d)
        assert prices.from_yahoo(["US10Y"], get, 0, pd.Timestamp(d + " 23:00", tz="UTC"))["failed"] == {}
        c = prices.load(["US10Y"]).US10Y
        assert np.allclose(c.pct_change().dropna(), pd.Series(base).pct_change().dropna()[:len(c) - 1]) and prices.contracts()["US10Y"] == "ZNH27.CBT"


def test_a_zero_price_counts_as_missing():
    days = pd.bdate_range("2026-12-14", periods=3, tz="America/New_York")
    assert list(prices.parse_yahoo(yahoo(days, [5.0, 0.0, 6.0]).json())) == [5.0, 6.0]


def test_a_broken_joined_series_does_not_wipe_a_good_contract():
    days = pd.bdate_range("2025-04-01", "2026-12-22", tz="America/New_York")        # Yahoo's cocoa series had a single day on 22 December 2026
    def get(url, params, headers): return yahoo(days[-1:], [6000.0]) if "CC=F" in url else yahoo(days, np.linspace(5000, 6000, len(days)))
    assert prices.from_yahoo(["COCOA"], get, 0, pd.Timestamp("2026-12-22 23:00", tz="UTC"))["failed"] == {}
    assert prices.load(["COCOA"]).COCOA.notna().sum() == len(days)
