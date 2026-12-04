from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,cv2,numpy as np
from osgeo import gdal,osr
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement';B=R/'outputs/NAC_ShadowCam_23scene_2m'
cv2.setNumThreads(2);gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)])
old=['M046499489SC','M046527657SC','M046654413SC','M046668500SC','M046682587SC','M046696674SC']
new=sorted(p.name.split('_4m')[0] for p in (O/'matching_orthos').glob('*_4m.tif'))
coarse={};fine={};detector=cv2.SIFT_create(nfeatures=9000,contrastThreshold=.012)
def hp(a,valid):
    z=np.where(valid,np.log(np.maximum(a,.0001)),0).astype('float32');low=cv2.GaussianBlur(z,(0,0),4)/np.maximum(cv2.GaussianBlur(valid.astype('float32'),(0,0),4),.001);h=z-low;s=np.percentile(abs(h[valid]),90)
    return np.uint8(np.clip(.5+.25*np.tanh(h/max(s,.02)),0,1)*255)
def source(name):return (B/'DOMs'/(name+'_NAC_adjusted_DOM_2m.tif')) if name.startswith('M046') else (O/'matching_orthos'/(name+'_4m.tif'))
def finegrey(name):
    if name in fine:return fine[name]
    cached=W/'features'/(name+'.npz')
    if cached.exists():d=np.load(cached);g=d['grey'];fine[name]=g;return g
    a=gdal.Open(str(source(name))).ReadAsArray(buf_xsize=2500,buf_ysize=2500,resample_alg=gdal.GRIORA_Average);v=(a>.0015)&(a<.2)&np.isfinite(a);g=hp(a,v);fine[name]=g;return g
for name in old+new+['MOSAIC','NAC']:
    if name=='MOSAIC':p=B/'NAC_ShadowCam_23scene_mosaic_2m.tif'
    elif name=='NAC':p=R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif'
    else:p=source(name)
    a=gdal.Open(str(p)).ReadAsArray(buf_xsize=1000,buf_ysize=1000,resample_alg=gdal.GRIORA_Average).astype('float32')
    valid=np.isfinite(a)&(a!=-32768)&(abs(a)<1e30)
    if name not in ['MOSAIC','NAC']:valid&=(a>.0015)&(a<.2);valid&=~(cv2.dilate((a>=.2).astype('uint8'),np.ones((5,5),'uint8'))>0)
    if name=='MOSAIC':grey=np.uint8(np.clip(a,0,1)*255)
    elif name=='NAC':grey=np.uint8(np.clip((np.log(np.maximum(a,.0001))-np.log(.0205))/(np.log(.23)-np.log(.0205)),0,1)*255)
    else:grey=hp(a,valid)
    k,d=detector.detectAndCompute(grey,cv2.erode(valid.astype('uint8'),np.ones((7,7),'uint8'))*255)
    coarse[name]=dict(xy=np.array([x.pt for x in k],'float32'),desc=d,grey=grey)
dominant=gdal.Open(str(B/'dominant_source_2m.tif')).ReadAsArray();alpha=gdal.Open(str(B/'ShadowCam_alpha_2m.tif')).ReadAsArray();mapping=json.loads((B/'source_index.json').read_text())
edges=json.loads((W/'pair_edges.json').read_text());gcps=[];pairs=[]
def refine(a,b,pa,pb):
    if not(25<pa[0]<2475 and 25<pa[1]<2475 and 25<pb[0]<2475 and 25<pb[1]<2475):return None
    pat=cv2.getRectSubPix(a,(31,31),tuple(map(float,pa)),patchType=cv2.CV_32F);sea=cv2.getRectSubPix(b,(39,39),tuple(map(float,pb)),patchType=cv2.CV_32F)
    cc=cv2.matchTemplate(sea,pat,cv2.TM_CCOEFF_NORMED);yy,xx=np.unravel_index(cc.argmax(),cc.shape)
    if cc[yy,xx]<.55 or not(1<=xx<8 and 1<=yy<8):return None
    def sub(l,m,r):return float(np.clip(.5*(l-r)/(l-2*m+r),-.5,.5)) if abs(l-2*m+r)>1e-6 else 0.
    delta=np.array([xx-4+sub(cc[yy,xx-1],cc[yy,xx],cc[yy,xx+1]),yy-4+sub(cc[yy-1,xx],cc[yy,xx],cc[yy+1,xx])])
    if np.linalg.norm(delta)>2.5:return None
    return pb+delta,float(cc[yy,xx])
for name in new:
    targets=old+[n for n in new if n>name]+['MOSAIC','NAC']
    for target in targets:
        a,b=coarse[name],coarse[target]
        if a['desc'] is None or b['desc'] is None:continue
        matches=cv2.FlannBasedMatcher(dict(algorithm=1,trees=5),dict(checks=100)).knnMatch(a['desc'],b['desc'],k=2)
        good=[m for m,n in matches if m.distance<.78*n.distance]
        if len(good)<8:continue
        x=np.array([a['xy'][m.queryIdx] for m in good]);y=np.array([b['xy'][m.trainIdx] for m in good]);M,ii=cv2.estimateAffinePartial2D(x,y,method=cv2.RANSAC,ransacReprojThreshold=1.5,maxIters=20000,confidence=.999)
        if M is None or ii.sum()<8:continue
        scale=np.hypot(M[0,0],M[1,0]);angle=np.degrees(np.arctan2(M[1,0],M[0,0]))
        if abs(scale-1)>.015 or abs(angle)>.5:continue
        err=np.linalg.norm(x@M[:,:2].T+M[:,2]-y,axis=1)
        picked=0;cells=set()
        for j,m in enumerate(good):
            if not ii[j] or err[j]>1.2:continue
            pa=(a['xy'][m.queryIdx]+.5)*2.5-.5;pb=(b['xy'][m.trainIdx]+.5)*2.5-.5
            cell=(int(pa[0]//50),int(pa[1]//50))
            if cell in cells:continue
            dest=target;ground=False
            if target=='MOSAIC':
                xx,yy=(np.array(b['xy'][m.trainIdx])*5).astype(int);xx=np.clip(xx,0,4999);yy=np.clip(yy,0,4999)
                if alpha[yy,xx]>.95 and dominant[yy,xx]>0:dest=mapping[str(int(dominant[yy,xx]))]
                elif alpha[yy,xx]<.02:ground=True
                else:continue
            elif target=='NAC':ground=True
            if ground:
                gcps.append(dict(scene=name,xy=pa.tolist(),ground_xy=(float(19500+10*(b['xy'][m.trainIdx][0]+.5)),float(-16000-10*(b['xy'][m.trainIdx][1]+.5))),key=target+'_'+str(m.trainIdx),score=float(err[j])))
                picked+=1;cells.add(cell);continue
            refined=refine(finegrey(name),finegrey(dest),pa,pb)
            if refined is not None:pb2,score=refined
            elif err[j]<.5 and m.distance<220:pb2=pb;score=.42
            else:continue
            edges.append(dict(new=name,old=dest,new_key=-1-int(m.queryIdx),old_key=(-1000001-int(m.trainIdx)) if target=='MOSAIC' else (-1-int(m.trainIdx)),new_xy=pa.tolist(),old_xy=pb2.tolist(),score=score,affine_residual_4m=float(err[j]*2.5)))
            picked+=1;cells.add(cell)
        pairs.append(dict(source=name,target=target,inliers=int(ii.sum()),selected=picked,affine=M.tolist()))
        if picked:print('Coarse matched',name,target,'inliers',int(ii.sum()),'selected',picked,flush=True)
(W/'all_pair_edges.json').write_text(json.dumps(edges,indent=2));(W/'new_nac_gcps.json').write_text(json.dumps(gcps,indent=2));(O/'coarse_match_summary.json').write_text(json.dumps(pairs,indent=2))
# Shared feature identifiers merge observations, including bridges between new scenes.
parent={}
def root(x):
    parent.setdefault(x,x)
    if parent[x]!=x:parent[x]=root(parent[x])
    return parent[x]
def union(a,b):parent[root(a)]=root(b)
for e in edges:union((e['new'],e['new_key']),(e['old'],e['old_key']))
groups={}
for e in edges:groups.setdefault(root((e['new'],e['new_key'])),[]).append(e)
tracks=[]
for ee in groups.values():
    obs={};keys={};scores=[];bad=False
    for e in ee:
        for n,k,xy in [(e['new'],e['new_key'],e['new_xy']),(e['old'],e['old_key'],e['old_xy'])]:
            if n in keys and keys[n]!=k:bad=True
            keys[n]=k;obs.setdefault(n,[]).append(xy)
        scores.append(e['score'])
    if not bad:tracks.append(dict(observations={n:np.median(v,axis=0).tolist() for n,v in obs.items()},score=float(np.mean(scores))))
tracks.sort(key=lambda t:(len(t['observations']),t['score']),reverse=True);occupied={n:set() for n in new};selected=[]
for t in tracks:
    fresh=[(n,(int(xy[0]//50),int(xy[1]//50))) for n,xy in t['observations'].items() if n in new and (int(xy[0]//50),int(xy[1]//50)) not in occupied[n]]
    if fresh:
        for n,c in fresh:occupied[n].add(c)
        selected.append(t)
# Ground matches use a separate coarse grid; keep at most one per new scene per 300 m cell.
kept=[];used=set()
for g in sorted(gcps,key=lambda g:g['score']):
    c=(g['scene'],int(g['xy'][0]//75),int(g['xy'][1]//75))
    if c not in used:used.add(c);kept.append(g)
(W/'tracks_all.json').write_text(json.dumps(selected,indent=2));(W/'nac_gcps_all.json').write_text(json.dumps(kept,indent=2))
summary={n:dict(ties=sum(n in t['observations'] for t in selected),nac_ground_matches=sum(g['scene']==n for g in kept)) for n in new}
(O/'combined_track_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2),flush=True)
