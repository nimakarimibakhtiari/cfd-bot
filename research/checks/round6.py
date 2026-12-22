# Last genuinely different ideas on top of v1.4. One fixed version each, rule set in advance: better in 80-99, 00-10 and 11-20.
from round4 import *
def sig12(a):return np.sign(a.ffill().pct_change(252,fill_method=None))
def xasset(A,B_,R,ca): # cross-asset momentum: bond and share trends must agree (shares: both up/down; bonds: bonds up, shares down); halve otherwise
    t,d=base(A,B_,R,ca);i,b=grp(A,B_,'idx'),grp(A,B_,'bond');si,sb=np.sign(sig12(A)[i].mean(axis=1)),np.sign(sig12(A)[b].mean(axis=1));t=t.copy()
    t[i]=t[i].where(np.sign(t[i]).eq(sb,axis=0),t[i]*.5);t[b]=t[b].where(np.sign(t[b]).eq(-si,axis=0),t[b]*.5);return t,d
def value(a,c_,rw,ro,ca,d): # five-year reversal, ranked inside each group
    A=a.ffill();v=np.log(A.shift(1175).rolling(260,min_periods=200).mean()/A);w=pd.DataFrame(0.,a.index,a.columns)
    for g in set(c_.values()):
        m=grp(a,c_,g);r=v[m].where(d['ok'][m]).rank(axis=1,pct=True);w[m]=((r.sub(r.mean(axis=1),axis=0))*3*.1/d['vol'][m]/len(a)).fillna(0)
    return pay(w.iloc[::21].reindex(a.index).ffill().fillna(0),a,c_,ro,d)
def ownpnl(t,d,n):r=(t.shift(2)*d['ret']).fillna(0);return r.rolling(n,min_periods=n//2).sum()
def curve(A,B_,R,ca): # halve everything while the strategy's own last six months are negative
    t,d=base(A,B_,R,ca);k=ownpnl(t,d,126).sum(axis=1);return t.mul(np.where(k<0,.5,1.),axis=0),d
def pick(A,B_,R,ca): # halve markets where following trends has lost money for three years
    t,d=base(A,B_,R,ca);return t.where(~(ownpnl(t,d,783)<0),t*.5),d
def breadth(A,B_,R,ca): # more risk when many markets trend strongly, less when few do (0.5 to 1.5, against its own past)
    t,d=base(A,B_,R,ca);g=t.abs().sum(axis=1);k=(g/g.rolling(1305,min_periods=500).mean()).clip(.5,1.5).fillna(1);return t.mul(k,axis=0),d
go4('v1.4')
for n,f in(('shares and bonds must agree',xasset),('halve after own bad six months',curve),('halve markets that never trend',pick),('more risk when trends are broad',breadth)):go4(n,f)
go4('+ five-year value',None,value)
