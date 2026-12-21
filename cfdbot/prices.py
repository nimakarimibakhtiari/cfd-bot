"""Daily closes live in state/prices.csv: first column date, then one column per market."""
import pandas as pd
from . import config


def path():
    return config.STATE / "prices.csv"


def load(markets):
    if not path().exists():
        raise RuntimeError("No prices yet. Run 'cfdbot backfill' (IG demo) or 'cfdbot import FILE.csv'.")
    d = pd.read_csv(path(), index_col=0, parse_dates=True).sort_index()
    d = d[~d.index.duplicated(keep="last")]
    return d[d.index.dayofweek < 5].reindex(columns=markets).apply(pd.to_numeric, errors="coerce")


def merge(new):
    """New prices win over old ones for the same day."""
    config.STATE.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(path(), index_col=0, parse_dates=True) if path().exists() else pd.DataFrame()
    d = new.combine_first(old).sort_index()
    d.index.name = "date"
    tmp = path().with_suffix(".tmp")
    d.to_csv(tmp)
    tmp.replace(path())
    return d
