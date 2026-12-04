"""Select and blend valid 2 m sources from the same 23-scene bundle solution."""
from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import os,json,subprocess,time
import numpy as np,cv2
from osgeo import gdal,osr,ogr
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(str(PATHS.workspace))
OUT=ROOT/'outputs/NAC_ShadowCam_23scene_2m'
BASE=ROOT/'outputs/NAC_ShadowCam_auto_BA'
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(2)
GT=(19500.,2.,0.,-16000.,0.,-2.)
def read(p):
    ds=gdal.Open(str(p));assert ds.GetGeoTransform()==GT
    assert (ds.RasterXSize,ds.RasterYSize)==(5000,5000)
    return ds.ReadAsArray().astype('float32'),ds.GetProjection()
def small(a):return cv2.resize(a,(1000,1000),interpolation=cv2.INTER_AREA)
def big(a):return cv2.resize(a,(5000,5000),interpolation=cv2.INTER_LINEAR)
def write(p,a,wkt,metadata=None,overviews=True):
    dtype=gdal.GDT_Byte if a.dtype==np.uint8 else gdal.GDT_Float32
    options=['TILED=YES','COMPRESS=DEFLATE']+(['PREDICTOR=3'] if dtype==gdal.GDT_Float32 else [])
    d=gdal.GetDriverByName('GTiff').Create(str(p),5000,5000,1,dtype,options=options)
    d.SetGeoTransform(GT);d.SetProjection(wkt);d.GetRasterBand(1).WriteArray(a)
    if dtype==gdal.GDT_Float32:d.GetRasterBand(1).SetNoDataValue(-32768)
    if metadata:d.SetMetadata(metadata)
    d.GetRasterBand(1).ComputeStatistics(False)
    if overviews:d.BuildOverviews('AVERAGE' if dtype==gdal.GDT_Float32 else 'NEAREST',[2,4,8,16])
    d=None
products=json.loads((OUT/'scene_products.json').read_text())
assert len(products)==23
nac,wkt=read(BASE/'DOM_2m/NAC_reference_2m.tif')
reference=np.clip((np.log(np.maximum(nac,.0001))-np.log(.0205))/(np.log(.23)-np.log(.0205)),0,1)
ns=small(nac)
dark=(ns<.05).astype('uint8');dark=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((3,3),'uint8'))
num,lab,stats,_=cv2.connectedComponentsWithStats(dark,8)
keep=np.zeros(num,'uint8');keep[1:]=(stats[1:,cv2.CC_STAT_AREA]>=400)
region=big(cv2.GaussianBlur(keep[lab].astype('float32'),(0,0),3))
confidence=np.clip((.05-big(cv2.GaussianBlur(ns,(0,0),1.5)))/(.05-.024),0,1)
confidence=confidence*confidence*(3-2*confidence)
shape=(5000,5000)
s1=np.zeros(shape,'float32');s2=np.zeros(shape,'float32')
t1=np.zeros(shape,'float32');t2=np.zeros(shape,'float32')
id1=np.zeros(shape,'uint8');id2=np.zeros(shape,'uint8')
count=np.zeros(shape,'uint8');geometric_count=np.zeros(shape,'uint8')
old_count=np.zeros(shape,'uint8');old_geometric=np.zeros(shape,'uint8')
old_weight=np.zeros(shape,'float32')
scene_info=[];mapping={0:'NAC or no dominant ShadowCam source'}
for i,product in enumerate(products,1):
    name=product['scene'];mapping[i]=name
    a,_=read(product['file']);physical=np.isfinite(a)&(a!=-32768)&(np.abs(a)<1e30)
    geometric_count+=physical.astype('uint8')
    valid=physical&(a>.0015)&(a<.2)
    saturated=cv2.dilate((a>=.2).astype('uint8'),np.ones((25,25),'uint8'))>0
    valid&=~saturated;count+=valid.astype('uint8')
    z=np.where(valid,np.log(np.maximum(a,.0001)),0).astype('float32')
    ws=small(valid.astype('float32'));zs=small(z)
    low=big(cv2.GaussianBlur(zs,(0,0),10)/np.maximum(cv2.GaussianBlur(ws,(0,0),10),.001))
    broad=big(cv2.GaussianBlur(zs,(0,0),40)/np.maximum(cv2.GaussianBlur(ws,(0,0),40),.001))
    detail=np.where(valid,z-low,0)
    sample=np.abs(detail[valid&(confidence>.5)])
    scale=float(np.percentile(sample,80)) if sample.size else .1
    texture=(.31+.19*np.tanh(detail/max(scale*1.6,.02))+.07*np.tanh((low-broad)/.2)).astype('float32')
    distance=cv2.distanceTransform(valid.astype('uint8'),cv2.DIST_L2,5)*2.
    edge_weight=np.minimum(distance/150.,1)*valid
    # Prefer usable signal away from boundaries. This is a display selection score,
    # not a calibrated uncertainty or an independent accuracy measure.
    quality=np.sqrt(np.clip(np.exp(low)/.01,.25,4))
    score=edge_weight*quality
    if name in ['M046499489SC','M046654413SC']:
        old_count+=valid.astype('uint8');old_geometric+=physical.astype('uint8');old_weight+=edge_weight
    first=score>s1
    s2[first]=s1[first];t2[first]=t1[first];id2[first]=id1[first]
    s1[first]=score[first];t1[first]=texture[first];id1[first]=i
    second=(~first)&(score>s2)
    s2[second]=score[second];t2[second]=texture[second];id2[second]=i
    scene_info.append(dict(index=i,scene=name,valid_pixels=int(valid.sum()),physical_pixels=int(physical.sum()),detail_scale=scale))
    print('Prepared',i,'/23',name,'valid dark pixels',int((valid&(nac<.024)).sum()),flush=True)
    del a,physical,valid,saturated,z,ws,zs,low,broad,detail,sample,texture,distance,edge_weight,quality,score,first,second
available=s1>0
distance=cv2.distanceTransform(available.astype('uint8'),cv2.DIST_L2,5)*2.
alpha=confidence*np.clip(distance/150.,0,1)*np.clip(s1+s2,0,1)*region
alpha=np.clip(alpha,0,1).astype('float32')
w1=s1**4;w2=s2**4
shadow=(t1*w1+t2*w2)/np.maximum(w1+w2,1e-12)
mosaic=np.clip(reference*(1-alpha)+shadow*alpha,0,1).astype('float32')
main=OUT/'NAC_ShadowCam_23scene_mosaic_2m.tif'
metadata={'PRODUCT':'NAC + 23 bundle-adjusted ShadowCam scene selection and blending',
    'CAMERA_SOLUTION':str(BASE/'nac/run__adjustment_out.h5'),'BRIGHTNESS_UNITS':'Normalized display brightness 0..1, not calibrated reflectance',
    'GEOMETRY':'Native ISIS camera CUBs projected with saved bundle correction, existing LOLA shape model, 2 m grid',
    'SOURCE_SELECTION':'Top two valid signal/interior scores per pixel from all 23; score^4 blending; 150 m feathering',
    'SHADOW_SELECTION':'Empirical NAC brightness, not a formal PSR map',
    'REFERENCE_STATUS':'NAC candidate CRS not independently checked against original product label',
    'GAPS':'NAC retained where all ShadowCam sources are unavailable or excluded; no invented fill'}
write(main,mosaic,wkt,metadata)
write(OUT/'valid_ShadowCam_scene_count_2m.tif',count,wkt,{'DESCRIPTION':'Count passing brightness/saturation mask; 0..23'})
dominant=np.where(alpha>.5,id1,0).astype('uint8')
write(OUT/'dominant_source_2m.tif',dominant,wkt,{'DESCRIPTION':'0=NAC; 1..23 see source_index.json'})
write(OUT/'ShadowCam_alpha_2m.tif',alpha,wkt,{'DESCRIPTION':'ShadowCam combined blending weight, 0..1'})
(OUT/'source_index.json').write_text(json.dumps(mapping,indent=2))
dark_native=nac<.024
old_missing=dark_native&(old_weight<=.01)
new_missing=dark_native&(~available)
gained=old_missing&available
# Show which of the previous missing pixels now have valid image data.
coverage=np.zeros(shape,'uint8');coverage[dark_native]=1;coverage[gained]=2;coverage[new_missing]=3
write(OUT/'dark_region_coverage_change_2m.tif',coverage,wkt,{'DESCRIPTION':'0=outside dark candidate;1=previously covered;2=newly covered;3=still missing'})
area=lambda m:float(np.sum(m)*4/1e6)
summary={'scene_count':23,'pixel_m':2,'width':5000,'height':5000,'geotransform':GT,
 'dark_definition':'NAC image brightness <0.024; empirical image dark candidate, not official PSR',
 'dark_candidate_area_km2':area(dark_native),
 'two_scene_missing_dark_area_km2':area(old_missing),
 'all23_missing_dark_area_km2':area(new_missing),
 'newly_covered_dark_area_km2':area(gained),
 'remaining_geometric_gap_dark_area_km2':area(dark_native&(geometric_count==0)),
 'dark_area_excluded_by_quality_km2':area(dark_native&(geometric_count>0)&(~available)),
 'dominant_shadowcam_area_km2':area(alpha>.5),
 'dark_candidate_coverage_percent':float(100*np.sum(dark_native&available)/np.sum(dark_native)),
 'maximum_scene_overlap':int(count.max()),'scenes':scene_info}
for s in scene_info:s['dominant_pixels']=int(np.sum(dominant==s['index']))
research_shape=Path(str(PATHS.boundary))
if research_shape.exists():
    mask_ds=gdal.Rasterize('',str(research_shape),format='MEM',outputBounds=(19500,-26000,29500,-16000),width=5000,height=5000,
                          outputSRS=wkt,burnValues=[1],outputType=gdal.GDT_Byte)
    research=mask_ds.ReadAsArray()>0;mask_ds=None
    rr=research&dark_native
    summary['existing_research_polygon']={'source':str(research_shape),'area_km2':area(research),
        'dark_candidate_area_km2':area(rr),'two_scene_missing_dark_area_km2':area(rr&(old_weight<=.01)),
        'all23_missing_dark_area_km2':area(rr&(~available)),
        'dark_candidate_coverage_percent':float(100*np.sum(rr&available)/max(1,np.sum(rr)))}
assert summary['all23_missing_dark_area_km2']<=summary['two_scene_missing_dark_area_km2']+1e-8
assert np.isfinite(mosaic).all()
assert np.max(np.abs(mosaic[alpha==0]-reference[alpha==0]))<1e-7
(OUT/'mosaic_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
def preview(a):return Image.fromarray(np.uint8(np.clip(cv2.resize(a,(1600,1600),interpolation=cv2.INTER_AREA),0,1)*255))
preview(mosaic).save(OUT/'mosaic_preview.png')
old,_=read(ROOT/'outputs/NAC_ShadowCam_mosaic_2m/NAC_ShadowCam_mosaic_2m.tif')
font=ImageFont.truetype(str(PATHS.font),26)
canvas=Image.new('RGB',(3000,1060),'white');draw=ImageDraw.Draw(canvas)
for i,(a,label) in enumerate([(reference,'NAC'),(old,'两景 ShadowCam + NAC'),(mosaic,'23 景择优融合 + NAC')]):
    image=Image.fromarray(np.uint8(np.clip(small(a),0,1)*255)).convert('RGB')
    canvas.paste(image,(i*1000,60));draw.text((i*1000+20,12),label,font=font,fill='black')
canvas.save(OUT/'NAC_two23_comparison.png')
if 'existing_research_polygon' in summary:
    ry,rx=np.where(research)
    x0=max(0,int(rx.min())-100);x1=min(5000,int(rx.max())+101)
    y0=max(0,int(ry.min())-100);y1=min(5000,int(ry.max())+101)
    cw=800;ch=round((y1-y0)*cw/(x1-x0))
    inset=Image.new('RGB',(cw*3,ch+60),'white');idraw=ImageDraw.Draw(inset)
    for i,(a,label) in enumerate([(reference,'NAC 原暗区'),(old,'两景补充'),(mosaic,'23 景补充')]):
        tile=Image.fromarray(np.uint8(np.clip(a[y0:y1,x0:x1],0,1)*255)).resize((cw,ch),Image.Resampling.LANCZOS).convert('RGB')
        inset.paste(tile,(i*cw,60));idraw.text((i*cw+20,12),label,font=font,fill='black')
    inset.save(OUT/'research_dark_region_comparison.png')
font_small=ImageFont.truetype(str(PATHS.font),20)
cov_small=cv2.resize(coverage,(1600,1600),interpolation=cv2.INTER_NEAREST)
rgb=np.zeros((1600,1600,3),'uint8');rgb[:]=[70,70,70];rgb[cov_small==1]=[90,130,190];rgb[cov_small==2]=[50,200,100];rgb[cov_small==3]=[230,70,50]
im=Image.fromarray(rgb);ImageDraw.Draw(im).text((20,20),'蓝：原已覆盖   绿：新增补齐   红：仍缺有效影像',font=font_small,fill='white');im.save(OUT/'dark_coverage_change.png')
desktop=Path(str(PATHS.export_dir))
for src,dst in [(main,desktop/'NAC_ShadowCam_23景镶嵌DOM_2m.tif'),(OUT/'mosaic_preview.png',desktop/'NAC_ShadowCam_23景镶嵌DOM_2m_预览.png'),(OUT/'NAC_two23_comparison.png',desktop/'NAC_ShadowCam_两景与23景_对比.png'),(OUT/'dark_coverage_change.png',desktop/'NAC_ShadowCam_23景_暗区补齐范围.png')]:
    if dst.exists():raise FileExistsError(dst)
    subprocess.run(['cp','--reflink=auto',str(src),str(dst)],check=True)
if (OUT/'research_dark_region_comparison.png').exists():
    subprocess.run(['cp','--reflink=auto',str(OUT/'research_dark_region_comparison.png'),str(desktop/'NAC_ShadowCam_23景_主研究区暗区对比.png')],check=True)
dom_dest=desktop/'23景ShadowCam_NAC平差_2mDOM';dom_dest.mkdir(exist_ok=True)
for p in (OUT/'DOMs').glob('*.tif'):
    subprocess.run(['cp','--reflink=auto',str(p),str(dom_dest/p.name)],check=True)
notes=f'''23 景 ShadowCam 沿用本次 NAC 约束平差的 2 m DOM 与镶嵌成果

主图：NAC_ShadowCam_23景镶嵌DOM_2m.tif（桌面）
23 景独立 DOM：桌面/23景ShadowCam_NAC平差_2mDOM/
三者对比：NAC_ShadowCam_两景与23景_对比.png
补齐范围：NAC_ShadowCam_23景_暗区补齐范围.png

全部 23 景使用同一已收敛的 NAC 约束平差相机解；原始 CUB 不覆盖。
前两景的相同解、相同设置的 2 m DOM 直接复用，其余 21 景从原始相机工作副本重新正射投影。
2 m、5000×5000、10 km×10 km，统一南极立体投影，中央经线 0 度，球半径 1737400 m。
未重新平差、未重建 DEM；地形仍沿用现有 LOLA 形状模型。

覆盖检查（沿用前一版的 NAC 亮度 <0.024 暗区候选口径）：
暗区候选总面积：{summary['dark_candidate_area_km2']:.4f} km²
两景时缺少有效 ShadowCam 的面积：{summary['two_scene_missing_dark_area_km2']:.4f} km²
23 景后仍缺少有效 ShadowCam 的面积：{summary['all23_missing_dark_area_km2']:.4f} km²
本次新增有效覆盖：{summary['newly_covered_dark_area_km2']:.4f} km²
暗区候选有效 ShadowCam 覆盖率：{summary['dark_candidate_coverage_percent']:.3f}%
其中未落入任何景几何覆盖的暗区：{summary['remaining_geometric_gap_dark_area_km2']:.4f} km²
有几何覆盖但未通过亮度/过曝边缘筛选的暗区：{summary['dark_area_excluded_by_quality_km2']:.4f} km²
这个暗区阈值是图像筛选，不是经过独立验证的永久阴影区分类。
既有研究区边界内的暗区覆盖统计（如可读取）：
{json.dumps(summary.get('existing_research_polygon',{}),ensure_ascii=False,indent=2)}

镶嵌方法：NAC 保留受光区；23 景都参与有效数据、可用信号和边缘距离筛选，
每像元选取较优的两景参与融合，避免把全部不同光照影像简单平均导致纹理减弱。
ShadowCam 有效值区间 0.0015～0.2，并扩大排除亮区过曝边缘；采用约 150 m 羽化。
对数、多尺度归一化用于提升暗区纹理并调整显示亮度。主图值为 0～1 的显示亮度，
不再是原始定量 I/F；影像未在镶嵌阶段额外平移，也没有合成未知地形纹理。
缺少有效 ShadowCam 时继续保留 NAC，因此“有像元”和“有可靠暗区细节”含义不同。

GIS 建议：灰度 0～1；主图已包含金字塔。单景 DOM 保留原亮度和 NoData=-32768。
2 m 表示像元间距，不等于 2 m 绝对定位精度。NAC 坐标仍是前述候选定义，原标签待核实。

完整过程与来源图层：{OUT}
valid_ShadowCam_scene_count_2m.tif：通过筛选的景数。
dominant_source_2m.tif：主导来源编号，0=NAC，1～23 见 source_index.json。
ShadowCam_alpha_2m.tif：ShadowCam 混合权重。
dark_region_coverage_change_2m.tif：0=暗区候选以外，1=原已覆盖，2=新增覆盖，3=仍缺有效覆盖。
camera_solution.json：本次实际使用的相机改正 HDF5 与 SHA256。
scene_products.json：23 景的输出与有效像元、裁剪边缘检查结果。
'''
(OUT/'文件说明.txt').write_text(notes)
(desktop/'NAC_ShadowCam_23景镶嵌DOM_2m_说明.txt').write_text(notes)
(dom_dest/'文件说明.txt').write_text(notes)
print(json.dumps({k:v for k,v in summary.items() if k!='scenes'},ensure_ascii=False,indent=2),flush=True)
print('All final products verified and copied to Desktop.',flush=True)
