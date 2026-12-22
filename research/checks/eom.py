import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
def mk(n,mult=1.,always=False,skip=0):
    def f(a,c_,rw,ro,ca,d):
        ix=a.index;k=pd.Series(range(len(ix)),ix);last=k.groupby(ix.to_period('M')).transform('max');on=((last-k<=n-1+skip)&(last-k>=skip)).astype(float).shift(-2).fillna(0)
        if always=='rest':on=1-on
        m=grp(a,c_,'bond');w=(d['ok'][m].mul(on,axis=0)*.1/d['vol'][m]/len(m)).fillna(0).reindex(columns=a.columns,fill_value=0.)
        h=w.shift(1).fillna(0).shift().fillna(0);side=pd.Series({q:(bt.SPREAD_BP[c_[q]]/2+1)/1e4 for q in a});rr=ro.reindex(index=a.index,columns=a.columns).fillna(0);w1=w.shift(1).fillna(0)
        return (h*d['ret']).sum(axis=1)-mult*(w1.diff().abs().fillna(0)*side).sum(axis=1)-mult*(h.abs()*rr*2*side).sum(axis=1)
    return f
go4('v1.4')
for n in(3,4,5,6,7,10):go4(f'last {n} days',None,mk(n))
go4('last 5 days, no cost',None,mk(5,0.));go4('last 5 days, double cost',None,mk(5,2.));go4('five days before that',None,mk(5,skip=5));go4('all other days (control)',None,mk(5,1.,'rest'))
bt.targets=lambda A,B_,R=None,_c=None:ot(A,B_,R,cyo);p,w,d,_=bt.run(old,cl0,raw_,rolls_);m=grp(old,cl0,'bond');r=d['ret'][m].where(d['ok'][m]);ix=r.index;k=pd.Series(range(len(ix)),ix);x=k.groupby(ix.to_period('M')).transform('max')-k
print('bonds',m,{q:str(old[q].first_valid_index().date()) for q in m});z=1e4*r.mean(axis=1)
for a_,b_ in(('1980','1989'),('1990','1999'),('2000','2009'),('2010','2019'),('2020','2024')):y=z[a_:b_];xx=x[a_:b_];u,v=y[xx<=4],y[xx>4];print(a_,b_,'bp a day: last five %.1f, other days %.1f, t of gap %.1f'%(u.mean(),v.mean(),(u.mean()-v.mean())/np.sqrt(u.var()/len(u)+v.var()/len(v))))
q=mk(5)(old,cl0,raw_,rolls_,cyo,d);q=q*(.07/(q['2000':'2020'].std()*261**.5));j=pd.concat([p,p+.25*q],axis=1).dropna()['1980':].values;rng=np.random.default_rng(0);L=63;o=[]
for _ in range(2000):i=(rng.integers(0,len(j)-L,len(j)//L)[:,None]+np.arange(L)).ravel();b=j[i];s_=b.mean(0)/b.std(0)*261**.5;o.append(s_[1]-s_[0])
print('Sharpe gain 1980-2024 %.3f, 90%% range %.2f to %.2f, chance of no gain %.1f%%'%(np.mean(o),*np.percentile(o,[5,95]),100*np.mean(np.array(o)<=0)))
