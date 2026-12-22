# Rule fixed 19:33, before any result: adopt the trained settings (average of seeds 1-3, learnt on 1980-2010) only if return per unit of risk beats the shipped
# bot in at least 4 of the 5 unseen windows AND the walk-forward years joined together beat it too.
import glob
from train import *
def trained(z,a,b):
    W,cm,p=dec(np.array(z));patience(p.pop('pat'));tn,cn,sc=fit(W,cm,{**p,'cost':1.25},(a,b));return {id(X):run(X,W,cm,p,tn,cn,sc,None)[0] for X in(A,B)}
def ship():
    patience(0.);return {id(X):run(X,SH,tn=K['trend'],cn=K['combined']/3,scale=K['scale'],train=None)[0] for X in(A,B)}
def line(n,d):print('%-30s'%n,' '.join('%6.3f'%v for v in per(d[id(A)],A,PA)+per(d[id(B)],B,PB)))
if __name__=='__main__':
    R={(r['a'],r['b'],r['seed']):r for r in(json.load(open(f)) for f in glob.glob('r_*.json'))};S=ship()
    print(' '*30,' '.join('%6s'%k[-6:] for k,_,_ in PA+PB));line('shipped',S);T=[]
    for (a,b,s),r in sorted(R.items()):
        d=trained(r['m'],a,b);line('to %s seed %d (%.2f, %d)'%(b,s,r['sm'],r['ev']),d);r['d']=d
        if b=='2011':T.append(d)
    if T:line('average of the 1980-2010 ones',{k:np.mean([d[k] for d in T],0) for k in S})
    if ('1980','2016',1) in R:
        i=A['t'];parts=[('1996','1996','2001'),('2001','2001','2006'),('2006','2006','2011')];x=[];y=[]
        for b,u,v in parts:
            x.append(R[('1980',b,1)]['d'][id(A)][i(u):i(v)]);y.append(S[id(A)][i(u):i(v)])
        x.append(np.mean([d[id(A)] for d in T],0)[i('2011'):i('2016')]);y.append(S[id(A)][i('2011'):i('2016')]);x.append(R[('1980','2016',1)]['d'][id(A)][i('2016'):i('2024-03-29')]);y.append(S[id(A)][i('2016'):i('2024-03-29')])
        print('walk-forward 1996-Mar 2024: trained %.3f shipped %.3f'%(sr(np.concatenate(x)),sr(np.concatenate(y))),'by part',[(round(sr(a),2),round(sr(b),2)) for a,b in zip(x,y)])
