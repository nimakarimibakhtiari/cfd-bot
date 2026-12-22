# Use the VIX as a forward-looking volatility for share indexes. Fixed rule: average of the bot's own estimate and the VIX, scaled by each market's own past ratio to it.
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
v=pd.read_csv('/home/claude/data/vixd/data/vix-daily.csv');v.columns=[c.upper() for c in v.columns];V=pd.Series(v['CLOSE'].values,pd.to_datetime(v['DATE']),dtype=float)
def mk(wt=.5,only=None):
    def f(A,B_,R,ca):
        t,d=base(A,B_,R,ca);x=(V/100).reindex(A.index.union(V.index)).ffill().reindex(A.index);t=t.copy();u=d['unit_size'].copy()
        for m in (only or grp(A,B_,'idx')):
            if m not in A:continue
            own=d['vol'][m];k=(own.rolling(783,min_periods=261).mean()/x.rolling(783,min_periods=261).mean());new=(1-wt)*own+wt*x*k;ra=(own/new).clip(.4,1.6).fillna(1);t[m]=t[m]*ra
        return t,d
    return f
go4('v1.4');go4('shares sized with VIX (half)',mk());go4('shares sized with VIX (all)',mk(1.));
def allm(A,B_,R,ca):
    t,d=base(A,B_,R,ca);x=(V/100).reindex(A.index.union(V.index)).ffill().reindex(A.index);k=(x.rolling(783,min_periods=261).median()/x).clip(.5,1.25).fillna(1);return t.mul(k,axis=0),d
go4('whole bot sized by VIX',allm)
