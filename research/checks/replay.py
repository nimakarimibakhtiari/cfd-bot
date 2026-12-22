import os,shutil,io,contextlib,sys,time,json
A0,A1=sys.argv[1:3];H='/tmp/replay_'+A0;shutil.rmtree(H,ignore_errors=True);os.makedirs(H);shutil.copy('/home/claude/cfd-bot/config.toml',H);os.environ['CFDBOT_HOME']=H
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
from cfdbot import app,config,prices,journal
import cfdbot;assert str(config.STATE).startswith(H)
a=pd.read_parquet(G+'t-futures_trend_following/src/data_download/all_contracts_settlement.parquet');a['d']=pd.to_datetime(a.trade_date);a['e']=pd.to_datetime(a.expiration).dt.tz_localize(None);a=a[(a.settlement_price>0)&(a.d>=pd.Timestamp(A0)-pd.Timedelta(days=800))].drop_duplicates(['d','raw_symbol'])
inv={v:k for k,v in RT.items()};back={v.removeprefix('1/'):k for k,v in prices.YAHOO.items()};code={v[0]:k for k,v in prices.CONTRACTS.items()}
by={k:g.set_index('d').sort_index() for k,g in a.groupby('root')};CON={}
def contract(sym):
    if sym in CON:return CON[sym]
    s0=sym.split('.')[0];root,let,yy=s0[:-3],s0[-3],int(s0[-2:]);g=by.get(inv.get(code[root]));mon=pd.Timestamp(2000+yy,'FGHJKMNQUVXZ'.index(let)+1,1)
    if g is None:raise RuntimeError('none')
    q=g[(g.raw_symbol.str[-2:]==f'{let}{yy%10}')|(g.raw_symbol.str[-3:]==f'{let}{yy:02d}')];q=q[(q.e>mon-pd.Timedelta(days=60))&(q.e<mon+pd.Timedelta(days=60))].settlement_price.sort_index();q=q[~q.index.duplicated()]
    CON[sym]=q;return q
class R:
    def __init__(s,x):s.x=x
    def json(s):return s.x
NOW=[None]
def get(url,params,headers):
    y=url.rsplit('/',1)[1]
    if '.' in y:x=contract(y)
    else:
        m=back[y]
        if m not in P:raise RuntimeError('no data')
        x=c[c.root==inv[m]].drop_duplicates('d').set_index('d').held_settlement if m in prices.COMMODITIES else P[m].dropna()
        if prices.YAHOO[m].startswith('1/'):x=1/x
    x=x[(x.index<=NOW[0])&(x.index>NOW[0]-pd.Timedelta(days=730 if params['range']=='2y' else 183))].dropna()
    if not len(x):raise RuntimeError('empty')
    t=(x.index+pd.Timedelta(hours=16)).tz_localize('America/New_York')
    return R({'chart':{'result':[{'meta':{'exchangeTimezoneName':'America/New_York'},'timestamp':[int(k.timestamp()) for k in t],'indicators':{'quote':[{'close':[float(v) for v in x]}]}}]}})
ms=list(config.load()['markets']);res=[];n=0;fails={};t0=time.time();state={}
for d in P[A0:A1].index:
    NOW[0]=d;now=pd.Timestamp(d)+pd.Timedelta(hours=23);now=now.tz_localize('UTC')
    r1=prices.from_yahoo(ms,get,0,now);r2=prices.carry_from_yahoo(ms,get,0,now)
    for k in r1['failed']:fails[k]=fails.get(k,0)+1
    r=app.run_day(config.load(),today=d);state[r['result']]=state.get(r['result'],0)+1
    if 'equity' in r:res.append((d,r['equity'],r['exposure'],len(r['orders'])));
print(A0,A1,state,'failures',{k:v for k,v in fails.items() if v<len(P[A0:A1])},'%.0fs'%(time.time()-t0))
