#include <math.h>
#include <string.h>
#include <stdlib.h>
// features: float F[nf][T][M]; group g: 0 = trend family (summed, clipped), 1 = others (clipped one by one)
static inline double cl(double x,double a,double b){return x<a?a:(x>b?b:x);}
typedef struct{int T,M,nf,ntr,nc;const float*F;const int*cls;const unsigned char*ok;const float*vol,*ret,*C,*roll;const signed char*cs;const float*side;const float*own;} D;
// W[nf][nc] weights, CM[nc] class risk multiplier. P: 0 expo,1 brake power,2 carry cut,3 buffer,4 gross,5 maxmkt,6 core,7 mintrade,8 krisk,9 corr mix,10 clip,11 cost mult,12 rebalance every n days,13 trend smoothing span
void run(D*d,const double*W,const double*CM,const double*P,double tn,double cn,double scale,int core_i,double*pnl,float*wout,double*norms,int t0,int t1){
 int T=d->T,M=d->M,nc=d->nc;double cur[64]={0},t[64],u[64],pt[64]={0},pu[64]={0},sm[64]={0};int pok[64]={0};double st=0,sc=0;long n1=0,n2=0;
 double a=P[13]>1?2.0/(P[13]+1):1;
 for(int i=0;i<T;i++){
  // yesterday's decision is filled today
  double pn=0;for(int m=0;m<M;m++){double c=cur[m];if(c==0)continue;pn+=c*d->ret[i*M+m]-fabs(c)*d->roll[i*M+m]*2*d->side[m]*P[11];}
  if(i>0){double core[64]={0},aim[64],nw[64];if(core_i>=0&&pok[core_i])core[core_i]=P[6];double g=0,sc0=0;
   int doit=P[12]<=1||i%(int)P[12]==0;
   if(doit){for(int m=0;m<M;m++){aim[m]=cl(pt[m],-P[5],P[5]);g+=fabs(aim[m]);sc0+=fabs(core[m]);}
   double k=g>0?fmin(1.0,0.93*(P[4]-sc0)/g):1;double g2=0;
   for(int m=0;m<M;m++){double x=cur[m]-core[m],b=P[3]*(d->own?d->own[m]:1)*pu[m]*k,q=aim[m]*k;double v=q==0?0:cl(x,q-b,q+b);v+=core[m];if(fabs(v-cur[m])<P[7]&&v*cur[m]>0)v=cur[m];nw[m]=cl(v,-P[5],P[5]);g2+=fabs(nw[m]);}
   double z=g2>0?fmin(1.0,P[4]/g2):1;for(int m=0;m<M;m++){nw[m]*=z;pn-=fabs(nw[m]-cur[m])*d->side[m]*P[11];cur[m]=nw[m];}}}
  pnl[i]=pn;if(wout)for(int m=0;m<M;m++)wout[i*M+m]=cur[m];
  // today's decision
  double sh[64],tot=0;int cnt[8]={0};for(int m=0;m<M;m++)if(d->ok[i*M+m])cnt[d->cls[m]]++;
  for(int m=0;m<M;m++){sh[m]=d->ok[i*M+m]?CM[d->cls[m]]/pow(cnt[d->cls[m]],P[0]):0;tot+=sh[m];}
  double r[64];
  for(int m=0;m<M;m++){t[m]=u[m]=r[m]=0;pok[m]=d->ok[i*M+m];if(!pok[m]||tot<=0)continue;int c=d->cls[m];double x=0,y=0;
   for(int f=0;f<d->ntr;f++){double w=W[f*nc+c];if(w!=0){float v=d->F[((long)f*T+i)*M+m];if(v==v)x+=w*v;}}
   if(i>=t0&&i<t1){st+=fabs(x);n1++;}
   x=cl(x/tn,-P[10],P[10]);y=x;
   for(int f=d->ntr;f<d->nf;f++){double w=W[f*nc+c];if(w!=0){float v=d->F[((long)f*T+i)*M+m];if(v==v)y+=w*v;}}
   if(i>=t0&&i<t1){sc+=fabs(y);n2++;}
   y=cl(y/cn,-P[10],P[10]);if(a<1){sm[m]=a*y+(1-a)*sm[m];y=sm[m];}
   double s=sh[m]/tot;double an=d->vol[i*M+m]*16;if(!(an>0))continue;u[m]=s*0.1/an;t[m]=y*u[m];r[m]=y*s*0.1;}
  double q=0;const float*C=d->C+(long)i*M*M;for(int a_=0;a_<M;a_++){if(r[a_]==0)continue;double z=0;for(int b=0;b<M;b++)z+=C[a_*M+b]*r[b];q+=r[a_]*(P[9]*z+(1-P[9])*r[a_]);}
  double k=sqrt(fmax(q,1e-12)),br=pow(cl(P[8]/k,0.4,2.0),P[1]);
  for(int m=0;m<M;m++){t[m]*=br*scale;u[m]*=scale;int cs=d->cs[i*M+m];if(t[m]*cs<0)t[m]*=P[2];pt[m]=t[m];pu[m]=u[m];}
 }
 norms[0]=n1?st/n1:1;norms[1]=n2?sc/n2:1;
}
