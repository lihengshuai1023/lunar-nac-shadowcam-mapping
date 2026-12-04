from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,subprocess,re,json
import numpy as np
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement';B=R/'outputs/NAC_ShadowCam_23scene_2m'
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
tracks=json.loads((W/'tracks_all.json').read_text());gcps=json.loads((W/'nac_gcps_all.json').read_text())
oldnames=json.loads((B/'camera_solution.json').read_text())['scenes'];newnames=sorted(json.loads((O/'combined_track_summary.json').read_text()))
sources={n:B/'adjusted_cubs'/(n+'.cub') for n in oldnames};sources.update({n:O/'initial_cubs'/(n+'.cub') for n in newnames})
serial={}
for n,p in sources.items():
    t=p.open('rb').read(65536).decode('ascii','ignore');serial[n]='KPLO/'+re.search(r'ExecutionSpacecraftTime\s*=\s*(\S+)',t)[1]+'/ShadowCam'
requests={n:[] for n in sources};labels={n:[] for n in sources}
for i,t in enumerate(tracks):
    for n,xy in t['observations'].items():requests[n].append((19500+4*(xy[0]+.5),-16000-4*(xy[1]+.5)));labels[n].append(('tie',i))
for i,g in enumerate(gcps):
    n=g['scene'];x,y=g['xy'];requests[n].append((19500+4*(x+.5),-16000-4*(y+.5)));labels[n].append(('gcp_measure',i))
    requests[n].append(g['ground_xy']);labels[n].append(('gcp_ground',i))
back={};roundtrip=[]
def map_scene(n):
    if not requests[n]:return n,[]
    text=''.join(f'{x:.12f} {y:.12f}\n' for x,y in requests[n])
    proc=subprocess.run([str(W/'map_back'),str(sources[n])],input=text,text=True,capture_output=True,env=ENV,check=True)
    rows=[list(map(float,s.split())) for s in proc.stdout.splitlines()]
    assert len(rows)==len(requests[n]),(n,len(rows),len(requests[n]))
    return n,rows
with ThreadPoolExecutor(max_workers=5) as ex:
    for n,rows in ex.map(map_scene,sources):
        for tag,row in zip(labels[n],rows):back[(n,*tag)]=row
        roundtrip.extend(row[5] for row in rows if np.isfinite(row).all())
def valid(row):return np.isfinite(row).all() and row[5]<.1
native=[]
for i,t in enumerate(tracks):
    obs={n:back[(n,'tie',i)] for n in t['observations'] if valid(back[(n,'tie',i)])}
    if len(obs)<2:continue
    newobs=[n for n in obs if n in newnames]
    if not newobs:continue
    xyz=np.mean([row[2:5] for n,row in obs.items() if n in oldnames] or [row[2:5] for row in obs.values()],axis=0)
    native.append(dict(id='SUPP_TIE_'+str(i).zfill(6),observations={n:row[:2] for n,row in obs.items()},xyz=xyz.tolist(),score=t['score']))
ground=[];checks=[]
for i,g in enumerate(gcps):
    m=back[(g['scene'],'gcp_measure',i)];p=back[(g['scene'],'gcp_ground',i)]
    if not valid(m) or not valid(p):continue
    obj=dict(id='SUPP_NAC_'+str(i).zfill(6),scene=g['scene'],sample=m[0],line=m[1],xyz=p[2:5],ground_xy=g['ground_xy'],source='NAC_DOM',sigma_horizontal_m=10,sigma_radius_m=100)
    # Hold out every fifth reference correspondence per scene for validation.
    prior=sum(a['scene']==g['scene'] for a in ground+checks)
    if prior%5==4:checks.append(obj)
    else:ground.append(obj)
counts={n:sum(n in t['observations'] for t in native)+sum(g['scene']==n for g in ground) for n in newnames}
eligible=[n for n in newnames if counts[n]>=12]
native=[t for t in native if len([n for n in t['observations'] if n not in newnames or n in eligible])>=2]
for t in native:t['observations']={n:sl for n,sl in t['observations'].items() if n not in newnames or n in eligible}
ground=[g for g in ground if g['scene'] in eligible]
checks=[g for g in checks if g['scene'] in eligible]
names=oldnames+eligible
(O/'working_cubs').mkdir(exist_ok=True)
if not (O/'working_cubs_initialized.json').exists():
    for n in names:subprocess.run(['cp','--reflink=auto',str(sources[n]),str(O/'working_cubs'/(n+'.cub'))],check=True)
    (O/'working_cubs_initialized.json').write_text(json.dumps(dict(scenes=names,source_cubes={n:str(sources[n]) for n in names}),indent=2))
(O/'all_images.lis').write_text(''.join(str(O/'working_cubs'/(n+'.cub'))+'\n' for n in names))
oldtext=(W/'prior_solved.pvl').read_text();blocks=re.findall(r'(?ms)^  Object = ControlPoint\n.*?^  End_Object',oldtext);output=[]
for block in blocks:
    header,groups=block.split('    Group = ControlMeasure',1);pid=re.search(r'^    PointId\s*=\s*(\S+)',header,re.M)[1];kind=re.search(r'^    PointType\s*=\s*(\S+)',header,re.M)[1]
    if kind=='Constrained':
        h='  Object = ControlPoint\n    PointId = '+pid+'\n    PointType = Constrained\n    AprioriXYZSource = Basemap\n    AprioriRadiusSource = AverageOfMeasures\n'
        for k in 'XYZ':h+=f'    Apriori{k} = '+re.search(r'^    Apriori'+k+r'\s*=\s*([^\n]+)',header,re.M)[1]+'\n'
        cov=re.search(r'AprioriCovarianceMatrix\s*=\s*(\([^)]*\))',header,re.S)[1];h+='    AprioriCovarianceMatrix = '+cov+'\n    LatitudeConstrained = True\n    LongitudeConstrained = True\n    RadiusConstrained = True\n'
    else:
        h='  Object = ControlPoint\n    PointId = '+pid+'\n    PointType = Free\n    AprioriXYZSource = AverageOfMeasures\n    AprioriRadiusSource = AverageOfMeasures\n'
        for k in 'XYZ':h+=f'    Apriori{k} = '+re.search(r'^    Adjusted'+k+r'\s*=\s*([^\n]+)',header,re.M)[1]+'\n'
    output.append(h+'\n    Group = ControlMeasure'+groups)
def measures(obs):
    text=''
    for j,(n,sl) in enumerate(sorted(obs.items(),key=lambda a:(a[0] not in oldnames,a[0]))):
        text+='    Group = ControlMeasure\n      SerialNumber = '+serial[n]+'\n      MeasureType = RegisteredSubPixel\n      ChooserName = supplement_multiscale\n'
        text+=f'      Sample = {sl[0]:.12f}\n      Line = {sl[1]:.12f}\n'
        if j==0:text+='      Reference = True\n'
        text+='    End_Group\n'
    return text
for t in native:
    h='  Object = ControlPoint\n    PointId = '+t['id']+'\n    PointType = Free\n    AprioriXYZSource = AverageOfMeasures\n    AprioriRadiusSource = AverageOfMeasures\n'
    for k,v in zip('XYZ',t['xyz']):h+=f'    Apriori{k} = {v:.12f} <meters>\n'
    output.append(h+measures(t['observations'])+'  End_Object')
for g in ground:
    xyz=np.array(g['xyz']);up=xyz/np.linalg.norm(xyz);cov=100*np.eye(3)+(10000-100)*np.outer(up,up)
    h='  Object = ControlPoint\n    PointId = '+g['id']+'\n    PointType = Constrained\n    AprioriXYZSource = Basemap\n    AprioriRadiusSource = DEM\n'
    for k,v in zip('XYZ',xyz):h+=f'    Apriori{k} = {v:.12f} <meters>\n'
    h+='    AprioriCovarianceMatrix = ('+', '.join(f'{cov[i,j]:.12g}' for i,j in [(0,0),(0,1),(0,2),(1,1),(1,2),(2,2)])+')\n    LatitudeConstrained = True\n    LongitudeConstrained = True\n    RadiusConstrained = True\n'
    output.append(h+measures({g['scene']:[g['sample'],g['line']]})+'  End_Object')
network='Object = ControlNetwork\n  NetworkId = NAC_ShadowCam_Supplement\n  TargetName = MOON\n  UserName = li\n  Created = 2026-11-22T16:00:00\n  LastModified = 2026-11-22T16:00:00\n  Description = "Existing NAC-constrained network plus validated native-coordinate supplement observations"\n  Version = 5\n\n'+'\n\n'.join(output)+'\nEnd_Object\nEnd\n'
(O/'combined_input.pvl').write_text(network)
(O/'native_new_ties.json').write_text(json.dumps(native,indent=2));(O/'new_nac_training_points.json').write_text(json.dumps(ground,indent=2));(O/'new_nac_check_points.json').write_text(json.dumps(checks,indent=2))
summary=dict(old_images=23,new_images=eligible,excluded_images=[n for n in newnames if n not in eligible]+['M056649892SC'],new_native_tie_points=len(native),new_nac_controls=len(ground),new_nac_checks=len(checks),native_measures_per_new_image=counts,roundtrip_error_max_m=float(max(roundtrip)),total_points=len(output))
(O/'network_build_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
