from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,csv
import numpy as np,cv2
from osgeo import gdal,osr
from PIL import Image,ImageDraw
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_rim_coverage'
P=R/'outputs/NAC_ShadowCam_23scene_2m'
gdal.UseExceptions();cv2.setNumThreads(2)
shot=cv2.imread(str(PATHS.rim_screenshot),0)
ds=gdal.Open(str(P/'NAC_ShadowCam_23scene_mosaic_2m.tif'));m=ds.ReadAsArray()
preview=np.uint8(np.clip(cv2.resize(m,(2500,2500),interpolation=cv2.INTER_AREA),0,1)*255)
sift=cv2.SIFT_create(nfeatures=12000,contrastThreshold=.015)
k1,d1=sift.detectAndCompute(shot,None);k2,d2=sift.detectAndCompute(preview,None)
matches=cv2.BFMatcher().knnMatch(d1,d2,k=2);good=[a for a,b in matches if a.distance<.75*b.distance]
x=np.float32([k1[a.queryIdx].pt for a in good]);y=np.float32([k2[a.trainIdx].pt for a in good])
affine,inliers=cv2.estimateAffinePartial2D(x,y,method=cv2.RANSAC,ransacReprojThreshold=2,maxIters=5000)
assert affine is not None and inliers.sum()>30,(len(good),inliers.sum())
line=np.array([[175,400],[225,460],[300,500],[390,535],[480,535],[560,490],[610,420],[645,350],[685,270],[735,205],[795,150],[850,120]],'float32')
screen=np.zeros(shot.shape,'uint8');cv2.polylines(screen,[line.astype('int32')],False,1,24)
mask_small=cv2.warpAffine(screen,affine,(2500,2500),flags=cv2.INTER_NEAREST)>0
mask=cv2.resize(mask_small.astype('uint8'),(5000,5000),interpolation=cv2.INTER_NEAREST)>0
alpha=gdal.Open(str(P/'ShadowCam_alpha_2m.tif')).ReadAsArray()
count=gdal.Open(str(P/'valid_ShadowCam_scene_count_2m.tif')).ReadAsArray()
dom=gdal.Open(str(P/'dominant_source_2m.tif')).ReadAsArray()
xy=line@affine[:,:2].T+affine[:,2]
points=[]
for screenpoint,(u,v) in zip(line,xy):
    col=int(2*u);row=int(2*v)
    points.append(dict(screen=screenpoint.tolist(),x=19500+4*(u+.5),y=-16000-4*(v+.5),col=col,row=row,alpha=float(alpha[row,col]),valid_scene_count=int(count[row,col]),dominant=int(dom[row,col])))
gdal.GetDriverByName('GTiff').CreateCopy(str(O/'rim_check_mask_2m.tif'),gdal.Open(str(P/'valid_ShadowCam_scene_count_2m.tif')))
dd=gdal.Open(str(O/'rim_check_mask_2m.tif'),gdal.GA_Update);dd.GetRasterBand(1).WriteArray(mask.astype('uint8'));dd=None
image=Image.fromarray(shot).convert('RGB');draw=ImageDraw.Draw(image);draw.line([tuple(x) for x in line],fill='orange',width=4)
for i,p in enumerate(line):draw.text(tuple(p+np.array([4,-20])),str(i+1),fill='red')
image.save(O/'screenshot_rim_check_points.png')
records=[]
for product in json.loads((P/'scene_products.json').read_text()):
    a=gdal.Open(product['file']).ReadAsArray()
    physical=np.isfinite(a)&(a!=-32768)&(np.abs(a)<1e30)
    high=cv2.dilate((a>=.2).astype('uint8'),np.ones((25,25),'uint8'))>0
    usable=physical&(a>.0015)&(a<.2)&(~high)
    record={'scene':product['scene'],'physical_cover_percent':float(100*physical[mask].mean()),'usable_cover_percent':float(100*usable[mask].mean()),'saturated_or_edge_percent':float(100*(physical&high)[mask].mean()),'median_value':float(np.median(a[mask&physical])) if (mask&physical).any() else None}
    record['point_values']=[float(a[p['row'],p['col']]) for p in points]
    records.append(record)
records.sort(key=lambda x:x['usable_cover_percent'],reverse=True)
summary={'status':'Screenshot rim polyline is an approximate region selected for diagnosis, not user-drawn exact gap mask','screenshot_to_2500pixel_affine':affine.tolist(),'inlier_matches':int(inliers.sum()),'rim_area_km2':float(mask.sum()*4/1e6),'geometric_crs':ds.GetProjection(),'points':points,'region':{'pixels_with_usable_scene_percent':float(100*(count[mask]>0).mean()),'median_usable_scenes':float(np.median(count[mask])),'median_shadowcam_weight':float(np.median(alpha[mask])),'weight_below_0_5_percent':float(100*(alpha[mask]<.5).mean())},'ranked_existing_scenes':records}
(O/'rim_diagnosis.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in summary.items() if k not in ['ranked_existing_scenes','geometric_crs']},ensure_ascii=False,indent=2))
print('Top existing scenes:',[(r['scene'],round(r['usable_cover_percent'],1)) for r in records[:8]])
