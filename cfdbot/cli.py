import argparse, json, sys
import pandas as pd
from . import alerts, app, companions, config, daytrader, filings, funded, isa, journal, news, prices, report

HELP = {"run": "do today's cycle", "signals": "show what the strategy wants", "status": "account and scoreboard", "report": "write state/report.html", "news": "ask Grok for today's news", "watch": "scan the 2,000 X accounts on the watchlist, up to the daily budget", "politicians": "show new trades and holdings reported by US and UK politicians", "companions": "readings for the index fund and Bitcoin beside the bot", "log-news": "record a news reading from a JSON file",
        "find": "search IG's markets by name", "check": "show IG's details for the markets in config.toml", "backfill": "download price history from IG demo", "update": "download the latest prices (Yahoo in paper mode, IG in ig-demo mode)",
        "import": "load prices from a CSV file", "sameday": "run the same-day Nasdaq method through today's US session (demo or live, see [sameday] in config.toml)", "sameday-paper": "score the same-day method on free prices with pretend money", "funded": "run the same-day method through today's US session on a funded-account test in MetaTrader 5 (see [funded] in config.toml)", "alerts": "score AlgoXFlow's option alerts against real option prices, as a slightly late follower", "funded-check": "look at the MetaTrader 5 account and say whether everything is ready. Never trades",
        "isa": "the S&P 500 and gold in a Trading 212 Stocks ISA: practice or live, see [isa] in config.toml", "isa-check": "look at the Trading 212 account and say whether everything is ready. Never trades", "isa-keys": "put in the Trading 212 key and secret: isa-keys practice, or isa-keys live", "isa-unlock": "allow the ISA bot to use real money (you have to type the loss you accept)",
        "preflight": "check whether the demo record is good enough for live", "go-live": "unlock live trading for the same-day method (you have to type the loss you accept)",
        "halt": "stop trading", "resume": "allow trading again after a halt"}


def main(argv=None):
    a = argparse.ArgumentParser("cfdbot", description="CFD trading bot. Pretend money and demo by default")
    s = a.add_subparsers(dest="cmd", required=True)
    for k, h in HELP.items():
        p = s.add_parser(k, help=h)
        if k in ("find", "import", "halt", "log-news", "isa-keys"):
            p.add_argument("text")
    x = a.parse_args(argv)
    c = config.load()
    show = lambda v: print(json.dumps(v, indent=1, default=str))
    if x.cmd == "run":
        r = app.run_day(c)
        show(r)
        report.build()
        return 1 if "error" in r["result"] or r["result"] == "halted" else 0
    if x.cmd == "signals":
        p, _ = app.plan(c, prices.load(list(app.usable(c))).dropna(how="all"))
        print(pd.DataFrame(p).T[["trend", "skew", "carry", "forecast", "target", "problem"]].to_string())
    elif x.cmd == "status":
        show({"halted": journal.halted(), "add_next_contract": app.expiring(c), **app.scoreboard()})
    elif x.cmd == "report":
        print(report.build())
    elif x.cmd == "news":
        show(news.read_now())
    elif x.cmd == "watch":
        show(news.scan_watchlist())
    elif x.cmd == "sameday":
        r = daytrader.run_session(c)
        show(r)
        return 1 if str(r["result"]).startswith(("error", "halted")) else 0
    elif x.cmd == "sameday-paper":
        show(daytrader.paper_update())
    elif x.cmd in ("funded", "funded-check"):
        try:
            r = funded.run(c) if x.cmd == "funded" else funded.check(c)
        except RuntimeError as e:
            show({"ready": False, "result": f"error: {e}"})
            return 1
        show(r)
        if x.cmd == "funded-check":
            return 0 if r["ready"] else 1
        return 1 if str(r["result"]).startswith(("error", "halted")) else 0
    elif x.cmd in ("isa", "isa-check"):
        r = isa.run(c) if x.cmd == "isa" else isa.check(c)
        show(r)
        return 1 if str(r.get("result")).startswith("error") or r.get("ready") is False else 0
    elif x.cmd == "isa-keys":
        if x.text not in isa.HOST:
            print("Say which: isa-keys practice, or isa-keys live")
            return 1
        return 0 if isa.save_keys(x.text) else 1
    elif x.cmd == "isa-unlock":
        if not isa.unlock(c) or not isa.save_keys("live"):
            return 1
        isa.switch("live")
        print("Real money is on. The next weekday run at 10:05am uses it.")
        return 0
    elif x.cmd == "alerts":
        show(alerts.update())
    elif x.cmd == "preflight":
        show(daytrader.preflight(c))
    elif x.cmd == "go-live":
        return 0 if daytrader.go_live(c) else 1
    elif x.cmd == "companions":
        show(companions.check())
    elif x.cmd == "politicians":
        show(filings.politician_watch())
    elif x.cmd == "log-news":
        j = json.loads(open(x.text, encoding="utf8").read())
        show(news.log_reading(j, j.get("source", "file"), "watch" if j.get("from_watchlist") else "news"))
    elif x.cmd == "update" and c["bot"]["mode"] == "paper":
        show({**prices.from_yahoo(list(c["markets"])), **prices.carry_from_yahoo(list(c["markets"]))})
    elif x.cmd == "halt":
        journal.halt("By hand: " + x.text)
    elif x.cmd == "resume":
        print("Was halted because:", journal.halted() or "it was not halted")
        if journal.halted() and input("Type RESUME to allow trading again: ") == "RESUME":
            journal.resume()
    elif x.cmd == "import":
        prices.merge(pd.read_csv(x.text, index_col=0, parse_dates=True))
    else:
        from .broker_ig import IGDemo
        ms = {k: v for k, v in c["markets"].items() if v.get("epic") or v.get("contracts")}
        ig = IGDemo(ms)
        if x.cmd == "find":
            show(ig.search(x.text))
        elif x.cmd == "check":
            for k, v in ms.items():
                d = ig.details((ig.active[k] or v["contracts"][-1])["epic"])
                i = d["instrument"]
                show({k: {"name": i["name"], "expiry": i["expiry"], "contractSize": i.get("contractSize"), "valueOfOnePip": i.get("valueOfOnePip"), "onePipMeans": i.get("onePipMeans"),
                          "currencies": [z["code"] for z in i.get("currencies") or []], "minDealSize": d["dealingRules"]["minDealSize"], "your_gbp_per_point": v.get("gbp_per_point")}})
        else:                                                    # IG allows 10,000 price points a week
            budget = 9500 if x.cmd == "backfill" else 600
            have = pd.read_csv(prices.path(), index_col=0) if prices.path().exists() else pd.DataFrame()
            for k in ms:
                n = 345 if x.cmd == "backfill" else 8
                if x.cmd == "backfill" and k in have and have[k].notna().sum() >= 330:
                    continue
                if n > budget:
                    print("Weekly price allowance nearly used. Run backfill again next week for:", k, "onwards")
                    break
                budget -= n
                prices.merge(ig.history(k, n).to_frame())
            show(prices.carry_from_yahoo(list(ms)))              # carry comes from exchange contracts in both modes
    return 0


if __name__ == "__main__":
    sys.exit(main())
