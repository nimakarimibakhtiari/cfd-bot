# Fewer knobs, trained the same way. Choice between them uses walk-forward 1996-2010 only; the winner alone is judged on 2011 onwards.
import sys;from ev import *
import train
G={'class':list(range(NF+NC,NF+2*NC)),'style':list(range(NF+2*NC,DIM)),'groups':[N.index(k) for k in('sk','lg','val','car','rel','acc')]}
G['class+groups']=G['class']+G['groups'];G['class+style']=G['class']+G['style']
def tr(ix,a,b,seed,pen,ev=500):
    r=np.random.default_rng(seed);n=len(ix)
    def f(v):
        z=np.zeros(DIM);z[ix]=v;return score(z,a,b)+.01*np.mean(z**2)-pen*np.mean(v**2)
    m=np.zeros(n);s=.6*np.ones(n);lam=16;mu=5
    for g in range(ev//lam):
        X=m+s*r.normal(size=(lam,n));o=np.argsort([-f(x) for x in X])[:mu];E=X[o];m=.3*m+.7*E.mean(0);s=np.maximum(.6*s+.4*np.sqrt(((E-m)**2).mean(0)),.03)
    z=np.zeros(DIM);z[ix]=m;return z
if __name__=='__main__':
    i=A['t'];out={}
    for job in sys.argv[1:]:
        g,pen=job.split(':');pen=float(pen);x=[];Z={}
        for b,v in(('1996','2001'),('2001','2006'),('2006','2011')):
            Z[b]=tr(G[g],'1980',b,1,pen);x.append(trained(Z[b],'1980',b)[id(A)][i(b):i(v)])
        print('%-13s pen %.2f walk-forward %.3f'%(g,pen,sr(np.concatenate(x))),[round(sr(y),2) for y in x],flush=True)
        Z['2011']=tr(G[g],'1980','2011',1,pen);json.dump({k:list(v) for k,v in Z.items()},open('low_%s_%s.json'%(g,pen),'w'));print('   ',Z['2011'][G[g]].round(2),flush=True)
