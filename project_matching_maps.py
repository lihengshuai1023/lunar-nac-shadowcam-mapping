from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,subprocess,json,sys,time
import numpy as np
from osgeo import gdal,osr
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement'
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)])
env=os.environ.copy();env.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1');env['PATH']=env['ISISROOT']+'/bin:'+env['PATH']
def worker(name):
    out=O/'matching_orthos'/(name+'_4m.tif');record=O/'matching_orthos'/(name+'.json')
    if out.exists() and record.exists():return
    cube=O/'initial_cubs'/(name+'.cub');assert cube.exists()
    wkt=gdal.Open(str(R/'outputs/NAC_ShadowCam_auto_BA/NAC_reference_10m.tif')).GetProjection()
    template=W/'matching_grid_4m.cub'
    mapped=W/(name+'_matching.cub')
    if mapped.exists():mapped.unlink()
    with (O/'matching_orthos'/(name+'_cam2map.log')).open('w') as f:
        subprocess.run(['cam2map',f'from={cube}',f'to={mapped}+Tile',f'map={template}','matchmap=true',
                        'warpalgorithm=reversepatch','patchsize=8','interp=bilinear',f'-log={O/"matching_orthos"/(name+"_cam2map.pvl")}'],env=env,check=True,stdout=f,stderr=f)
    d=gdal.Open(str(mapped));a=d.ReadAsArray();valid=np.isfinite(a)&(abs(a)<1e30);a=np.where(valid,a,-32768).astype('float32')
    dst=gdal.GetDriverByName('GTiff').Create(str(out),2500,2500,1,gdal.GDT_Float32,options=['TILED=YES','COMPRESS=DEFLATE','PREDICTOR=3']);dst.SetGeoTransform(d.GetGeoTransform());dst.SetProjection(wkt);dst.GetRasterBand(1).SetNoDataValue(-32768);dst.GetRasterBand(1).WriteArray(a);dst=None;d=None
    record.write_text(json.dumps({'scene':name,'valid_pixels':int(valid.sum()),'matching_usable_pixels':int((valid&(a>.0015)&(a<.2)).sum()),'camera':'initial ISIS camera, before new bundle'},indent=2))
if __name__=='__main__':
    if len(sys.argv)>1:worker(sys.argv[1])
    else:
        (O/'matching_orthos').mkdir(exist_ok=True)
        wkt=gdal.Open(str(R/'outputs/NAC_ShadowCam_auto_BA/NAC_reference_10m.tif')).GetProjection();template=W/'matching_grid_4m.cub'
        if not template.exists():
            d=gdal.GetDriverByName('ISIS3').Create(str(template),2500,2500,1,gdal.GDT_Float32);d.SetProjection(wkt);d.SetGeoTransform((19500.,4.,0.,-16000.,0.,-4.));d=None
            with template.open('r+b') as f:
                label=f.read(65536)
                if b'Moon_2000' in label:f.seek(label.index(b'Moon_2000'));f.write(b'MOON     ')
        names=[p.stem for p in sorted((O/'initial_cubs').glob('*.cub')) if p.stem!='M056649892SC']
        with ThreadPoolExecutor(max_workers=4) as ex:
            jobs={ex.submit(subprocess.run,[sys.executable,str(Path(__file__).resolve()),name],env=env,check=True,
                           stdout=(O/'matching_orthos'/(name+'_worker.log')).open('w'),stderr=subprocess.STDOUT):name for name in names}
            for future in as_completed(jobs):
                name=jobs[future]
                try:future.result();print('Matching ortho ready',name,flush=True)
                except Exception as error:print('FAILED',name,str(error),flush=True)
