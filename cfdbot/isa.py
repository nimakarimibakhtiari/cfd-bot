"""Half S&P 500, half gold, in a Trading 212 Stocks ISA. It buys once, then puts the two back to halves when a new month starts.

An ISA cannot hold CFDs, borrow or bet on falls, so the other methods in this bot cannot run there. Of 13 rules an ISA does allow, none beat this plain one (research/isa_ideas.py).
It only ever trades these two funds and leaves everything else in the account alone. Practice mode uses Trading 212's practice service and real money is locked until the owner unlocks it."""
import base64, json, os, time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from . import config, journal, web

FUNDS = {"S&P 500": ("IE00BFMXXD54", "VUAG.L"), "gold": ("IE00B4ND3602", "SGLN.L")}      # Vanguard S&P 500 (Acc) and iShares Physical Gold, both priced in pounds or pence
HOST = {"practice": "https://demo.trading212.com", "live": "https://live.trading212.com"}
PAUSE = 5.5                                     # seconds before each request. Trading 212 allows one look at the account every 5
BAND, NEW = .025, 10                            # leave differences under 2.5% alone, and wait for at least GBP 10 of new money
PENCE = {"GBX": "GBp"}


def quote(symbol):
    """-> (currency, price). Only used to size the first purchase, before Trading 212 shows a price of its own."""
    m = web.get("https://query1.finance.yahoo.com/v8/finance/chart/" + symbol, params={"range": "5d", "interval": "1d"}, headers={"User-Agent": "Mozilla/5.0"}).json()["chart"]["result"][0]["meta"]
    if time.time() - m["regularMarketTime"] > 6 * 86400:
        raise RuntimeError(f"The newest price for {symbol} is too old.")
    return m["currency"], float(m["regularMarketPrice"])


class Trading212:
    def __init__(self, mode, send=None):
        k = [config.secret(f"T212_{mode.upper()}_{x}") for x in ("KEY", "SECRET")]
        self.base, self.send = HOST[mode] + "/api/v0", send or requests.request
        self.head = {"Authorization": "Basic " + base64.b64encode(":".join(k).encode()).decode()}

    def call(self, method, path, body=None):
        time.sleep(PAUSE)
        r = self.send(method, self.base + path, headers=self.head, json=body, timeout=60, allow_redirects=False)
        if r.status_code != 200:
            raise RuntimeError(f"Trading 212 answered {r.status_code} to {path}. {r.text[:200]}")
        return r.json()

    def funds(self):
        """-> {name: (ticker, currency)}"""
        have, out = self.call("GET", "/equity/metadata/instruments"), {}
        for name, (isin, _) in FUNDS.items():
            hit = [x for x in have if x["isin"] == isin and x["currencyCode"] in ("GBP", "GBX")]
            if len(hit) != 1:
                raise RuntimeError(f"Expected one fund for {name} ({isin}) priced in pounds, found {len(hit)}.")
            out[name] = hit[0]["ticker"], hit[0]["currencyCode"]
        return out

    def cash(self):
        x = self.call("GET", "/equity/account/summary")
        if x["currency"] != "GBP":
            raise RuntimeError(f"The account is in {x['currency']}, not pounds.")
        return float(x["cash"]["availableToTrade"])

    def held(self, tickers):
        """-> {ticker: (quantity, worth in pounds)}"""
        out = {t: (0., 0.) for t in tickers}
        for p in self.call("GET", "/equity/positions"):
            if p["instrument"]["ticker"] in out:
                out[p["instrument"]["ticker"]] = float(p["quantity"]), float(p["walletImpact"]["currentValue"])
        return out


def notes(mode, new=None):
    f = config.STATE / f"isa_{mode}.json"
    if new is None:
        return json.loads(f.read_text(encoding="utf8")) if f.exists() else {"given": 0., "month": "", "tried": "", "plan": None}
    config.STATE.mkdir(parents=True, exist_ok=True)
    t = f.with_suffix(".tmp"); t.write_text(json.dumps(new), encoding="utf8"); os.replace(t, f)


def unlocked(use):
    f = config.STATE / "isa_unlocked.json"
    return f.exists() and use <= json.loads(f.read_text(encoding="utf8"))["use_gbp"]


def unlock(c, ask=input, show=print):
    """Only the owner can do this, at the keyboard."""
    use = c["isa"]["use_gbp"]
    if not notes("practice")["given"]:
        show("Run it in practice mode first. Real money stays locked until the practice account has bought both funds.")
        return False
    show(f"This lets the bot buy £{use:g} of two funds with your real money. They can fall: half S&P 500, half gold has dropped 16% from its high in pounds since 2005, and each alone by more than a third. It averaged about 1% a month, not 10%.")
    want = f"I can lose £{use:g}"
    if ask(f"Type exactly: {want}\n> ").strip() != want:
        show("Not unlocked.")
        return False
    config.STATE.mkdir(parents=True, exist_ok=True)
    (config.STATE / "isa_unlocked.json").write_text(json.dumps({"at": journal.now().isoformat(), "use_gbp": use}), encoding="utf8")
    show('Unlocked. Now set mode = "live" under [isa] in config.toml.')
    return True


def prices(funds, held):
    out = {}
    for name, (t, unit) in funds.items():
        q, worth = held[t]
        if q > 0:
            out[t] = worth / q
            continue
        seen, p = quote(FUNDS[name][1])
        if seen != PENCE.get(unit, unit):
            raise RuntimeError(f"{name}: Trading 212 prices it in {unit} but the outside price is in {seen}.")
        out[t] = p / 100 if seen == "GBp" else p
    return out


def step(b, n, use, now, save):
    """One look. Decides a plan (how many of each to own), then moves towards it. A plan stays until it is reached, so a lost answer can never lead to buying twice."""
    day, funds = str(now.date()), b.funds()
    ts = [t for t, _ in funds.values()]
    if [o for o in b.call("GET", "/equity/orders") if o.get("ticker") in ts]:
        return "waiting for an order that is still open"
    held, cash = b.held(ts), b.cash()
    p, mine = prices(funds, held), sum(w for _, w in held.values())
    if not n["plan"]:
        new = max(0., min(use - n["given"], cash * .99))
        new = new if new >= NEW else 0.
        pot = mine + new
        off = max(abs(held[t][1] - pot / 2) for t in ts)
        if pot < NEW:
            return "no money to invest"
        if not new and (n["month"] == day[:7] or off <= BAND * pot):
            n["month"] = day[:7]; save(n)
            return "nothing to do"
        n["plan"] = {"own": {t: int(pot / 2 / p[t] * 100) / 100 for t in ts}, "new": new, "pot": pot}; save(n)
    plan, gap = n["plan"], lambda h: {t: round(n["plan"]["own"][t] - h[t][0], 2) for t in ts}
    small = lambda g: all(abs(q) * p[t] <= BAND * plan["pot"] for t, q in g.items())
    g = gap(held)
    if not small(g):
        if n["tried"] == day:
            return "already tried today, next try tomorrow"
        n["tried"] = day; save(n)
        for t, q in sorted(g.items(), key=lambda x: x[1]):          # sales first, so their money is there for the purchase
            if q > 0:
                q = min(q, int(b.cash() * .995 / p[t] * 100) / 100)
            if q:
                b.call("POST", "/equity/orders/market", {"ticker": t, "quantity": q, "extendedHours": False})
                journal.write("isa_order", ticker=t, quantity=q, about_gbp=round(q * p[t], 2))
                for _ in range(10):
                    if abs(b.held(ts)[t][0] - held[t][0] - q) < .005:
                        break
                else:
                    return "waiting for an order to go through"
        if not small(gap(b.held(ts))):
            return "part done, the rest tomorrow"
    n["given"], n["month"], n["plan"] = n["given"] + plan["new"], day[:7], None; save(n)
    return "bought and balanced" if plan["new"] else "balanced"


def run(c, send=None, now=None):
    x, now = c["isa"], now or datetime.now(ZoneInfo("Europe/London")).replace(tzinfo=None)
    mode, use = x["mode"], float(x["use_gbp"])
    if mode not in HOST:
        return {"result": "off"}
    if mode == "live" and not unlocked(use):
        return {"result": "error: real money is locked. Run 'cfdbot isa-unlock' yourself."}
    if journal.halted():
        return {"result": "halted"}
    if now.weekday() > 4 or not 485 <= now.hour * 60 + now.minute <= 980:
        return {"result": "the London market is shut"}
    try:
        r = step(Trading212(mode, send), notes(mode), use, now, lambda n: notes(mode, n))
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        r = f"error: {type(e).__name__}: {e}"
        journal.tell(f"ISA bot ({mode}): {e}")
    journal.write("isa", mode=mode, result=r)
    return {"mode": mode, "result": r}


def check(c, send=None):
    """Looks, and never trades."""
    mode = c["isa"]["mode"] if c["isa"]["mode"] in HOST else "practice"
    try:
        b = Trading212(mode, send)
        f = b.funds(); h, cash = b.held([t for t, _ in f.values()]), b.cash(); p = prices(f, h)
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        return {"ready": False, "mode": mode, "problem": str(e)}
    n = notes(mode); worth = sum(w for _, w in h.values())
    return {"ready": True, "mode": mode, "will_use_gbp": c["isa"]["use_gbp"], "cash": cash, "funds": {k: {"ticker": t, "price": round(p[t], 2), "own": h[t][0], "worth": round(h[t][1], 2)} for k, (t, _) in f.items()},
            "put_in": round(n["given"], 2), "worth": round(worth, 2), "gain": round(worth - n["given"], 2) if n["given"] else 0, "real_money_unlocked": unlocked(float(c["isa"]["use_gbp"]))}
