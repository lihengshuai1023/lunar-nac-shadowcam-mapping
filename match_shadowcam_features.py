from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import os,sys,re,json,subprocess,math
from concurrent.futures import ThreadPoolExecutor,as_completed
import numpy as np,cv2
from osgeo import gdal,osr
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement'
BASE=R/'outputs/NAC_ShadowCam_23scene_2m';cv2.setNumThreads(2);gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)])
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
oldnames=['M046499489SC','M046527657SC','M046654413SC','M046668500SC','M046682587SC','M046696674SC']
newnames=sorted(p.stem.split('_4m')[0] for p in (O/'matching_orthos').glob('*_4m.tif'))
cache=W/'features';cache.mkdir(exist_ok=True)
def features(name):
    path=cache/(name+'.npz')
    if path.exists():return np.load(path)
    if name in oldnames:
        src=BASE/'DOMs'/(name+'_NAC_adjusted_DOM_2m.tif');ds=gdal.Open(str(src));a=ds.ReadAsArray(buf_xsize=2500,buf_ysize=2500,resample_alg=gdal.GRIORA_Average)
    else:
        ds=gdal.Open(str(O/'matching_orthos'/(name+'_4m.tif')));a=ds.ReadAsArray()
    a=a.astype('float32');valid=np.isfinite(a)&(a>.0015)&(a<.2)
    bad=cv2.dilate((a>=.2).astype('uint8'),np.ones((9,9),'uint8'))>0;valid&=~bad
    z=np.where(valid,np.log(np.maximum(a,.0001)),0);weight=valid.astype('float32')
    low=cv2.GaussianBlur(z,(0,0),4)/np.maximum(cv2.GaussianBlur(weight,(0,0),4),.001)
    hp=z-low;scale=float(np.percentile(abs(hp[valid]),90));grey=np.uint8(np.clip(.5+.3*np.tanh(hp/max(scale,.02)),0,1)*255)
    mask=cv2.erode(valid.astype('uint8'),np.ones((15,15),'uint8'))*255
    detector=cv2.SIFT_create(nfeatures=20000,contrastThreshold=.012,edgeThreshold=12)
    k,d=detector.detectAndCompute(grey,mask)
    xy=np.array([p.pt for p in k],dtype='float32');response=np.array([p.response for p in k],dtype='float32')
    np.savez_compressed(path,xy=xy,desc=d,response=response,grey=grey,valid=valid.astype('uint8'))
    print('Features',name,len(k),flush=True);return np.load(path)
allf={n:dict(features(n)) for n in oldnames+newnames}
pair_records=[];edges=[]
def refine(a,b,pa,pb):
    # Local normalized high-pass image correlation refines a SIFT observation.
    x,y=pa;u,v=pb
    if not(25<x<2475 and 25<y<2475 and 30<u<2470 and 30<v<2470):return None
    pat=cv2.getRectSubPix(a,(31,31),(float(x),float(y)),patchType=cv2.CV_32F)
    sea=cv2.getRectSubPix(b,(39,39),(float(u),float(v)),patchType=cv2.CV_32F)
    cc=cv2.matchTemplate(sea,pat,cv2.TM_CCOEFF_NORMED);yy,xx=np.unravel_index(cc.argmax(),cc.shape);score=float(cc[yy,xx])
    if score<.6 or not(1<=xx<8 and 1<=yy<8):return None
    def sub(l,m,r):return float(np.clip(.5*(l-r)/(l-2*m+r),-.5,.5)) if abs(l-2*m+r)>1e-7 else 0.
    dx=xx-4+sub(cc[yy,xx-1],cc[yy,xx],cc[yy,xx+1]);dy=yy-4+sub(cc[yy-1,xx],cc[yy,xx],cc[yy+1,xx])
    if np.hypot(dx,dy)>2.:return None
    return np.array([u+dx,v+dy]),score
for new in newnames:
    for old in oldnames:
        fa,fb=allf[new],allf[old]
        if len(fa['xy'])<10:continue
        matcher=cv2.FlannBasedMatcher(dict(algorithm=1,trees=5),dict(checks=100))
        matches=matcher.knnMatch(fa['desc'],fb['desc'],k=2)
        good=[a for a,b in matches if a.distance<.72*b.distance]
        if len(good)<10:continue
        x=np.array([fa['xy'][m.queryIdx] for m in good]);y=np.array([fb['xy'][m.trainIdx] for m in good])
        affine,inside=cv2.estimateAffinePartial2D(x,y,method=cv2.RANSAC,ransacReprojThreshold=1.5,maxIters=10000,confidence=.999)
        if affine is None:continue
        ii=inside.ravel()>0;scale=float(np.hypot(affine[0,0],affine[1,0]));angle=float(np.degrees(np.arctan2(affine[1,0],affine[0,0])))
        if ii.sum()<12 or abs(scale-1)>.02 or abs(angle)>1.:continue
        residual=np.linalg.norm(x@affine[:,:2].T+affine[:,2]-y,axis=1)
        cellbest={};refined=0
        for j,m in enumerate(good):
            if not ii[j]:continue
            pa=fa['xy'][m.queryIdx];pb=fb['xy'][m.trainIdx];r=refine(fa['grey'],fb['grey'],pa,pb)
            # Strong SIFT matches can survive illumination changes that invalidate intensity correlation.
            if r is not None:
                pb2,score=r;refined+=1
            elif residual[j]<.5 and m.distance<180:
                pb2=pb;score=.45
            else:continue
            cell=(int(pa[0]//50),int(pa[1]//50))
            e=dict(new=new,old=old,new_key=int(m.queryIdx),old_key=int(m.trainIdx),new_xy=pa.tolist(),old_xy=pb2.tolist(),score=score,affine_residual_4m=float(residual[j]))
            if cell not in cellbest or score>cellbest[cell]['score']:cellbest[cell]=e
        picked=list(cellbest.values());edges.extend(picked)
        pair_records.append(dict(new=new,old=old,inliers=int(ii.sum()),selected=len(picked),locally_refined=refined,scale=scale,angle_deg=angle,affine=affine.tolist()))
        print('Matched',new,old,'inliers',int(ii.sum()),'selected',len(picked),flush=True)
(O/'pair_match_summary.json').write_text(json.dumps(pair_records,indent=2))
(W/'pair_edges.json').write_text(json.dumps(edges,indent=2))
# Merge by shared detected keypoints to form multi-image tracks.
parent={}
def root(a):
    parent.setdefault(a,a)
    if parent[a]!=a:parent[a]=root(parent[a])
    return parent[a]
def union(a,b):parent[root(a)]=root(b)
for e in edges:union((e['new'],e['new_key']),(e['old'],e['old_key']))
groups={}
for e in edges:groups.setdefault(root((e['new'],e['new_key'])),[]).append(e)
tracks=[]
for ee in groups.values():
    obs={};keys={};scores=[];ambiguous=False
    for e in ee:
        for n,k,xy in [(e['new'],e['new_key'],e['new_xy']),(e['old'],e['old_key'],e['old_xy'])]:
            if n in keys and keys[n]!=k:ambiguous=True
            keys[n]=k;obs.setdefault(n,[]).append(xy)
        scores.append(e['score'])
    if ambiguous:continue
    observations={n:np.median(v,axis=0).tolist() for n,v in obs.items()}
    tracks.append(dict(observations=observations,score=float(np.mean(scores))))
# Cap dense clusters per new image. Multi-image tracks receive preference.
tracks.sort(key=lambda t:(len(t['observations']),t['score']),reverse=True)
selected=[];occupied={n:set() for n in newnames}
for t in tracks:
    newobs=[(n,xy) for n,xy in t['observations'].items() if n in newnames]
    fresh=[(n,(int(xy[0]//50),int(xy[1]//50))) for n,xy in newobs if (int(xy[0]//50),int(xy[1]//50)) not in occupied[n]]
    if not fresh:continue
    for n,c in fresh:occupied[n].add(c)
    selected.append(t)
(W/'tracks_4m.json').write_text(json.dumps(selected,indent=2))
summary={n:sum(n in t['observations'] for t in selected) for n in newnames}
(O/'feature_track_summary.json').write_text(json.dumps({'merged_tracks':len(selected),'tracks_per_new_scene':summary,'pair_count':len(pair_records)},indent=2))
print('Track summary',summary,'total',len(selected),flush=True)
