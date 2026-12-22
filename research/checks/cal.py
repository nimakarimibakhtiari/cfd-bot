import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
def tom(a,c_,rw,ro,ca,d): # shares: long only the last trading day and first three of each month
    ix=a.index;k=pd.Series(range(len(ix)),ix);per=ix.to_period('M');first=k.groupby(per).transform('min');last=k.groupby(per).transform('max');on=((k-first<=2)|(k==last)).astype(float);m=grp(a,c_,'idx')
    on=on.shift(-2).fillna(0) # calendar is known ahead; pay() fills two days later
    w=d['ok'][m].mul(on,axis=0)*.1/d['vol'][m]/len(m);return pay(w.fillna(0).reindex(columns=a.columns,fill_value=0.),a,c_,ro,d)
def seas(a,c_,rw,ro,ca,d): # same calendar month in the past 10 years, all markets, ranked within group
    r=d['ret'].where(d['ok']);mr=r.groupby(r.index.to_period('M')).sum(min_count=10);w=pd.DataFrame(0.,a.index,a.columns)
    sc=mr.apply(lambda x:sum(x.shift(12*i).fillna(0) for i in range(1,11))/sum(x.shift(12*i).notna().astype(float) for i in range(1,11)).where(lambda q:q>=3))
    s_=pd.DataFrame(sc.reindex(a.index.to_period('M')).values,a.index,a.columns)
    for g in set(c_.values()):
        m=grp(a,c_,g);q=s_[m].rank(axis=1,pct=True);w[m]=((q.sub(q.mean(axis=1),axis=0))*3*.1/d['vol'][m]/len(a)).fillna(0)
    return pay(w,a,c_,ro,d)
def boom(a,c_,rw,ro,ca,d): # government bonds: long the last five trading days of the month
    ix=a.index;k=pd.Series(range(len(ix)),ix);last=k.groupby(ix.to_period('M')).transform('max');on=(last-k<=4).astype(float).shift(-2).fillna(0);m=grp(a,c_,'bond')
    w=d['ok'][m].mul(on,axis=0)*.1/d['vol'][m]/len(m);return pay(w.fillna(0).reindex(columns=a.columns,fill_value=0.),a,c_,ro,d)
go4('v1.4')
for n,f in(('turn of the month in shares',tom),('same month in past years',seas),('month-end in bonds',boom)):go4('+ '+n,None,f)
