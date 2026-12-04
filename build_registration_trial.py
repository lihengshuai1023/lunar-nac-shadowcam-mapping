from project_config import get_paths
PATHS = get_paths()
from osgeo import gdal
from pathlib import Path
import numpy as np,json,csv,shutil,warnings

gdal.UseExceptions()
root=Path(str(PATHS.workspace));out=root/'outputs/NAC_ShadowCam_配准检查';out.mkdir(exist_ok=True)
folder=Path(str(PATHS.seed_doms));paths=sorted(folder.glob('*.tif'))
trial=json.loads((root/'work/registration_check/translation_trial.json').read_text());dx=trial['shadow_map_delta_x_m'];dy=trial['shadow_map_delta_y_m']
ref=gdal.Open(str(paths[0]));wkt=ref.GetProjection();gt=ref.GetGeoTransform()
co=['TILED=YES','COMPRESS=DEFLATE','PREDICTOR=3','BIGTIFF=IF_SAFER']
nac=Path(str(PATHS.nac_dom))
fixed=out/'NAC_DOM_1m_坐标定义修复候选.tif'
if not fixed.exists():
 ds=gdal.Translate(str(fixed),str(nac),outputSRS=wkt,creationOptions=co)
 ds.SetMetadataItem('CRS_REPAIR_STATUS','CANDIDATE_POLAR_STEREOGRAPHIC_BASED_ON_PRODUCT_DESCRIPTION_CONFIRM_SOURCE_LABEL')
 ds.SetMetadataItem('PIXEL_VALUES','UNCHANGED_FROM_INPUT_NO_RESAMPLING');ds=None
print('已保存NAC坐标定义修复候选；没有平移NAC或重采样其像元。',flush=True)
shift_dir=out/'ShadowCam_23景_整体平移候选';shift_dir.mkdir(exist_ok=True)
stack=[]
for p in paths:
 dst=shift_dir/(p.stem+'_relative_shift.tif')
 ds=gdal.Translate(str(dst),str(p),creationOptions=co)
 t=list(ds.GetGeoTransform());t[0]+=dx;t[3]+=dy;ds.SetGeoTransform(t)
 ds.SetMetadataItem('ALIGNMENT_STATUS','TRIAL_RELATIVE_TRANSLATION_TO_NAC_NOT_ABSOLUTE_GROUND_CONTROL')
 ds.SetMetadataItem('MAP_SHIFT_X_METERS',str(dx));ds.SetMetadataItem('MAP_SHIFT_Y_METERS',str(dy));ds=None
 mem=gdal.Warp('',str(dst),format='MEM',dstSRS=wkt,outputBounds=(19500,-26000,29500,-16000),width=1000,height=1000,resampleAlg='bilinear',srcNodata=-32768,dstNodata=-32768)
 a=mem.ReadAsArray();valid=np.isfinite(a)&(a>.003)&(a<.25);stack.append(np.where(valid,a,np.nan));mem=None
stack=np.stack(stack)
with warnings.catch_warnings():
 warnings.simplefilter('ignore',RuntimeWarning);shade=np.nanmedian(stack,axis=0)
base=gdal.Open(str(root/'work/registration_check/nac_10m.tif')).ReadAsArray()
valid=np.isfinite(shade);dark=(base<.035)&(base>0);inside=dark&valid
# Separate display stretches; this output is deliberately not a combined reflectance measurement.
def stretch(a,mask):
 lo,hi=np.percentile(a[mask],[1,99]);z=np.zeros(a.shape,np.uint8);z[mask]=1+np.uint8(254*np.clip((a[mask]-lo)/(hi-lo),0,1));return z,(float(lo),float(hi))
bn,nbounds=stretch(base,np.isfinite(base)&(base>0));ss,sbounds=stretch(shade,inside)
mosaic=bn.copy();mosaic[inside]=ss[inside]
provenance=np.ones(base.shape,np.uint8);provenance[inside]=2

def write(name,a,dtype,nodata=None):
 ds=gdal.GetDriverByName('GTiff').Create(str(out/name),a.shape[1],a.shape[0],1,dtype,options=['TILED=YES','COMPRESS=DEFLATE'])
 ds.SetProjection(wkt);ds.SetGeoTransform(gt);band=ds.GetRasterBand(1);band.WriteArray(a)
 if nodata is not None:band.SetNoDataValue(nodata)
 ds.SetMetadataItem('PRODUCT_STATUS','TRIAL_DISPLAY_ONLY_NOT_RADIOMETRIC_OR_GEODETICALLY_VALIDATED')
 ds.SetMetadataItem('NAC_DARK_THRESHOLD','0.035_DISPLAY_HEURISTIC_NOT_PSR_BOUNDARY')
 ds=None
write('NAC_ShadowCam_10m_试镶嵌显示图.tif',mosaic,gdal.GDT_Byte,0)
write('NAC_ShadowCam_10m_试镶嵌来源图.tif',provenance,gdal.GDT_Byte,0)
trial['mosaic_display']={'grid_m':10,'NAC_dark_threshold':.035,'threshold_is_PSR_boundary':False,'NAC_display_p1_p99':nbounds,'Shadow_display_p1_p99':sbounds,'shadow_replaced_fraction':float(inside.mean()),'source_code':{'1':'NAC display','2':'ShadowCam candidate dark region display'},'shadow_candidate_valid_range':[.003,.25]}
(out/'配准试验参数.json').write_text(json.dumps(trial,ensure_ascii=False,indent=2))
with (out/'局部纹理位移检查.csv').open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.DictWriter(f,fieldnames=list(trial['sites'][0]));w.writeheader();w.writerows(trial['sites'])
np.save(root/'work/registration_check/trial_mosaic_byte.npy',mosaic)
np.save(root/'work/registration_check/shifted_shadow_median.npy',shade)
np.save(root/'work/registration_check/shadow_display_mask.npy',inside)
readme=f'''NAC 与 ShadowCam 配准检查和试镶嵌\n\n一 本次检查的输入\nNAC：{nac}\nShadowCam：{folder}，共23景TIF，每景1000×1000像元，10m格距，已正射。\n两组文件的数字范围均为X=19500～29500m，Y=-26000～-16000m。\n\n二 发现的问题\nNAC标签自述为LROC NAC South Pole DOM 1m，P892S1350窗口，I/F；它不是LOLA激光测高影像。其GeoTIFF投影码被读取为American Polyconic，且逆扁率误写为1737400，而非球体应有的0。\nLROC南极相关产品采用南极立体投影，中心90S/0E，月球半径1737400m。依据该描述和现有数据格网，另存了南极立体投影定义修复候选；仍须用原始下载产品标签确认裁剪坐标来源。原始文件没有修改。\n\n三 相对配准试验\n将NAC以平均法临时降到10m，与23景ShadowCam比较。用局部对数高通纹理互相关初筛，共得到85个场景窗口、归并为10个空间位置。5个位置拟合，另5个位置检查。\n候选整体平移：ShadowCam地图X加{dx:.2f}m，地图Y加{dy:.2f}m，即向地图左约40.5m、向地图上约1.2m。这只是以当前NAC为固定参照的相对位置调整。\n检查位置的局部位移与整体模型之差：中位数{trial['check_site_local_shift_minus_model_median_m']:.2f}m，最大值{trial['check_site_local_shift_minus_model_max_m']:.2f}m。\n这些是经过相关性筛选的纹理窗口一致性统计，可能受到光照和窗口选择影响；不是独立控制点精度，不证明绝对定位达到几米。最终采用前，需人工逐点核查稳定坑缘和地貌，并在未参与估计的位置验证。\n\n四 输出怎样使用\n1 NAC_DOM_1m_坐标定义修复候选.tif：仅修改坐标系定义；逐像元值、行列尺寸和原有仿射变换保持不变。可先加载它与原ShadowCam对照。\n2 ShadowCam_23景_整体平移候选：每景另存TIF，仅修改仿射起点，保留原10m格距与像元值。没有修改原始相机或DEM。\n3 NAC_ShadowCam_10m_试镶嵌显示图.tif：仅作显示。NAC作为背景，NAC值<0.035且有候选ShadowCam值的位置使用ShadowCam中位数，两者各自作显示拉伸。0.035不是正式PSR边界，ShadowCam的0.003～0.25也只是预览筛选阈值。此图不能用作合并I/F定量分析或正式测图产品。\n4 来源图：1表示NAC显示值，2表示ShadowCam候选暗区显示值。\n5 局部纹理位移检查.csv、配准试验参数.json：保存估计依据与处理参数。\n6 VRT文件依赖原始外置盘路径；独立TIF不依赖该路径。\n\n五 正式处理路线\n先核对原NAC产品及修复坐标定义；再人工核查共同地物并采用保留检查点的平移或必要时仿射配准。局部坡地若出现不一致偏移，应检查DEM和相机，不宜用高阶橡皮拉伸掩盖。若后续要继续测高，应把外部约束引入相机/DEM处理并重新正射，而不只是移动DOM。\n正式镶嵌用NAC保留受光地表、ShadowCam填补经确认的PSR有效范围，先屏蔽饱和及无效像元，再选择接缝。两种照明不可直接视为相同反照率；用于展示可以分别匀色，但应保留原始亮度和来源掩膜。\n当前ShadowCam为10m格距，放到1m输出格网只会增加采样点，不会获得1m细节；精细成果需从原始CUB和可靠DEM重新生成高分辨率DOM。\n\n参考\nLROC South Pole NAC Mosaic：https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_POLE_SOUTH\nASP image_align：https://stereopipeline.readthedocs.io/en/stable/tools/image_align.html\nGDAL gdalwarp：https://gdal.org/en/stable/programs/gdalwarp.html\n'''
(out/'使用说明.txt').write_text(readme,encoding='utf-8')
print('已保存23景平移候选与10m显示试镶嵌。',flush=True)
