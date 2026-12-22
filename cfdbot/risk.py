"""Risk rails. They run after the strategy and nothing else can switch them off, the connector included."""
from dataclasses import dataclass
import numpy as np
from .strategy import rebalance


@dataclass(frozen=True)
class Rails:
    max_gross: float = 1.5        # total position size as a multiple of the account
    max_market: float = 0.35      # any one market
    daily_loss: float = 0.03      # after losing this much in a day, only reduce
    max_drawdown: float = 0.15    # from the peak: close everything and halt
    max_stale_days: int = 5       # refuse to trade on older prices
    max_move: float = 0.25        # a bigger one-day move is treated as a data error
    sp500_core: float = 0.15      # steady US500 holding, on top of the trend trades and inside max_gross
    min_trade: float = 0.01       # skip changes smaller than this share of the account
    risk_level: float = 1.0       # scales every position and exposure limit together. The loss limits do not move.

    def __post_init__(self):
        k = self.risk_level
        if not 0.25 <= k <= 1.5:
            raise ValueError("risk_level must be between 0.25 and 1.5")
        for name in ("max_gross", "max_market", "sp500_core", "min_trade"):
            object.__setattr__(self, name, getattr(self, name) * k)


def cap(w, rails):
    w = np.clip(np.nan_to_num(np.asarray(w, float)), -rails.max_market, rails.max_market)
    g = np.abs(w).sum()
    return w * min(1.0, rails.max_gross / g) if g > 0 else w


def core_holding(markets, usable, rails):
    """The steady S&P 500 holding, as a vector. Zero when that market is missing or its data is bad."""
    return np.array([rails.sp500_core if m == "US500" and ok else 0.0 for m, ok in zip(markets, usable)])


def next_positions(target, current, unit, rails, core=0.0):
    """Trend trades move around the core holding. The target is capped first, a little under the limit, because capping
    only at the end would nudge every position every day and hand the profit to the broker in spread."""
    target, current, unit = (np.nan_to_num(np.asarray(x, float)) for x in (target, current, unit))
    target, unit = target * rails.risk_level, unit * rails.risk_level
    core = np.broadcast_to(np.asarray(core, float), target.shape)
    aim = np.clip(target, -rails.max_market, rails.max_market)
    g, room = np.abs(aim).sum(), rails.max_gross - np.abs(core).sum()
    k = min(1.0, 0.93 * room / g) if g > 0 else 1.0
    new = rebalance(aim * k, current - core, unit * k) + core
    small = (np.abs(new - current) < rails.min_trade) & (new * current > 0)
    return cap(np.where(small, current, new), rails)


def account_state(equity, peak, previous, rails):
    """-> 'halt', 'reduce_only' or 'ok'. Bad numbers count as a halt."""
    if not all(np.isfinite([equity, peak, previous])) or min(equity, peak, previous) <= 0:
        return "halt"
    if equity / peak - 1 <= -rails.max_drawdown:
        return "halt"
    return "reduce_only" if equity / previous - 1 <= -rails.daily_loss else "ok"


def reduce_only(new, current):
    """Positions may shrink or stay, never grow or flip."""
    new, current = np.asarray(new, float), np.asarray(current, float)
    return np.where(new * current <= 0, 0.0, np.sign(current) * np.minimum(np.abs(new), np.abs(current)))


def bad_markets(close, today, rails):
    """Markets whose newest price is missing, stale or impossible: name -> reason."""
    out = {}
    for m in close:
        s = close[m].dropna()
        if len(s) < 2:
            out[m] = "no prices"
        elif (today - s.index[-1]).days > rails.max_stale_days:
            out[m] = f"last price is {(today - s.index[-1]).days} days old"
        elif s.iloc[-1] <= 0 or abs(s.iloc[-1] / s.iloc[-2] - 1) > rails.max_move:
            out[m] = "price jump looks like a data error"
    return out
