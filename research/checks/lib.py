import ctypes,pickle,numpy as np,pandas as pd,os
L=ctypes.CDLL('/home/claude/opt/eng.so');A,B,NM,K=pickle.load(open('/home/claude/opt/data.pkl','rb'))
class DD(ctypes.Structure):_fields_=[(k,ctypes.c_int) for k in('T','M','nf','ntr','nc')]+[(k,ctypes.c_void_p) for k in('F','cls','ok','vol','ret','C','roll','cs','side','own')]
N=A['names'];NTR=N.index('sk');NF=len(N);NC=6
def ds(X):
    d=DD(X['F'].shape[1],X['F'].shape[2],NF,NTR,NC,*[X[k].ctypes.data for k in('F','cls','ok','vol','ret','C','roll','cs','side')],X['own'].ctypes.data if 'own' in X else None);return d
for X in(A,B):
    for k_ in('F','ok','vol','ret','C','roll','cs','side'):X[k_]=np.ascontiguousarray(X[k_])
    X['d']=ds(X);X['core']=X['cols'].index('US500');X['t']=lambda a,X=X:X['index'].searchsorted(pd.Timestamp(a))
Pd=dict(expo=.75,bp=.7,cut=.5,buf=.2,gross=1.5,mm=.35,core=.15,mint=.01,krisk=K['risk'],mix=.8,clip=2.,cost=1.,every=1,smooth=1);PK=list(Pd)
f64=lambda x:np.ascontiguousarray(x,np.float64);ptr=lambda x:x.ctypes.data_as(ctypes.c_void_p)
def run(X,W,CM=None,p={},tn=None,cn=None,scale=None,train=('1980','2011'),pos=False):
    """W: dict feature -> weight or 6 weights. Norms and scale come from `train` on the long dataset unless given."""
    w=np.zeros((NF,NC));
    for k,v in W.items():w[N.index(k)]=v
    CM=np.ones(NC) if CM is None else f64(CM);q=f64([{**Pd,**p}[k] for k in PK]);T,M=X['F'].shape[1:];pn=np.zeros(T);no=np.zeros(2);wo=np.zeros((T,M),np.float32) if pos else None
    t0,t1=(int(X['t'](train[0])),int(X['t'](train[1]))) if train else (0,0)
    L.run(ctypes.byref(X['d']),ptr(w),ptr(CM),ptr(q),ctypes.c_double(tn or 1),ctypes.c_double(cn or 1),ctypes.c_double(scale or 1),X['core'],ptr(pn),ptr(wo) if pos else None,ptr(no),t0,t1);return (pn,no,wo) if pos else (pn,no)
def fit(W,CM=None,p={},train=('1980','2011'),vol=.0685,X=None):
    X=X or A;_,n=run(X,W,CM,p,1,1,1,train);tn=n[0] or 1;_,n=run(X,W,CM,p,tn,1,1,train);cn=n[1] or 1;sc=2.5
    t0,t1=X['t'](train[0]),X['t'](train[1])
    for _ in range(3):
        x,_n=run(X,W,CM,p,tn,cn,sc,None);v=x[t0:t1].std()*261**.5;sc=float(np.clip(sc*(vol/v),.3,12))
    return tn,cn,sc
def sr(x):return x.mean()/x.std()*261**.5 if x.std()>0 else 0
PA=(('80-89','1980','1990'),('90-99','1990','2000'),('00-10','2000','2011'),('11-20','2011','2021'),('21-24','2021','2024-03-29'));PB=(('2nd 12-20','2012','2021'),('21-24','2021','2024-04'),('24-26','2024-04','2026-07'))
def per(x,X,PP):return [sr(x[X['t'](a):X['t'](b)]) for _,a,b in PP]
SW={**{k:1/3*NM[k]/K[k] for k in('ew16','ew32','ew64')},**{'br%d'%n:.25*NM['br%d'%n]/K['breakout'] for n in(40,80,160,320)},**{'mo%d'%n:1/3*NM['mo%d'%n]/K['momentum'] for n in(63,126,261)}}
SH={**SW,'sk':NM['sk']/K['skew']/3,'lg':1/3}   # group weights 3:1:1, scaled so the clipped trend counts as 1
