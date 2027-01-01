"""The trained filter (T5): a model that guesses whether a same-day breakout trade will pay. Final exam on MetaTrader history. Rules were written before any of those prices were seen."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

R = Path(__file__).resolve().parents[1]; LATE = 6; FE = ["past", "width", "gap", "move", "slot", "r5", "r20", "volratio", "busy", "dow"]
NY, EU, UK = ("America/New_York", 570, 390), ("Europe/Berlin", 540, 510), ("Europe/London", 480, 510)
ZONE = {"NAS": NY, "SPX": NY, "DOW": NY, "RUS": NY, "DAX": EU, "CAC": EU, "STOXX": EU, "IBEX": EU, "SMI": EU, "AEX": EU, "FTSE": UK, "NIKKEI": ("Asia/Tokyo", 540, 360), "ASX": ("Australia/Sydney", 600, 360), "HSI": ("Asia/Hong_Kong", 570, 390)}
sr = lambda x: x.mean() / x.std() * 252 ** .5 if len(x) > 60 and x.std() > 0 else np.nan


def models(): return HistGradientBoostingRegressor(max_depth=3, learning_rate=.03, max_iter=150, min_samples_leaf=80, l2_regularization=10, random_state=0), make_pipeline(StandardScaler(), RidgeCV(np.logspace(0, 5, 11)))
def table(t): return t[FE].clip(-20, 20).fillna(0)
def fit(t): z = t.z.clip(*t.z.quantile([.01, .99])); return [m.fit(table(t), z) for m in models()]
def guess(ms, t): return np.mean([m.predict(table(t)) for m in ms], 0)


def utc(seconds):
    """Broker clock to UTC: New York plus 7 hours, as the bot assumes."""
    t = pd.to_datetime(np.asarray(seconds), unit="s") - pd.Timedelta(hours=7); return t.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").tz_convert("UTC")


def grid(z, zone, op, N, need=.84):
    x = utc(z["time"]).tz_convert(zone).tz_localize(None); m = x.hour * 60 + x.minute - op; q = np.asarray((m >= 0) & (m < N) & (x.dayofweek < 5)); x, m = x[q], np.asarray(m[q]).astype(int); u, ix = np.unique(x.normalize().values, return_inverse=True); g = {}
    for k, c in (("O", "open"), ("C", "close"), ("V", "tick_volume"), ("S", "spread")): g[k] = np.full((len(u), N), np.nan); g[k][ix, m] = z[c][q]
    ok = ((~np.isnan(g["C"])).sum(1) >= need * N) & ~np.isnan(g["C"][:, -15:]).all(1) & ~np.isnan(g["O"][:, :5]).all(1); g = {k: v[ok] for k, v in g.items()}
    return pd.DatetimeIndex(u[ok]), pd.DataFrame(g["O"]).bfill(axis=1).values[:, 0], pd.DataFrame(g["C"]).ffill(axis=1).bfill(axis=1).values, np.nan_to_num(g["V"]), float(np.nanmedian(g["S"]) * z["point"])


def trades(nm, days, o, C, V, side, fri=None):
    N = C.shape[1]; K = list(range(30, N - 29, 30)); cols = [k + LATE - 1 for k in K]; out = N - 5; prev = np.r_[np.nan, C[:-1, -1]]; sig = pd.DataFrame(np.abs(C / o[:, None] - 1)).rolling(14, min_periods=14).mean().shift(1).values; hi, lo = np.fmax(o, prev), np.fmin(o, prev); D = len(C)
    v = np.cumsum(V, 1)[:, cols]; vr = v / pd.DataFrame(v).rolling(14, min_periods=14).mean().shift(1).values; c = pd.Series(C[:, -1]); ret = c.pct_change(); v14 = ret.rolling(14).std().shift(1).values; v250 = ret.rolling(250, min_periods=100).std().shift(1).values; r5 = (c.shift(1) / c.shift(6) - 1).values; r20 = (c.shift(1) / c.shift(21) - 1).values; fr = np.asarray(days.dayofweek == 4)
    W, U, S = (np.zeros((D, len(K))) for _ in range(3))
    for j, k in enumerate(K):
        p, s = C[:, cols[j]], sig[:, k - 1]; up, dn = hi * (1 + s), lo * (1 - s); W[:, j] = np.where(np.isnan(prev) | np.isnan(s), 0, np.where(p > up, 1, np.where(p < dn, -1, 0))); U[:, j] = np.where(W[:, j] > 0, p / up - 1, 1 - p / dn) / np.where(s > 0, s, np.nan); S[:, j] = s
    Q = []
    for d in range(120, D):
        pos, e = 0, None
        for j in range(len(K) + 1):
            new = W[d, j] if j < len(K) else 0
            if j < len(K) and fri and K[j] >= fri and fr[d] and new != pos: new = 0
            if new != pos:
                px = C[d, cols[j]] if j < len(K) else C[d, out - 1]
                if pos: Q.append(e + [pos * (px / epx - 1)])
                if new: epx = px; e = [nm, d, days[d], j, U[d, j], S[d, j] / v14[d], new * (o[d] / prev[d] - 1) / v14[d], new * (px / o[d] - 1) / v14[d], K[j] / N, new * r5[d] / v14[d], new * r20[d] / v14[d], v14[d] / v250[d], vr[d, j], days[d].dayofweek, v14[d], new]
                pos = new
    T = pd.DataFrame(Q, columns=["m", "d", "date", "j"] + FE + ["v14", "side", "res"]); T["cost"] = side; T["z"] = (T.res - 4 * side) / T.v14; return T.replace([np.inf, -np.inf], np.nan)


def luck(q, days, side, n=1000, seed=0):
    """Return per unit of risk of the filter, of taking everything, and of 1,000 random filters that take as many trades each year."""
    q = q.reset_index(drop=True); x = ((q.res - 2 * side) * np.clip(.0106 / q.v14, 0, 2)).values; di = days.get_indexer(q.date); D = len(days); f = lambda y: sr(np.bincount(di, x * y, D)); yr = q.date.dt.year.values; g = np.random.default_rng(seed); base = np.lexsort((np.arange(len(q)), yr)); B = []
    for _ in range(n): y = np.empty(len(q)); y[base] = q.yes.values[np.lexsort((g.random(len(q)), yr))]; B.append(f(y))
    return f(q.yes.values.astype(float)), f(np.ones(len(q))), np.array(B)


def exam(start="2020-06-01"):
    A = pd.read_csv(R / "research/index_trades.csv.gz", parse_dates=["date"]); tot = {1: [], 2: []}; better = []
    for f in sorted((R / "state/research/mt5").glob("*.npz")):
        k = f.stem
        if k not in ZONE: continue
        z = dict(np.load(f)); days, o, C, V, spread = grid(z, *ZONE[k])
        if len(days) < 250: print(f"{k}: only {len(days)} usable days, left out"); continue
        side = (spread / 2) / C[-1, -1] + .5 / 27500; T = trades(k, days, o, C, V, side, 330 if ZONE[k] == NY else None); T = T[(T.date >= start) & (T.v14 > 0)]; N = []
        for y in sorted(T.date.dt.year.unique()): te = T[T.date.dt.year == y]; N.append(te.assign(p=guess(fit(A[A.date < f"{y}-01-01"]), te)))
        q = pd.concat(N); q["yes"] = q.p > 0; dd = days[days >= q.date.min()]; line = f"{k:7s} {str(dd[0])[:7]} to {str(dd[-1])[:7]} spread {spread:7.2f} = {1e4 * side:4.2f} hundredths of a % a side | taken {100 * q.yes.mean():3.0f}% of {len(q):4d}"
        for c in (1, 2):
            a, e, B = luck(q, dd, side * c); line += f" | {'real' if c == 1 else 'doubled'} costs: all {e:5.2f}, filter {a:5.2f}, luck {100 * (B >= a).mean():3.0f}%"
            if k != "NAS": tot[c].append((a, B))
        d = q.z[q.yes].mean() - q.z[~q.yes].mean(); print(line + f" | yes minus no {d:+.3f}", flush=True)
        if k != "NAS": better.append(d > 0)
    if not better: print("no markets to judge"); return
    L = {c: (sum(b for _, b in v) >= sum(a for a, _ in v)).mean() for c, v in tot.items()}; print(f"\nAll {len(better)} markets together: luck does this well {100 * L[1]:.1f}% of the time at real costs, {100 * L[2]:.1f}% at doubled costs. Yes beats no in {sum(better)} of {len(better)}."); print("PASS" if L[1] <= .05 and L[2] <= .05 and sum(better) >= 2 / 3 * len(better) else "FAIL")


if __name__ == "__main__": exam(*sys.argv[1:])
