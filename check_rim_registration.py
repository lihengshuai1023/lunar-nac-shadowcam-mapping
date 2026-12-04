from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import numpy as np,cv2,json
from osgeo import gdal
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_rim_coverage'
cv2.setNumThreads(2);gdal.UseExceptions()
target=gdal.Open(str(R/'outputs/NAC_ShadowCam_23scene_2m/NAC_ShadowCam_23scene_mosaic_2m.tif')).ReadAsArray(buf_xsize=1000,buf_ysize=1000)
mask=gdal.Open(str(O/'rim_check_mask_2m.tif')).ReadAsArray()>0
cnt=gdal.Open(str(R/'outputs/NAC_ShadowCam_23scene_2m/valid_ShadowCam_scene_count_2m.tif')).ReadAsArray();missing=mask&(cnt==0)
sift=cv2.SIFT_create(nfeatures=8000,contrastThreshold=.012)
kt,dt=sift.detectAndCompute(np.uint8(np.clip(target,0,1)*255),None)
results=[]
for name in ['M023602420SC','M023588272SC','M018887025SC']:
    a=gdal.Open(str(O/(name+'_screening_10m.tif'))).ReadAsArray();valid=np.isfinite(a)&(a>.0015)&(a<.2)
    z=np.where(valid,np.log(np.maximum(a,.0001)),0).astype('float32');w=valid.astype('float32')
    low=cv2.GaussianBlur(z,(0,0),4)/np.maximum(cv2.GaussianBlur(w,(0,0),4),.001)
    hp=z-low;scale=np.percentile(abs(hp[valid]),90)
    grey=np.uint8(np.clip(.5+.25*np.tanh(hp/max(scale,.02)),0,1)*255)
    m=cv2.erode(valid.astype('uint8'),np.ones((9,9),'uint8'))*255
    ks,ds=sift.detectAndCompute(grey,m)
    match=cv2.FlannBasedMatcher(dict(algorithm=1,trees=5),dict(checks=80)).knnMatch(ds,dt,k=2)
    good=[a for a,b in match if a.distance<.75*b.distance]
    x=np.float32([ks[a.queryIdx].pt for a in good]);y=np.float32([kt[a.trainIdx].pt for a in good])
    matrix,inlier=cv2.estimateAffinePartial2D(x,y,method=cv2.RANSAC,ransacReprojThreshold=2,maxIters=10000)
    info=dict(scene=name,descriptor_matches=len(good),inlier_matches=int(inlier.sum()) if inlier is not None else 0)
    if matrix is not None and inlier.sum()>=15:
        residual=np.linalg.norm(x@matrix[:,:2].T+matrix[:,2]-y,axis=1)[inlier.ravel()>0]
        info.update(affine_10m_grid=matrix.tolist(),median_inlier_m=float(np.median(residual)*10),scale=float(np.hypot(matrix[0,0],matrix[1,0])),note='Image-space exploratory alignment, not a solved camera correction or independent accuracy')
        v=valid&~(cv2.dilate((a>=.2).astype('uint8'),np.ones((5,5),'uint8'))>0)
        aligned=cv2.warpAffine(v.astype('uint8'),matrix,(1000,1000),flags=cv2.INTER_NEAREST)>0
        av=cv2.resize(aligned.astype('uint8'),(5000,5000),interpolation=cv2.INTER_NEAREST)>0
        info.update(aligned_rim_usable_percent=float(100*av[mask].mean()),aligned_missing_recovery_percent=float(100*av[missing].mean()))
    results.append(info);print(json.dumps(info),flush=True)
(O/'candidate_exploratory_registration.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
