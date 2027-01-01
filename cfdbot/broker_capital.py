"""Capital.com connection for the same-day method, demo or live. Written from their public API page (open-api.capital.com, January 2027).

Demo is the default. Live works only after the owner has run 'cfdbot go-live' and typed the amount they can lose."""
import time
from datetime import timedelta, timezone
import pandas as pd
import requests
from . import config

HOSTS = {"demo": "https://demo-api-capital.backend-capital.com", "live": "https://api-capital.backend-capital.com"}


class BrokerError(RuntimeError):
    pass


class Capital:
    def __init__(self, env="demo", http=None, pause=0.15):
        self.env, self.host, self.pause, self.h = env, HOSTS[env], pause, http or requests.Session()
        self.name = "capital-" + env
        self.login()

    def login(self):
        p = f"CAPITAL_{self.env.upper()}_"
        r = self.h.post(self.host + "/api/v1/session", json={"identifier": config.secret(p + "EMAIL"), "password": config.secret(p + "API_PASSWORD")},
                        headers={"X-CAP-API-KEY": config.secret(p + "API_KEY")}, timeout=20, allow_redirects=False)
        if r.status_code != 200:
            raise BrokerError(f"Capital.com {self.env} sign-in failed ({r.status_code}).")
        self.token = {"CST": r.headers["CST"], "X-SECURITY-TOKEN": r.headers["X-SECURITY-TOKEN"]}

    def call(self, verb, path, body=None, **params):
        """Reads are retried. An order is sent once and never repeated blindly: the caller checks what happened instead."""
        for k in range(3 if verb == "GET" else 1):
            time.sleep(self.pause * (1 + 10 * k))
            try:
                r = self.h.request(verb, self.host + "/api/v1" + path, json=body, params=params or None, headers=self.token, timeout=20, allow_redirects=False)
            except requests.RequestException as e:
                err = type(e).__name__
                continue
            if r.status_code == 200:
                return r.json()
            err = str(r.status_code)
            if r.status_code == 401:                             # the session ends after 10 quiet minutes
                self.login()
                if verb != "GET":                                # refused before it was acted on, so once more is safe
                    r = self.h.request(verb, self.host + "/api/v1" + path, json=body, headers=self.token, timeout=20, allow_redirects=False)
                    if r.status_code == 200:
                        return r.json()
                    err = str(r.status_code)
            elif r.status_code == 400:
                try:
                    err += " " + str(r.json().get("errorCode", ""))
                except ValueError:
                    pass
                break
        raise BrokerError(f"Capital.com {path.split('?')[0]} failed: {err}")

    def account(self):
        a = self.call("GET", "/accounts")["accounts"]
        a = [x for x in a if x.get("preferred")] or a
        b = a[0]["balance"]
        return {"equity": float(b["balance"]) + float(b.get("profitLoss") or 0), "currency": a[0]["currency"]}     # balance leaves out open trades

    def market(self, epic):
        d = self.call("GET", f"/markets/{epic}")
        s, r, i = d["snapshot"], d["dealingRules"], d["instrument"]
        return {"bid": float(s["bid"]), "offer": float(s["offer"]), "open": s["marketStatus"] == "TRADEABLE", "smallest": float(r["minDealSize"]["value"]),
                "step": float((r.get("minSizeIncrement") or r["minDealSize"])["value"]), "currency": i["currency"], "lot": float(i.get("lotSize") or 1)}

    def value_per_point(self, market_currency, account_currency, lot=1.0):
        """Account money gained when one contract moves one point."""
        if market_currency == account_currency:
            return lot
        for epic, flip in ((account_currency + market_currency, True), (market_currency + account_currency, False)):
            try:
                m = self.market(epic)
            except BrokerError:
                continue
            rate = (m["bid"] + m["offer"]) / 2
            return lot / rate if flip else lot * rate
        raise BrokerError(f"No exchange rate between {market_currency} and {account_currency}")

    def bars(self, epic, now, days=35, resolution="MINUTE_30"):
        """Open and close prices (middle of bid and offer), New York time. Fetched in ten-day pieces, because one call returns at most 1,000."""
        out, end = {}, pd.Timestamp(now).tz_convert("UTC")
        start = end - timedelta(days=days)
        while start < end:
            stop = min(start + timedelta(days=10), end)
            f = "%Y-%m-%dT%H:%M:%S"
            for p in self.call("GET", f"/prices/{epic}", resolution=resolution, max=1000, **{"from": start.strftime(f), "to": stop.strftime(f)})["prices"]:
                mid = lambda q: (float(q["bid"]) + float(q["ask"])) / 2
                out[pd.Timestamp(p["snapshotTimeUTC"], tz="UTC")] = (mid(p["openPrice"]), mid(p["closePrice"]))
            start = stop
        d = pd.DataFrame.from_dict(out, orient="index", columns=["open", "close"]).sort_index()
        d.index = pd.DatetimeIndex(d.index).tz_convert("America/New_York").tz_localize(None)
        return d

    def positions(self, epic=None):
        return [{"id": x["position"]["dealId"], "epic": x["market"]["epic"], "size": float(x["position"]["size"]) * (1 if x["position"]["direction"] == "BUY" else -1), "level": float(x["position"]["level"])}
                for x in self.call("GET", "/positions")["positions"] if epic in (None, x["market"]["epic"])]

    def confirm(self, ref):
        last = {}
        for _ in range(6):
            try:
                last = self.call("GET", f"/confirms/{ref}")
                if last.get("dealStatus"):
                    return last
            except BrokerError:
                pass
            time.sleep(self.pause * 5)
        return last

    def open(self, epic, size, stop_distance):
        """size: positive buys, negative sells. Returns the deal number and price. Raises unless the broker confirms it."""
        ref = self.call("POST", "/positions", {"epic": epic, "direction": "BUY" if size > 0 else "SELL", "size": abs(size), "guaranteedStop": False, "trailingStop": False, "stopDistance": round(stop_distance, 1)})["dealReference"]
        c = self.confirm(ref)
        if c.get("dealStatus") != "ACCEPTED":
            raise BrokerError(f"order not accepted: {c.get('dealStatus', 'no confirmation')} {c.get('reason') or c.get('rejectReason') or ''}".strip())
        ids = [x["dealId"] for x in c.get("affectedDeals") or [] if x.get("status") in (None, "OPENED")] or [c["dealId"]]
        return ids[0], float(c["level"])

    def close(self, deal):
        c = self.confirm(self.call("DELETE", f"/positions/{deal}")["dealReference"])
        if c.get("dealStatus") != "ACCEPTED":
            raise BrokerError(f"close not accepted: {c.get('dealStatus', 'no confirmation')}")
        return float(c["level"])
