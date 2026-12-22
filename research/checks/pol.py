# Copy politicians after publication. Rule fixed before looking: buy at the first weekly close at least one day after a purchase is public,
# hold 26 weeks, equal weight, 0.2% round trip, against SPY. An edge needs t > 2 overall and a positive excess in all three periods.
import json,glob,numpy as np,pandas as pd,collections
D='/home/claude/data/kad2/public/data/'
rows=[]
for f in glob.glob(D+'filer/*.json'):
    for t in json.load(open(f))['trades']:rows.append((t['filer_id'],t['source_id'],t['ticker'],t['asset_class'],t['transaction_type'],t['public_date'] or t['filing_date'],t['transaction_date'],t['est_value'] or 0))
T=pd.DataFrame(rows,columns='who src tick cls type pub tran val'.split());T['pub']=pd.to_datetime(T['pub'],errors='coerce');T['tran']=pd.to_datetime(T['tran'],errors='coerce')
print(len(T),T.src.value_counts().to_dict(),T.cls.value_counts().head(5).to_dict(),T.type.value_counts().head(6).to_dict())
PX={}
for f in glob.glob(D+'ticker/*.json'):
    j=json.load(open(f));h=j.get('history') or []
    if len(h)>20:PX[j['ticker']]=pd.Series([x[1] for x in h],pd.to_datetime([x[0] for x in h]),dtype=float)
print('tickers with prices',len(PX),'SPY' in PX);W=pd.DataFrame({k:v[~v.index.duplicated()].resample('W-FRI').last() for k,v in PX.items()}).ffill(limit=2);W=W[W.index<='2026-12-18'];R=W.pct_change(fill_method=None);R=R.where(R.abs()<1.5)
B=T[(T.cls=='stock')&T.type.str.startswith('Purchase')&T.tick.notna()&T['pub'].notna()];print('stock purchases',len(B),'priced %.0f%%'%(100*B.tick.isin(W.columns).mean()))
B=B[B.tick.isin(W.columns)];S=T[(T.cls=='stock')&T.type.str.contains('Sale')&T.tick.isin(W.columns)&T['pub'].notna()]
B.to_pickle('B.pkl');S.to_pickle('S.pkl');R.to_pickle('R.pkl')
def port(b,hold=26,date='pub'):
    ix=R.index;pos=np.zeros(R.shape,np.float32);cm={c:i for i,c in enumerate(R.columns)};st=ix.searchsorted(b[date]+pd.Timedelta(days=1))
    for i,c in zip(st,b.tick.map(cm)):
        if i<len(ix):pos[i+1:i+1+hold,c]+=1
    p=pd.DataFrame(pos,ix,R.columns).where(R.notna(),0);n=p.sum(axis=1);return (p*R.fillna(0)).sum(axis=1).div(n.where(n>=10))-.002/hold,n
spy=R['SPY']
def rep(n,b,**k):
    r,c=port(b,**k);x=(r-spy).dropna();beta=np.cov(r[x.index],spy[x.index])[0,1]/spy[x.index].var();a=r[x.index]-beta*spy[x.index]
    per=[('13-18','2013','2018'),('19-22','2019','2022'),('23-26','2023','2026')]
    print(f'{n:38s} buys {len(b):6d} | a year {100*((1+r[x.index]).prod()**(52/len(x))-1):5.1f}% vs S&P {100*((1+spy[x.index]).prod()**(52/len(x))-1):5.1f}% | excess t {x.mean()/x.std()*len(x)**.5:5.2f} | after market risk {5200*a.mean():5.1f}%/yr t {a.mean()/a.std()*len(a)**.5:5.2f} |',' '.join(f'{k_} {5200*x[u:v].mean():+.1f}' for k_,u,v in per if len(x[u:v])>20));return x
if __name__=='__main__':
    H=B[B.src!='oge_executive']
    rep('Congress, all',H);rep('House',B[B.src=='house_clerk']);rep('Senate',B[B.src=='senate_efd']);rep('White House and cabinet',B[B.src=='oge_executive'])
    rep('Congress, $50k or more',H[H.val>=50000]);one=H.drop_duplicates(['who','tick','pub'])
    rep('Congress, one vote per person and stock',one)
    c=one.sort_values('pub');k=[];
    for t,g in c.groupby('tick'):
        d=g['pub'].values;w=g.who.values
        for i in range(len(d)):
            if len(set(w[(d<=d[i])&(d>d[i]-np.timedelta64(30,'D'))]))>=3:k.append(g.index[i])
    rep('3+ members buying the same stock in 30d',c.loc[k]);rep('IMPOSSIBLE: on the trade date',H,date='tran')
    sl=S[S.src!='oge_executive'];rep('stocks Congress SOLD',sl);rep('Congress, hold 4 weeks',H,hold=4);rep('Congress, hold 52 weeks',H,hold=52)
