#!/usr/bin/env bash
set -euo pipefail
export ISISROOT=${LUNAR_ISIS_ROOT:?Run through run.py}
export ISISDATA=${LUNAR_ISIS_DATA:?Run through run.py}
export PATH="$ISISROOT/bin:$PATH"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
example_root="${LUNAR_WORKSPACE:?Run through run.py}/outputs/NAC_ShadowCam_auto_BA"
old_root="${LUNAR_SEED_CAMERA_PROJECT:?Run through run.py}"
mode="$1"
case "$mode" in
  baseline) input="$example_root/internal_input" ;;
  nac) input="$example_root/nac_input" ;;
  *) echo '用法：bash solve.sh baseline|nac' >&2; exit 2 ;;
esac
mkdir -p "$example_root/$mode"
if [[ ! -f "$input.net" || "$input.pvl" -nt "$input.net" ]]; then
  cnetpvl2bin from="$input.pvl" to="$input.net" > "$example_root/$mode/convert.log" 2>&1
fi
jigsaw \
  fromlist="$old_root/outputs/ShadowCam_full23_jigsaw/adjusted_fullframe_cubes.lis" \
  cnet="$input.net" onet="$example_root/$mode/solved.net" \
  control_point_coordinate_type_bundle=latitudinal \
  control_point_coordinate_type_reports=latitudinal \
  camsolve=angles twist=yes overexisting=yes spsolve=none \
  camera_angles_sigma=0.05 \
  radius=yes point_latitude_sigma=1000 point_longitude_sigma=1000 point_radius_sigma=20 \
  update=no outlier_rejection=no errorpropagation=no \
  maxits=50 sigma0=1e-6 \
  bundleout_txt=yes imagescsv=yes output_csv=yes residuals_csv=yes outadjustmenth5=yes \
  file_prefix="$example_root/$mode/run_" \
  -log="$example_root/$mode/run.pvl" \
  > "$example_root/$mode/console.log" 2>&1
