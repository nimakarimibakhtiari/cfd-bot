import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
a=pd.read_parquet(G+'t-futures_trend_following/src/data_download/all_contracts_settlement.parquet');a['d']=pd.to_datetime(a.trade_date);a['e']=pd.to_datetime(a.expiration).dt.tz_localize(None)
cm={k:v for k,v in RT.items() if v in('GOLD','SILVER','COPPER','PLATINUM','USCRUDE','NATGAS','CORN','WHEAT','SOYBEANS')}
a=a[a.root.isin(cm)&(a.settlement_price>0)];O=s.raw_signals;sub={};held={}
for r,m in cm.items():
    g=a[a.root==r];H=g.drop_duplicates(['d','raw_symbol']).pivot(index='d',columns='raw_symbol',values='settlement_price').sort_index();E=g.groupby('raw_symbol').e.first()
    H=H.loc[:,H.notna().sum()>=330];out={k:pd.Series(np.nan,P.index) for k in('trend','skew')}
    pick=pd.Series(None,index=P.index,dtype=object)
    for d in P.index:
        c=[k for k in H.columns if E[k]>d+pd.Timedelta(days=35)]
        if d in H.index:c=[k for k in c if pd.notna(H.at[d,k]) and H[k][:d].notna().sum()>=330]
        else:c=[]
        if c:pick[d]=min(c,key=lambda k:E[k])
    pick=pick.ffill()
    for k in pick.dropna().unique():
        x=O(H[[k]].dropna().rename(columns={k:m}));i=pick.index[pick==k]
        for q in out:out[q].loc[i]=x[0][q][m].reindex(i).ffill().values
    sub[m]=out;held[m]=pick
def live(close,*q,**kw):
    x=O(close,*q,**kw)
    for m in sub:
        for k in('trend','skew'):x[0][k][m]=sub[m][k].reindex(close.index).combine_first(x[0][k][m])
    return x
cov=np.mean([sub[m]['trend'].loc['2014':].notna().mean() for m in sub]);print('single-contract signal available on %.0f%% of days since 2014'%(100*cov))
bt.targets=lambda A,B_,R=None,_c=None:ot(A,B_,R,cyn)
def show(n):p=bt.run(P,clp,None,rl)[0];print(f'{n:40s}',' '.join(k+' '+f1(p,x) for k,x in NR),flush=True);return p
b0=show('properly joined signals (simulation)');s.raw_signals=live;b1=show('single-contract signals (live path)');s.raw_signals=O
f2=lambda p:'Sharpe %.2f return %.1f%% worst %.0f%%'%(p.mean()/p.std()*261**.5,100*((1+p).prod()**(261/len(p))-1),100*((1+p).cumprod()/(1+p).cumprod().cummax()-1).min())
for n,p in(('simulation',b0),('live path',b1)):print('2012-2026',n,f2(p['2012':]))
print('daily correlation %.2f'%b0.corr(b1))
rng=np.random.default_rng(1)
def skip(f,hold=None):
    def t(A,B_,R=None,_c=None):
        x,d=ot(A,B_,R,ca_);k=rng.random(len(x))<f
        if hold:k=np.zeros(len(x),bool);[k.__setitem__(slice(i,i+hold),True) for i in range(200,len(x),261)]
        x=x.fillna(0);x[k]=np.nan;return x.ffill().fillna(0),d
    return t
for n,f,h in(('run every weekday',0,None),('forget 2 days in 5 at random',.4,None),('forget 4 days in 5 at random',.8,None),('three weeks off every year',0,15)):
    r=[]
    for A_,c_,rw,ro,ca_,per in((old,cl0,raw_,rolls_,cyo,PER),(P,clp,None,rl,cyn,NR)):
        bt.targets=skip(f,h);p=bt.run(A_,c_,rw,ro)[0];e=(1+p).cumprod();r.append(' '.join(k+' '+f1(p,x) for k,x in per)+' worst %.0f%%'%(100*(e/e.cummax()-1).min()))
    print(f'{n:34s}',' | '.join(r),flush=True)
