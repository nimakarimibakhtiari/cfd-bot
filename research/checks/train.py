# Better training, not more signals. Fixed in advance. Pass = better than v1.4 in 80-99, 00-10 and 11-20, then look at the rest.
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
src=open('/home/claude/cfd-bot/cfdbot/strategy.py',encoding='utf8').read()
def version(seed):
    r=np.random.default_rng(seed);u=lambda lo,hi:float(np.exp(r.uniform(np.log(lo),np.log(hi))));k=u(.6,1.7);t=src
    sp=[int(16*k),int(32*k),int(64*k)];bo=[int(n*u(.7,1.4)) for n in(40,80,160,320)];mo=[int(n*u(.7,1.4)) for n in(63,126,261)]
    t=t.replace('[ew(16) / K["ew16"], ew(32) / K["ew32"], ew(64) / K["ew64"]]',f'[ew({sp[0]})/K["ew16"], ew({sp[1]})/K["ew32"], ew({sp[2]})/K["ew64"]]').replace('(40, 80, 160, 320)',str(tuple(bo))).replace('(63, 126, 261)',str(tuple(mo)))
    t=t.replace('span=35',f'span={int(u(22,55))}').replace('Path(__file__).parent','Path("/home/claude/cfd-bot/cfdbot")')
    g={'__name__':'x','__file__':'x'};exec(compile(t,'x','exec'),g);return g['targets']
VS=[version(s_) for s_ in range(100,112)]
def bag(A,B_,R,ca): # average the decisions of 12 randomly set versions
    _,d=base(A,B_,R,ca);return sum(v(A,B_,R,ca)[0].fillna(0) for v in VS)/len(VS),d
def learn(A,B_,R,ca): # every year, re-weight the three signals by their own past results (all history so far, shrunk half way to today's weights)
    t,d=base(A,B_,R,ca);sig=d['signals'];uz=d['unit_size'];ret=d['ret'];pn={k:((sig[k].fillna(0)*uz).shift(2)*ret).sum(axis=1) for k in sig}
    yrs=sorted(set(A.index.year));w0=dict(s.WEIGHTS);W=pd.DataFrame(index=A.index,columns=list(sig),dtype=float)
    for y in yrs:
        h={k:v[v.index.year<y] for k,v in pn.items()};i=A.index.year==y
        if len(h['trend'])<261*5:
            for k in sig:W.loc[i,k]=w0[k]
            continue
        sr={k:max(0,v.mean()/v.std()) if v.std()>0 else 0 for k,v in h.items()};z=sum(sr.values()) or 1
        for k in sig:W.loc[i,k]=.5*w0[k]+.5*sum(w0.values())*sr[k]/z
    f0=sum(w0[k]*sig[k].fillna(0) for k in sig);f1=sum(sig[k].fillna(0).mul(W[k],axis=0) for k in sig);ratio=(f1.clip(-6.7,6.7)/f0.clip(-6.7,6.7).where(f0.abs()>.3)).clip(0,2)
    return t*ratio.fillna(1),d
def conf(A,B_,R,ca): # trade bigger only when the trend speeds agree with each other
    t,d=base(A,B_,R,ca);a=A.ffill();ag=sum(np.sign(a.diff(n)) for n in(21,63,126,261))/4;k=.5+.75*ag.abs();return t*k.where(np.sign(ag)==np.sign(t),.5),d
def slowde(A,B_,R,ca): # cut risk in steps as the account falls from its peak, restore on recovery
    t,d=base(A,B_,R,ca);p=(t.shift(2)*d['ret']).sum(axis=1);e=(1+p).cumprod();dd=e/e.cummax()-1;return t.mul((1+dd*4).clip(.4,1),axis=0),d
go4('v1.4')
for n,f in(('average of 12 versions',bag),('relearn weights every year',learn),('bigger when speeds agree',conf),('cut risk as the account falls',slowde)):go4(n,f)
