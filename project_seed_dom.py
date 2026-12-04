"""Apply the existing 23-scene bundle solution and generate aligned native 2 m DOMs."""
from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,sys,subprocess,json,time,hashlib
import numpy as np
from osgeo import gdal,osr
ROOT=Path(str(PATHS.workspace))
BASE=ROOT/'outputs/NAC_ShadowCam_auto_BA'
OUT=ROOT/'outputs/NAC_ShadowCam_23scene_2m'
WORK=ROOT/'work/nac_23scene_2m'
OLD=Path(str(PATHS.seed_camera_project / 'outputs/ShadowCam_full23_jigsaw'))
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
ENV['PATH']=ENV['ISISROOT']+'/bin:'+ENV['PATH']
osr.SetPROJSearchPaths([str(PATHS.proj_data)])
gdal.UseExceptions()
GT=(19500.,2.,0.,-16000.,0.,-2.)
H5=BASE/'nac/run__adjustment_out.h5'
def execute(args,log):
    with log.open('w') as f:subprocess.run(args,env=ENV,check=True,stdout=f,stderr=f)
def worker(name):
    work=WORK/name;work.mkdir(exist_ok=True)
    product=OUT/'DOMs'/f'{name}_NAC_adjusted_DOM_2m.tif'
    record=OUT/'logs'/f'{name}.json'
    if product.exists() and record.exists():return json.loads(record.read_text())
    original=gdal.Open(str(Path(str(PATHS.seed_doms))/(name+'_jigsaw_LOLA_10m.tif')))
    a=original.ReadAsArray();valid=np.isfinite(a)&(np.abs(a)<1e30)&(a!=-32768)
    yy,xx=np.where(valid)
    bounds=[max(0,int(xx.min())*5-100),max(0,int(yy.min())*5-100),min(5000,(int(xx.max())+1)*5+100),min(5000,(int(yy.max())+1)*5+100)]
    wkt=gdal.Open(str(BASE/'NAC_reference_10m.tif')).GetProjection()
    started=time.monotonic()
    for attempt in range(2):
        x0,y0,x1,y1=bounds;nx=x1-x0;ny=y1-y0
        template=work/'grid.cub';mapped=work/'projected.cub'
        if template.exists():template.unlink()
        if mapped.exists():mapped.unlink()
        d=gdal.GetDriverByName('ISIS3').Create(str(template),nx,ny,1,gdal.GDT_Float32)
        local_gt=(GT[0]+2*x0,2.,0.,GT[3]-2*y0,0.,-2.)
        d.SetGeoTransform(local_gt);d.SetProjection(wkt);d=None
        with template.open('r+b') as f:
            label=f.read(65536)
            if b'Moon_2000' in label:f.seek(label.index(b'Moon_2000'));f.write(b'MOON     ')
        execute(['cam2map',f'from={OUT/"adjusted_cubs"/(name+".cub")}',f'to={mapped}+Tile',f'map={template}',
                 'matchmap=true','warpalgorithm=reversepatch','patchsize=8','interp=bilinear',
                 f'-log={OUT/"logs"/(name+"_cam2map.pvl")}'],OUT/'logs'/(name+'_cam2map.log'))
        d=gdal.Open(str(mapped));assert d.GetGeoTransform()==local_gt
        values=d.ReadAsArray();ok=np.isfinite(values)&(np.abs(values)<1e30)
        touches=(x0>0 and ok[:,:5].any()) or (x1<5000 and ok[:,-5:].any()) or (y0>0 and ok[:5,:].any()) or (y1<5000 and ok[-5:,:].any())
        if touches and attempt==0:
            d=None;bounds=[0,0,5000,5000];continue
        assert not touches,'Unexpected footprint truncation'
        break
    result=np.full((5000,5000),-32768,dtype='float32')
    result[y0:y1,x0:x1]=np.where(ok,values,-32768)
    dest=gdal.GetDriverByName('GTiff').Create(str(product),5000,5000,1,gdal.GDT_Float32,options=['TILED=YES','COMPRESS=DEFLATE','PREDICTOR=3'])
    dest.SetGeoTransform(GT);dest.SetProjection(wkt)
    dest.GetRasterBand(1).SetNoDataValue(-32768);dest.GetRasterBand(1).WriteArray(result)
    dest.SetMetadata({'SOURCE_CUBE':str(OUT/'adjusted_cubs'/(name+'.cub')),'CAMERA_ADJUSTMENT':str(H5),
                      'GRID':'2 m pixels, 10 km study area; not a claim of absolute accuracy',
                      'DEM':'Existing ISIS LOLA radius shape model; no new DEM reconstruction',
                      'RESAMPLING':'cam2map reversepatch, patchsize=8, bilinear, original camera CUB',
                      'REFERENCE_STATUS':'NAC candidate CRS; original product metadata not independently verified'})
    dest=None;d=None
    info=dict(scene=name,file=str(product),valid_pixels=int(ok.sum()),window=bounds,edge_check_passed=True,
              seconds=round(time.monotonic()-started,2),reused=False)
    record.write_text(json.dumps(info,indent=2))
    return info
def main():
    for d in [OUT/'DOMs',OUT/'adjusted_cubs',OUT/'logs',WORK]:d.mkdir(parents=True,exist_ok=True)
    sources=[Path(p) for p in (OLD/'adjusted_fullframe_cubes.lis').read_text().splitlines()]
    assert len(sources)==23 and H5.exists()
    digest=hashlib.sha256(H5.read_bytes()).hexdigest()
    manifest=OUT/'camera_solution.json'
    if manifest.exists():assert json.loads(manifest.read_text())['sha256']==digest
    else:
        for src in sources:
            subprocess.run(['cp','--reflink=auto',str(src),str(OUT/'adjusted_cubs'/src.name)],check=True)
        lis=OUT/'all23_adjusted_work_copies.lis';lis.write_text(''.join(str(OUT/'adjusted_cubs'/src.name)+'\n' for src in sources))
        execute(['jigsaw',f'fromlist={lis}',f'adjustment_input={H5}',f'-log={OUT/"apply_cameras.pvl"}'],OUT/'apply_cameras.log')
        manifest.write_text(json.dumps(dict(source_h5=str(H5),sha256=digest,scenes=[p.stem for p in sources],update='Applied saved absolute camera tables to new work copies'),indent=2))
    for name in ['M046499489SC','M046654413SC']:
        dest=OUT/'DOMs'/f'{name}_NAC_adjusted_DOM_2m.tif';record=OUT/'logs'/f'{name}.json'
        if not record.exists():
            src=BASE/'DOM_2m'/dest.name
            assert src.exists()
            subprocess.run(['cp','--reflink=auto',str(src),str(dest)],check=True)
            d=gdal.Open(str(dest));a=d.ReadAsArray();v=np.isfinite(a)&(a!=-32768)
            record.write_text(json.dumps(dict(scene=name,file=str(dest),valid_pixels=int(v.sum()),window=[0,0,5000,5000],edge_check_passed=True,reused=True),indent=2))
    names=[p.stem for p in sources if not (OUT/'logs'/(p.stem+'.json')).exists()]
    priority={'M046696674SC':0,'M046682587SC':1,'M046668500SC':2}
    names.sort(key=lambda n:(priority.get(n,3),n))
    print('Camera tables applied. Already complete:',23-len(names),'remaining:',len(names),flush=True)
    failed=[]
    with ThreadPoolExecutor(max_workers=PATHS.projection_workers) as ex:
        futures={ex.submit(execute,[sys.executable,str(Path(__file__).resolve()),'--worker',n],OUT/'logs'/(n+'_worker.log')):n for n in names}
        for future in as_completed(futures):
            name=futures[future]
            try:future.result();print('Completed',name,'total',len(list((OUT/'logs').glob('M*.json'))),'/23',flush=True)
            except Exception as error:failed.append(name);print('FAILED',name,str(error),flush=True)
    if failed:raise RuntimeError('Failed scenes: '+','.join(failed))
    records=[json.loads((OUT/'logs'/(p.stem+'.json')).read_text()) for p in sources]
    for r in records:
        d=gdal.Open(r['file']);assert d.GetGeoTransform()==GT and (d.RasterXSize,d.RasterYSize)==(5000,5000)
        assert r['valid_pixels']>10000
    (OUT/'scene_products.json').write_text(json.dumps(records,indent=2))
    print('All 23 native camera 2 m DOMs verified.',flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:
        r=worker(sys.argv[2]);print(json.dumps(r),flush=True)
    else:main()
