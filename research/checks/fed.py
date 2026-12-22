import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
F='/home/claude/data/fed/fed-sentiment-bonds/';e=pd.read_csv(F+'results/events.csv',parse_dates=['date']).set_index('date').sort_index();e['chg']=e.llm_score.diff()
print('statements',len(e),'scores',e.llm_score.value_counts().sort_index().to_dict(),'changes',int((e.chg!=0).sum()))
r1=bt.run(old,cl0,raw_,rolls_)[2]['ret'];r2=bt.run(P,clp,None,rl)[2]['ret'];cut=pd.Timestamp('2024-03-28');ms=['US10Y','US30Y','US500','USTECH','EURUSD','GBPUSD','JPYUSD','GOLD'];RR=pd.concat([r1[ms][:cut],r2.reindex(columns=ms)[cut+pd.Timedelta(days=1):]]).fillna(0)
v=RR.rolling(60).std().shift(1)
print('after the statement day; positive = market rose when tone turned hawkish')
for k,off in(('statement day',(0,1)),('next 5 days',(1,6)),('next 20 days',(1,21))):
    o=[]
    for m in ms:
        x=[];y=[]
        for d_,c in e.chg.items():
            i=RR.index.searchsorted(d_)
            if np.isnan(c) or i+off[1]>=len(RR) or i<60:continue
            x.append(c);y.append(RR[m].iloc[i+off[0]:i+off[1]].sum()/v[m].iloc[i])
        c=np.corrcoef(x,y)[0,1];o.append('%s %+.1f'%(m,c*((len(x)-2)/(1-c*c))**.5))
    print('%-14s n %d t-values: '%(k,len(x)),' '.join(o))
def sl(a,c_,rw,ro,ca,d,use='chg'):
    s_=np.sign(e[use].fillna(0));s_=s_.reindex(a.index.union(s_.index)).ffill().reindex(a.index).fillna(0);sg={'US10Y':-1,'US30Y':-1,'US500':-1,'USTECH':-1,'EURUSD':-1,'GBPUSD':-1,'JPYUSD':-1,'GOLD':-1};w=pd.DataFrame(0.,a.index,a.columns)
    for m,g in sg.items():
        if m in a:w[m]=(g*s_*.1/d['vol'][m]).where(d['ok'][m],0).fillna(0)/8
    return pay(w,a,c_,ro,d)
go4('v1.4');go4('+ follow changes in Fed tone',None,sl);go4('+ follow level of Fed tone',None,lambda *a:sl(*a,use='llm_score'))
