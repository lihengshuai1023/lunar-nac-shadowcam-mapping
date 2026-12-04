from project_config import get_paths
PATHS = get_paths()
from osgeo import gdal,ogr
from pathlib import Path
import json

gdal.UseExceptions();root=Path(str(PATHS.data_volume))
paths=[root/'ShadowCam_23景全幅_最大值镶嵌_10m.tif',root/'ShadowCam_23景全幅_清理后最大值镶嵌_10m.tif',root/'pit_mosaic_all23_mean_2m.tif',root/'ShadowCam_最终成果/03_全条带底图/ShadowCam_23景_LOLA参考_全条带DOM_2m.tif',root/'ShadowCam_最终成果/02_研究区_Export_Output_2/研究区_ShadowCam地形正射DOM_2m.tif',root/'ShadowCam_最终成果/02_研究区_Export_Output_2/研究区_ShadowCam立体DEM_5m_完整覆盖.tif']
info=[]
for p in paths:
 ds=gdal.Open(str(p));gt=ds.GetGeoTransform();band=ds.GetRasterBand(1)
 v={'path':str(p),'file_mb':round(p.stat().st_size/1024**2,2),'size':[ds.RasterXSize,ds.RasterYSize],'grid':[gt[1],gt[5]],'gt':gt,'bounds':[gt[0],gt[3]+ds.RasterYSize*gt[5],gt[0]+ds.RasterXSize*gt[1],gt[3]],'nodata':band.GetNoDataValue(),'metadata':ds.GetMetadata(),'band_metadata':band.GetMetadata(),'projection':ds.GetProjection()}
 info.append(v)
 print(json.dumps({k:v[k] for k in v if k!='projection'},ensure_ascii=False))
Path('work/registration_check/volume_candidates.json').write_text(json.dumps(info,ensure_ascii=False,indent=2))
p=root/'ShadowCam_最终成果/02_研究区_Export_Output_2/研究区边界_Export_Output_2.shp';v=ogr.Open(str(p));layer=v.GetLayer();print('PSR_boundary_extent',layer.GetExtent(),'crs',layer.GetSpatialRef().ExportToProj4())
