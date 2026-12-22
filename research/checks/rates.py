import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
S='8005- 8008+ 8103- 8104+ 8111- 8203+ 8204- 8308+ 8411- 8707+ 8711- 8712+ 8911- 9309+ 9311- 9401+ 9511- 9612+ 9705- 9708+ 98010 9802+ 9803- 9908+ 0101- 0406+ 0705- 0911+ 0912- 1004+ 1006- 1008+ 1103- 1204+ 13020 1303- 1312+ 1401- 1405+ 1406- 1409+ 1410- 1507+ 1508- 1510+ 1908- 2201+ 2405- 2406+ 2407- 2609+'.split()
ch=pd.Series({(pd.Timestamp((1900 if int(x[:2])>=78 else 2000)+int(x[:2]),int(x[2:4]),1)+pd.offsets.MonthEnd(0)):{'+':1.,'-':-1.,'0':0.}[x[4]] for x in S}).sort_index()
def f(ms,cut=.5):
    def g(A,B_,R,ca):
        t,d=base(A,B_,R,ca);r=ch.reindex(A.index.union(ch.index)).ffill().reindex(A.index).shift(1).fillna(0);t=t.copy()
        for m in ms:
            if m in t:t[m]=t[m].where(np.sign(t[m])*-r>=0,t[m]*cut)
        return t,d
    return g
go4('v1.4');go4('US bonds must fit rate direction',f(['US10Y','US30Y']));go4('  same, all bonds',f(['US10Y','US30Y','BUND','GILT']));go4('  same, bonds and gold',f(['US10Y','US30Y','GOLD']))
