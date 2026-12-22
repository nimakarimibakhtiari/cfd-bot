# IG's published dated-contract spreads (22 Dec 2026), as basis points of today's price. Currencies = forward spread + average spot spread.
from lib import *
BP=dict(US500=1.4,USTECH=1.4,GERMANY40=4,FTSE100=4,JAPAN225=4,HONGKONG=8,EURUSD=10,GBPUSD=8,JPYUSD=6,AUDUSD=17,CADUSD=5.5,CHFUSD=11.5,NZDUSD=11,MXNUSD=20,GOLD=1.7,SILVER=7,COPPER=7.5,PLATINUM=15,USCRUDE=7.5,NATGAS=64,CORN=22,WHEAT=18,SOYBEANS=15,SUGAR=28,COCOA=14,COFFEE=14,US10Y=4.2,US30Y=4.7,BUND=1.5,GILT=3)
def use(real=True,gas=True):
    for X in(A,B):
        if 'side0' not in X:X['side0']=X['side'].copy();X['roll0']=X['roll'].copy()
        if not real:X['side']=X['side0'].copy();X['roll']=X['roll0'].copy()
        else:
            X['side']=np.array([BP.get(m,15)/2e4+1e-4 for m in X['cols']],np.float32);r=X['roll0'].copy();q=pd.Series(X['index'].quarter);ch=(q!=q.shift()).values
            for j,m in enumerate(X['cols']):
                if X['cls'][j] in(0,1,5):r[:,j]=ch
            if gas:
                j=X['cols'].index('NATGAS');X['side'][j]=9.5/2e4+1e-4;r[:,j]=.03/261/(2*X['side'][j])
            X['roll']=np.ascontiguousarray(r)
        X['d']=ds(X)
def patience(g):
    for X in(A,B):X['own']=np.array([(max(.5,BP[m]+2)/7)**g for m in X['cols']],np.float32);X['d']=ds(X)
use();patience(0.)
