from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,subprocess,json,re,hashlib,datetime,urllib.request,urllib.parse,xml.etree.ElementTree as ET
R=Path(str(PATHS.workspace))
INPUT=Path(str(PATHS.raw_cubes))
OUT=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement';DATA=Path(str(PATHS.isis_data / 'kplo/kernels'))
ENV=os.environ.copy();ENV.update(ISISROOT=str(PATHS.isis_root),ISISDATA=str(PATHS.isis_data),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1');ENV['PATH']=ENV['ISISROOT']+'/bin:'+ENV['PATH']
S3='https://asc-isisdata.s3.us-west-2.amazonaws.com/'
def get(url):
    with urllib.request.urlopen(url,timeout=45) as response:return response.read()
def fetch_kernel(key):
    dest=DATA/key.split('/kernels/',1)[1]
    if not dest.exists():
        dest.parent.mkdir(exist_ok=True,parents=True);tmp=dest.with_suffix(dest.suffix+'.download')
        for attempt in range(4):
            result=subprocess.run(['curl','-fL','--retry','3','--retry-all-errors','--continue-at','-','--connect-timeout','20','--max-time','180',S3+key,'-o',str(tmp)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if result.returncode==0:tmp.replace(dest);break
        assert dest.exists(),f'Kernel download failed: {key}'
    return str(dest)
def kernel_keys(kind,month):
    prefix=f'usgs_data/kplo/kernels/{kind}/'+('kplo_sc_' if kind=='ck' else 'kplo_d_')+month
    root=ET.fromstring(get(S3+'?'+urllib.parse.urlencode({'list-type':'2','prefix':prefix})))
    keys=[e.text for e in root.iter() if e.tag.split('}')[-1]=='Key']
    assert keys,(kind,month)
    return keys
def scene(src):
    n=src.stem;record=OUT/'preprocessing'/(n+'.json')
    if record.exists() and json.loads(record.read_text()).get('status')=='ready':return json.loads(record.read_text())
    label=R/'outputs/NAC_ShadowCam_official_candidates'/(n+'_official_label.xml')
    root=ET.fromstring(label.read_text());md5=next(e.text for e in root.iter() if e.tag.split('}')[-1]=='md5_checksum')
    digest=hashlib.md5()
    with src.open('rb') as f:
        for b in iter(lambda:f.read(16*1024**2),b''):digest.update(b)
    assert digest.hexdigest()==md5,(n,'source MD5 mismatch')
    t=src.open('rb').read(65536).decode('ascii','ignore')
    start=re.search(r'^\s*StartTime\s*=\s*(\S+)',t,re.M)[1].strip('"')
    day=start[:10].replace('-','')
    paths={}
    for kind,ext in [('ck','.bc'),('spk','.bsp')]:
        keys=kernel_keys(kind,day[:6]);candidates=[]
        for k in keys:
            m=re.search(r'_(\d{8})_(\d{8})_v(\d+)'+re.escape(ext)+'$',k)
            if m and m[1]<=day<m[2]:candidates.append((int(m[3]),m[1],k))
        assert candidates,(n,kind,'no covering kernel filename')
        candidates.sort(reverse=True);paths[kind]=fetch_kernel(candidates[0][2])
    cube=OUT/'initial_cubs'/src.name
    if cube.exists():cube.unlink()
    with (OUT/'preprocessing'/(n+'_mask.log')).open('w') as f:
        subprocess.run(['mask',f'from={src}',f'to={cube}+Tile','minimum=0','preserve=inside','spixels=all',f'-log={OUT/"preprocessing"/(n+"_mask.pvl")}'],env=ENV,check=True,stdout=f,stderr=f)
    base=Path(str(PATHS.isis_data / 'base/kernels'))
    args=['spiceinit',f'from={cube}','web=no','shape=user','model=' + str(PATHS.isis_data / 'base/dems/ldem_128ppd_Mar2011_clon180_radius_pad.cub'),
          f'ck={paths["ck"]}',f'spk={paths["spk"]}',f'tspk=({DATA/"tspk/moon_pa_de421_1900-2050.bpc"},{DATA/"tspk/de430.bsp"})',
          f'pck=({DATA/"pck/pck00010.tpc"},{DATA/"pck/moon_080317.tf"},{DATA/"pck/moon_assoc_me.tf"})',
          f'fk={DATA/"fk/kplo_v06.tf"}',f'ik={DATA/"ik/kplo_shadowcam_v00.ti"}',f'sclk={DATA/"sclk/kplo_sclkscet_v939.tsc"}',f'iak={DATA/"iak/kplo_instrumentAddendum_v02.ti"}',f'-log={OUT/"preprocessing"/(n+"_spice.pvl")}']
    with (OUT/'preprocessing'/(n+'_spice.log')).open('w') as f:subprocess.run(args,env=ENV,check=True,stdout=f,stderr=f)
    info=dict(scene=n,input=str(src),cube=str(cube),source_md5=md5,checksum_passed=True,start_time=start,calibration='Official calibrated SC.cub; no repeat radiometric calibration',invalid_pixel_policy='Negative and special invalid pixels masked to ISIS NULL; saturated pixels retained in science CUB and separately excluded from matching/mosaic',kernels=paths,status='ready')
    record.write_text(json.dumps(info,ensure_ascii=False,indent=2));return info
if __name__=='__main__':
    for p in [OUT/'initial_cubs',OUT/'preprocessing',W]:p.mkdir(parents=True,exist_ok=True)
    sources=sorted(INPUT.glob('*.cub'));assert len(sources)==PATHS.profile_input_scenes
    done=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as ex:
        jobs={ex.submit(scene,p):p for p in sources}
        for future in as_completed(jobs):
            n=jobs[future].stem
            try:done.append(future.result());print('Prepared',n,flush=True)
            except Exception as e:errors.append({'scene':n,'error':str(e)});print('FAILED',n,str(e),flush=True)
    (OUT/'preprocessing_summary.json').write_text(json.dumps({'ready':done,'errors':errors},ensure_ascii=False,indent=2))
    if errors:raise RuntimeError(errors)
