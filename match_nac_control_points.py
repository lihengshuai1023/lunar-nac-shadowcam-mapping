from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import re, json, csv, math
import numpy as np
import cv2
from osgeo import gdal

ROOT=Path(str(PATHS.workspace))
W=ROOT/'work/nac_auto_example'
O=ROOT/'outputs/NAC_ShadowCam_auto_BA'
OLD=Path(str(PATHS.seed_camera_project))
R=1737400.
def value(x): return float(getattr(x,'value',x))
def xyz_to_map(v):
    x,y,z=v; r=np.linalg.norm(v)
    return np.array([2*R*y/(r-z),2*R*x/(r-z)])
def map_to_xyz(x,y,r):
    lat=2*np.arctan2(np.hypot(x,y),2*R)-np.pi/2
    lon=np.arctan2(x,y)
    return r*np.array([np.cos(lat)*np.cos(lon),np.cos(lat)*np.sin(lon),np.sin(lat)])
def covariance(v,h=5.,r=50.):
    up=v/np.linalg.norm(v)
    return h*h*np.eye(3)+(r*r-h*h)*np.outer(up,up)
def hp(a):
    z=np.log(np.clip(np.nan_to_num(a,nan=.02),.0001,.3)).astype('float32')
    return z-cv2.GaussianBlur(z,(0,0),4)
text=(W/'existing.pvl').read_text()
blocks=re.findall(r'(?ms)^  Object = ControlPoint\n.*?^  End_Object',text)
points=[]
for block in blocks:
    header=block.split('    Group = ControlMeasure',1)[0]
    v=np.array([float(re.search(r'^    Adjusted'+k+r'\s*=\s*([-+0-9.eE]+)',header,re.M)[1]) for k in 'XYZ'])
    measures=[]
    for group in re.findall(r'(?ms)^    Group = ControlMeasure\n.*?^    End_Group',block):
        if re.search(r'^\s*(Ignore|JigsawRejected)\s*=\s*(True|Yes)',group,re.M|re.I):continue
        m={key:re.search(r'^\s*'+key+r'\s*=\s*(\S+)',group,re.M)[1] for key in ['SerialNumber','Sample','Line']}
        measures.append(m)
    pid=re.search(r'^    PointId\s*=\s*(\S+)',header,re.M)[1]
    points.append(dict(id=pid,xyz=v,xy=xyz_to_map(v),block=block,measures=measures))
print('parsed',len(points),'network points',flush=True)
sources=(OLD/'outputs/ShadowCam_full23_jigsaw/adjusted_fullframe_cubes.lis').read_text().splitlines()
serials={}
for path in sources:
    label=Path(path).open('rb').read(65536).decode('ascii',errors='ignore')
    sn='KPLO/'+re.search(r'ExecutionSpacecraftTime\s*=\s*(\S+)',label)[1]+'/ShadowCam'
    serials[Path(path).stem]=sn
inventory=json.loads((W/'shadow_inventory.json').read_text())
names=[x['image'].split('_jigsaw')[0] for x in inventory]
stack=np.load(W/'shadow_stack.npy')
nac=np.load(W/'nac_10m.npy').astype('float32')
hn=hp(nac); hstack=[hp(a) for a in stack]
idx={serials[name]:i for i,name in enumerate(names)}
raw=[]
cv2.setNumThreads(2)
for pi,p in enumerate(points):
    x,y=p['xy']; cx=(x-19500)/10-.5;cy=(-16000-y)/10-.5
    if not(45<cx<955 and 45<cy<955): continue
    hits=[]
    for m in p['measures']:
        j=idx[str(m['SerialNumber'])]
        valid=cv2.getRectSubPix(np.isfinite(stack[j]).astype('float32'),(49,49),(float(cx),float(cy)))
        if valid.min()<.99: continue
        template=cv2.getRectSubPix(hstack[j],(49,49),(float(cx),float(cy)))
        search=cv2.getRectSubPix(hn,(73,73),(float(cx),float(cy)))
        if template.std()<.02: continue
        corr=cv2.matchTemplate(search,template,cv2.TM_CCOEFF_NORMED)
        yy,xx=np.unravel_index(corr.argmax(),corr.shape);score=float(corr[yy,xx])
        if score<.4 or not(1<=xx<24 and 1<=yy<24): continue
        def sub(l,m,r):
            return float(np.clip(.5*(l-r)/(l-2*m+r),-.5,.5)) if abs(l-2*m+r)>1e-8 else 0.
        dx=xx-12+sub(corr[yy,xx-1],corr[yy,xx],corr[yy,xx+1])
        dy=yy-12+sub(corr[yy-1,xx],corr[yy,xx],corr[yy+1,xx])
        other=corr.copy();other[max(0,yy-3):yy+4,max(0,xx-3):xx+4]=-1
        margin=score-float(other.max())
        if margin<.025: continue
        hits.append(dict(scene=names[j],score=score,dx=dx,dy=dy,margin=margin))
    if not hits: continue
    best=max(hits,key=lambda a:a['score'])
    near=[h for h in hits if np.hypot(h['dx']-best['dx'],h['dy']-best['dy'])<1.]
    if len(near)<2 or best['score']<.5:continue
    dx=float(np.median([h['dx'] for h in near]));dy=float(np.median([h['dy'] for h in near]))
    raw.append(dict(point_id=p['id'],point_index=pi,x=float(x),y=float(y),cx=float(cx),cy=float(cy),dx_px=dx,dy_px=dy,score=best['score'],n_agree=len(near),scene=best['scene'],hits=near))
    if pi%300==0:print('processed',pi,'of',len(points),'candidates',len(raw),flush=True)
assert len(raw)>10,len(raw)
delta=np.array([[r['dx_px'],r['dy_px']] for r in raw]);med=np.median(delta,axis=0)
inliers=[r for r in raw if np.linalg.norm(np.array([r['dx_px'],r['dy_px']])-med)<1.]
# One point per 500 m cell, and at least 400 m separation, so repeated scene matches
# and near-identical patches are not counted as independent reference points.
selected=[];cells=set()
for r in sorted(inliers,key=lambda r:(r['score'],r['n_agree']),reverse=True):
    cell=(int(r['cx']//50),int(r['cy']//50))
    if cell in cells or any(np.hypot(r['x']-s['x'],r['y']-s['y'])<400 for s in selected):continue
    cells.add(cell); selected.append(r)
selected.sort(key=lambda r:(r['x'],r['y']))
for i,r in enumerate(selected):
    r['role']='check' if i%3==1 else 'control'
    r['nac_x']=r['x']+10*r['dx_px'];r['nac_y']=r['y']-10*r['dy_px']
assert sum(r['role']=='control' for r in selected)>=6,len(selected)
(O/'自动匹配点_含检查点.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2))
keys=['point_id','role','x','y','nac_x','nac_y','dx_px','dy_px','score','n_agree','scene']
with (O/'自动匹配点_含检查点.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');writer.writeheader();writer.writerows(selected)
lookup={r['point_id']:r for r in selected if r['role']=='control'}
def build(use_reference):
    output=[]
    for p in points:
        block=p['block']; before,groups=block.split('    Group = ControlMeasure',1)
        before=re.sub(r'(?m)^\s*#.*\n','',before)
        before=re.sub(r'(?m)^    (Apriori[XYZ]|Adjusted[XYZ]|AprioriXYZSource|AprioriRadiusSource|AprioriCovarianceMatrix|AdjustedCovarianceMatrix|LatitudeConstrained|LongitudeConstrained|RadiusConstrained|AprioriXYZSourceFile|AprioriRadiusSourceFile)\s*=.*?(?=\n    [A-Za-z]|\n\n|\Z)','',before,flags=re.S)
        # Rebuild the point header so no old adjusted covariance or ground source is inherited.
        v=p['xyz'].copy(); ref=lookup.get(p['id']) if use_reference else None
        before='  Object = ControlPoint\n    PointType = '+('Constrained' if ref else 'Free')+'\n    PointId = '+p['id']+'\n'
        before+='    ChooserName = NAC_auto_demo\n'
        if ref:
            v=map_to_xyz(ref['nac_x'],ref['nac_y'],np.linalg.norm(v))
            cov=covariance(v)
            before+='    AprioriXYZSource = Basemap\n    AprioriXYZSourceFile = "nac_candidate.vrt"\n'
            # Radius is kept from the prior ShadowCam solution, not measured from NAC.
            before+='    AprioriRadiusSource = AverageOfMeasures\n'
            before+='    LatitudeConstrained = True\n    LongitudeConstrained = True\n    RadiusConstrained = True\n'
            before+='    AprioriCovarianceMatrix = ('+', '.join(f'{cov[i,j]:.15g}' for i,j in [(0,0),(0,1),(0,2),(1,1),(1,2),(2,2)])+')\n'
        else:
            before+='    AprioriXYZSource = AverageOfMeasures\n    AprioriRadiusSource = AverageOfMeasures\n'
        for k,val in zip('XYZ',v):before+=f'    Apriori{k} = {val:.14f} <meters>\n'
        groups=re.sub(r'(?m)^(\s*)JigsawRejected(\s*=\s*)(Yes|True)\s*$',r'\1Ignore\2True',groups)
        output.append(before+'\n    Group = ControlMeasure'+groups)
    header=text[:text.index('  Object = ControlPoint')]
    return header+'\n\n'.join(output)+'\nEnd_Object\nEnd\n'
(O/'internal_input.pvl').write_text(build(False))
(O/'nac_input.pvl').write_text(build(True))
summary=dict(original_points=len(points),raw_candidates=len(raw),consensus_candidates=len(inliers),selected_sites=len(selected),control_sites=len(lookup),check_sites=len(selected)-len(lookup),median_dx_dy_px=med.tolist(),reference_sigma_horizontal_m=5,reference_sigma_radius_m=50,reference_status='candidate CRS; relative demonstration only')
(O/'匹配摘要.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
