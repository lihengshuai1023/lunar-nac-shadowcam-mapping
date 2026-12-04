from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,cv2,numpy as np
from osgeo import gdal,osr
from PIL import Image,ImageDraw,ImageFont
R=Path(str(PATHS.workspace));I=R/'outputs/NAC_ShadowCam_seam_revision';O=R/'outputs/NAC_ShadowCam_clarity'
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(4)
def read(p):
 d=gdal.Open(str(p));return d.ReadAsArray().astype('float32'),d.GetGeoTransform(),d.GetProjection()
def write(name,a,gt,wkt,description):
 d=gdal.GetDriverByName('GTiff').Create(str(O/name),a.shape[1],a.shape[0],1,gdal.GDT_Float32,options=['TILED=YES','COMPRESS=DEFLATE','PREDICTOR=3','NUM_THREADS=2']);d.SetGeoTransform(gt);d.SetProjection(wkt);d.GetRasterBand(1).SetNoDataValue(-32768);d.GetRasterBand(1).WriteArray(a);d.SetMetadata({'DESCRIPTION':description,'BRIGHTNESS_UNITS':'Display normalization 0..1; not I/F','BUNDLE':'Unchanged 30-scene trial1 solution','REFERENCE_STATUS':'Inherited candidate NAC south-polar CRS; not independently verified','SOURCE_RESOLUTION':'NAC native 1m where used; ShadowCam native DOM 2m, interpolated in 1m output','ENHANCEMENT':'Bounded multiscale detail emphasis; no generated terrain; not a quantitative radiometric product'});d.GetRasterBand(1).ComputeStatistics(False);d.BuildOverviews('AVERAGE',[2,4,8,16,32]);d=None
base,gt,wkt=read(I/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif');alpha,_,_=read(I/'ShadowCam_alpha_2m.tif')
assert gt==(19500.,2.,0.,-16000.,0.,-2.) and base.shape==(5000,5000)
# Bounded adaptive enhancement, with low response in low-structure shadow regions.
smooth=cv2.GaussianBlur(base,(0,0),1.0);mean=cv2.GaussianBlur(smooth,(0,0),8)
contrast=np.sqrt(np.maximum(cv2.GaussianBlur(smooth*smooth,(0,0),8)-mean*mean,0));gate=np.clip((contrast-.005)/.025,0,1);gate=cv2.GaussianBlur(gate,(0,0),2)
fine=base-cv2.GaussianBlur(base,(0,0),.85);fine=np.sign(fine)*np.maximum(abs(fine)-.0015,0)
medium=base-cv2.GaussianBlur(base,(0,0),2.5)
strength=.20*(1-alpha)+.42*alpha*gate
change=np.clip(strength*fine+.10*alpha*gate*medium,-.025,.025)
optimized=np.clip(base+change,0,1).astype('float32')
write('NAC_ShadowCam_30scene_clarity_2m.tif',optimized,gt,wkt,'Conservative adaptive clarity enhancement of existing 2m mosaic; source geometry unchanged')
print('Optimized 2m ready',flush=True)
# Use the original 1m NAC values, not an enlarged 2m reference.
nac1,gt1,_=read(str(PATHS.nac_dom));assert nac1.shape==(10000,10000) and gt1==(19500.,1.,0.,-16000.,0.,-1.)
nac2,_,_=read(R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif')
normalize=lambda a:np.clip((np.log(np.maximum(a,.0001))-np.log(.0205))/(np.log(.23)-np.log(.0205)),0,1)
n1=normalize(nac1);del nac1
n2=normalize(nac2);del nac2
# Exact display-component replacement: preserve the adjusted ShadowCam contribution;
# replace the interpolated NAC display component by the native NAC display component.
up=lambda a:cv2.resize(a,(10000,10000),interpolation=cv2.INTER_LINEAR)
full=up(optimized);a1=up(alpha);old_nac=up(n2)
full+=(1-a1)*(n1-old_nac);np.clip(full,0,1,out=full)
write('NAC_ShadowCam_nativeNAC_clarity_1m_grid.tif',full,gt1,wkt,'1m grid hybrid: native 1m NAC component restored; ShadowCam from adjusted native 2m DOMs with bounded display enhancement, bilinear interpolation; not 1m ShadowCam resolving power')
print('Native NAC 1m-grid hybrid ready',flush=True)
# Consistent display comparisons. Do not independently stretch each panel.
font=ImageFont.truetype(str(PATHS.font),23)
def panel(arrays,titles,path):
 h,w=arrays[0].shape;im=Image.new('RGB',(w*len(arrays),h+60),'white');draw=ImageDraw.Draw(im)
 for i,(a,title) in enumerate(zip(arrays,titles)):
  im.paste(Image.fromarray(np.uint8(np.clip(a,0,1)*255)).convert('RGB'),(i*w,60));draw.text((i*w+12,14),title,font=font,fill='black')
 im.save(O/path)
# Three 900m x 900m crops sampled on a common 1m grid, displayed 1:1.
for label,cx,cy in [('NAC_sunlit',3920,2620),('ShadowCam_floor',2460,2260),('rim',3440,1790)]:
 x0=int(cx*2-450);y0=int(cy*2-450);x1=x0+900;y1=y0+900
 M=np.array([[.5,0,x0/2-.25],[0,.5,y0/2-.25]],dtype='float64')
 before=cv2.warpAffine(base,M,(900,900),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
 panel([before,full[y0:y1,x0:x1]],['原2m版（同范围放大）','优化版：原生1m NAC＋2m ShadowCam'],f'compare_{label}.png')
M=np.array(json.loads((R/'work/seam_revision/screenshot_affine.json').read_text()));before=cv2.warpAffine(base,M,(1033,699),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR);after=cv2.warpAffine(full,M*2,(1033,699),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
panel([before,after],['上一版','本次：细节保留与适度增强'],'compare_user_screenshot.png')
Image.fromarray(np.uint8(cv2.resize(full,(1800,1800),interpolation=cv2.INTER_AREA)*255)).save(O/'preview.png')
# Checks on the native NAC replacement and unchanged 2m geometry.
clear=a1<.001;native_error=abs(full-n1);pure_nac_max=float(native_error[clear].max()) if clear.any() else None
stats={'dimensions_2m':[5000,5000],'dimensions_1m_grid':[10000,10000],'extent_m':[19500,-26000,29500,-16000],'native_NAC_1m':True,'ShadowCam_input_DOM_m':2,'ShadowCam_interpolation':'bilinear; no new resolving power','max_2m_enhancement':float(abs(optimized-base).max()),'mean_2m_enhancement':float(abs(optimized-base).mean()),'display_clipped_zero_fraction':float((full==0).mean()),'display_clipped_one_fraction':float((full==1).mean()),'nearly_pure_NAC_component_max_difference':pure_nac_max}
assert np.isfinite(full).all() and full.min()>=0 and full.max()<=1 and abs(optimized-base).max()<.025001
for name,size,pixel in [('NAC_ShadowCam_30scene_clarity_2m.tif',5000,2),('NAC_ShadowCam_nativeNAC_clarity_1m_grid.tif',10000,1)]:
 d=gdal.Open(str(O/name));assert d.RasterXSize==size and d.GetGeoTransform()[1]==pixel and d.GetRasterBand(1).GetOverviewCount()==5
(O/'quality_checks.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2));print(json.dumps(stats,indent=2),flush=True)
