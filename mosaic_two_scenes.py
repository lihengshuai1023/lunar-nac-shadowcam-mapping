from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import os,json,subprocess
import numpy as np,cv2
from osgeo import gdal,osr
from PIL import Image

ROOT=Path(str(PATHS.workspace))
P=ROOT/'outputs/NAC_ShadowCam_auto_BA/DOM_2m'
O=ROOT/'outputs/NAC_ShadowCam_mosaic_2m';O.mkdir(exist_ok=True)
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(2)
names=['M046499489SC','M046654413SC']
def read(path):
    ds=gdal.Open(str(path));a=ds.ReadAsArray().astype('float32')
    assert (ds.RasterXSize,ds.RasterYSize)==(5000,5000)
    assert ds.GetGeoTransform()==(19500.,2.,0.,-16000.,0.,-2.)
    return a,ds.GetProjection(),ds.GetGeoTransform()
def small(a):return cv2.resize(a,(1000,1000),interpolation=cv2.INTER_AREA)
def big(a):return cv2.resize(a,(5000,5000),interpolation=cv2.INTER_LINEAR)
nac,wkt,gt=read(P/'NAC_reference_2m.tif')
reference=np.clip((np.log(np.maximum(nac,.0001))-np.log(.0205))/(np.log(.23)-np.log(.0205)),0,1)
ns=small(nac)
dark=(ns<.05).astype('uint8')
dark=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((3,3),'uint8'))
num,lab,stats,_=cv2.connectedComponentsWithStats(dark,8)
keep=np.zeros(num,'uint8');keep[1:]=(stats[1:,cv2.CC_STAT_AREA]>=400)
dark=keep[lab].astype('float32')
region=big(cv2.GaussianBlur(dark,(0,0),3))
confidence=np.clip((.05-big(cv2.GaussianBlur(ns,(0,0),1.5)))/(.05-.024),0,1)
confidence=confidence*confidence*(3-2*confidence)
textures=[];weights=[];scene_stats=[]
for name in names:
    a,_,_=read(P/(name+'_NAC_adjusted_DOM_2m.tif'))
    valid=(a>.0015)&(a<.2)&np.isfinite(a)
    saturated=cv2.dilate((a>=.2).astype('uint8'),np.ones((25,25),'uint8'))>0
    valid &= ~saturated
    z=np.log(np.maximum(a,.0001));z=np.where(valid,z,0).astype('float32')
    ws=small(valid.astype('float32'));zs=small(z)
    low=big(cv2.GaussianBlur(zs,(0,0),10)/np.maximum(cv2.GaussianBlur(ws,(0,0),10),.001))
    broad=big(cv2.GaussianBlur(zs,(0,0),40)/np.maximum(cv2.GaussianBlur(ws,(0,0),40),.001))
    detail=np.where(valid,z-low,0)
    scale=float(np.percentile(np.abs(detail[valid&(confidence>.5)]),80))
    texture=(.31+.19*np.tanh(detail/max(scale*1.6,.02))+.07*np.tanh((low-broad)/.2)).astype('float32')
    distance=cv2.distanceTransform(valid.astype('uint8'),cv2.DIST_L2,5)*2.
    weight=np.minimum(distance/150.,1)*valid
    textures.append(texture);weights.append(weight)
    scene_stats.append(dict(scene=name,valid_fraction=float(valid.mean()),detail_scale=scale))
    print('Prepared shadow source',name,flush=True)
    del a,z,zs,low,broad,detail,distance,valid,saturated
total=weights[0]+weights[1]
shadow=(textures[0]*weights[0]+textures[1]*weights[1])/np.maximum(total,1e-8)
distance=cv2.distanceTransform((total>.01).astype('uint8'),cv2.DIST_L2,5)*2.
alpha=confidence*np.clip(distance/150.,0,1)*np.clip(total,0,1)*region
alpha=np.clip(alpha,0,1).astype('float32')
mosaic=np.clip(reference*(1-alpha)+shadow*alpha,0,1).astype('float32')
output=O/'NAC_ShadowCam_mosaic_2m.tif'
ds=gdal.GetDriverByName('GTiff').Create(str(output),5000,5000,1,gdal.GDT_Float32,
    options=['TILED=YES','COMPRESS=DEFLATE','PREDICTOR=3','BIGTIFF=IF_SAFER'])
ds.SetGeoTransform(gt);ds.SetProjection(wkt)
ds.GetRasterBand(1).SetNoDataValue(-32768);ds.GetRasterBand(1).WriteArray(mosaic)
ds.SetMetadata({'PRODUCT':'NAC + two bundle-adjusted ShadowCam scenes, 2 m display DOM mosaic',
    'SOURCES':'; '.join(['NAC_reference_2m.tif']+[n+'_NAC_adjusted_DOM_2m.tif' for n in names]),
    'BRIGHTNESS_UNITS':'Normalized display brightness 0..1, not calibrated I/F',
    'BLENDING':'NAC retained in lit areas; valid ShadowCam complements dark image regions; 150 m feathering',
    'SHADOW_SELECTION':'Empirical image brightness selection, not an independently classified PSR map',
    'SHADOWCAM_TONE':'Logarithmic multiscale illumination normalization; detail preserved at native 2 m grid',
    'GEOMETRY':'Input georeferencing unchanged during mosaicking',
    'REFERENCE_STATUS':'Candidate NAC CRS; original product projection metadata not independently verified',
    'COVERAGE':'No invented content; NAC retained where both ShadowCam sources are unavailable or excluded'})
band=ds.GetRasterBand(1);band.ComputeStatistics(False)
ds.BuildOverviews('AVERAGE',[2,4,8,16]);ds=None
# Weights provide an auditable provenance layer, separately from the user's DOM.
provenance=O/'source_weights.tif'
d=gdal.GetDriverByName('GTiff').Create(str(provenance),5000,5000,3,gdal.GDT_Byte,options=['TILED=YES','COMPRESS=DEFLATE'])
d.SetGeoTransform(gt);d.SetProjection(wkt)
for i,(name,a) in enumerate([('NAC',1-alpha),(names[0],alpha*weights[0]/np.maximum(total,1e-8)),(names[1],alpha*weights[1]/np.maximum(total,1e-8))]):
    d.GetRasterBand(i+1).WriteArray(np.uint8(np.round(a*255)));d.GetRasterBand(i+1).SetDescription(name+' weight / 255')
d=None
preview=Image.fromarray(np.uint8(np.clip(small(mosaic),0,1)*255))
preview.resize((1600,1600),resample=Image.Resampling.LANCZOS).save(O/'mosaic_preview.png')
# A reference-only and a blended panel with an identical display curve.
left=Image.fromarray(np.uint8(small(reference)*255));right=Image.fromarray(np.uint8(small(mosaic)*255))
canvas=Image.new('L',(2000,1000));canvas.paste(left,(0,0));canvas.paste(right,(1000,0));canvas.save(O/'NAC_vs_mosaic.png')
summary=dict(pixel_m=2,width=5000,height=5000,geotransform=gt,range_min=float(mosaic.min()),range_max=float(mosaic.max()),
    dominant_shadowcam_area_km2=float(np.sum(alpha>.5)*4/1e6),blended_area_km2=float(np.sum(alpha>.01)*4/1e6),
    dark_candidate_area_km2=float(np.sum(nac<.024)*4/1e6),dark_candidate_area_without_shadowcam_km2=float(np.sum((nac<.024)&(total<=.01))*4/1e6),
    scenes=scene_stats,notes=['Brightness adjusted for visual inspection; not a calibrated reflectance mosaic.',
    'Only the requested two ShadowCam scenes are used; other scenes were not introduced.'])
(O/'mosaic_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
check=gdal.Open(str(output));assert check.GetGeoTransform()==gt
assert check.GetRasterBand(1).GetOverviewCount()==4
assert np.isfinite(mosaic).all() and np.ptp(mosaic)>.5
assert np.max(np.abs(mosaic[alpha==0]-reference[alpha==0]))<1e-7
check=None
desktop=Path(str(PATHS.export_dir))
targets=[(output,desktop/'NAC_ShadowCam_镶嵌DOM_2m.tif'),(O/'mosaic_preview.png',desktop/'NAC_ShadowCam_镶嵌DOM_2m_预览.png')]
for src,dst in targets:
    if dst.exists():raise FileExistsError(f'Refusing to overwrite existing desktop file: {dst}')
    subprocess.run(['cp','--reflink=auto',str(src),str(dst)],check=True)
notes=f'''NAC 与两景 ShadowCam 的 2 m DOM 镶嵌预览成果

主文件：NAC_ShadowCam_镶嵌DOM_2m.tif
预览图：NAC_ShadowCam_镶嵌DOM_2m_预览.png

5000×5000 像元，2 m，Float32，统一亮度范围 0～1。
坐标为南极立体投影，中央经线 0 度，月球球半径 1737400 m。
覆盖 X=19500～29500 m，Y=-26000～-16000 m。
已生成金字塔，GIS 可直接打开；若需要手动设置显示，使用灰度 0～1。

输入：NAC_reference_2m.tif、M046499489SC 与 M046654413SC 的平差后 2 m DOM。
NAC 保留受光区，ShadowCam 有效影像补充暗区，重叠处加权、约 150 m 羽化。
剔除了 ShadowCam 无效值、明显亮区过曝及其边缘；亮度采用对数和多尺度归一化。
这些是为了观察衔接而做的显示调整，像元不再代表原始 I/F，不能直接用于定量反射率比较。
镶嵌过程不再移动影像，不修改先前平差几何，也未重建 DEM。

ShadowCam 权重超过一半的区域约 {summary['dominant_shadowcam_area_km2']:.2f} km²；
有明显混合权重的区域约 {summary['blended_area_km2']:.2f} km²。
NAC 亮度低于 0.024 的暗区候选中，约 {summary['dark_candidate_area_without_shadowcam_km2']:.2f} km² 没有通过本例筛选的 ShadowCam 数据。
暗区阈值只是影像筛选，不是正式 PSR 判定。
两景覆盖不到或数据被排除的地方保留 NAC，因此中央暗区的一部分仍较黑，数据缺口未被虚构填补。
照明方向、影像质量及覆盖差异仍会形成可见边界，几何对齐不保证亮度完全一致。
本例 NAC 使用候选坐标定义，原产品投影标签仍待核实；2 m 像元不等于 2 m 绝对精度。

完整过程、来源权重和对比图位于：
{O}
source_weights.tif 三个波段依次表示 NAC、M046499489SC、M046654413SC 的混合权重（除以255）。
'''
(O/'文件说明.txt').write_text(notes)
(desktop/'NAC_ShadowCam_镶嵌DOM_2m_说明.txt').write_text(notes)
print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
print('Verified mosaic and copied to Desktop',flush=True)
