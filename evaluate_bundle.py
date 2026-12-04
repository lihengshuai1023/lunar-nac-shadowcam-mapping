from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,os,json,csv,hashlib
import numpy as np
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';run=O/'trial1'
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
assert 'Converged                    = TRUE' in (run/'console.log').read_text()
rows=list(csv.reader((run/'run__residuals.csv').open()))[3:];residuals={};byimage={}
for r in rows:
    if len(r)<10 or (len(r)>10 and r[10].strip()):continue
    kind='old_network' if r[0].startswith('FULL') else ('new_ties' if r[0].startswith('SUPP_TIE') else 'new_NAC')
    residuals.setdefault(kind,[]).append(float(r[9]));byimage.setdefault(Path(r[1]).stem,[]).append(float(r[9]))
def stats(a):
    a=np.array(a,float);return dict(n=len(a),rms=float(np.sqrt(np.mean(a*a))),median=float(np.median(a)),p95=float(np.percentile(a,95)),max=float(a.max()))
summary={'residual_vector_pixels':{k:stats(a) for k,a in residuals.items()},'image_residual_vector_pixels':{k:stats(a) for k,a in byimage.items()}}
pointrows={r[0]:r for r in list(csv.reader((run/'run__bundleout_points.csv').open()))[3:]}
old=json.loads((R/'outputs/NAC_ShadowCam_auto_BA/自动匹配点_含检查点.json').read_text());errors=[]
for a in old:
    if a['role']!='check':continue
    row=pointrows[a['point_id']];x,y,z=np.array(row[-3:],float)*1000;r=np.sqrt(x*x+y*y+z*z)
    xy=np.array([2*1737400*y/(r-z),2*1737400*x/(r-z)]);errors.append(np.linalg.norm(xy-[a['nac_x'],a['nac_y']]))
summary['old_NAC_withheld_planar_m']=stats(errors)
checks=json.loads((O/'new_nac_check_points.json').read_text());groups={}
for c in checks:groups.setdefault(c['scene'],[]).append(c)
def evaluate_group(item):
    name,points=item;cube=O/'working_cubs'/(name+'.cub')
    text=''.join(f'{p["sample"]-1:.12f} {p["line"]-1:.12f}\n' for p in points)
    proc=subprocess.run([str((PATHS.workspace / 'work/supplement/image_rays')),str(cube)],input=text,text=True,capture_output=True,env=ENV,check=True)
    rows=[np.array(s.split(),float) for s in proc.stdout.splitlines()];assert len(rows)==len(points)
    result=[]
    for point,row in zip(points,rows):
        x,y,z=row[:3];r=np.linalg.norm(row[:3]);xy=np.array([2*1737400*y/(r-z),2*1737400*x/(r-z)])
        d=xy-point['ground_xy'];result.append(dict(scene=name,point=point['id'],east_m=float(d[0]),north_m=float(d[1]),planar_m=float(np.linalg.norm(d))))
    return result
with ThreadPoolExecutor(max_workers=4) as ex:details=[r for rows in ex.map(evaluate_group,groups.items()) for r in rows]
(O/'new_NAC_check_details.json').write_text(json.dumps(details,indent=2));summary['new_NAC_withheld_DOM_planar_m']=stats([r['planar_m'] for r in details])
summary['new_NAC_withheld_by_scene_m']={n:stats([r['planar_m'] for r in details if r['scene']==n]) for n in groups}
summary['notes']=['Old checks compare adjusted network coordinates against withheld NAC positions.','New checks compare updated-camera rays intersecting the unchanged LOLA shape model with withheld NAC positions; this is a different statistic.','Both are relative to the candidate NAC datum, not independent absolute accuracy.']
(O/'final_quality_summary.json').write_text(json.dumps(summary,indent=2))
h5=run/'run__adjustment_out.h5';(O/'accepted_solution.json').write_text(json.dumps(dict(run='trial1',h5=str(h5),sha256=hashlib.sha256(h5.read_bytes()).hexdigest(),applied_to_working_cubes=True,scene_count=30),indent=2))
print(json.dumps(summary,indent=2))
