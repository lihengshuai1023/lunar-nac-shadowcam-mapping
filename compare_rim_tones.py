from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import cv2,numpy as np
from osgeo import gdal
from PIL import Image
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';cv2.setNumThreads(2)
def read(p):return gdal.Open(str(p)).ReadAsArray(buf_xsize=1000,buf_ysize=1000,resample_alg=gdal.GRIORA_Average).astype('float32')
old=read(R/'outputs/NAC_ShadowCam_23scene_2m/NAC_ShadowCam_23scene_mosaic_2m.tif')
nac=read(R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif')
rim=read(R/'outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif')>0
rim=cv2.GaussianBlur(cv2.dilate(rim.astype('float32'),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(31,31))),(0,0),5)
def guided(z,w,r,eps):
    box=lambda a:cv2.boxFilter(a,-1,(2*r+1,2*r+1),normalize=True,borderType=cv2.BORDER_REFLECT)
    weight=np.maximum(box(w),.001);mean=box(z*w)/weight;var=np.maximum(box(z*z*w)/weight-mean*mean,0)
    a=var/(var+eps);b=mean-a*mean
    return (box(a*w)/weight)*z+box(b*w)/weight
texture=np.zeros(old.shape,'float32');total=np.zeros_like(texture)
for name,priority in [('M023623631SC',3),('M056296395SC',2.5),('M065861670SC',1.5),('M018950694SC',.5)]:
    f=O/'DOMs_2m'/(name+'_joint_NAC_DOM_2m.tif')
    if not f.exists():f=O/'matching_orthos'/(name+'_4m.tif')
    a=read(f);v=(a>.0015)&(a<.2)&np.isfinite(a);v&=~(cv2.dilate((a>=.2).astype('uint8'),np.ones((5,5),'uint8'))>0)
    z=np.where(v,np.log(np.maximum(a,.0001)),0).astype('float32');w=v.astype('float32')
    fill=cv2.GaussianBlur(z,(0,0),10)/np.maximum(cv2.GaussianBlur(w,(0,0),10),.001);z=np.where(v,z,fill)
    lo=guided(z,w,10,.04);broad=guided(z,w,40,.25);detail=z-lo;s=max(float(np.percentile(abs(detail[v&(rim>.5)]),80)),.08)
    t=.31+.19*np.tanh(detail/(s*1.6))+.07*np.tanh((lo-broad)/.2)
    weight=np.minimum(cv2.distanceTransform(v.astype('uint8'),cv2.DIST_L2,5)/15,1)*priority
    texture+=weight*t;total+=weight
texture/=np.maximum(total,1e-8)
conf=np.clip((.055-cv2.GaussianBlur(nac,(0,0),1.5))/.02,0,1);conf=conf*conf*(3-2*conf)
alpha=rim*conf*np.minimum(total,1)
result=old*(1-alpha)+texture*alpha
canvas=Image.new('L',(2000,1000));canvas.paste(Image.fromarray(np.uint8(np.clip(old,0,1)*255)),(0,0));canvas.paste(Image.fromarray(np.uint8(np.clip(result,0,1)*255)),(1000,0));canvas.save('work/supplement/rim_tone_test.png')
