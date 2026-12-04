from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,subprocess,hashlib
import numpy as np,cv2
from osgeo import gdal,osr
from PIL import Image,ImageDraw,ImageFont
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';B=R/'outputs/NAC_ShadowCam_23scene_2m'
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(2)
GT=(19500.,2.,0.,-16000.,0.,-2.)
def read(p):
    d=gdal.Open(str(p));assert d.GetGeoTransform()==GT and (d.RasterXSize,d.RasterYSize)==(5000,5000)
    return d.ReadAsArray().astype('float32'),d.GetProjection()
def small(a):return cv2.resize(a,(1000,1000),interpolation=cv2.INTER_AREA)
def big(a):return cv2.resize(a,(5000,5000),interpolation=cv2.INTER_LINEAR)
def guided(z,w,r,eps):
    box=lambda a:cv2.boxFilter(a,-1,(2*r+1,2*r+1),normalize=True,borderType=cv2.BORDER_REFLECT)
    weight=np.maximum(box(w),.001);mean=box(z*w)/weight;var=np.maximum(box(z*z*w)/weight-mean*mean,0)
    a=var/(var+eps);b=mean-a*mean
    return (box(a*w)/weight)*z+box(b*w)/weight
def write(path,a,wkt,desc,overviews=True):
    dt=gdal.GDT_Byte if a.dtype==np.uint8 else gdal.GDT_Float32;opts=['TILED=YES','COMPRESS=DEFLATE']+(['PREDICTOR=3'] if dt==gdal.GDT_Float32 else [])
    d=gdal.GetDriverByName('GTiff').Create(str(path),5000,5000,1,dt,options=opts);d.SetGeoTransform(GT);d.SetProjection(wkt);d.GetRasterBand(1).WriteArray(a);d.SetMetadataItem('DESCRIPTION',desc)
    if dt==gdal.GDT_Float32:d.GetRasterBand(1).SetNoDataValue(-32768)
    d.GetRasterBand(1).ComputeStatistics(False)
    if overviews:d.BuildOverviews('NEAREST' if dt==gdal.GDT_Byte else 'AVERAGE',[2,4,8,16])
    d=None
products=json.loads((O/'scene_products.json').read_text());assert len(products)==30
nac,wkt=read(R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif');ns=small(nac)
reference=np.clip((np.log(np.maximum(nac,.0001))-np.log(.0205))/(np.log(.23)-np.log(.0205)),0,1)
original_rim=read(R/'outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif')[0]>0
rim=big(cv2.GaussianBlur(cv2.dilate(small(original_rim.astype('float32')),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(31,31))),(0,0),5))
rim=np.clip(rim,0,1)
dark=(ns<.05).astype('uint8');dark=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((3,3),'uint8'))
num,lab,stats,_=cv2.connectedComponentsWithStats(dark,8);keep=np.zeros(num,'uint8');keep[1:]=(stats[1:,cv2.CC_STAT_AREA]>=400)
region=big(cv2.GaussianBlur(keep[lab].astype('float32'),(0,0),3))
blur_nac=big(cv2.GaussianBlur(ns,(0,0),1.5))
c=np.clip((.05-blur_nac)/(.05-.024),0,1);confidence=c*c*(3-2*c)*region
c=np.clip((.055-blur_nac)/.02,0,1);repair_conf=c*c*(3-2*c)
confidence=np.maximum(confidence,repair_conf*rim)
old_count=read(B/'valid_ShadowCam_scene_count_2m.tif')[0].astype('uint8')
shape=nac.shape;s1=np.zeros(shape,'float32');s2=np.zeros_like(s1);t1=np.zeros_like(s1);t2=np.zeros_like(s1)
id1=np.zeros(shape,'uint8');id2=np.zeros_like(id1);count=np.zeros_like(id1);new_count=np.zeros_like(id1);physical_count=np.zeros_like(id1)
mapping={0:'NAC or no dominant ShadowCam'};scene_stats=[]
priorities={'M023623631SC':3.,'M056296395SC':2.5,'M065861670SC':1.5,'M034935182SC':1.,'M060955242SC':1.,'M018950694SC':.55,'M016603040SC':.5}
for index,product in enumerate(products,1):
    name=product['scene'];mapping[index]=name;a,_=read(product['file']);physical=np.isfinite(a)&(a!=-32768)&(abs(a)<1e30)
    physical_count+=physical.astype('uint8');valid=physical&(a>.0015)&(a<.2)
    saturated=cv2.dilate((a>=.2).astype('uint8'),np.ones((25,25),'uint8'))>0;valid&=~saturated
    count+=valid.astype('uint8')
    if product['new_scene']:new_count+=valid.astype('uint8')
    z=np.where(valid,np.log(np.maximum(a,.0001)),0).astype('float32');ws=small(valid.astype('float32'));zs=small(z)
    gauss_small=cv2.GaussianBlur(zs,(0,0),10)/np.maximum(cv2.GaussianBlur(ws,(0,0),10),.001)
    gauss_big=cv2.GaussianBlur(zs,(0,0),40)/np.maximum(cv2.GaussianBlur(ws,(0,0),40),.001)
    low=big(gauss_small);broad=big(gauss_big);detail=z-low;values=abs(detail[valid&(confidence>.5)])
    scale=max(float(np.percentile(values,80)) if len(values) else .1,.02)
    texture=.31+.19*np.tanh(detail/(scale*1.6))+.07*np.tanh((low-broad)/.2)
    # Guided illumination fields avoid dark high-pass halos at abrupt bright/dark boundaries.
    guide=np.where(ws>.8,zs/np.maximum(ws,.001),gauss_small)
    q1=guided(guide,ws,10,.04);q2=guided(guide,ws,40,.25)
    lo=big(q1);br=big(q2);gd=z-lo;sample=abs(gd[valid&(rim>.5)]);gscale=max(float(np.percentile(sample,80)) if len(sample) else .1,.08)
    rim_texture=.31+.19*np.tanh(gd/(gscale*1.6))+.07*np.tanh((lo-br)/.2)
    texture=(1-rim)*texture+rim*rim_texture
    distance=cv2.distanceTransform(valid.astype('uint8'),cv2.DIST_L2,5)*2;edge=np.minimum(distance/150.,1)*valid
    score=edge*np.sqrt(np.clip(np.exp(low)/.01,.25,4))
    if product['new_scene']:
        outside=np.where(old_count>0,.08,1.)
        score*=outside*(1-rim)+priorities.get(name,1)*rim
    first=score>s1;s2[first]=s1[first];t2[first]=t1[first];id2[first]=id1[first];s1[first]=score[first];t1[first]=texture[first];id1[first]=index
    second=(~first)&(score>s2);s2[second]=score[second];t2[second]=texture[second];id2[second]=index
    scene_stats.append(dict(index=index,scene=name,new=product['new_scene'],usable_pixels=int(valid.sum()),normalization_scale=scale,rim_normalization_scale=gscale))
    print('Prepared mosaic source',index,'/',len(products),name,flush=True)
    del a,physical,valid,saturated,z,zs,ws,low,broad,detail,values,texture,guide,lo,br,gd,sample,rim_texture,distance,edge,score,first,second
available=count>0;distance=cv2.distanceTransform(available.astype('uint8'),cv2.DIST_L2,5)*2
alpha=np.clip(confidence*np.minimum(distance/150.,1),0,1)
w1=s1**4;w2=s2**4;shadow=(t1*w1+t2*w2)/np.maximum(w1+w2,1e-12)
mosaic=np.clip(reference*(1-alpha)+shadow*alpha,0,1).astype('float32')
main=O/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif'
write(main,mosaic,wkt,'NAC + 23 old and 7 accepted new ShadowCam scenes; current 30-image joint bundle; normalized display brightness 0..1, not calibrated reflectance')
ds=gdal.Open(str(main),gdal.GA_Update);ds.SetMetadata({'BUNDLE_SOLUTION':str(O/'trial1/run__adjustment_out.h5'),'SOURCE_IMAGES':'23 previous + 7 accepted supplement scenes','EXCLUDED_SUPPLEMENT':'M056649892SC: weak signal, no reliable ties','DEM':'Unchanged LOLA shape model; no new DEM reconstructed','RIM_BLEND':'New-data priority, guided illumination normalization, 150 m feather, original pixel content retained','QUALITY':'New withheld NAC checks median 2.47 m, max 13.92 m; relative to candidate NAC datum, not absolute accuracy','REFERENCE_STATUS':'Candidate NAC CRS, original metadata pending independent verification','BRIGHTNESS_UNITS':'Display normalization 0..1, not I/F'});ds=None
write(O/'valid_scene_count_2m.tif',count,wkt,'Usable ShadowCam count, 0..30')
write(O/'new_scene_count_2m.tif',new_count,wkt,'Usable supplementary ShadowCam count, 0..7')
dominant=np.where(alpha>.5,id1,0).astype('uint8');write(O/'dominant_source_2m.tif',dominant,wkt,'0=NAC; other source IDs see source_index.json')
write(O/'ShadowCam_alpha_2m.tif',alpha,wkt,'ShadowCam blend weight, 0..1')
(O/'source_index.json').write_text(json.dumps(mapping,indent=2))
area=lambda a:float(np.sum(a)*4/1e6)
dark_native=nac<.024;old_rim_missing=original_rim&(old_count==0);new_rim_missing=original_rim&(~available)
summary=dict(scene_count=30,new_accepted=7,new_excluded=['M056649892SC'],pixel_m=2,width=5000,height=5000,
 rim_area_km2=area(original_rim),previous_missing_rim_km2=area(old_rim_missing),current_missing_rim_km2=area(new_rim_missing),
 recovered_previous_rim_gap_percent=float(100*np.sum(old_rim_missing&available)/max(1,np.sum(old_rim_missing))),
 rim_with_usable_data_percent=float(100*available[original_rim].mean()),rim_median_shadowcam_weight=float(np.median(alpha[original_rim])),
 dark_candidate_area_km2=area(dark_native),previous_missing_dark_km2=area(dark_native&(old_count==0)),current_missing_dark_km2=area(dark_native&(~available)),
 remaining_geometric_dark_gap_km2=area(dark_native&(physical_count==0)),scenes=scene_stats,
 notes=['Approximate rim selected from user screenshot, not a precise gap boundary.','Empirical brightness thresholds are not a formal PSR map or independent SNR validation.','Coverage and display continuity do not establish independent absolute geolocation accuracy.'])
for s in scene_stats:s['dominant_pixels']=int(np.sum(dominant==s['index']))
(O/'mosaic_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
change=np.zeros(shape,'uint8');change[original_rim]=1;change[old_rim_missing&available]=2;change[new_rim_missing]=3
write(O/'rim_gap_change_2m.tif',change,wkt,'0=outside checked rim,1=previously covered,2=newly covered,3=still lacks usable data')
preview=Image.fromarray(np.uint8(np.clip(small(mosaic),0,1)*255));preview.resize((1600,1600),Image.Resampling.LANCZOS).save(O/'mosaic_preview.png')
old,_=read(B/'NAC_ShadowCam_23scene_mosaic_2m.tif');font=ImageFont.truetype(str(PATHS.font),25)
canvas=Image.new('RGB',(2000,1060),'white');draw=ImageDraw.Draw(canvas)
for i,(a,title) in enumerate([(old,'原 23 景镶嵌'),(mosaic,'新增 7 景后：30 景联合平差与边缘修复')]):
    canvas.paste(Image.fromarray(np.uint8(small(a)*255)).convert('RGB'),(i*1000,60));draw.text((i*1000+15,12),title,font=font,fill='black')
canvas.save(O/'before_after_whole.png')
diag=json.loads((R/'outputs/NAC_ShadowCam_rim_coverage/rim_diagnosis.json').read_text());M=np.array(diag['screenshot_to_2500pixel_affine'])*2
if PATHS.rim_screenshot.exists():
    shot=Image.open(str(PATHS.rim_screenshot));cw,ch=shot.size
    compare=Image.new('RGB',(cw*2,ch+70),'white');draw=ImageDraw.Draw(compare)
    for i,(a,title) in enumerate([(old,'原 23 景：边缘暗带'),(mosaic,'新增影像与联合平差后')]):
        cropped=cv2.warpAffine(a,M,(cw,ch),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
        image=Image.fromarray(np.uint8(np.clip(cropped,0,1)*255)).convert('RGB');compare.paste(image,(i*cw,70));draw.text((i*cw+15,14),title,font=font,fill='black')
    compare.save(O/'before_after_user_rim.png')
assert np.isfinite(mosaic).all() and mosaic.min()>=0 and mosaic.max()<=1
assert summary['current_missing_rim_km2']<=summary['previous_missing_rim_km2']+1e-8
check=gdal.Open(str(main));assert check.GetGeoTransform()==GT and check.GetRasterBand(1).GetOverviewCount()==4
print(json.dumps({k:v for k,v in summary.items() if k!='scenes'},ensure_ascii=False,indent=2),flush=True)
