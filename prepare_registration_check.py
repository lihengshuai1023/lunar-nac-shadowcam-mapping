from project_config import get_paths
PATHS = get_paths()
from osgeo import gdal
from pathlib import Path
import json
import numpy as np
gdal.UseExceptions()
root=Path(str(PATHS.workspace))
out=root/'outputs/NAC_ShadowCam_配准检查';out.mkdir(exist_ok=True)
nac=Path(str(PATHS.nac_dom))
shadow=Path(str(PATHS.seed_doms))
ref=gdal.Open(str(shadow/'M046499489SC_jigsaw_LOLA_10m.tif'));wkt=ref.GetProjection()
# This candidate changes CRS metadata only; source pixels and geotransform are unchanged.
gdal.Translate(str(out/'NAC_1m_南极立体投影候选.vrt'),str(nac),format='VRT',outputSRS=wkt)
gdal.Translate(str(root/'work/registration_check/nac_10m.tif'),str(out/'NAC_1m_南极立体投影候选.vrt'),width=1000,height=1000,resampleAlg='average')
summary=[]
arrays=[]
for p in sorted(shadow.glob('*.tif')):
 ds=gdal.Open(str(p));a=ds.ReadAsArray()
 assert ds.RasterXSize==ds.RasterYSize==1000 and ds.GetGeoTransform()==ref.GetGeoTransform()
 valid=np.isfinite(a)&(a!=ds.GetRasterBand(1).GetNoDataValue());good=valid&(a>.003)&(a<.25)
 arrays.append(np.where(good,a,np.nan));summary.append({'image':p.name,'valid_fraction':float(valid.mean()),'not_saturated_candidate_fraction':float(good.mean())})
np.save(root/'work/registration_check/shadow_stack.npy',np.stack(arrays))
np.save(root/'work/registration_check/nac_10m.npy',gdal.Open(str(root/'work/registration_check/nac_10m.tif')).ReadAsArray())
(root/'work/registration_check/shadow_inventory.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print('23景均为相同10m格网；已生成不重采样的NAC坐标定义候选VRT。')
