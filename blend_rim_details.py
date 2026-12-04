from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,cv2,numpy as np
from osgeo import gdal,osr
from PIL import Image,ImageDraw,ImageFont
R=Path(str(PATHS.workspace));I=R/'outputs/NAC_ShadowCam_supplement';O=R/'outputs/NAC_ShadowCam_seam_revision';W=R/'work/seam_revision'
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(2)
# Reuse verified raster I/O and illumination estimator, with no input data mutations.
s=open(R/'work/supplement/mosaic_final.py').read();exec('GT='+s.split('GT=')[1].split('products=json.loads')[0])
base,wkt=read(I/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif')
weight=cv2.resize(np.load(W/'blend_300.npz')['weight'],(5000,5000),interpolation=cv2.INTER_LINEAR)
products=json.loads((I/'scene_products.json').read_text());donor=np.zeros_like(base);valid_all=np.ones(base.shape,'uint8')
for scene,fraction in [('M056296395SC',.85),('M060955242SC',.15)]:
 p=next(p for p in products if p['scene']==scene);a,_=read(p['file']);valid=(a>.0015)&(a<.2)
 valid_all&=valid.astype('uint8');z=np.where(valid,np.log(np.maximum(a,.0001)),0).astype('float32');ws=small(valid.astype('float32'));zs=small(z)
 gs=cv2.GaussianBlur(zs,(0,0),10)/np.maximum(cv2.GaussianBlur(ws,(0,0),10),.001);guide=np.where(ws>.8,zs/np.maximum(ws,.001),gs)
 lo=big(guided(guide,ws,10,.04));br=big(guided(guide,ws,40,.25));texture=.31+.19*np.tanh((z-lo)/(.12*1.6))+.07*np.tanh((lo-br)/.2)
 donor+=fraction*texture
 print('Normalized native 2 m',scene,flush=True)
 del a,z,ws,zs,gs,guide,lo,br,texture
edge=cv2.distanceTransform(valid_all,cv2.DIST_L2,5)*2;weight*=np.minimum(edge/150,1)
nac,_=read(R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif');q=np.clip((.055-big(cv2.GaussianBlur(small(nac),(0,0),2)))/.02,0,1);weight*=q*q*(3-2*q)
# Retain good existing terrain: donor must contain coherent local contrast,
# estimated after suppressing pixel noise; do not replace detailed floor by grain.
b=small(base);d=small(donor)
def local_contrast(a):
 a=cv2.GaussianBlur(a,(0,0),.4);m=cv2.GaussianBlur(a,(0,0),3.2)
 return np.sqrt(np.maximum(cv2.GaussianBlur(a*a,(0,0),3.2)-m*m,0))
bs=local_contrast(b);ds=local_contrast(d)
gate=np.clip((ds/(bs+.005)-.5)/.5,0,1);gate=cv2.GaussianBlur(gate,(0,0),2)
weight*=big(gate)
# Preserve the previous broad illumination field; transfer observed local detail.
base_low=big(cv2.GaussianBlur(b,(0,0),10));donor_low=big(cv2.GaussianBlur(d,(0,0),10))
donor=np.clip(donor+base_low-donor_low,0,1)
mosaic=np.clip(base*(1-weight)+donor*weight,0,1).astype('float32');main=O/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif'
write(main,mosaic,wkt,'Same 30 native DOMs and bundle; localized continuous blend with M056296395SC (85%) and M060955242SC (15%); broad feather, local contrast gate, previous broad illumination field retained; display units 0..1, not I/F')
write(O/'donor_weight_2m.tif',weight,wkt,'Fraction replaced by donor blend, 0..1; donor fractions M056 85%, M060 15%; remaining fraction from previous 30-scene mosaic')
previous_id,_=read(I/'dominant_source_2m.tif');mapping=json.loads((I/'source_index.json').read_text());source_id=int(next(k for k,v in mapping.items() if v=='M056296395SC'))
write(O/'dominant_source_2m.tif',np.where(weight>.5,source_id,previous_id).astype('uint8'),wkt,'Simplified donor-group label: M056 when donor blend weight >0.5, otherwise previous leading source; full provenance is base mosaic + donor_weight_2m.tif')
(O/'source_index.json').write_text(json.dumps(mapping,indent=2))
# Preserve previous coverage and base alpha as provenance only; donor weight is a separate field.
alpha,_=read(I/'ShadowCam_alpha_2m.tif');write(O/'ShadowCam_alpha_2m.tif',alpha*(1-weight)+weight,wkt,'Total ShadowCam blend fraction after local donor mixture')
preview=Image.fromarray(np.uint8(np.clip(small(mosaic),0,1)*255));preview.resize((1600,1600),Image.Resampling.LANCZOS).save(O/'mosaic_preview.png')
font=ImageFont.truetype(str(PATHS.font),25)
canvas=Image.new('RGB',(2000,1060),'white');draw=ImageDraw.Draw(canvas)
for i,(a,title) in enumerate([(base,'上一版：30景'),(mosaic,'本次：局部来源替换、连续羽化')]):
 canvas.paste(Image.fromarray(np.uint8(small(a)*255)).convert('RGB'),(i*1000,60));draw.text((i*1000+15,12),title,font=font,fill='black')
canvas.save(O/'before_after_whole.png')
for key,M,cw,ch in [('user_detail',np.array(json.loads((W/'screenshot_affine.json').read_text())),1033,699),('original_rim',np.array(json.loads((R/'outputs/NAC_ShadowCam_rim_coverage/rim_diagnosis.json').read_text())['screenshot_to_2500pixel_affine'])*2,1033,699)]:
 compare=Image.new('RGB',(cw*2,ch+70),'white');draw=ImageDraw.Draw(compare)
 for i,(a,title) in enumerate([(base,'上一版：平滑斑块、条带混入'),(mosaic,'本次：替换局部来源、平滑过渡')]):
  cropped=cv2.warpAffine(a,M,(cw,ch),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR);im=Image.fromarray(np.uint8(np.clip(cropped,0,1)*255)).convert('RGB');compare.paste(im,(i*cw,70));draw.text((i*cw+15,14),title,font=font,fill='black')
 compare.save(O/('before_after_'+key+'.png'))
summary=json.loads((I/'mosaic_summary.json').read_text());summary['revision_method']='Continuous local-detail donor blend, contrast gate, previous broad illumination field retained';summary['donor_sources']={'M056296395SC':.85,'M060955242SC':.15};summary['weight_gt_half_km2']=float(np.sum(weight>.5)*4/1e6);summary['display_changed_gt_0_01_km2']=float(np.sum(abs(mosaic-base)>.01)*4/1e6)
(O/'mosaic_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));assert np.isfinite(mosaic).all();print('Final blend complete',summary['display_changed_gt_0_01_km2'],flush=True)
