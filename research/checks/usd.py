import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
def usdcap(lim):
    def f(A,B_,R,ca):
        t,d=base(A,B_,R,ca);m=grp(A,B_,'fx');n=t[m].sum(axis=1).abs();return t.assign(**{x:t[x]*(lim/n).clip(upper=1).fillna(1) for x in m}),d
    return f
def grpcap(A,B_,R,ca): # no group may carry more than 40% of the book's stand-alone risk
    t,d=base(A,B_,R,ca);r=(t*d['vol']).abs();tot=r.sum(axis=1);t=t.copy()
    for g in set(B_.values()):
        m=grp(A,B_,g);k=(.4*tot/r[m].sum(axis=1)).clip(upper=1).fillna(1);t[m]=t[m].mul(k,axis=0)
    return t,d
go4('v1.4');go4('net dollar bet at most 50%',usdcap(.5));go4('net dollar bet at most 30%',usdcap(.3));go4('no group above 40% of risk',grpcap)
bt.targets=lambda A,B_,R=None,_c=None:ot(A,B_,R,cyo);p,w,d,_=bt.run(old,cl0,raw_,rolls_);m=grp(old,cl0,'fx');n=w[m].sum(axis=1)['1980':]
print('net FX: average size %.0f%%, above 60%% on %.0f%% of days, largest %.0f%%'%(100*n.abs().mean(),100*(n.abs()>.6).mean(),100*n.abs().max()))
fxp=(w.shift().fillna(0)[m]*d['ret'][m]).sum(axis=1)['1980':];b=n.shift().abs()>.6
print('FX P&L on big-bet days: Sharpe %.2f, other days %.2f'%tuple(x.mean()/x.std()*261**.5 for x in(fxp[b],fxp[~b])),'| worst FX days when big',[(str(i.date()),round(100*v,1)) for i,v in fxp[b].nsmallest(5).items()],'| worst 10-day',round(100*fxp.where(b,0).rolling(10).sum().min(),1))
print('worst whole-bot days',[(str(i.date()),round(100*v,1)) for i,v in p['1980':].nsmallest(5).items()])
