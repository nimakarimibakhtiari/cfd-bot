import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from pol import *
H=B[B.src!='oge_executive'];one=H.drop_duplicates(['who','tick','pub']).sort_values('pub')
def clus(one,m,days):
    k=[]
    for t,g in one.groupby('tick'):
        d=g['pub'].values;w=g.who.values
        for i in range(len(d)):
            if len(set(w[(d<=d[i])&(d>d[i]-np.timedelta64(days,'D'))]))>=m:k.append(g.index[i])
    return one.loc[k]
c=clus(one,3,30);pop=one.tick.value_counts();print('most common in clusters',c.tick.value_counts().head(12).to_dict())
for m in(2,3,4,5):rep(f'{m}+ members, 30 days',clus(one,m,30))
for d in(14,60):rep(f'3+ members, {d} days',clus(one,3,d))
for h in(8,52):rep(f'3+ members, hold {h} weeks',c,hold=h)
rep('one entry per stock per quarter',c[~c.assign(q=c['pub'].dt.to_period('Q')).duplicated(['tick','q'])])
big=list(pop.index[:10]);rep('without the 10 most-bought stocks',c[~c.tick.isin(big)]);rep('ONLY those 10',c[c.tick.isin(big)])
# control: the same stocks, always held once they had been in a cluster (no timing at all)
f=c.groupby('tick')['pub'].min();ix=R.index;P=pd.DataFrame({t:(ix>f[t]+pd.Timedelta(days=8)) for t in f.index},ix)&R[f.index].notna();ew=(R[f.index].where(P)).mean(axis=1);r,_=port(c);x=(r-ew).dropna();print('against simply holding every stock that ever had a cluster: %.1f%%/yr, t %.2f'%(5200*x.mean(),x.mean()/x.std()*len(x)**.5))
cs=clus(S[S.src!='oge_executive'].drop_duplicates(['who','tick','pub']).sort_values('pub'),3,30);rep('3+ members SELLING (should lag if real)',cs)
# does their net buying time the market? (this is what the index-trading bot could use)
A=pd.concat([H.assign(s=1),S[S.src!='oge_executive'].assign(s=-1)]).drop_duplicates(['who','tick','pub','s']);n=A.groupby([pd.Grouper(key='pub',freq='W-FRI')]).s.agg(['sum','count']);net=(n['sum'].rolling(8).sum()/n['count'].rolling(8).sum()).reindex(R.index)
for k in(4,13):
    fw=spy.rolling(k).sum().shift(-k-1);z=pd.concat([net,fw],axis=1).dropna();q=z.iloc[::k];cr=q.corr().iloc[0,1];print(f'net buying vs S&P over the next {k} weeks: correlation {cr:.2f}, t {cr*((len(q)-2)/(1-cr**2))**.5:.2f} (n={len(q)})')
