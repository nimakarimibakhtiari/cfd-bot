"""Append-only record of everything the bot saw, wanted and did, plus the halt switch."""
import json, subprocess, sys
from datetime import datetime, timezone
from . import config


def now():
    return datetime.now(timezone.utc)


def write(kind, **data):
    config.STATE.mkdir(parents=True, exist_ok=True)
    with (config.STATE / "journal.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps({"at": now().isoformat(), "kind": kind, **data}, default=float) + "\n")


def tell(text):
    """A message box that stays on the screen until the owner clicks it. Windows only, and the bot carries on meanwhile."""
    write("told_owner", text=text)
    if sys.platform == "win32":
        try:
            subprocess.Popen([sys.executable, "-c", "import ctypes, sys; ctypes.windll.user32.MessageBoxW(0, sys.argv[1], 'Trading bot', 0x40 | 0x1000)", text], creationflags=0x08000000)
        except OSError:
            pass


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
        tell(f"The bot has stopped: {reason}")


def resume():
    (config.STATE / "HALT").unlink(missing_ok=True)
    write("resume")
