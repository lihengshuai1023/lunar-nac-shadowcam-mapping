from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import subprocess,os,json,sys
import numpy as np,cv2
from osgeo import gdal,osr
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_rim_coverage';W=R/'work/rim_coverage'
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);cv2.setNumThreads(1)
env=os.environ.copy();env.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
env['PATH']=env['ISISROOT']+'/bin:'+env['PATH']
names=['M023602420SC','M023588272SC','M018887025SC','M081154938SC','M083518064SC','M085872975SC','M085879821SC','M091869597SC','M091876436SC']
paths={}
for line in (W/'local_cubes.txt').read_text().splitlines():
    p=Path(line)
    if p.stem in names and p.stem not in paths:paths[p.stem]=p
def worker(name):
    target=O/(name+'_screening_10m.tif');report=O/(name+'_screening.json')
    if target.exists() and report.exists():return
    mapped=W/(name+'_map.cub')
    if mapped.exists():mapped.unlink()
    args=['cam2map',f'from={paths[name]}',f'to={mapped}+Tile',
          'map=' + str(PATHS.seed_camera_project / 'work/full_jigsaw/arcgis/target_10m.cub'),
          'matchmap=true','warpalgorithm=reversepatch','patchsize=8','interp=bilinear',f'-log={W/(name+".pvl")}']
    with (W/(name+'_cam2map.log')).open('w') as f:subprocess.run(args,env=env,check=True,stdout=f,stderr=f)
    d=gdal.Open(str(mapped));a=d.ReadAsArray();physical=np.isfinite(a)&(np.abs(a)<1e30);a=np.where(physical,a,-32768).astype('float32')
    out=gdal.GetDriverByName('GTiff').Create(str(target),1000,1000,1,gdal.GDT_Float32,options=['TILED=YES','COMPRESS=DEFLATE'])
    out.SetGeoTransform(d.GetGeoTransform());out.SetProjection(d.GetProjection());out.GetRasterBand(1).SetNoDataValue(-32768);out.GetRasterBand(1).WriteArray(a);out.SetMetadataItem('STATUS','10 m candidate screening only; original camera geometry, not current NAC bundle');out=None
    mask=gdal.Open(str(O/'rim_check_mask_2m.tif')).ReadAsArray()>0
    cnt=gdal.Open(str(R/'outputs/NAC_ShadowCam_23scene_2m/valid_ShadowCam_scene_count_2m.tif')).ReadAsArray()
    oldmissing=mask&(cnt==0)
    usable=physical&(a>.0015)&(a<.2)&~(cv2.dilate((a>=.2).astype('uint8'),np.ones((5,5),'uint8'))>0)
    v=cv2.resize(usable.astype('uint8'),(5000,5000),interpolation=cv2.INTER_NEAREST)>0
    ph=cv2.resize(physical.astype('uint8'),(5000,5000),interpolation=cv2.INTER_NEAREST)>0
    diag=json.loads((O/'rim_diagnosis.json').read_text())
    info=dict(scene=name,source_cube=str(paths[name]),status='10 m native-camera preliminary screening, not yet tied to current NAC solution',
              physical_rim_cover_percent=float(100*ph[mask].mean()),usable_rim_cover_percent=float(100*v[mask].mean()),
              missing_rim_recovery_percent=float(100*v[oldmissing].mean()),new_rim_area_km2=float((v&oldmissing).sum()*4/1e6),
              point_values=[float(a[p['row']//5,p['col']//5]) for p in diag['points']])
    report.write_text(json.dumps(info,ensure_ascii=False,indent=2));print(json.dumps(info),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:worker(sys.argv[1])
    else:
        with ThreadPoolExecutor(max_workers=3) as ex:
            fut={ex.submit(subprocess.run,[sys.executable,str(Path(__file__).resolve()),n],env=env,check=True,stdout=(W/(n+'_worker.log')).open('w'),stderr=subprocess.STDOUT):n for n in names}
            for f in as_completed(fut):
                n=fut[f]
                try:f.result();print('Screened',n,flush=True)
                except Exception as error:print('FAILED',n,error,flush=True)
