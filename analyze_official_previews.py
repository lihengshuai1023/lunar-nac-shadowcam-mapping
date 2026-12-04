from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import json,csv
import numpy as np,cv2
from osgeo import gdal
from PIL import Image,ImageDraw,ImageFont
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_official_candidates'
gdal.UseExceptions();cv2.setNumThreads(2)
rows=json.loads((O/'initial_candidates.json').read_text())
diag=json.loads((R/'outputs/NAC_ShadowCam_rim_coverage/rim_diagnosis.json').read_text())
mask=gdal.Open(str(R/'outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif')).ReadAsArray()>0
cnt=gdal.Open(str(R/'outputs/NAC_ShadowCam_23scene_2m/valid_ShadowCam_scene_count_2m.tif')).ReadAsArray();missing=mask&(cnt==0)
source_to_crop=np.array(diag['screenshot_to_2500pixel_affine'])*.4
results=[];panels=[];masks={}
shot=Image.open(str(PATHS.rim_screenshot)).convert('RGB')
cw=700;ch=round(shot.height*cw/shot.width);font=ImageFont.truetype(str(PATHS.font),21)
for row in rows:
    n=row['scene'];record=json.loads((O/(n+'_retrieval.json')).read_text())
    if record['status']!='ok':continue
    ds=gdal.Open(str(O/(n+'_official_crop_10m.tif')));a=ds.ReadAsArray()
    physical=np.isfinite(a)&(a!=-32768)&(abs(a)<1e30)
    saturated=cv2.dilate((a>=.2).astype('uint8'),np.ones((5,5),'uint8'))>0
    valid=physical&(a>.0015)&(a<.2)&(~saturated)
    ph=cv2.resize(physical.astype('uint8'),(5000,5000),interpolation=cv2.INTER_NEAREST)>0
    v=cv2.resize(valid.astype('uint8'),(5000,5000),interpolation=cv2.INTER_NEAREST)>0
    masks[n]=v
    r=dict(row)
    r.update(rim_physical_percent=float(100*ph[mask].mean()),rim_passing_same_brightness_rule_percent=float(100*v[mask].mean()),
             current_gap_potential_recovery_percent=float(100*v[missing].mean()),additional_area_km2=float(np.sum(v&missing)*4/1e6),
             median_rim_signal=float(np.median(cv2.resize(a,(5000,5000),interpolation=cv2.INTER_NEAREST)[mask&ph])),
             source_data_type=record['source_data_type'],screening_status='Official 10 m map crop in original geometry, empirical brightness screen; not current bundle adjustment')
    results.append(r)
    # Preview keeps faint data visible for inspection rather than treating low signal as proven invalid.
    positive=physical&(a>0)&(a<.2)
    z=np.where(positive,np.log(np.maximum(a,1e-7)),0).astype('float32');w=positive.astype('float32')
    low=cv2.GaussianBlur(z,(0,0),10)/np.maximum(cv2.GaussianBlur(w,(0,0),10),.001)
    broad=cv2.GaussianBlur(z,(0,0),40)/np.maximum(cv2.GaussianBlur(w,(0,0),40),.001)
    detail=z-low;scale=np.percentile(abs(detail[positive]),80)
    grey=np.clip(.36+.23*np.tanh(detail/max(scale*1.6,.02))+.08*np.tanh((low-broad)/.2),0,1);grey[~positive]=0
    q=cv2.warpAffine(np.uint8(grey*255),source_to_crop,(shot.width,shot.height),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
    image=Image.fromarray(q).convert('RGB').resize((cw,ch),Image.Resampling.LANCZOS)
    image.save(O/(n+'_rim_preview.png'))
    panels.append((r,image))
priority=['M023623631SC','M056296395SC','M018950694SC','M034935182SC','M060955242SC','M065861670SC','M016603040SC','M056649892SC']
alignment={a['scene']:a for a in json.loads((O/'exploratory_alignment_checks.json').read_text())} if (O/'exploratory_alignment_checks.json').exists() else {}
for r in results:
    r['recommended_order']=priority.index(r['scene'])+1
    r['exploratory_inlier_matches']=alignment.get(r['scene'],{}).get('n_inliers',0)
    r['full_cube_downloaded']=False
results.sort(key=lambda r:r['recommended_order'])
(O/'official_candidates_screened.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
with (O/'官方新增候选筛选表.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(results[0]));writer.writeheader();writer.writerows(results)
canvas=Image.new('RGB',(cw*3,(ch+100)*3),'white');draw=ImageDraw.Draw(canvas)
canvas.paste(shot.resize((cw,ch)),(0,100));draw.text((15,12),'当前镶嵌图',font=font,fill='black')
ordered=[(next(x for x in panels if x[0]['scene']==r['scene'])) for r in results]
for i,(r,image) in enumerate(ordered,1):
    x=(i%3)*cw;y=(i//3)*(ch+100)
    canvas.paste(image,(x,y+100));draw.text((x+10,y+8),r['scene']+'  '+r['date'][:10],font=font,fill='black')
    text=f'近似缺口初筛补充 {r["current_gap_potential_recovery_percent"]:.1f}%'
    draw.text((x+10,y+42),text,font=font,fill='black')
canvas.save(O/'official_rim_candidates_contact_sheet.png')
for subset in [[r['scene'] for r in results[:2]],[r['scene'] for r in results[:3]]]:
    union=np.logical_or.reduce([masks[n] for n in subset])
    print('Combination',subset,'gap recovery',float(100*union[missing].mean()),'rim usable',float(100*union[mask].mean()))
print('Ranked results:',[(r['scene'],round(r['current_gap_potential_recovery_percent'],1),round(r['rim_passing_same_brightness_rule_percent'],1),r['median_rim_signal']) for r in results])
