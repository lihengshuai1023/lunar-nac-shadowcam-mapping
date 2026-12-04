from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,sys,subprocess,json,time
import numpy as np
from osgeo import gdal,osr
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement';B=R/'outputs/NAC_ShadowCam_23scene_2m'
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1');ENV['PATH']=ENV['ISISROOT']+'/bin:'+ENV['PATH']
gdal.UseExceptions();osr.SetPROJSearchPaths([str(PATHS.proj_data)]);GT=(19500.,2.,0.,-16000.,0.,-2.)
def worker(n):
    target=O/'DOMs_2m'/(n+'_joint_NAC_DOM_2m.tif');record=O/'projection_logs'/(n+'.json')
    if target.exists() and record.exists():return
    src=B/'DOMs'/(n+'_NAC_adjusted_DOM_2m.tif') if n.startswith('M046') else O/'matching_orthos'/(n+'_4m.tif')
    d=gdal.Open(str(src));a=d.ReadAsArray(buf_xsize=1000,buf_ysize=1000,resample_alg=gdal.GRIORA_Average);valid=np.isfinite(a)&(a!=-32768)&(abs(a)<1e30)
    yy,xx=np.where(valid);bounds=[max(0,int(xx.min())*5-100),max(0,int(yy.min())*5-100),min(5000,(int(xx.max())+1)*5+100),min(5000,(int(yy.max())+1)*5+100)]
    wkt=d.GetProjection();d=None
    scene=W/'final_projection'/n;scene.mkdir(parents=True,exist_ok=True);start=time.monotonic()
    for attempt in range(2):
        x0,y0,x1,y1=bounds;template=scene/'grid.cub';mapped=scene/'mapped.cub'
        for p in [template,mapped]:
            if p.exists():p.unlink()
        gt=(19500+2*x0,2.,0.,-16000-2*y0,0.,-2.)
        d=gdal.GetDriverByName('ISIS3').Create(str(template),x1-x0,y1-y0,1,gdal.GDT_Float32);d.SetProjection(wkt);d.SetGeoTransform(gt);d=None
        with template.open('r+b') as f:
            label=f.read(65536)
            if b'Moon_2000' in label:f.seek(label.index(b'Moon_2000'));f.write(b'MOON     ')
        with (O/'projection_logs'/(n+'_cam2map.log')).open('w') as f:
            subprocess.run(['cam2map',f'from={O/"working_cubs"/(n+".cub")}',f'to={mapped}+Tile',f'map={template}','matchmap=true','warpalgorithm=reversepatch','patchsize=8','interp=bilinear',f'-log={O/"projection_logs"/(n+"_cam2map.pvl")}'],env=ENV,check=True,stdout=f,stderr=f)
        d=gdal.Open(str(mapped));assert d.GetGeoTransform()==gt
        a=d.ReadAsArray();ok=np.isfinite(a)&(abs(a)<1e30)
        touch=(x0>0 and ok[:,:5].any()) or (x1<5000 and ok[:,-5:].any()) or (y0>0 and ok[:5,:].any()) or (y1<5000 and ok[-5:,:].any())
        d=None
        if touch and attempt==0:bounds=[0,0,5000,5000];continue
        assert not touch;break
    values=np.full((5000,5000),-32768,dtype='float32');values[y0:y1,x0:x1]=np.where(ok,a,-32768)
    out=gdal.GetDriverByName('GTiff').Create(str(target),5000,5000,1,gdal.GDT_Float32,options=['TILED=YES','COMPRESS=DEFLATE','PREDICTOR=3'])
    out.SetGeoTransform(GT);out.SetProjection(wkt);out.GetRasterBand(1).SetNoDataValue(-32768);out.GetRasterBand(1).WriteArray(values)
    out.SetMetadata({'SOURCE_CUBE':str(O/'working_cubs'/(n+'.cub')),'BUNDLE_SOLUTION':str(O/'trial1/run__adjustment_out.h5'),'DEM':'Existing ISIS LOLA radius shape model; unchanged','RESAMPLING':'Native camera CUB, cam2map reversepatch 8, bilinear','NOTE':'2 m pixel spacing does not certify 2 m geolocation accuracy; NAC candidate CRS'})
    out=None
    info=dict(scene=n,file=str(target),valid_pixels=int(ok.sum()),window=bounds,edge_check_passed=True,seconds=round(time.monotonic()-start,1),new_scene=not n.startswith('M046'))
    record.write_text(json.dumps(info,indent=2))
if __name__=='__main__':
    if len(sys.argv)>1:worker(sys.argv[1])
    else:
        assert (O/'accepted_solution.json').exists()
        for p in [O/'DOMs_2m',O/'projection_logs',W/'final_projection']:p.mkdir(exist_ok=True,parents=True)
        names=json.loads((O/'working_cubs_initialized.json').read_text())['scenes']
        priority=['M023623631SC','M056296395SC','M018950694SC','M065861670SC','M034935182SC','M060955242SC','M016603040SC']
        names.sort(key=lambda n:(priority.index(n) if n in priority else 10,n))
        errors=[]
        with ThreadPoolExecutor(max_workers=PATHS.projection_workers) as ex:
            jobs={ex.submit(subprocess.run,[sys.executable,str(Path(__file__).resolve()),n],env=ENV,check=True,stdout=(O/'projection_logs'/(n+'_worker.log')).open('w'),stderr=subprocess.STDOUT):n for n in names}
            for future in as_completed(jobs):
                n=jobs[future]
                try:future.result();print('Final 2 m DOM ready',n,len(list((O/'projection_logs').glob('M*.json'))),'/',len(names),flush=True)
                except Exception as error:errors.append(n);print('FAILED',n,str(error),flush=True)
        assert not errors,errors
        products=[json.loads((O/'projection_logs'/(n+'.json')).read_text()) for n in names]
        for p in products:
            d=gdal.Open(p['file']);assert d.GetGeoTransform()==GT and (d.RasterXSize,d.RasterYSize)==(5000,5000)
        (O/'scene_products.json').write_text(json.dumps(products,indent=2));print('All final DOMs verified.',flush=True)
