import io,contextlib,sys,time
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
import multiprocessing as mp
src=open('/home/claude/cfd-bot/cfdbot/strategy.py',encoding='utf8').read()
PP=(('80-99','1980','1999'),('00-10','2000','2010'),('11-24','2011','2024'))
def one(seed):
    r=np.random.default_rng(seed);u=lambda lo,hi:float(np.exp(r.uniform(np.log(lo),np.log(hi))))
    def mk(A,B_,R=None,_c=None):
        ns=s;o=(dict(s.WEIGHTS),s.CARRY_CUT)
        return ot(A,B_,R,cyo)
    k=u(.6,1.7);txt=src
    sp=[int(16*k),int(32*k),int(64*k)];bo=[int(n*u(.7,1.4)) for n in(40,80,160,320)];mo=[int(n*u(.7,1.4)) for n in(63,126,261)]
    txt=txt.replace('[ew(16) / K["ew16"], ew(32) / K["ew32"], ew(64) / K["ew64"]]',f'[ew({sp[0]})/K["ew16"]*{k**-.0}, ew({sp[1]})/K["ew32"], ew({sp[2]})/K["ew64"]]').replace('(40, 80, 160, 320)',str(tuple(bo))).replace('(63, 126, 261)',str(tuple(mo)))
    txt=txt.replace('span=35',f'span={int(u(22,55))}').replace('"trend": 3.0, "skew": 1.0, "long": 1.0',f'"trend": 3.0, "skew": {u(.5,2)}, "long": {u(.5,2)}').replace('CARRY_CUT = 0.5',f'CARRY_CUT = {r.uniform(.2,.8)}').replace('** 0.75',f'** {r.uniform(.5,1.)}').replace('** 0.7,',f'** {r.uniform(.5,.9)},').replace('0.8 * c + 0.2 * eye','(lambda q:q*c+(1-q)*eye)(%f)'%r.uniform(.6,.95)).replace('Path(__file__).parent','Path("/home/claude/cfd-bot/cfdbot")').replace('buffer=0.2',f'buffer={r.uniform(.1,.35)}')
    g={'__name__':'x','__file__':'x'};exec(compile(txt,'x','exec'),g);bt.targets=lambda A,B_,R=None,_c=None:g['targets'](A,B_,R,cyo)
    p=bt.run(old,cl0,raw_,rolls_)[0];return [p[a:b].mean()/p[a:b].std()*261**.5 for _,a,b in PP]+[p['1980':].mean()/p['1980':].std()*261**.5]
if __name__=='__main__':
    t0=time.time()
    with mp.Pool(2) as P_:z=np.array(P_.map(one,range(120),chunksize=5))
    print('120 random settings, %.0fs'%(time.time()-t0));print('Sharpe      ',*(x[0] for x in PP),'all')
    for q in(0,5,50,95,100):print('pct %3d     '%q,np.percentile(z,q,axis=0).round(2))
    bt.targets=lambda A,B_,R=None,_c=None:ot(A,B_,R,cyo);p=bt.run(old,cl0,raw_,rolls_)[0]['1980':].values
    rng=np.random.default_rng(0);mu,L=p.mean(),21
    print('normal luck, by months of paper trading (return, worst fall)')
    for m in(3,6,12,24):
        n=21*m
        for nm,edge in(('edge as in the past',1.),('half the edge',.5),('no edge',0.)):
            i=(rng.integers(0,len(p)-L,(20000,m))[:,:,None]+np.arange(L)).reshape(20000,-1);x=p[i]-mu*(1-edge);e=np.cumprod(1+x,axis=1);f=e[:,-1]-1;dd=(e/np.maximum.accumulate(np.maximum(e,1),axis=1)-1).min(1)
            print(f'{m:3d}m {nm:22s} return 5%/50%/95%:',(100*np.percentile(f,(5,50,95))).round(1),'chance of a loss %.0f%%'%(100*(f<0).mean()),'fall beaten 1 time in 20: %.0f%%'%(100*np.percentile(dd,5)))
