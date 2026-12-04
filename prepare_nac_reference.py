from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import os,subprocess,json
import numpy as np
from osgeo import gdal,osr
ROOT=Path(str(PATHS.workspace))
W=ROOT/'work/nac_auto_example';W.mkdir(exist_ok=True)
O=ROOT/'outputs/NAC_ShadowCam_auto_BA';O.mkdir(exist_ok=True)
OLD=Path(str(PATHS.seed_camera_project))
env=os.environ.copy();env.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data))
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)])
subprocess.run([env['ISISROOT']+'/bin/cnetbin2pvl',f'from={OLD/"outputs/ShadowCam_full23_jigsaw/jigsaw_final.net"}',f'to={W/"existing.pvl"}'],env=env,check=True)
sources=sorted(Path(str(PATHS.seed_doms)).glob('*.tif'))
assert len(sources)==23
reference=gdal.Open(str(sources[0]));wkt=reference.GetProjection()
# Explicit candidate CRS assignment for this experiment, not a verified repair of provenance.
gdal.Translate(str(O/'nac_candidate.vrt'),str(PATHS.nac_dom),format='VRT',outputSRS=wkt)
gdal.Translate(str(O/'NAC_reference_10m.tif'),str(O/'nac_candidate.vrt'),width=1000,height=1000,resampleAlg='average',creationOptions=['TILED=YES','COMPRESS=DEFLATE'])
np.save(W/'nac_10m.npy',gdal.Open(str(O/'NAC_reference_10m.tif')).ReadAsArray())
arrays=[];inventory=[]
for source in sources:
    d=gdal.Open(str(source));a=d.ReadAsArray()
    assert d.GetGeoTransform()==(19500.,10.,0.,-16000.,0.,-10.)
    valid=np.isfinite(a)&(a!=d.GetRasterBand(1).GetNoDataValue())&(a>.003)&(a<.25)
    arrays.append(np.where(valid,a,np.nan));inventory.append({'image':source.name})
np.save(W/'shadow_stack.npy',np.stack(arrays))
(W/'shadow_inventory.json').write_text(json.dumps(inventory,indent=2))
print('Prepared the original control network and 23 scene DOM matching arrays')
