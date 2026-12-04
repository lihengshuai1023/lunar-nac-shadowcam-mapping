from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import numpy as np,cv2
from osgeo import gdal
from PIL import Image,ImageDraw
gdal.UseExceptions();cv2.setNumThreads(2)
P=Path('outputs/NAC_ShadowCam_auto_BA/DOM_2m')
def load(n):return gdal.Open(str(P/n)).ReadAsArray(buf_xsize=1000,buf_ysize=1000).astype('float32')
nac=load('NAC_reference_2m.tif')
sc=[load(n+'_NAC_adjusted_DOM_2m.tif') for n in ['M046499489SC','M046654413SC']]
# Reference display curve: preserve bright-area structure while lifting the shadow floor.
v=np.clip((np.log(np.maximum(nac,.0001))-np.log(.0205))/(np.log(.23)-np.log(.0205)),0,1)
dark=(nac<.05).astype('uint8')
dark=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((3,3),'uint8'))
num,lab,stats,_=cv2.connectedComponentsWithStats(dark,8)
keep=np.zeros(num,'uint8');keep[1:]=(stats[1:,cv2.CC_STAT_AREA]>=400)
dark=keep[lab].astype(bool)
textures=[];weights=[]
for a in sc:
    valid=(a>.0015)&(a<.2)&np.isfinite(a)
    bad=(a>=.2).astype('uint8');bad=cv2.dilate(bad,np.ones((5,5),'uint8'))>0
    valid &= ~bad
    z=np.log(np.maximum(a,.0001))
    w=valid.astype('float32');z=np.where(valid,z,0)
    low=cv2.GaussianBlur(z,(0,0),10)/np.maximum(cv2.GaussianBlur(w,(0,0),10),.001)
    broad=cv2.GaussianBlur(z,(0,0),40)/np.maximum(cv2.GaussianBlur(w,(0,0),40),.001)
    detail=np.where(valid,z-low,0)
    scale=float(np.percentile(np.abs(detail[valid&dark]),80))
    print('detail scale',scale,'dark valid',int((valid&dark).sum()))
    texture=.31+.19*np.tanh(detail/max(scale*1.6,.02))+.07*np.tanh((low-broad)/.2)
    distance=cv2.distanceTransform(valid.astype('uint8'),cv2.DIST_L2,5)
    weight=np.minimum(distance/15,1)*valid
    textures.append(texture);weights.append(weight)
total=weights[0]+weights[1]
shadow=(textures[0]*weights[0]+textures[1]*weights[1])/np.maximum(total,1e-8)
available=total>.01
dist=cv2.distanceTransform(available.astype('uint8'),cv2.DIST_L2,5)
confidence=np.clip((.05-cv2.GaussianBlur(nac,(0,0),1.5))/(.05-.024),0,1)
confidence=confidence*confidence*(3-2*confidence)
region=cv2.GaussianBlur(dark.astype('float32'),(0,0),3)
alpha=confidence*np.clip(dist/15,0,1)*np.clip(total,0,1)*region
merged=v*(1-alpha)+shadow*alpha
imgs=[]
for a,title in [(v,'NAC'),(shadow,'ShadowCam normalized'),(merged,'Blended'),(alpha,'ShadowCam weight')]:
 im=Image.fromarray(np.uint8(np.clip(a,0,1)*255)).convert('RGB');ImageDraw.Draw(im).text((15,15),title,fill='orange');imgs.append(im)
out=Image.new('RGB',(2000,2000))
for i,im in enumerate(imgs):out.paste(im,((i%2)*1000,(i//2)*1000))
out.resize((1600,1600)).save('work/nac_mosaic/prototype.png')
np.savez_compressed('work/nac_mosaic/prototype.npz',reference=v,shadow=shadow,alpha=alpha,merged=merged)
