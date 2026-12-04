from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,sys,subprocess,json,time,urllib.request,hashlib
import numpy as np
from osgeo import gdal
R=Path(str(PATHS.workspace))
O=R/'outputs/NAC_ShadowCam_official_candidates';W=R/'work/official_rim_search'
gdal.UseExceptions()
for k,v in {'GDAL_DISABLE_READDIR_ON_OPEN':'EMPTY_DIR','GDAL_HTTP_TIMEOUT':'25','GDAL_HTTP_CONNECTTIMEOUT':'15','GDAL_HTTP_MAX_RETRY':'1','CPL_VSIL_CURL_ALLOWED_EXTENSIONS':'.tif','GDAL_PAM_ENABLED':'NO','GDAL_HTTP_MULTIRANGE':'YES'}.items():gdal.SetConfigOption(k,v)
rows=json.loads((O/'initial_candidates.json').read_text())
def worker(n):
    row=next(a for a in rows if a['scene']==n);target=O/(n+'_official_crop_10m.tif');record=O/(n+'_retrieval.json')
    if target.exists() and record.exists():return
    info={'scene':n,'date':row['date'],'source_url':row['preview_raw_url'],'status':'failed'}
    try:
        start=time.monotonic()
        d=gdal.Open('/vsicurl/'+row['preview_raw_url'])
        assert d is not None
        info.update(source_size=[d.RasterXSize,d.RasterYSize],source_geotransform=d.GetGeoTransform(),source_projection=d.GetProjection(),source_data_type=gdal.GetDataTypeName(d.GetRasterBand(1).DataType),source_overviews=d.GetRasterBand(1).GetOverviewCount())
        ref=gdal.Open(str(R/'outputs/NAC_ShadowCam_auto_BA/DOM_2m/NAC_reference_2m.tif'))
        wkt=ref.GetProjection()
        result=gdal.Warp(str(target),d,format='GTiff',outputBounds=(19500,-26000,29500,-16000),width=1000,height=1000,dstSRS=wkt,
                         dstNodata=-32768,resampleAlg='average',creationOptions=['TILED=YES','COMPRESS=DEFLATE'])
        result.SetMetadataItem('STATUS','Official remotely sampled map COG; 10 m candidate screening, not current bundle-adjusted DOM')
        result.SetMetadataItem('SOURCE_URL',row['preview_raw_url']);result=None;d=None
        data=gdal.Open(str(target)).ReadAsArray();valid=np.isfinite(data)&(data!=-32768)&(np.abs(data)<1e30)
        assert valid.mean()>.05,valid.mean()
        label=O/(n+'_official_label.xml')
        with urllib.request.urlopen(row['label_url'],timeout=25) as response:body=response.read(1_000_001)
        assert len(body)<1_000_001 and b'<Product_Observational' in body
        label.write_bytes(body)
        info.update(status='ok',valid_fraction=float(valid.mean()),seconds=round(time.monotonic()-start,1),label_url=row['label_url'],label_sha256=hashlib.sha256(body).hexdigest())
    except Exception as error:
        info['error']=str(error)
        if target.exists() and not info.get('valid_fraction'):target.unlink()
    record.write_text(json.dumps(info,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in info.items() if k not in ['source_projection']},ensure_ascii=False),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:worker(sys.argv[1])
    else:
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures={executor.submit(subprocess.run,[sys.executable,str(Path(__file__).resolve()),a['scene']],check=True,
                stdout=(W/(a['scene']+'.log')).open('w'),stderr=subprocess.STDOUT):a['scene'] for a in rows}
            for f in as_completed(futures):
                n=futures[f]
                try:f.result();print('Retrieved',n,flush=True)
                except Exception as error:print('FAILED',n,error,flush=True)
