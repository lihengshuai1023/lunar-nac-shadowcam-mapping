from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import numpy as np,json
root=Path(str(PATHS.workspace))
a=np.load(root/'work/registration_check/nac_10m.npy').astype(float)
b=np.load(root/'work/registration_check/shadow_stack.npy').astype(float)

def mean_filter(x,r=4):
 q=np.pad(x,((r,r),(r,r)),mode='reflect');cs=np.pad(q,((1,0),(1,0))).cumsum(0).cumsum(1);n=2*r+1
 return (cs[n:,n:]-cs[:-n,n:]-cs[n:,:-n]+cs[:-n,:-n])/(n*n)

def hp(x):
 z=np.log(np.maximum(np.nan_to_num(x,nan=.02),.0001));return z-mean_filter(z)
ha=hp(a);rows=[];window=np.outer(np.hanning(128),np.hanning(128));centers=list(range(96,930,112))
for j,scene in enumerate(b):
 hb=hp(scene)
 for cy in centers:
  for cx in centers:
   sl=np.s_[cy-64:cy+64,cx-64:cx+64];v=np.isfinite(scene[sl])&(a[sl]>.002)
   if v.mean()<.85:continue
   x=np.where(v,ha[sl],0);y=np.where(v,hb[sl],0)
   x=(x-x[v].mean())*v*window;y=(y-y[v].mean())*v*window
   if x.std()<.004 or y.std()<.004:continue
   corr=np.fft.fftshift(np.fft.ifft2(np.fft.fft2(x)*np.conj(np.fft.fft2(y))).real)
   n=corr[49:80,49:80];yy,xx=np.unravel_index(n.argmax(),n.shape);dy=int(yy-15);dx=int(xx-15)
   # Verify an interior normalized correlation after the proposed shift.
   rr=np.arange(20,108);cc=np.arange(20,108);xs=ha[sl][np.ix_(rr,cc)];ys=hb[sl][np.ix_(rr-dy,cc-dx)]
   vs=v[np.ix_(rr,cc)]&np.isfinite(scene[sl][np.ix_(rr-dy,cc-dx)])
   if vs.mean()<.8:continue
   coeff=float(np.corrcoef(xs[vs],ys[vs])[0,1]);zero=float(np.corrcoef(ha[sl][v],hb[sl][v])[0,1])
   rows.append({'scene':j,'cx':cx,'cy':cy,'dx':dx,'dy':dy,'correlation':coeff,'zero_correlation':zero})
Path(root/'work/registration_check/correlation_probe.json').write_text(json.dumps(rows,indent=2))
for j in range(len(b)):
 hits=[r for r in rows if r['scene']==j and r['correlation']>.35]
 if hits:print(j,'accepted_test_windows',len(hits),'median_dx_dy',np.median([[r['dx'],r['dy']] for r in hits],axis=0),'corr_med',np.median([r['correlation'] for r in hits]))
print('tested_windows',len(rows),'above_035',sum(r['correlation']>.35 for r in rows))
