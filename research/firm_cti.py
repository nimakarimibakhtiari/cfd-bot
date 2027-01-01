"""City Traders Imperium 2-Step against FundedNext, same trading (rules read 1 January 2027)."""
import sys;sys.path[:0]=[__file__.rsplit('research',2)[0]+'research']
import account_choice as A
from firm_value import line,stats,fn
from swapfree_accounts import shuffled,real
J,J2,D,S=A.data();F=dict(t=(.10,.05),days=3,loss=.10,daily=.05,fee={10:99*.85,25:199*.85,50:329*.85},first=15,nxt=21,split=.8,refund_at=99,back=0,off=1.)
def cti(y,m,x,pot0=300.,start=25,seed=0):return A.walk(y,m,x,F,pot0=pot0,start=start,g=.02)
for lab,X in {'2005-20 half edge':list(shuffled(J[:'2020'],.5,2500)),'2021-26 half edge':list(shuffled(J['2021':],.5,2500)),'real order 2005-25':list(real(J,'2005','2025-12'))}.items():
    print('##',lab);line('FundedNext 15K',stats(fn,X));line('FundedNext 25K',stats(fn,X,start=25));line('CTI 25K',stats(cti,X));line('CTI 50K',stats(cti,X,start=50))
