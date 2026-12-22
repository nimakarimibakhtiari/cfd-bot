"""IG demo account. The address is fixed to the demo server; there is no switch for a live one.

Each market needs an 'epic' (IG's name for it), 'expiry' and 'gbp_per_point' in config.toml. Use 'cfdbot find "gold"'
to look them up. Set 'price_epic' to the undated market, because dated contracts have too little history for the signals. Use 'cfdbot check' and compare gbp_per_point against the deal ticket on IG's site before relying on it."""
import json, math, time
from datetime import date
import pandas as pd
import requests
from . import config

HOST = "https://demo-api.ig.com/gateway/deal"


class IGDemo:
    name = "ig-demo"

    def __init__(self, markets, host=HOST, http=None, pause=1.1, today=None):
        if host != HOST and not host.startswith("http://127.0.0.1:"):
            raise RuntimeError("Only IG's demo server is allowed.")
        self.m, self.host, self.pause = markets, host, pause
        self.active = {k: config.active_contract(v, today or date.today()) for k, v in markets.items()}
        self.f = config.STATE / "ig_demo.json"
        self.s = json.loads(self.f.read_text(encoding="utf8")) if self.f.exists() else {}
        self.h = http or requests.Session()
        self.h.headers.update({"X-IG-API-KEY": config.secret("IG_DEMO_API_KEY"), "Accept": "application/json; charset=UTF-8", "Content-Type": "application/json"})
        r = self.h.post(self.host + "/session", json={"identifier": config.secret("IG_DEMO_USERNAME"), "password": config.secret("IG_DEMO_PASSWORD")},
                        headers={"VERSION": "2"}, timeout=30, allow_redirects=False)
        if r.status_code != 200:
            raise RuntimeError(f"IG demo sign-in failed ({r.status_code}).")
        self.h.headers.update({"CST": r.headers["CST"], "X-SECURITY-TOKEN": r.headers["X-SECURITY-TOKEN"]})
        self._pos = None

    def call(self, verb, path, version, body=None, **params):
        time.sleep(self.pause)                                   # IG allows 60 requests a minute per app
        hd = {"VERSION": version}
        if verb == "DELETE":                                     # IG takes DELETE-with-body as a POST
            verb, hd["_method"] = "POST", "DELETE"
        r = self.h.request(verb, self.host + path, json=body, params=params or None, headers=hd, timeout=30, allow_redirects=False)
        if r.status_code != 200:
            code = ""
            try:
                code = r.json().get("errorCode", "")
            except ValueError:
                pass
            raise RuntimeError(f"IG {path.split('?')[0]} answered {r.status_code} {code}")
        return r.json()

    def search(self, text):
        return [{k: x.get(k) for k in ("epic", "instrumentName", "expiry", "bid", "offer")} for x in self.call("GET", "/markets", "1", searchTerm=text)["markets"]]

    def details(self, epic):
        return self.call("GET", f"/markets/{epic}", "3")

    def history(self, market, days):
        x = self.call("GET", f"/prices/{self.m[market].get('price_epic') or self.active[market]['epic']}/DAY/{days}", "2")["prices"]
        mid = {}
        for p in x:
            b, a = p["closePrice"].get("bid"), p["closePrice"].get("ask")
            if b and a:
                mid[pd.Timestamp(p["snapshotTime"].split(" ")[0].replace(":", "-").replace("/", "-"))] = (a + b) / 2
        x = pd.Series(mid, name=market, dtype=float)
        return 1 / x if self.m[market].get("invert") else x

    def quote(self, m, price):
        """The strategy's price -> (IG's price, direction). IG quotes USD/JPY where the strategy uses JPY/USD, so both flip."""
        return (1 / price, -1) if self.m[m].get("invert") else (price, 1)

    def mark(self, price, day, close=None, contracts=None):
        self.price = price
        eq = [a for a in self.call("GET", "/accounts", "1")["accounts"] if a.get("preferred")][0]["balance"]
        eq = float(eq["balance"]) + float(eq["profitLoss"])
        prev = self.s.get("previous", eq) if self.s.get("day") == day else self.s.get("equity", eq)
        self.s = {"day": day, "previous": prev, "equity": eq, "peak": max(eq, self.s.get("peak", eq))}
        config.STATE.mkdir(parents=True, exist_ok=True)
        self.f.write_text(json.dumps(self.s), encoding="utf8")

    def account(self):
        return self.s["equity"], self.s["peak"], self.s["previous"]

    def positions(self):
        if self._pos is None:
            self._pos = {}
            back = {e: k for k, v in self.m.items() for e in [v.get("epic")] + [x["epic"] for x in v.get("contracts", [])] if e}
            for x in self.call("GET", "/positions", "2")["positions"]:
                m = back.get(x["market"]["epic"])
                if m:                                            # positions the bot does not know about are left alone
                    sign = 1 if x["position"]["direction"] == "BUY" else -1
                    self._pos.setdefault(m, []).append({"id": x["position"]["dealId"], "size": sign * float(x["position"]["size"]), "epic": x["market"]["epic"]})
        return self._pos

    def needs_roll(self, m):
        """True when a position sits in a contract other than the active one."""
        a = self.active.get(m)
        return bool(a) and any(p["epic"] != a["epic"] for p in self.positions().get(m, []))

    def weights(self):
        out = {}
        for m, ps in self.positions().items():
            if m not in self.price:
                raise RuntimeError(f"Open position in {m} but no price for it")
            q, sign = self.quote(m, self.price[m])
            out[m] = sign * sum(p["size"] for p in ps) * self.m[m]["gbp_per_point"] * q / self.s["equity"]
        return out

    def confirm(self, ref):
        for _ in range(5):
            try:
                c = self.call("GET", f"/confirms/{ref}", "1")
                return c.get("dealStatus"), c.get("reason")
            except RuntimeError:
                time.sleep(self.pause)
        return "UNKNOWN", "no confirmation"

    def close(self, p, size):
        ref = self.call("DELETE", "/positions/otc", "1", {"dealId": p["id"], "epic": None, "expiry": None, "direction": "SELL" if p["size"] > 0 else "BUY", "size": size,
                                                          "level": None, "orderType": "MARKET", "quoteId": None, "timeInForce": None})["dealReference"]
        return self.confirm(ref)

    def set_position(self, m, weight, price, vol):
        k = self.m[m]
        price, sign = self.quote(m, price)
        want = sign * weight * self.s["equity"] / (price * k["gbp_per_point"])
        want = math.copysign(math.floor(abs(want) * 100 + 1e-9) / 100, want)        # round towards zero
        now_in, done = self.active[m], []
        every = self.positions().get(m, [])
        have = [p for p in every if now_in and p["epic"] == now_in["epic"]]
        for p in (p for p in every if p not in have):            # roll: leave old contracts first, then rebuild in the new one
            done.append(self.close(p, abs(p["size"])))
            if done[-1][0] != "ACCEPTED":                        # never hold both contracts by accident
                self._pos = None
                return {"status": "problem", "detail": done}
        if not now_in:
            want = 0.0
        cur = sum(p["size"] for p in have)
        # close first: everything if flipping or going flat, otherwise just the excess
        cut = abs(cur) if want * cur <= 0 else max(0.0, abs(cur) - abs(want))
        for p in have:
            q = round(min(abs(p["size"]), cut), 2)
            if q <= 0:
                continue
            done.append(self.close(p, q))
            cut -= q
            cur -= math.copysign(q, p["size"])
        add = round(want - cur, 2)
        if abs(add) >= 0.01 and (want * add > 0):
            low = float(self.details(now_in["epic"])["dealingRules"]["minDealSize"]["value"])
            if abs(add) < low:
                done.append(("SKIPPED", f"smaller than IG's minimum of {low}"))
            else:
                ref = self.call("POST", "/positions/otc", "2", {"epic": now_in["epic"], "expiry": now_in["expiry"], "direction": "BUY" if add > 0 else "SELL", "size": abs(add),
                    "orderType": "MARKET", "currencyCode": k.get("currency", "GBP"), "forceOpen": True, "guaranteedStop": False, "level": None, "limitDistance": None, "limitLevel": None,
                    "quoteId": None, "stopLevel": None, "stopDistance": round(price * vol / 16 * 8, 1)})["dealReference"]   # emergency stop: 8 normal days away
                done.append(self.confirm(ref))
        self._pos = None
        bad = [d for d in done if d[0] not in ("ACCEPTED", "SKIPPED")]
        return {"status": "problem" if bad else "filled" if done else "unchanged", "detail": done}
