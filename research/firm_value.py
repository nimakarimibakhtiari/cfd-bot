"""Where a £300 pot buys the most: FundedNext 15K against Funded Trading Plus Activation Accounts, same trading, each firm's own rules (read 1 January 2027)."""
import sys,os;sys.path[:0]=[os.path.join(os.environ.get('BOT',r'C:\Users\NOone\cfd-bot'),'research')]
import numpy as np
from swapfree_accounts import GBP,shuffled,real
import account_choice as A
FT={25:(4,195),50:(4,325)}
def ft(y,m,x,pot0=300.,start=25,Q=1.,g=.06,c=.03,refuse=0.,seed=0,fees=FT):
    pot,T,paid,tries=pot0,len(y),0,0;cash=np.zeros(T//21+1);st=None;r=np.random.default_rng(seed)
    for i in range(T):
        if st is None:
            z=[s for s in sorted(fees) if sum(fees[s])*GBP<=pot and (s<=start or paid)]
            if not z:break
            S=z[-1];pot-=fees[S][0]*GBP;cash[i//21]-=fees[S][0]*GBP;tries+=1;st,bal=0,1.
        if st==0:
            room=bal-.94;q=Q*min(1.,max(.8*room,.002)/.028);d,lo=q*y[i],q*m[i]
            if bal+d<1.02<=bal+q*x[i]-.001:d=1.021-bal
            if room<.005 or lo<=-.04*bal or bal+lo<=.94:st=None;continue
            bal+=d
            if bal>=1.02:pot-=fees[S][1]*GBP;cash[i//21]-=fees[S][1]*GBP;st,bal,peak,w0,best,nd=1,1.,1.,1.,0.,0
            continue
        floor=min(1.,peak-.06);room=bal-floor;q=Q*min(1.,max(.8*room,.002)/.028);d,lo=q*y[i],q*m[i];peak=max(peak,bal+q*max(x[i],y[i],0.))
        if room<.005 or lo<=-.03*bal or bal+lo<=min(1.,peak-.06):st=None;continue
        bal+=d;best=max(best,d);nd+=y[i]!=0
        if bal-min(1.,peak-.06)<=0:st=None;continue
        if nd>=10 and bal-1>=max(g,.03)-1e-9 and best<=.25*(bal-w0) and (bal-1-c)*S*1000>=50:
            if r.random()<refuse:st=None;continue
            a=.8*(bal-1-c)*S*1000*GBP;pot+=a;cash[i//21]+=a;paid+=1;bal=w0=1+c;best,nd=0.,0
    return cash,tries,paid
def fn(y,m,x,pot0=300.,start=15,refuse=0.,seed=0,F=A.plan(A.TWO,0)):
    if not refuse:return A.walk(y,m,x,F,pot0=pot0,start=start)
    c,t,p=A.walk(y,m,x,F,pot0=pot0,start=start);r=np.random.default_rng(seed);c=c.copy();k=np.flatnonzero(c>0)
    for i in k:
        if r.random()<refuse:c[i:]=0;break                           # kind to nobody: the pot for another try is not replayed
    return c,t,p
def stats(f,Ps,pot0=300.,**k):
    Z=[f(*p,pot0=pot0,seed=i,**k) for i,p in enumerate(Ps)];n=max(len(z[0]) for z in Z);C=np.array([np.pad(z[0],(0,n-len(z[0]))) for z in Z]);e=C.sum(1);first=[int(np.argmax(w>0))+1 for w in C if (w>0).any()]
    return dict(paid=np.mean([z[2]>0 for z in Z]),ahead=(e>0).mean(),lost=(e<=-.65*pot0).mean(),mid=np.median(e),pm=e.mean()/n,mo=(C>0).mean(),tries=np.mean([z[1] for z in Z]),first=np.median(first) if first else 99)
def line(k,q):print(f"  {k:34s} paid {100*q['paid']:3.0f}% | ahead {100*q['ahead']:3.0f}% | lose most {100*q['lost']:3.0f}% | middle {q['mid']:5.0f} | {q['pm']:5.1f} a month | months paid {100*q['mo']:3.0f}% | first money month {q['first']:.0f} | tries {q['tries']:.1f}",flush=True)
if __name__=='__main__':
    J,J2,D,S=A.data();tr=list(shuffled(J[:'2020'],.5,1500));base=stats(fn,tr);print('2005-20 half edge, choosing');line('FundedNext 15K',base);R=[]
    for start in(25,50):
        for Q in(.6,.85,1.):
            for g,c in((.03,0),(.04,.015),(.06,.03),(.08,.04),(.08,.05),(.10,.05),(.10,.06)):
                q=stats(ft,tr,start=start,Q=Q,g=g,c=c);R.append((q['pm'],q['ahead'],start,Q,g,c,q))
    for start in(25,50):
        print(f' Funded Trading Plus {start}K, five best averages and five best chances')
        for w in sorted((r for r in R if r[2]==start),key=lambda r:-r[0])[:5]+sorted((r for r in R if r[2]==start),key=lambda r:-r[1])[:5]:line(f'Q{w[3]} pay at {100*w[4]:.0f}% leave {100*w[5]:.1f}%',w[6])
    ok=[r for r in R if round(r[1],2)>=round(base['ahead'],2)]
    if not ok:print('NOTHING reaches the FundedNext share ahead');raise SystemExit
    b=max(ok,key=lambda r:r[0]);P=dict(start=b[2],Q=b[3],g=b[4],c=b[5]);print('CHOSEN',P)
    L={'2005-20 half edge':list(shuffled(J[:'2020'],.5,2500,seed=9)),'2021-26 half edge':list(shuffled(J['2021':],.5,2500)),'real order 2005-25':list(real(J,'2005','2025-12')),'real order, double costs':list(real(J2,'2005','2025-12')),'May 2024 on, full':list(shuffled(J['2024-05':],1,1500)),'no edge at all':list(shuffled(J,0,2500))}
    for lab,X in L.items():print('##',lab);line('FundedNext 15K',stats(fn,X));line('FT+ chosen',stats(ft,X,**P));line('FT+ 25K same rule',stats(ft,X,**{**P,'start':25}))
    print('## 2005-20 half edge, payouts sometimes refused')
    for w in(.1,.25,.4):line(f'FundedNext, refuse {w:.0%}',stats(fn,L['2005-20 half edge'],refuse=w));line(f'FT+ chosen, refuse {w:.0%}',stats(ft,L['2005-20 half edge'],refuse=w,**P))
