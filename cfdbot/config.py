"""Settings come from config.toml, secrets only from environment variables or a private .env file."""
import os, tomllib
from pathlib import Path

HOME = Path(os.environ.get("CFDBOT_HOME", Path(__file__).resolve().parents[1]))
STATE = HOME / "state"


def load_env():
    f = HOME / ".env"
    for line in f.read_text().splitlines() if f.exists() else []:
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
    c = tomllib.loads((HOME / "config.toml").read_text())
    if c["bot"]["mode"] not in ("paper", "ig-demo"):
        raise RuntimeError("bot.mode must be 'paper' or 'ig-demo'. This version has no real-money mode.")
    return c


def classes(c):
    return {m: v["class"] for m, v in c["markets"].items()}
