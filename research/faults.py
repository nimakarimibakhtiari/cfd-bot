"""Whole FundedNext 15K accounts through the bot's own code while things go wrong: computer off, lost connection, refused orders, lost replies, damaged notes.
BAD=1 switches the faults on. Needs the minute-price files of the research session, which are too big for the repository."""
import sys;sys.path[:0]=['tests','.']
import numpy as np,pandas as pd,tempfile,pathlib,glob,os,json
from cfdbot import config,journal,daytrader as dt,funded
from cfdbot.broker_mt5 import MT5
from fake_mt5 import FakeMT5
from multi import B
DATA=os.environ.get('DATA','life3.pkl');OLD=os.environ.get('OLD')=='1';BAD=os.environ.get('BAD','0')=='1'
LOG=[];journal.write=lambda k,**x:LOG.append((k,x));HALT=[None];journal.halted=lambda:HALT[0];journal.tell=lambda t:LOG.append(('told',{'text':t}));journal.halt=lambda r:(HALT.__setitem__(0,r),LOG.append(('halt',{'reason':r})))[0];dt.CLOSED=set()
def prep():
    if os.path.exists(DATA):return pd.read_pickle(DATA)
    a=np.load('oaf.npz');b=np.load('nq.npz');da,db=pd.DatetimeIndex(a['d']),pd.DatetimeIndex(b['days']);m=da<db[0];N={k:np.r_[a[k][m],b[l]] for k,l in zip('ohlc',('open','high','low','close'))};dn=da[m].append(db)
    s=np.load('spy.npz');ks=list(s.files);print(ks);ds=pd.DatetimeIndex(s['days'] if 'days' in ks else s['d']);S={k:(s[l] if l in ks else s[k])*10 for k,l in zip('ohlc',('open','high','low','close'))}
    g=pd.read_parquet('/home/claude/data/x/sherwynjoel_xauusd-historical-data/xauusd_m1_full.parquet',columns=['high','low','close']);g.index=pd.DatetimeIndex(g.index).tz_convert('America/New_York').tz_localize(None);g=g[~g.index.duplicated()].sort_index()
    days=dn[~dn.duplicated()].intersection(ds[~ds.duplicated()]);days=days[(days>=g.index[0].normalize())&(days<g.index[-1].normalize())];i=dn.searchsorted(days);j=ds.searchsorted(days);N={k:v[i] for k,v in N.items()};S={k:v[j] for k,v in S.items()}
    grid=days.values[:,None]+(np.arange(390)+571).astype('timedelta64[m]')[None];ix=np.clip(g.index.searchsorted(pd.DatetimeIndex(grid.ravel()),side='left')-1,0,None);Gc=g['close'].values[ix].reshape(len(days),390)
    q=(g.index+pd.Timedelta(hours=7,minutes=30)).normalize();lo=g['low'].groupby(q).min().reindex(days).values;hi=g['high'].groupby(q).max().reindex(days).values
    o=dict(days=days,N=N,S=S,G=Gc,glo=lo,ghi=hi);pd.to_pickle(o,'life3.pkl');return o
X=prep();days,N,S,G=X['days'],X['N'],X['S'],X['G'];C=N['c'];M=pd.DataFrame({'open':N['o'][:,::30].ravel(),'close':C[:,29::30].ravel()},[d+pd.Timedelta(minutes=570+30*k) for d in days for k in range(13)]);sc,gc=S['c'][:,389],G[:,389]
need=sorted({k+j for k in range(30,361,30) for j in(6,7)}|set(range(15,385,30))|{385,386,387,389})
class Clock:
    def __call__(x):return x.t
def gap(f,name,o,weekend):
    for p in f.pos.values():
        if p.symbol==name and ((p.type==0 and o<p.sl) or (p.type==1 and o>p.sl)):p.sl=(o if weekend else p.sl*(1-.0005*(1 if p.type==0 else -1)))+(-1 if p.type==0 else 1)*f.q(name)[1]/2
    f.tick(o,name=name)
def life(i0,n=504,sc_=sc):
    HALT[0]=None;rng=np.random.default_rng(i0);cnt=dict(off=0,died=0,down=0,restart=0,refused=0,silent=0,forgot=0,halts=0,overnight=0)
    config.STATE=pathlib.Path(tempfile.mkdtemp());LOG.clear();st=['phase1','phase2','funded'];si=0;login=1000;ck=Clock();paid=k=0;since=0;out={};worst=wopen=0;bad=[]
    def new():
        nonlocal login;login+=1;f=FakeMT5(balance=15000.);f.login=login;f.clock=ck;f.m30=M;f.more['SPX500'][2]=1.;f.more['XAUUSD'][2]=100.;return f,funded.Funded({'funded':dict(stage=st[si],start_balance=15000)},MT5(f,ck),ck)
    ck.t=days[i0].tz_localize(dt.NY).to_pydatetime().replace(hour=9);f,t=new()
    for i in range(i0,min(i0+n,len(days)-1)):
        daymin=0.
        d0=days[i].tz_localize(dt.NY);e0=f.account_info().equity;f.spread=1.8*N['o'][i,0]/25000;f.more['SPX500'][1]=sc[i]*.00007;f.more['XAUUSD'][1]=gc[i]*.00007;f.d1={'SPX500':sc[max(0,i-200):i],'XAUUSD':gc[max(0,i-200):i]};f.m30=M[days[max(0,i-34)]:days[i]+pd.Timedelta(hours=17)]
        wk=i>0 and (days[i]-days[i-1]).days>1;gap(f,'SPX500',S['o'][i,0],wk);f.tick(G[i,0],X['glo'][i] if np.isfinite(X['glo'][i]) else None,name='XAUUSD');last=last_q=0;gap(f,f.name,N['o'][i,0],wk)
        if HALT[0]:cnt['halts']+=1
        HALT[0]=None;rng=np.random.default_rng((i0,i));u=rng.random(6);mins=rng.integers(15,389,3);off=dead=False;dn=rs=die=999;f.lost=False
        if BAD:off=u[0]<.03;die=mins[0] if u[1]<.02 else 999;dn=mins[1] if u[2]<.04 else 999;rs=mins[2] if u[3]<.03 else 999;off=bool(off);cnt['off']+=off;cnt['died']+=die<999;cnt['down']+=dn<999;cnt['restart']+=rs<999
        for q in need:
            a=slice(last+1,q) if q>last+1 else slice(last,last+1);f.tick(C[i,q-1],N['l'][i,a].min(),N['h'][i,a].max());f.tick(S['c'][i,q-1],S['l'][i,a].min(),S['h'][i,a].max(),name='SPX500');f.tick(G[i,q-1],G[i,a].min(),name='XAUUSD');last=q-1
            ck.t=(d0+pd.Timedelta(minutes=570+q)).to_pydatetime();
            if BAD and not off and not dead and q<die:
                f.down=dn<=q<dn+30
                if last_q<rs<=q:f.lost=True
                z=np.random.default_rng((i0,i,q)).random(3);f.refuse=int(z[0]<.03);f.silent=int(z[1]<.01);a0=f.refuse;b0=f.silent;deal0=t.s['deal']
                try:
                    t.step()
                except Exception as err:
                    LOG.append(('sameday_error',{'error':str(err)[:80]}))
                    if OLD:
                        if not t.s['deal']:dead=True
                    else:t.b.reconnect()
                cnt['refused']+=a0-f.refuse;cnt['silent']+=b0-f.silent;f.refuse=f.silent=0;f.down=False
                if t.s['deal'] and t.s['deal']!=deal0 and z[2]<.005:t.s['deal']=None;cnt['forgot']+=1
            elif not BAD:t.step()
            last_q=q;w=f.lost,f.down;f.lost=f.down=False;e=f.account_info().equity;f.lost,f.down=w;worst=min(worst,(e-e0)/15000);daymin=min(daymin,(e-e0)/15000);ol=sum(min(f.pnl(p),0) for p in f.pos.values())/15000;wopen=min(wopen,ol)
        for p in f.pos.values():
            if p.magic==27010114:cnt['overnight']+=1;BAD or bad.append(('overnight Nasdaq',str(days[i])[:10]))
            if not p.sl:bad.append(('no stop',str(days[i])[:10]))
        f.lost=False;since+=1;e=f.account_info().equity
        if daymin<=-.05:return dict(end='lost in '+st[si]+' (daily limit)',month=(i-i0)/21,paid=paid,worst=worst,open=wopen,bad=bad,cnt=cnt,doubles=0,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
        if min(e,f.balance)<=13500:return dict(end='lost in '+st[si],month=(i-i0)/21,paid=paid,worst=worst,open=wopen,bad=bad,cnt=cnt,doubles=0,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
        z=t.s.get('finished','')
        if 'SPENT' in z:return dict(end='spent in '+st[si],month=(i-i0)/21,paid=paid,worst=worst,open=wopen,bad=bad,cnt=cnt,doubles=0,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
        if 'PASSED' in z:out[st[si]]=round((i-i0)/21,1);si+=1;since=0;f,t=new()
        elif t.s.get('paused')==str(days[i].date()):
            if f.pos:bad.append(('open at payout',str(days[i])[:10]))
            paid+=.8*(f.balance-15000);k+=1;f.balance=15000.
    return dict(end='still going in '+st[si],month=n/21,paid=paid,worst=worst,open=wopen,bad=bad,cnt=cnt,doubles=0,err=[x[1]['error'] for x in LOG if 'error' in x[0]][:3],**out)
if __name__=='__main__':
    from multiprocessing import Pool
    step=int(sys.argv[1]);tag=sys.argv[2];ix=[i for i in range(210,len(days)-400) if days[i].month!=days[i-1].month][::step]
    with Pool(2) as p:R=p.map(life,ix,chunksize=1)
    d=pd.DataFrame(R,[str(days[i].date())[:7] for i in ix]);d.to_pickle(f'chaos_{tag}.pkl');c=pd.DataFrame(list(d.cnt)).sum()
    print(funded.__file__);print(tag,'tries',len(d),days[ix[0]].date(),days[ix[-1]].date(),'| passed both %.0f%% | paid %.0f%% | average $%.0f | lost to a limit %d | spent %d | deepest day %.2f%%'%(100*(d.phase2.notna().mean() if 'phase2' in d else 0),100*(d.paid>0).mean(),d.paid.mean(),d.end.str.contains('lost').sum(),d.end.str.contains('spent').sum(),100*d.worst.min()));print('  happened:',c.to_dict());print('  other errors:',pd.Series([e for x in d.err for e in x]).value_counts().head(6).to_dict(),'bad:',[b for x in d.bad for b in x][:6])
