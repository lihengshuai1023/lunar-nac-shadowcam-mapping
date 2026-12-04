from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from osgeo import gdal,ogr
import numpy as np,json

gdal.UseExceptions();root=Path(str(PATHS.data_volume));tmp=Path('work/registration_check')
base=root/'ShadowCam_最终成果';paths={
 'final_dom':base/'02_研究区_Export_Output_2/研究区_ShadowCam地形正射DOM_2m.tif',
 'strip_dom':base/'03_全条带底图/ShadowCam_23景_LOLA参考_全条带DOM_2m.tif',
 'clean_max':root/'ShadowCam_23景全幅_清理后最大值镶嵌_10m.tif'}
ref=gdal.Open(str(paths['final_dom']));wkt=ref.GetProjection()
for name,p in paths.items():
 opts=dict(format='GTiff',outputBounds=(19500,-26000,29500,-16000),width=1000,height=1000,dstSRS=wkt,resampleAlg='average',dstNodata=-32768)
 ds=gdal.Warp(str(tmp/(name+'_10m.tif')),str(p),**opts);a=ds.ReadAsArray();ds=None
 np.save(tmp/(name+'_10m.npy'),a)
 v=np.isfinite(a)&(a!=-32768);print(name,'region_valid%',float(v.mean()*100),'p1p99',np.percentile(a[v],[1,99]).tolist())
# Shared polygon mask, not a brightness threshold.
mask=gdal.GetDriverByName('GTiff').Create(str(tmp/'final_psr_mask_10m.tif'),1000,1000,1,gdal.GDT_Byte);mask.SetProjection(wkt);mask.SetGeoTransform((19500,10,0,-16000,0,-10));mask.GetRasterBand(1).Fill(0)
v=ogr.Open(str(base/'02_研究区_Export_Output_2/研究区边界_Export_Output_2.shp'));layer=v.GetLayer();gdal.RasterizeLayer(mask,[1],layer,burn_values=[1]);arr=mask.ReadAsArray();mask=None
print('PSR polygon grid area km2',float(arr.sum()*.0001))
