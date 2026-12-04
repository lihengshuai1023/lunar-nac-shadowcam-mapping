from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import numpy as np,json,csv
root=Path(str(PATHS.workspace))
# Reuse exactly the contrast transform from the screening probe.
exec((root/'work/registration_check/correlation_probe.py').read_text().split('ha=hp(a);rows=[]')[0])
ha=hp(a);window=np.outer(np.hanning(128),np.hanning(128));rows=[]
old=json.loads((root/'work/registration_check/correlation_probe.json').read_text())
for r in old:
 if r['correlation']<.35 or not(-6<=r['dx']<=-2 and abs(r['dy'])<=2):continue
 scene=b[r['scene']];hb=hp(scene);cy,cx=r['cy'],r['cx'];sl=np.s_[cy-64:cy+64,cx-64:cx+64];v=np.isfinite(scene[sl])&(a[sl]>.002)
 x=np.where(v,ha[sl],0);y=np.where(v,hb[sl],0);x=(x-x[v].mean())*v*window;y=(y-y[v].mean())*v*window
 corr=np.fft.fftshift(np.fft.ifft2(np.fft.fft2(x)*np.conj(np.fft.fft2(y))).real);py,px=64+r['dy'],64+r['dx']
 def sub(l,m,rr):
  den=l-2*m+rr;return float(np.clip(.5*(l-rr)/den,-.5,.5)) if den else 0.
 r['sub_dx']=r['dx']+sub(corr[py,px-1],corr[py,px],corr[py,px+1]);r['sub_dy']=r['dy']+sub(corr[py-1,px],corr[py,px],corr[py+1,px]);rows.append(r)
positions=sorted(set((r['cx'],r['cy']) for r in rows));sites=[]
for cx,cy in positions:
 hits=[r for r in rows if (r['cx'],r['cy'])==(cx,cy)]
 sites.append({'cx':cx,'cy':cy,'n_scenes':len(hits),'dx_px':float(np.median([r['sub_dx'] for r in hits])),'dy_px':float(np.median([r['sub_dy'] for r in hits])),'median_corr_before':float(np.median([r['zero_correlation'] for r in hits])),'median_corr_after_local':float(np.median([r['correlation'] for r in hits]))})
# Alternate spatial sites for a fit/check split, rather than counting scenes as independent points.
train=sites[::2];test=sites[1::2]
dx=float(np.median([s['dx_px'] for s in train]));dy=float(np.median([s['dy_px'] for s in train]));errors=[np.hypot(s['dx_px']-dx,s['dy_px']-dy)*10 for s in test]
summary={'status':'relative_translation_trial_not_absolute_accuracy','grid_m':10,'n_candidate_scene_windows':len(rows),'n_spatial_sites':len(sites),'n_fit_sites':len(train),'n_check_sites':len(test),'shadow_image_dx_pixels':dx,'shadow_image_dy_pixels':dy,'shadow_map_delta_x_m':dx*10,'shadow_map_delta_y_m':-dy*10,'check_site_local_shift_minus_model_median_m':float(np.median(errors)),'check_site_local_shift_minus_model_max_m':float(np.max(errors)),'limitations':['NAC CRS definition is repaired as a candidate based on its product description and LROC standard; original crop provenance still needs confirmation.','Cross-sensor illumination differs. Correlation windows are screened candidates, not manually identified independent ground-control points.','Check statistics are consistency of local texture shifts, not independent absolute geolocation accuracy.','The reference may be an uncontrolled NAC mosaic. Relative agreement cannot establish absolute accuracy.'],'sites':sites}
(root/'work/registration_check/translation_trial.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
