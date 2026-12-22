"""Pretend broker. Fills at the latest close plus half the spread and slippage, and pays for every contract change or holding fee."""
import json
from datetime import date
from . import config
from .backtest import HOLD_FEE, side_cost
from .prices import dated


class Paper:
    name = "paper"

    def __init__(self, classes, start=10_000.0):
        self.cls, self.f = classes, config.STATE / "paper.json"
        self.s = json.loads(self.f.read_text(encoding="utf8")) if self.f.exists() else {"cash": start, "peak": start, "previous": start, "pos": {}, "marked": None}

    def save(self):
        config.STATE.mkdir(parents=True, exist_ok=True)
        tmp = self.f.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.s, indent=1), encoding="utf8")
        tmp.replace(self.f)

    def side(self, m):
        return side_cost(m, self.cls[m])

    def mark(self, price, day, close=None, contracts=None):
        """Move open positions to the new prices. price: market -> close. With close (the price table), gains are measured inside today's
        table, so a switch to a new contract does not look like a price move. A switch costs one round trip of spread."""
        if self.s["marked"] == day:
            return
        self.s["previous"], contracts = self.s["cash"], contracts or {}
        for m, p in self.s["pos"].items():
            start = p["price"]
            if close is not None and m in close and self.s["marked"]:
                then = close[m].dropna()[:self.s["marked"]]
                start = float(then.iloc[-1]) if len(then) else start
            if price.get(m):
                move = price[m] / start - 1
                self.s["cash"] += p["gbp"] * move
                p["gbp"], p["price"] = p["gbp"] * (1 + move), price[m]
            now_in, quarter = contracts.get(m), lambda d: (int(d[5:7]) - 1) // 3
            if now_in and dated(now_in):
                rolled = p.get("contract") not in (None, now_in)
            else:
                rolled = bool(self.s["marked"]) and quarter(day) != quarter(self.s["marked"])
            p["contract"] = now_in
            if m in HOLD_FEE:
                nights = (date.fromisoformat(day) - date.fromisoformat(self.s["marked"])).days if self.s["marked"] else 0
                self.s["cash"] -= abs(p["gbp"]) * HOLD_FEE[m] * nights / 365
            elif rolled:
                self.s["cash"] -= abs(p["gbp"]) * 2 * self.side(m)
        self.s["peak"], self.s["marked"] = max(self.s["peak"], self.s["cash"]), day
        self.save()

    def account(self):
        return self.s["cash"], self.s["peak"], self.s["previous"]

    def weights(self):
        e = max(self.s["cash"], 1e-9)
        return {m: p["gbp"] / e for m, p in self.s["pos"].items()}

    def set_position(self, m, weight, price, vol):
        old = self.s["pos"].get(m, {"gbp": 0.0})["gbp"]
        new = weight * self.s["cash"]
        self.s["cash"] -= abs(new - old) * self.side(m)
        self.s["pos"][m] = {**self.s["pos"].get(m, {}), "gbp": new, "price": price}
        if abs(new) < 1e-9:
            del self.s["pos"][m]
        self.save()
        return {"status": "filled", "traded_gbp": round(new - old, 2)}
