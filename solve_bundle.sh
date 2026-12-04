#!/usr/bin/env bash
set -euo pipefail
export ISISROOT=${LUNAR_ISIS_ROOT:?Run through run.py} ISISDATA=${LUNAR_ISIS_DATA:?Run through run.py}
export PATH="$ISISROOT/bin:$PATH"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
root="${LUNAR_WORKSPACE:?Run through run.py}/outputs/NAC_ShadowCam_supplement"
input="${1:-$root/combined_input}"
name="${2:-trial0}"
mkdir -p "$root/$name"
if [[ ! -f "$input.net" || "$input.pvl" -nt "$input.net" ]]; then
 cnetpvl2bin from="$input.pvl" to="$input.net" > "$root/$name/convert.log" 2>&1
fi
jigsaw fromlist="$root/all_images.lis" cnet="$input.net" onet="$root/$name/solved.net" \
 control_point_coordinate_type_bundle=latitudinal control_point_coordinate_type_reports=latitudinal \
 camsolve=angles twist=yes overexisting=yes spsolve=none camera_angles_sigma=0.05 \
 radius=yes point_latitude_sigma=1000 point_longitude_sigma=1000 point_radius_sigma=20 \
 update=no outlier_rejection=no errorpropagation=no maxits=50 sigma0=1e-6 \
 bundleout_txt=yes imagescsv=yes output_csv=yes residuals_csv=yes outadjustmenth5=yes \
 file_prefix="$root/$name/run_" -log="$root/$name/run.pvl" > "$root/$name/console.log" 2>&1
