# Trends in the economy instead of prices. Fixed: growth = unemployment lower than a year ago; inflation = yearly CPI higher than a year ago; used from the end of the following month.
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from round4 import *
GR='7801+ 7908- 7909+ 7910- 79110 8001- 81050 8106+ 8109- 8307+ 8506- 8507+ 86020 8604+ 86050 8606+ 8911- 90010 9002- 9006+ 9007- 93010 9302+ 95110 9512- 96010 9602- 9604+ 96050 9606+ 99040 9905+ 0101- 0311+ 07060 0708+ 0709- 1006+ 16090 1610+ 19010 1902+ 2003- 2104+ 23050 2308- 25060 2507- 26050 2606- 2607+'
IN='7801+ 7803- 7805+ 8012- 8401+ 8501- 8601+ 8602- 8703+ 8808- 8812+ 9004- 9008+ 9103- 9104+ 9107- 9210+ 9212- 9301+ 9303- 9305+ 9306- 9408+ 9410- 9501+ 9508- 9510+ 9512- 9603+ 9604- 9607+ 9703- 9901+ 0103- 0104+ 0106- 0211+ 0311- 0404+ 0505- 0507+ 0511- 0601+ 0609- 0709+ 0811- 0911+ 1011- 1103+ 1203- 1306+ 1308- 1403+ 1411- 1601+ 1801- 1804+ 1811- 1912+ 2003- 2103+ 2212- 25020 2601- 2603+'
def ser(S,ix):
    c=pd.Series({pd.Timestamp((1900 if int(x[:2])>=70 else 2000)+int(x[:2]),int(x[2:4]),1)+pd.offsets.MonthEnd(2):{'+':1.,'-':-1.,'0':0.}[x[4]] for x in S.split()}).sort_index();return c.reindex(ix.union(c.index)).ffill().reindex(ix).fillna(0)
SG={'idx':(1,-1),'bond':(-1,-1),'metal':(0,1),'energy':(1,1),'agri':(0,1)}
def view(a,c_):
    g,i=ser(GR,a.index),ser(IN,a.index);v=pd.DataFrame(0.,a.index,a.columns)
    for m in a:
        k=c_[m]
        if k in SG:x,y=SG[k];v[m]=(x*g+y*i)/max(1,abs(x)+abs(y))
    return v
def sleeve(a,c_,rw,ro,ca,d):
    n=sum(c_[m]!='fx' for m in a);w=(view(a,c_)*.1/d['vol']).where(d['ok'],0).fillna(0)/n*2;return pay(w,a,c_,ro,d)
def filt(A,B_,R,ca):
    t,d=base(A,B_,R,ca);return t.where(np.sign(t)*np.sign(view(A,B_))>=0,t*.5),d
go4('v1.4');go4('+ economy trends (own trades)',None,sleeve);go4('halve trades against the economy',filt)
