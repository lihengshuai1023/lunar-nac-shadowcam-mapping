from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import csv,json,datetime
import numpy as np
from osgeo import gdal,ogr,osr
R=Path(str(PATHS.workspace));W=R/'work/rim_coverage';O=R/'outputs/NAC_ShadowCam_rim_coverage'
gdal.UseExceptions();ogr.UseExceptions()
catalog=W/'official_shadowcam_observations.csv'
if not catalog.exists():catalog=Path(str(PATHS.catalog))
d=gdal.Open(str(O/'rim_check_mask_2m.tif'));rim=d.ReadAsArray()>0
count=gdal.Open(str(R/'outputs/NAC_ShadowCam_23scene_2m/valid_ShadowCam_scene_count_2m.tif')).ReadAsArray()
missing=rim&(count==0)
def polygon(mask):
    mem=gdal.GetDriverByName('MEM').Create('',5000,5000,1,gdal.GDT_Byte);mem.SetGeoTransform(d.GetGeoTransform());mem.SetProjection(d.GetProjection());mem.GetRasterBand(1).WriteArray(mask.astype('uint8'))
    vec=ogr.GetDriverByName('Memory').CreateDataSource('');ly=vec.CreateLayer('mask',geom_type=ogr.wkbPolygon);ly.CreateField(ogr.FieldDefn('value',ogr.OFTInteger))
    gdal.Polygonize(mem.GetRasterBand(1),mem.GetRasterBand(1),ly,0,[])
    multi=ogr.Geometry(ogr.wkbMultiPolygon)
    for feature in ly:
        if feature['value']==1:multi.AddGeometry(feature.GetGeometryRef())
    return multi.UnionCascaded()
ring=polygon(rim);gap=polygon(missing)
local={Path(s).stem for s in (W/'local_cubes.txt').read_text().splitlines()}
current={x['scene'] for x in json.loads((R/'outputs/NAC_ShadowCam_23scene_2m/scene_products.json').read_text())}
rank=[]
for row in csv.DictReader(catalog.open(encoding='utf-8-sig')):
    geom=ogr.CreateGeometryFromWkt(row['wkt'])
    if not geom.IsValid():geom=geom.MakeValid()
    if not geom.Intersects(gap):continue
    overlap=geom.Intersection(gap).GetArea()
    if overlap<1000:continue
    n=row['image_name']+'C';day=datetime.date.fromisoformat(row['start_time'][:10]);base=f'https://pds.shadowcam.im-ldi.com/observation/{day.year}/{day.strftime("%j")}/{row["image_name"]}/'
    rank.append(dict(scene=n,date=row['start_time'],dqi=row['dqi'],missing_rim_geometric_percent=100*overlap/gap.GetArea(),whole_rim_geometric_percent=100*geom.Intersection(ring).GetArea()/ring.GetArea(),
                     emission_deg=float(row['emission_angle']),incidence_deg=float(row['incidence_angle']),subsolar_longitude_deg=float(row['sub_solar_longitude']),pixel_m=float(row['scaled_pixel_width']),
                     available_local=n in local,in_current23=n in current,product_page=row['url'],preview_raw_url=base+row['image_name']+'_map_raw.tif',preview_stretched_url=base+row['image_name']+'_map_stretched.tif',cal_url=base+n+'.cub',label_url=base+n+'.xml'))
rank.sort(key=lambda r:(r['dqi']!='0',-round(r['missing_rim_geometric_percent'],2),-round(r['whole_rim_geometric_percent'],2),r['emission_deg']))
with (O/'official_catalog_rim_candidates.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rank[0]));writer.writeheader();writer.writerows(rank)
(O/'official_catalog_rim_candidates.json').write_text(json.dumps(rank,ensure_ascii=False,indent=2))
# Select several low-emission full-cover candidates from distinct solar directions.
selected=[];bins=set()
for r in rank:
    if r['in_current23'] or r['dqi']!='0' or r['missing_rim_geometric_percent']<95 or r['whole_rim_geometric_percent']<90 or r['emission_deg']>25:continue
    b=int(r['subsolar_longitude_deg']//45)
    if b in bins:continue
    bins.add(b);selected.append(r)
    if len(selected)>=6:break
(O/'selected_catalog_candidates.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2))
print('Catalogue candidates intersecting approximate rim gaps:',len(rank))
print(json.dumps(selected,ensure_ascii=False,indent=2))
print('Gap area km2',gap.GetArea()/1e6,'ring area km2',ring.GetArea()/1e6)
geo=ogr.GetDriverByName('GeoJSON').CreateDataSource(str(O/'rim_check_regions.geojson'));sr=osr.SpatialReference();sr.ImportFromWkt(d.GetProjection());ly=geo.CreateLayer('rim_regions',sr,ogr.wkbMultiPolygon);ly.CreateField(ogr.FieldDefn('region',ogr.OFTString))
for name,g in [('approximate_rim',ring),('no_usable_current23',gap)]:
    feature=ogr.Feature(ly.GetLayerDefn());feature['region']=name;feature.SetGeometry(g);ly.CreateFeature(feature)
geo=None
