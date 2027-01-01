"""Settings come from config.toml, secrets only from environment variables or a private .env file."""
import os, tomllib
from datetime import date
from pathlib import Path

HOME = Path(os.environ.get("CFDBOT_HOME", Path(__file__).resolve().parents[1]))
STATE = HOME / "state"


def load_env():
    f = HOME / ".env"
    for line in f.read_text(encoding="utf8").splitlines() if f.exists() else []:
        k, sep, v = line.strip().partition("=")
        if sep and not k.startswith("#") and v.strip():
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def secret(name):
    load_env()
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"{name} is not set. Add it to {HOME / '.env'} (see .env.example).")
    return v


def load():
    c = tomllib.loads((HOME / "config.toml").read_text(encoding="utf8"))
    if c["bot"]["mode"] not in ("paper", "ig-demo"):
        raise RuntimeError("bot.mode must be 'paper' or 'ig-demo'. This version has no real-money mode.")
    c.setdefault("isa", {"mode": "off", "use_gbp": 0})
    return c


def classes(c):
    return {m: v["class"] for m, v in c["markets"].items()}


ROLL_DAYS = 5


def active_contract(market, today):
    """Pick the contract to trade: the first one more than ROLL_DAYS from expiry. A market lists its contracts in date order:
    contracts = [{epic = "...", expiry = "MAR-27", expiry_date = "2027-03-19"}, ...]. A single epic without a list also works."""
    if not market.get("contracts"):
        return ({"epic": market["epic"], "expiry": market.get("expiry", "-"), "expiry_date": market.get("expiry_date")}) if market.get("epic") else None
    for k in market["contracts"]:
        if (date.fromisoformat(k["expiry_date"]) - today).days > ROLL_DAYS:
            return k
    return None
