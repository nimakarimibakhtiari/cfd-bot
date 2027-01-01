"""The same-day Nasdaq method. Everything is closed before the US market shuts, so no nightly charge is ever paid.

For each half hour of the US day (New York time) it asks: has the price moved further from today's open than it usually has by this time?
"Usually" is the average of the last 14 days. Above the upper line it holds long, below the lower line it holds short, in between it holds nothing.
The rules and every setting come from a published study of 2007-2024 (Zarattini, Aziz and Barbon). None was tuned here. See README for how it did since.

Research, the pretend account and the broker connection all call wanted(), so they cannot drift apart."""
import numpy as np

LOOKBACK = 14                                    # days in "usually"
FIRST, LAST, STEP = 30, 360, 30                  # decisions at 10:00, 10:30 ... 15:30, as minutes after 09:30
CLOSE = 385                                      # out at 15:55
SLOTS = list(range(FIRST, LAST + 1, STEP))
NORMAL_DAY = 0.0106                              # the Nasdaq's middling 14-day volatility, 2016 to 2026


def usual(moves):
    """moves: one row per past day, one column per slot, |price / open - 1|. Newest day last. None until there are 14 full days."""
    m = np.asarray(moves, float)
    return None if m.ndim != 2 or len(m) < LOOKBACK or not np.isfinite(m[-LOOKBACK:]).all() else m[-LOOKBACK:].mean(0)


def lines(day_open, prev_close, typical):
    """-> (upper, lower). A gap overnight widens the side it came from."""
    return max(day_open, prev_close) * (1 + typical), min(day_open, prev_close) * (1 - typical)


def wanted(price, day_open, prev_close, typical):
    """-> 1 long, -1 short, 0 nothing. Any missing or silly number means nothing."""
    x = (price, day_open, prev_close, typical)
    if not all(v is not None and np.isfinite(v) and v > 0 for v in x):
        return 0
    if max(x[:3]) / min(x[:3]) > 1.25:           # a quarter away from the open or yesterday is a data error, not a market
        return 0
    up, low = lines(day_open, prev_close, typical)
    return 1 if price > up else -1 if price < low else 0


def calm(closes):
    """Trade smaller when the market is wild and larger when it is quiet: 1 on a normal day, never above 2. 0 without 15 closes."""
    c = np.asarray(closes, float)[-(LOOKBACK + 1):]
    if len(c) < LOOKBACK + 1 or not (np.isfinite(c) & (c > 0)).all():
        return 0.0
    sd = np.std(c[1:] / c[:-1] - 1, ddof=1)
    return float(min(2.0, NORMAL_DAY / sd)) if sd > 0 else 0.0


def size(equity, price, value_per_point, leverage, step, smallest, risk_left=None, stop=None):
    """Contracts to hold, rounded down. risk_left: the most this trade may still lose today. 0 when even the smallest trade is too big."""
    if min(equity, price, value_per_point, leverage, step) <= 0:
        return 0.0
    n = equity * leverage / (price * value_per_point)
    if risk_left is not None and stop:
        n = min(n, max(risk_left, 0) / (price * stop * value_per_point))
    n = np.floor(n / step + 1e-9) * step
    return float(round(n, 8)) if n >= smallest else 0.0
