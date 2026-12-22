"""A single-file HTML report of the bot's account, positions and rules."""
import html
from . import config, journal
from .app import scoreboard


def build():
    d, s, h = journal.read("day"), scoreboard(), journal.halted()
    e = [r["equity"] for r in d]
    lo, hi = (min(e), max(e)) if e else (0, 1)
    pts = " ".join(f"{i * 700 / max(len(e) - 1, 1):.1f},{190 - 180 * (v - lo) / ((hi - lo) or 1):.1f}" for i, v in enumerate(e))
    esc = lambda x: html.escape(str(x))
    pos = sorted(d[-1]["positions"].items(), key=lambda x: -abs(x[1])) if d else []
    rows = "".join(f"<tr><td>{esc(m)}</td><td>{'Long' if w > 0 else 'Short'}</td><td>{abs(w):.1%}</td><td>{d[-1]['signals'].get(m, 0):+.2f}</td></tr>" for m, w in pos)
    out = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>CFD bot report</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui;max-width:760px;margin:2rem auto;padding:0 1rem}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #8884}}.halt{{border:2px solid #d03b3b;padding:.7rem;border-radius:8px}}svg{{width:100%}}</style>
<h1>CFD bot</h1><p>Demo money only. {esc(d[-1]['broker'] + ', ' + d[-1]['day']) if d else 'No runs yet.'}</p>{f'<p class="halt"><b>Halted.</b> {esc(h)}</p>' if h else ''}
<h2>Account{f': £{e[-1]:,.2f}' if e else ''}</h2><svg viewBox="0 0 700 200" role="img" aria-label="Account value over time"><polyline fill="none" stroke="#257de0" stroke-width="2" points="{pts}"/></svg>
<p>Change {s.get('account_change', 0):+.2%}, worst fall {s.get('worst_fall', 0):.2%}, {s['days']} days. {esc(s['note'])}</p>
<h2>Positions</h2><table><tr><th>Market</th><th>Side</th><th>Share of account</th><th>Signal (-2 to 2)</th></tr>{rows or '<tr><td colspan=4>None</td></tr>'}</table></html>"""
    config.STATE.mkdir(parents=True, exist_ok=True)
    f = config.STATE / "report.html"
    f.write_text(out, encoding="utf8")
    return f
