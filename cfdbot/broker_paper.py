"""Pretend broker. Fills at the latest close plus half the spread and slippage, and pays a roll cost each quarter."""
import json
from . import config
from .backtest import SPREAD_BP, SLIP_BP


class Paper:
    name = "paper"

    def __init__(self, classes, start=10_000.0):
        self.cls, self.f = classes, config.STATE / "paper.json"
        self.s = json.loads(self.f.read_text()) if self.f.exists() else {"cash": start, "peak": start, "previous": start, "pos": {}, "marked": None}

    def save(self):
        config.STATE.mkdir(parents=True, exist_ok=True)
        tmp = self.f.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.s, indent=1))
        tmp.replace(self.f)

    def side(self, m):
        return (SPREAD_BP[self.cls[m]] / 2 + SLIP_BP) / 1e4

    def mark(self, price, day):
        """Move open positions to the new prices. price: market -> close. Each pos is {'gbp': signed size, 'price': p}."""
        if self.s["marked"] == day:
            return
        self.s["previous"] = self.s["cash"]
        for m, p in self.s["pos"].items():
            if price.get(m):
                move = price[m] / p["price"] - 1
                self.s["cash"] += p["gbp"] * move
                p["gbp"], p["price"] = p["gbp"] * (1 + move), price[m]
            if self.s["marked"] and (int(day[5:7]) - 1) // 3 != (int(self.s["marked"][5:7]) - 1) // 3:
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
        self.s["pos"][m] = {"gbp": new, "price": price}
        if abs(new) < 1e-9:
            del self.s["pos"][m]
        self.save()
        return {"status": "filled", "traded_gbp": round(new - old, 2)}
