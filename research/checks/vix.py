import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
D='/home/claude/data/pst/data/futures/'
def sl(sym,cost,thr):
    a=pd.read_csv(D+f'adjusted_prices_csv/{sym}.csv',index_col=0,parse_dates=True).iloc[:,0].resample('B').last().ffill(limit=5)
    q=pd.read_csv(D+f'multiple_prices_csv/{sym}.csv',index_col=0,parse_dates=True);q['g']=(pd.to_datetime(q.PRICE_CONTRACT.astype(str).str[:6],format='%Y%m')-pd.to_datetime(q.CARRY_CONTRACT.astype(str).str[:6],format='%Y%m')).dt.days/30.4
    q=q.resample('B').last();slope=((q.PRICE-q.CARRY)/q.g/q.PRICE).ffill(limit=5);px=q.PRICE.ffill()   # monthly slope, positive = later contracts dearer
    r=a.diff()/px.shift();vol=r.ewm(span=35,min_periods=60).std()*16;vol=vol.clip(lower=.5)
    pos=pd.Series(np.where(slope>thr,-1.,np.where(slope<-thr,1.,0.)),a.index)*.1/vol
    pos=pos.where((pos-pos.shift()).abs()>.02).ffill().fillna(0).where(slope.notna(),0)
    w=pos.shift(1).fillna(0);return w.shift().fillna(0)*r.fillna(0)-w.diff().abs().fillna(0)*cost-w.abs()*2*cost/21, slope,w
bt.targets=lambda A,B_,R=None,_c=None:ot(A,B_,R,cyo);b=bt.run(old,cl0,raw_,rolls_)[0]
PV=(('06-10','2006','2010'),('11-20','2011','2020'),('21-24','2021','2024'))
def sh(x):x=x.dropna();return '%.2f'%(x.mean()/x.std()*261**.5) if len(x)>200 else '-'
print('bot',' '.join(k+' '+sh(b[x:y]) for k,x,y in PV))
for sym,c in(('VIX',.005),('V2X',.005),('VIX',.01)):
    try:p,slope,w=sl(sym,c,.02)
    except Exception as e:print(sym,repr(e)[:200]);continue
    p=p.reindex(b.index).fillna(0);p0=p[w.ne(0).idxmax():]
    print(sym,'cost %.1f%% a side'%(100*c),'from',p0.index[0].date(),'| alone',' '.join(k+' '+sh(p0[x:y]) for k,x,y in PV),'| vol %.1f%% worst day %.1f%% worst fall %.0f%%'%(100*p0.std()*16.2,100*p0.min(),100*((1+p0).cumprod()/(1+p0).cumprod().cummax()-1).min()),'| corr %.2f'%p0.corr(b[p0.index[0]:]),'| bot + quarter',' '.join(k+' '+sh((b+.25*p*(.07/(p0.std()*261**.5)))[x:y]) for k,x,y in PV))
