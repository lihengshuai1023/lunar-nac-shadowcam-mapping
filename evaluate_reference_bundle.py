from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import csv,json
import numpy as np
O=Path(str(PATHS.workspace / 'outputs/NAC_ShadowCam_auto_BA'))
sites=json.loads((O/'自动匹配点_含检查点.json').read_text())
summary={};details=[]
for name in ['baseline_strict','nac_strict','baseline','nac']:
    if not (O/name/'run__bundleout_points.csv').exists():continue
    rows={r[0]:r for r in list(csv.reader((O/name/'run__bundleout_points.csv').open()))[3:]};s={}
    for role in ['control','check']:
        errs=[]
        for a in sites:
            if a['role']!=role:continue
            r=rows[a['point_id']];x,y,z=np.array(r[-3:],float)*1000;rr=np.sqrt(x*x+y*y+z*z)
            xy=np.array([2*1737400*y/(rr-z),2*1737400*x/(rr-z)])
            e=xy-[a['nac_x'],a['nac_y']];err=np.linalg.norm(e);errs.append(err)
            details.append(dict(run=name,point_id=a['point_id'],role=role,east_error_m=e[0],north_error_m=e[1],planar_error_m=err))
        s[role]=dict(n=len(errs),median_m=float(np.median(errs)),rms_m=float(np.sqrt(np.mean(np.array(errs)**2))),p95_m=float(np.percentile(errs,95)),max_m=float(max(errs)))
    a=list(csv.reader((O/name/'run__residuals.csv').open()))[3:]
    e=np.array([float(r[9]) for r in a if len(r)>9 and not(len(r)>10 and r[10].strip())])
    s['internal']=dict(n_measures=len(e),median_vector_px=float(np.median(e)),p95_vector_px=float(np.percentile(e,95)),vector_rms_px=float(np.sqrt(np.mean(e*e))),max_vector_px=float(max(e)))
    summary[name]=s
(O/'评估结果.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
with (O/'逐点平面偏差.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(details[0]));w.writeheader();w.writerows(details)
print(json.dumps(summary,indent=2))
