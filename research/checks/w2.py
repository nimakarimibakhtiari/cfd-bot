from costs import *
import costs
W=pickle.load(open('wide.pkl','rb'));BP.update(RUSSELL=4,EUROPE50=5,FRANCE40=4,NETHERLANDS25=5,SWISS20=4,USDNOK_=25,USDSEK_=25,ZARUSD=40,PLNUSD=40,SGDUSD=20,BRENT=6,HEATOIL=8,GASOLINE=12,GASOIL=9,COTTON=25,SOYMEAL=20,SOYOIL=20,CATTLE=20,HOGS=30,ORANGEJUICE=50,US5Y=3,BOBL=2,BTP=3,OAT=4)
base30=A['cols'];G={k:v for k,v in W['classes'].items()}
def sub(cols):
    j=[W['cols'].index(m) for m in cols];X=dict(names=W['names'],index=W['index'],cols=list(cols),F=W['F'][:,:,j],C=W['C'][:,j][:,:,j]);
    for k in('ok','vol','ret','roll','cs'):X[k]=W[k][:,j]
    X['cls']=np.ascontiguousarray(W['cls'][j]);X['side']=np.array([BP[m]/2e4+1e-4 for m in cols],np.float32);r=X['roll'].copy();q=pd.Series(X['index'].quarter);ch=(q!=q.shift()).values
    for n,m in enumerate(cols):
        if X['cls'][n] in(0,1,5):r[:,n]=ch
        if m=='NATGAS':X['side'][n]=9.5/2e4+1e-4;r[:,n]=.03/261/(2*X['side'][n])
    X['roll']=r
    for k in('F','ok','vol','ret','C','roll','cs','side'):X[k]=np.ascontiguousarray(X[k])
    X['own']=np.ones(len(cols),np.float32);X['d']=ds(X);X['core']=0;X['t']=lambda a,ix=W['index']:ix.searchsorted(pd.Timestamp(a));return X
def dd(x):c=np.cumprod(1+x);return (c/np.maximum.accumulate(c)-1).min()
U={'30 as shipped':base30}
more=[m for m in W['cols'] if m not in base30];cl=lambda g:[m for m in more if G[m]==g]
U['+3 energy (Yahoo has them)']=base30+['BRENT','HEATOIL','GASOLINE'];U['+4 energy']=base30+cl('energy');U['+energy +farm']=base30+cl('energy')+cl('agri');U['+farm']=base30+cl('agri');U['+indices']=base30+cl('idx');U['+fx']=base30+cl('fx');U['+bonds']=base30+cl('bond');U['all 54']=W['cols']
if __name__=='__main__':
    print(' '*46,[k for k,_,_ in PA],'2000-24 return, worst')
    for n,c in U.items():
        X=sub(c)
        for g,m in((1.5,.35),(2.5,.5)):
            x,_=run(X,SH,p=dict(gross=g,mm=m),tn=K['trend'],cn=K['combined']/3,scale=K['scale'],train=None);y=x[X['t']('2000'):X['t']('2024-03-29')]
            print('%-32s cap %.1f/%.2f  '%(n,g,m),' '.join('%6.3f'%v for v in per(x,X,PA)),'  %.1f%% %.0f%%'%(100*(np.prod(1+y)**(261/len(y))-1),100*dd(y)))
