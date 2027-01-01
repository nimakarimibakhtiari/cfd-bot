"""A stand-in for Trading 212's web service, with the same fields its API specification lists."""
from types import SimpleNamespace as N

LIST = [dict(ticker="VUAGl_EQ", shortName="VUAG", isin="IE00BFMXXD54", name="Vanguard S&P 500 (Acc)", currencyCode="GBP", type="ETF"), dict(ticker="VUAAl_EQ", shortName="VUAA", isin="IE00BFMXXD54", name="Vanguard S&P 500 (Acc)", currencyCode="USD", type="ETF"),
        dict(ticker="SGLNl_EQ", shortName="SGLN", isin="IE00B4ND3602", name="iShares Physical Gold", currencyCode="GBX", type="ETF"), dict(ticker="AAPL_US_EQ", isin="US0378331005", name="Apple", currencyCode="USD", type="STOCK")]


class FakeT212:
    def __init__(x, cash=300.):
        x.cash, x.price, x.own, x.sent, x.queue, x.urls = cash, {"VUAGl_EQ": 100., "SGLNl_EQ": 60., "AAPL_US_EQ": 200.}, {}, [], [], []
        x.shut, x.lost, x.refuse, x.currency, x.list = False, False, False, "GBP", LIST

    def fill(x, t, q): x.cash -= q * x.price[t]; x.own[t] = x.own.get(t, 0) + q; x.own = {k: v for k, v in x.own.items() if abs(v) > 1e-9}

    def __call__(x, method, url, headers=None, json=None, timeout=None, allow_redirects=None):
        assert allow_redirects is False and headers["Authorization"].startswith("Basic "); x.urls.append(url); path = url.split("/api/v0")[1]; ok = lambda b: N(status_code=200, json=lambda: b, text="")
        if path == "/equity/account/summary": return ok({"currency": x.currency, "totalValue": x.cash + sum(q * x.price[t] for t, q in x.own.items()), "cash": {"availableToTrade": x.cash}})
        if path == "/equity/metadata/instruments": return ok(x.list)
        if path == "/equity/positions": return ok([{"instrument": {"ticker": t}, "quantity": q, "currentPrice": x.price[t], "walletImpact": {"currentValue": q * x.price[t], "currency": "GBP"}} for t, q in x.own.items()])
        if path == "/equity/orders": return ok([{"ticker": t, "quantity": q} for t, q in x.queue])
        assert (method, path) == ("POST", "/equity/orders/market") and json["extendedHours"] is False; t, q = json["ticker"], json["quantity"]
        if x.refuse or q * x.price[t] > x.cash + 1e-6 or q < -x.own.get(t, 0) - 1e-9: return N(status_code=400, json=lambda: {}, text="insufficient")
        x.sent.append((t, q)); x.queue.append((t, q)) if x.shut else x.fill(t, q)
        if x.lost: raise OSError("connection lost after sending")
        return ok({"id": 1, "status": "NEW"})
