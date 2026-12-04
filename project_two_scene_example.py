from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import os,subprocess,json,csv,sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from osgeo import gdal,osr
ROOT=Path(str(PATHS.workspace))
O=ROOT/'outputs/NAC_ShadowCam_auto_BA'
OLD=Path(str(PATHS.seed_camera_project))
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
ENV['PATH']=ENV['ISISROOT']+'/bin:'+ENV['PATH']
osr.SetPROJSearchPaths([str(PATHS.proj_data)])
gdal.UseExceptions()
def run(args,log):
    with log.open('w') as f:subprocess.run(args,env=ENV,check=True,stdout=f,stderr=f)
names=['M046654413SC','M046499489SC']
mode=sys.argv[1] if len(sys.argv)>1 else 'nac'
assert mode in ['nac','baseline']
copies=O/('adjusted_cubs' if mode=='nac' else 'baseline_cubs');copies.mkdir(exist_ok=True)
for n in names:
    subprocess.run(['cp','--reflink=auto',str(OLD/'outputs/ShadowCam_full23_jigsaw/adjusted_cubs'/f'{n}.cub'),str(copies/f'{n}.cub')],check=True)
lis=O/f'{mode}_two_work_copies.lis'
lis.write_text(''.join(str(copies/f'{n}.cub')+'\n' for n in names))
run(['jigsaw',f'fromlist={lis}',f'adjustment_input={O/mode/"run__adjustment_out.h5"}',f'-log={O/(mode+"_apply_cameras.pvl")}'],O/(mode+'_apply_cameras.log'))
template=OLD/'work/full_jigsaw/arcgis/target_10m.cub'
def project(n):
    mapped=O/f'{n}_{mode}_10m.cub'
    if mapped.exists():mapped.unlink()
    run(['cam2map',f'from={copies/(n+".cub")}',f'to={mapped}+Tile',f'map={template}',
         'matchmap=true','warpalgorithm=reversepatch','patchsize=8','interp=nearestneighbor',
         f'-log={O/(n+"_"+mode+"_cam2map.pvl")}'],O/(n+'_'+mode+'_cam2map.log'))
    ds=gdal.Open(str(mapped));a=ds.ReadAsArray();a=np.where(np.isfinite(a)&(np.abs(a)<1e30),a,-32768).astype('float32')
    suffix='after' if mode=='nac' else 'before'
    out=gdal.GetDriverByName('GTiff').Create(str(O/(n+'_'+suffix+'_10m.tif')),1000,1000,1,gdal.GDT_Float32,options=['TILED=YES','COMPRESS=DEFLATE'])
    out.SetGeoTransform(ds.GetGeoTransform());out.SetProjection(ds.GetProjection())
    out.GetRasterBand(1).SetNoDataValue(-32768);out.GetRasterBand(1).WriteArray(a)
    out.SetMetadataItem('PURPOSE','Experimental relative NAC alignment; candidate reference CRS')
    out.SetMetadataItem('CAMERA_ADJUSTMENT',str(O/mode/'run__adjustment_out.h5'))
    out.SetMetadataItem('DEM','Existing ISIS LOLA radius shape model, unchanged in this demonstration')
    out=None;ds=None
    print('projected',mode,n,flush=True)
for n in names:project(n)
assert (O/'nac_candidate.vrt').exists() and (O/'NAC_reference_10m.tif').exists(),'Run prepare_inputs.py first'
print('Finished actual camera update on copies and DOM reprojection',flush=True)
