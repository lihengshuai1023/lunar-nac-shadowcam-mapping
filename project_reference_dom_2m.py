"""Generate the NAC reference and the two camera-adjusted reference DOMs at 2 m."""
from pathlib import Path
import json
import os
import subprocess
import numpy as np
from osgeo import gdal, osr
from project_config import get_paths

paths = get_paths()
root = paths.workspace
output = root / "outputs/NAC_ShadowCam_auto_BA/DOM_2m"
output.mkdir(parents=True, exist_ok=True)
gdal.UseExceptions()
osr.SetPROJSearchPaths([str(paths.proj_data)])
reference = gdal.Open(str(root / "outputs/NAC_ShadowCam_auto_BA/NAC_reference_10m.tif"))
wkt = reference.GetProjection()
gt = (19500.0, 2.0, 0.0, -16000.0, 0.0, -2.0)
nac = gdal.Open(str(paths.nac_dom))
if nac.GetGeoTransform() != (19500.0, 1.0, 0.0, -16000.0, 0.0, -1.0):
    raise ValueError("This reference case expects the documented 10 km NAC 1 m grid.")
dest = gdal.Translate(
    str(output / "NAC_reference_2m.tif"), nac, width=5000, height=5000,
    outputSRS=wkt, resampleAlg="average",
    creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3"])
dest = None
nac = None
template = output / "grid_2m.cub"
dataset = gdal.GetDriverByName("ISIS3").Create(str(template), 5000, 5000, 1, gdal.GDT_Float32)
dataset.SetGeoTransform(gt)
dataset.SetProjection(wkt)
dataset = None
with template.open("r+b") as stream:
    label = stream.read(65536)
    if b"Moon_2000" in label:
        stream.seek(label.index(b"Moon_2000"))
        stream.write(b"MOON     ")
env = os.environ.copy()
env.update(ISISROOT=str(paths.isis_root), ISISDATA=str(paths.isis_data))
env["PATH"] = str(paths.isis_root / "bin") + os.pathsep + env.get("PATH", "")
products = []
for name in ["M046499489SC", "M046654413SC"]:
    cube = root / "outputs/NAC_ShadowCam_auto_BA/adjusted_cubs" / (name + ".cub")
    if not cube.exists():
        raise FileNotFoundError(f"Run reference-project-two first: {cube}")
    mapped = output / (name + "_2m.cub")
    with (output / (name + "_cam2map.log")).open("w") as log:
        subprocess.run([
            "cam2map", "from=" + str(cube), "to=" + str(mapped) + "+Tile",
            "map=" + str(template), "matchmap=true", "warpalgorithm=reversepatch",
            "patchsize=8", "interp=bilinear",
        ], env=env, check=True, stdout=log, stderr=log)
    d = gdal.Open(str(mapped))
    values = d.ReadAsArray()
    values = np.where(np.isfinite(values) & (np.abs(values) < 1e30), values, -32768).astype("float32")
    target = output / (name + "_NAC_adjusted_DOM_2m.tif")
    out = gdal.GetDriverByName("GTiff").Create(
        str(target), 5000, 5000, 1, gdal.GDT_Float32,
        options=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3"])
    out.SetGeoTransform(gt)
    out.SetProjection(wkt)
    out.GetRasterBand(1).SetNoDataValue(-32768)
    out.GetRasterBand(1).WriteArray(values)
    out = None
    d = None
    products.append(str(target))
    print("Created", target, flush=True)
(output / "reference_2m_products.json").write_text(json.dumps(products, indent=2))
