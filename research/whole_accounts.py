"""Version 2.0's own code, start to finish on FundedNext 15K accounts: Nasdaq minutes, S&P minutes and gold minutes, through a stand-in MetaTrader."""
import sys  # needs the minute-price files used in the research session, which are too big for the repository
import numpy as np,pandas as pd,tempfile,pathlib,glob,os,json
from cfdbot import config,journal,daytrader as dt,funded
from cfdbot.broker_mt5 import MT5
from fake_mt5 import FakeMT5
from multi import B
LOG=[];journal.write=lambda k,**x:LOG.append((k,x));journal.halted=lambda:None;dt.CLOSED=set()
def prep():
    if os.path.exists('life2.pkl'):return pd.read_pickle('life2.pkl')
    a=np.load('oaf.npz');b=np.load('nq.npz');da,db=pd.DatetimeIndex(a['d']),pd.DatetimeIndex(b['days']);m=da<db[0];N={k:np.r_[a[k][m],b[l]] for k,l in zip('ohlc',('open','high','low','close'))};dn=da[m].append(db)
    s=np.load('spy.npz');ks=list(s.files);print(ks);ds=pd.DatetimeIndex(s['days'] if 'days' in ks else s['d']);S={k:(s[l] if l in ks else s[k])*10 for k,l in zip('ohlc',('open','high','low','close'))}
    g=pd.concat([pd.read_csv(x,usecols=['time','high','low','close']) for x in glob.glob(B+'currencies/oanda/XAU_USD/*/*.csv')]);g.index=pd.to_datetime(g.pop('time')).dt.tz_localize('UTC').dt.tz_convert('America/New_York').dt.tz_localize(None) if False else pd.DatetimeIndex(pd.to_datetime(g.pop('time'))).tz_localize('UTC').tz_convert('America/New_York').tz_localize(None);g=g[~g.index.duplicated()].sort_index()
    days=dn[~dn.duplicated()].intersection(ds[~ds.duplicated()]);days=days[(days>=g.index[0].normalize())&(days<g.index[-1].normalize())];i=dn.searchsorted(days);j=ds.searchsorted(days);N={k:v[i] for k,v in N.items()};S={k:v[j] for k,v in S.items()}
    grid=days.values[:,None]+(np.arange(390)+571).astype('timedelta64[m]')[None];ix=np.clip(g.index.searchsorted(pd.DatetimeIndex(grid.ravel()),side='left')-1,0,None);Gc=g['close'].values[ix].reshape(len(days),390)
    q=(g.index+pd.Timedelta(hours=7,minutes=30)).normalize();lo=g['low'].groupby(q).min().reindex(days).values;hi=g['high'].groupby(q).max().reindex(days).values
    o=dict(days=days,N=N,S=S,G=Gc,glo=lo,ghi=hi);pd.to_pickle(o,'life2.pkl');return o
X=prep();days,N,S,G=X['days'],X['N'],X['S'],X['G'];C=N['c'];M=pd.DataFrame({'open':N['o'][:,::30].ravel(),'close':C[:,29::30].ravel()},[d+pd.Timedelta(minutes=570+30*k) for d in days for k in range(13)]);sc,gc=S['c'][:,389],G[:,389]
need=sorted({k+j for k in range(30,361,30) for j in(6,7)}|set(range(15,385,30))|{385,386,387,389})
class Clock:
    def __call__(x):return x.t
def life(i0,n=504,sc_=sc):
    config.STATE=pathlib.Path(tempfile.mkdtemp());LOG.clear();st=['phase1','phase2','funded'];si=0;login=1000;ck=Clock();paid=k=0;since=0;out={};worst=wopen=0;bad=[]
    def new():
        nonlocal login;login+=1;f=FakeMT5(balance=15000.);f.login=login;f.clock=ck;f.m30=M;f.more['SPX500'][2]=1.;f.more['XAUUSD'][2]=100.;return f,funded.Funded({'funded':dict(stage=st[si],start_balance=15000)},MT5(f,ck),ck)
    ck.t=days[i0].tz_localize(dt.NY).to_pydatetime().replace(hour=9);f,t=new()
    for i in range(i0,min(i0+n,len(days)-1)):
        d0=days[i].tz_localize(dt.NY);e0=f.account_info().equity;f.spread=1.8*N['o'][i,0]/25000;f.more['SPX500'][1]=sc[i]*.00007;f.more['XAUUSD'][1]=gc[i]*.00007;f.d1={'SPX500':sc[max(0,i-200):i],'XAUUSD':gc[max(0,i-200):i]};f.m30=M[days[max(0,i-34)]:days[i]+pd.Timedelta(hours=17)]
        f.tick(S['o'][i,0],name='SPX500');f.tick(G[i,0],X['glo'][i] if np.isfinite(X['glo'][i]) else None,name='XAUUSD');last=0;f.price=C[i,0]
        for q in need:
            a=slice(last+1,q) if q>last+1 else slice(last,last+1);f.tick(C[i,q-1],N['l'][i,a].min(),N['h'][i,a].max());f.tick(S['c'][i,q-1],S['l'][i,a].min(),S['h'][i,a].max(),name='SPX500');f.tick(G[i,q-1],G[i,a].min(),name='XAUUSD');last=q-1
            ck.t=(d0+pd.Timedelta(minutes=570+q)).to_pydatetime();t.step();e=f.account_info().equity;worst=min(worst,(e-e0)/15000);ol=sum(min(f.pnl(p),0) for p in f.pos.values())/15000;wopen=min(wopen,ol)
        for p in f.pos.values():
            if p.magic==27010114:bad.append(('overnight Nasdaq',str(days[i])[:10]))
            if not p.sl:bad.append(('no stop',str(days[i])[:10]))
        since+=1;e=f.account_info().equity
        if min(e,f.balance)<=13500:return dict(end='lost in '+st[si],month=(i-i0)/21,paid=paid,worst=worst,open=wopen,bad=bad,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
        z=t.s.get('finished','')
        if 'SPENT' in z:return dict(end='spent in '+st[si],month=(i-i0)/21,paid=paid,worst=worst,open=wopen,bad=bad,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
        if 'PASSED' in z:out[st[si]]=round((i-i0)/21,1);si+=1;since=0;f,t=new()
        elif t.s.get('paused')==str(days[i].date()):
            if f.pos:bad.append(('open at payout',str(days[i])[:10]))
            paid+=.8*(f.balance-15000);k+=1;f.balance=15000.
    return dict(end='still going in '+st[si],month=n/21,paid=paid,worst=worst,open=wopen,bad=bad,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
if __name__=='__main__':
    from multiprocessing import Pool
    print('days',len(days),days[0].date(),days[-1].date());step=int(sys.argv[1]) if len(sys.argv)>1 else 4
    ix=[i for i in range(210,len(days)-252) if days[i].month!=days[i-1].month][::step]
    with Pool(2) as p:R=p.map(life,ix,chunksize=1)
    d=pd.DataFrame(R,[str(days[i].date())[:7] for i in ix]);d.to_pickle('life2_out.pkl');print(d[['end','month','paid','worst','open']+[c for c in('phase1','phase2') if c in d]].round(3).to_string());print('tries',len(d),'| passed both %.0f%% | paid %.0f%% | average $%.0f a try | deepest day %.2f%% | deepest open loss %.2f%%'%(100*d.get('phase2',pd.Series(dtype=float)).notna().mean(),100*(d.paid>0).mean(),d.paid.mean(),100*d.worst.min(),100*d.open.min()));print('faults:',[b for x in d.bad for b in x][:10],'errors:',sorted({e for x in d.err for e in x})[:6])
