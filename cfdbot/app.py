"""One daily run: prices -> strategy -> rails -> orders -> journal. Any error stops it before trading."""
import numpy as np
import pandas as pd
from . import config, journal, prices, news
from .risk import Rails, account_state, bad_markets, cap, core_holding, next_positions, reduce_only
from .strategy import targets


def make_broker(c):
    if c["bot"]["mode"] == "paper":
        from .broker_paper import Paper
        return Paper(config.classes(c), c["bot"]["paper_start_gbp"])
    from .broker_ig import IGDemo
    return IGDemo(usable(c))


def usable(c):
    return {m: v for m, v in c["markets"].items() if c["bot"]["mode"] == "paper" or ((v.get("epic") or v.get("contracts")) and v.get("gbp_per_point"))}


def plan(c, close, today=None):
    """What the strategy wants, with reasons. No broker involved."""
    today = pd.Timestamp(today or journal.now().date())
    rails = Rails(**c.get("rails", {}))
    bad = bad_markets(close, today, rails)
    t, d = targets(close, {m: config.classes(c)[m] for m in close}, carry=prices.load_carry())
    row, ok = t.iloc[-1], d["ok"].iloc[-1]
    out = {}
    for m in close:
        why = bad.get(m) or (None if ok[m] else "needs 330 days of prices")
        out[m] = {"usable": why is None, "problem": why, "target": 0.0 if why else float(row[m]), "unit": float(d["unit_size"][m].iloc[-1]), "volatility": float(d["vol"][m].iloc[-1]),
                  "price": float(close[m].dropna().iloc[-1]) if close[m].notna().any() else None,
                  **{k: None if why else round(float(v[m].iloc[-1]), 2) for k, v in d["signals"].items()}, "forecast": round(float(d["forecast"][m].iloc[-1]), 2),
                  "carry": {1: "paid to hold long", -1: "paid to hold short", 0: "unknown"}[int(d["carry_side"][m].iloc[-1])]}
    return out, rails


def expiring(c, today=None):
    """Markets that need a new contract added to config.toml: market -> days until the last listed one expires."""
    today, out = pd.Timestamp(today or journal.now().date()), {}
    for m, v in usable(c).items():
        last = v["contracts"][-1]["expiry_date"] if v.get("contracts") else v.get("expiry_date")
        if last and (pd.Timestamp(last) - today).days <= 14:
            out[m] = (pd.Timestamp(last) - today).days
    return out


def run_day(c, broker=None, today=None):
    if journal.halted():
        return {"result": "halted", "reason": journal.halted(), "next": "Work out why, then run 'cfdbot resume'."}
    try:
        ms = list(usable(c))
        if not ms:
            raise RuntimeError("No markets are set up yet (epic and gbp_per_point in config.toml).")
        close = prices.load(ms).dropna(how="all")
        p, rails = plan(c, close, today)
        broker = broker or make_broker(c)
        day = str(close.index[-1].date())
        if any(r["day"] == day and r["broker"] == broker.name for r in journal.read("day")):
            return {"result": "already done", "day": day}
        broker.mark({m: x["price"] for m, x in p.items() if x["price"]}, day, close, prices.contracts())
        equity, peak, prev = broker.account()
        state = account_state(equity, peak, prev, rails)
        have = broker.weights()
        cur = np.array([have.get(m, 0.0) for m in ms])
        good = np.array([p[m]["usable"] for m in ms])
        reading = news.multiplier(news.latest()) if c["bot"].get("news_can_cut_size") else 1.0
        if state == "halt":
            new = np.zeros(len(ms))
        else:
            want = np.array([p[m]["target"] for m in ms]) * reading
            if c.get("watch", {}).get("can_cut_size"):
                k = news.watch_multiplier(dict(zip(ms, want)))
                want = want * np.array([k[m] for m in ms])
            unit = np.nan_to_num([p[m]["unit"] for m in ms])
            new = next_positions(want, cur, unit, rails, core_holding(ms, good, rails))
            new = cap(np.where(good, new, cur), rails)           # leave a market alone when its data is bad
            if c["bot"]["mode"] == "ig-demo":                    # nothing new in a contract about to expire
                left = expiring(c, today)
                soon = np.array([left.get(m, 99) <= config.ROLL_DAYS for m in ms])
                new = np.where(soon, reduce_only(new, cur), new)
            if state == "reduce_only":
                new = reduce_only(new, cur)
    except Exception as e:
        journal.write("error", error=f"{type(e).__name__}: {e}")
        return {"result": "no trades: error", "error": str(e)}
    orders = []
    # shrink positions before growing others, so exposure never spikes in between
    for i in sorted(range(len(ms)), key=lambda i: abs(new[i]) - abs(cur[i])):
        m = ms[i]
        roll = getattr(broker, "needs_roll", lambda m: False)(m)
        if (abs(new[i] - cur[i]) < 1e-6 and not roll) or not p[m]["price"]:
            continue
        try:
            r = broker.set_position(m, float(new[i]), p[m]["price"], p[m]["volatility"])
        except Exception as e:
            r = {"status": "problem", "detail": str(e)}
        orders.append({"market": m, "from": round(cur[i], 4), "to": round(float(new[i]), 4), **r})
        journal.write("order", day=day, broker=broker.name, **orders[-1], why={k: p[m][k] for k in ("trend", "skew", "long", "forecast", "carry")})
        if r["status"] == "problem":
            journal.halt(f"Order problem in {m}. Check the account by hand.")
            break
    if state == "halt":
        journal.halt("Account is 15% below its peak (or its numbers look wrong). Positions closed.")
    equity = broker.account()[0]
    journal.write("day", day=day, broker=broker.name, equity=equity, peak=peak, state=state, news_multiplier=reading, exposure=float(np.abs(new).sum()),
                  positions={m: float(x) for m, x in zip(ms, new) if x}, signals={m: p[m]["forecast"] for m in ms if p[m]["usable"]}, prices={m: p[m]["price"] for m in ms}, moves={m: float(x) for m, x in close.ffill().pct_change(fill_method=None).iloc[-1].items() if x == x})
    return {"result": state, "day": day, "equity": round(equity, 2), "exposure": round(float(np.abs(new).sum()), 2), "orders": orders, "add_next_contract": expiring(c, today), "skipped": {m: p[m]["problem"] for m in ms if not p[m]["usable"]}}


def scoreboard():
    """How the bot's own forecasts and account have done since it started."""
    d = {r["day"]: r for r in journal.read("day")}
    days = sorted(d)
    if len(days) < 2:
        return {"days": len(days), "note": "Not enough days yet."}
    hits = [np.sign(d[a]["signals"][m]) == np.sign(d[b]["moves"][m]) for a, b in zip(days, days[1:]) for m in d[a]["signals"] if d[a]["signals"][m] and d[b].get("moves", {}).get(m)]
    e = pd.Series([d[x]["equity"] for x in days])
    both = (1 + e.pct_change().fillna(0) + pd.Series([0.0] + [0.6 * d[x].get("moves", {}).get("US500", 0.0) for x in days[1:]])).cumprod()
    return {"with_60pct_index_fund": {"change": round(float(both.iloc[-1] - 1), 4), "worst_fall": round(float((both / both.cummax() - 1).min()), 4)}, "days": len(days), "from": days[0], "to": days[-1], "account_change": round(float(e.iloc[-1] / e.iloc[0] - 1), 4), "worst_fall": round(float((e / e.cummax() - 1).min()), 4),
            "next_day_direction_right": round(float(np.mean(hits)), 3) if hits else None, "forecasts_scored": len(hits),
            "note": "Under a year of days, luck outweighs skill. The backtest had losing years too."}
