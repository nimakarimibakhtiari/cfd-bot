"""Append-only record of everything the bot saw, wanted and did, plus the halt switch."""
import json
from datetime import datetime, timezone
from . import config


def now():
    return datetime.now(timezone.utc)


def write(kind, **data):
    config.STATE.mkdir(parents=True, exist_ok=True)
    with (config.STATE / "journal.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps({"at": now().isoformat(), "kind": kind, **data}, default=float) + "\n")


def read(kind=None, last=None):
    f = config.STATE / "journal.jsonl"
    rows = [json.loads(x) for x in f.read_text(encoding="utf8").splitlines()] if f.exists() else []
    rows = [r for r in rows if kind is None or r["kind"] == kind]
    return rows[-last:] if last else rows


def halted():
    f = config.STATE / "HALT"
    return f.read_text(encoding="utf8") if f.exists() else None


def halt(reason):
    config.STATE.mkdir(parents=True, exist_ok=True)
    if not halted():
        (config.STATE / "HALT").write_text(f"{now().isoformat()} {reason}", encoding="utf8")
        write("halt", reason=reason)


def resume():
    (config.STATE / "HALT").unlink(missing_ok=True)
    write("resume")
