from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,cv2,numpy as np
from osgeo import gdal,osr
from PIL import Image,ImageDraw,ImageFont
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/seam_revision'
osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(2)
a=gdal.Open(str(O/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif')).ReadAsArray();shot=cv2.imread(str(PATHS.detail_screenshot),0)
sift=cv2.SIFT_create(12000);k1,d1=sift.detectAndCompute(shot,None);ref=cv2.resize(np.uint8(a*255),(2500,2500));k2,d2=sift.detectAndCompute(ref,None)
pairs=cv2.BFMatcher().knnMatch(d1,d2,k=2);good=[m for m,n in pairs if m.distance<.7*n.distance];M,mask=cv2.estimateAffinePartial2D(np.float32([k1[m.queryIdx].pt for m in good]),np.float32([k2[m.trainIdx].pt for m in good]),method=cv2.RANSAC,ransacReprojThreshold=2)
M*=2;print('affine',M,'inliers',mask.sum(),flush=True);(W/'screenshot_affine.json').write_text(json.dumps(M.tolist()))
h,w=shot.shape;get=lambda a:cv2.warpAffine(a,M,(w,h),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
font=ImageFont.truetype(str(PATHS.font),18)
products=json.loads((O/'scene_products.json').read_text());items=[('CURRENT',get(a)),('NAC',get(gdal.Open(str(R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif')).ReadAsArray()))]
for p in products:
 b=get(gdal.Open(p['file']).ReadAsArray());valid=(b>.0015)&(b<.2);frac=np.mean(valid[170:450,400:800]);v=np.log(np.maximum(b,.0001));vals=v[valid];q=np.percentile(vals,[2,98]) if len(vals) else [0,1];im=np.clip((v-q[0])/max(q[1]-q[0],.01),0,1);im[~valid]=0
 items.append((p['scene']+f' {frac:.2f}',im))
can=Image.new('RGB',(4*520,8*380),'white');dr=ImageDraw.Draw(can)
for i,(name,img) in enumerate(items):
 x=i%4*520;y=i//4*380;can.paste(Image.fromarray(np.uint8(np.clip(img,0,1)*255)).resize((520,350)),(x,y+30));dr.text((x+5,y+3),name,font=font,fill='black')
can.save(W/'source_montage.jpg')
