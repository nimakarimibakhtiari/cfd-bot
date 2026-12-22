import sys,time,json
from costs import *
SP={};
for n in N[:NTR]:
    k=''.join(c for c in n if c.isdigit());SP[n]={'ew':2.2,'br':.8,'mo':.6}.get(n[:2],1)*(int(k) if k else 30)
LS=np.array([np.log2(SP[n]/50) for n in N[:NTR]]);base_w=np.array([SH.get(n,0.) for n in N]);DIM=NF+NC+NC+6
def dec(z):
    w=base_w+z[:NF]*np.where(np.arange(NF)<NTR,.10,.15);W=np.repeat(w[:,None],NC,1);W[:NTR]*=np.exp(.25*np.outer(LS,z[NF:NF+NC]));cm=np.exp(.4*z[NF+NC:NF+2*NC]);g=z[-6:]
    p=dict(expo=float(np.clip(.75+.15*g[0],.2,1.2)),bp=float(np.clip(.7+.15*g[1],0,1.2)),cut=float(np.clip(.5+.25*g[2],0,1)),buf=float(np.clip(.2*np.exp(.4*g[3]),.02,.8)),smooth=float(np.clip(np.exp(.7*g[4]),1,20)),pat=float(np.clip(.3*g[5]+.3,0,1.2)))
    return {n:W[i] for i,n in enumerate(N)},cm,p
def blocks(a,b):
    ys=list(range(int(a),int(b),5));return [(str(y),str(min(y+5,int(b)))) for y in ys if int(b)-y>=3]
def score(z,a,b,full=False):
    W,cm,p=dec(z);patience(p.pop('pat'));p2={**p,'cost':1.25};tn,cn,sc=fit(W,cm,p2,(a,b));x,_=run(A,W,cm,p2,tn,cn,sc,None);S=np.array([sr(x[A['t'](u):A['t'](v)]) for u,v in blocks(a,b)])
    return S.mean()-.5*S.std()-.01*np.mean(z**2)
def cma(a,b,seed,secs,lam=20):
    r=np.random.default_rng(seed);n=DIM;mu=lam//2;w=np.log(mu+.5)-np.log(np.arange(1,mu+1));w/=w.sum();me=1/(w**2).sum();cs=(me+2)/(n+me+5);ds_=1+cs+2*max(0,((me-1)/(n+1))**.5-1);cc=(4+me/n)/(n+4+2*me/n);c1=2/((n+1.3)**2+me);cm_=min(1-c1,2*(me-2+1/me)/((n+2)**2+me));cv=(n+2)/3;c1=min(1,c1*cv);cm_=min(1-c1,cm_*cv)
    m=r.normal(0,.3,n);sg=.6;D=np.ones(n);pc=np.zeros(n);ps=np.zeros(n);ch=n**.5*(1-1/(4*n));t=time.time();best=(-9,m);ev=0;g=0
    while time.time()-t<secs:
        Z=r.normal(size=(lam,n));X=m+sg*Z*D**.5;f=np.array([score(x,a,b) for x in X]);ev+=lam;o=np.argsort(-f)
        if f[o[0]]>best[0]:best=(f[o[0]],X[o[0]].copy())
        old_=m;m=w@X[o[:mu]];y=(m-old_)/sg;ps=(1-cs)*ps+(cs*(2-cs)*me)**.5*y/D**.5;g+=1;h=np.linalg.norm(ps)/(1-(1-cs)**(2*g))**.5<(1.4+2/(n+1))*ch;pc=(1-cc)*pc+h*(cc*(2-cc)*me)**.5*y;Y=(X[o[:mu]]-old_)/sg;D=(1-c1-cm_)*D+c1*pc**2+cm_*(w@Y**2);sg*=np.exp(cs/ds_*(np.linalg.norm(ps)/ch-1))
    return m,score(m,a,b),best,ev
if __name__=='__main__':
    jobs=json.loads(sys.argv[1])
    for a,b,seed,secs in jobs:
        m,sm,best,ev=cma(a,b,seed,secs);json.dump(dict(a=a,b=b,seed=seed,m=list(m),sm=sm,best=best[0],ev=ev,s0=score(np.zeros(DIM),a,b)),open(f'/home/claude/opt/r_{a}_{b}_{seed}.json','w'));print(a,b,seed,'evals',ev,'start %.3f now %.3f best %.3f'%(score(np.zeros(DIM),a,b),sm,best[0]),flush=True)
