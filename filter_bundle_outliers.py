from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import csv,re,json
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement'
rows=list(csv.reader((O/'trial0/run__residuals.csv').open()))[3:]
bad=set()
for r in rows:
    if len(r)<10 or not r[0].startswith('SUPP_TIE'):continue
    if float(r[9])>1.5:bad.add((r[0],r[2]))
text=(O/'combined_input.pvl').read_text();blocks=re.findall(r'(?ms)^  Object = ControlPoint\n.*?^  End_Object',text)
changed=0;ignored_points=0
for block in blocks:
    pid=re.search(r'^    PointId\s*=\s*(\S+)',block,re.M)[1]
    if not pid.startswith('SUPP_TIE'):continue
    edited=block
    for group in re.findall(r'(?ms)^    Group = ControlMeasure\n.*?^    End_Group',block):
        sn=re.search(r'SerialNumber\s*=\s*(\S+)',group)[1]
        if (pid,sn) in bad:
            edited=edited.replace(group,group.replace('    End_Group','      Ignore = True\n    End_Group'));changed+=1
    valid=[g for g in re.findall(r'(?ms)^    Group = ControlMeasure\n.*?^    End_Group',edited) if 'Ignore = True' not in g]
    if len(valid)<2:
        edited=edited.replace('  Object = ControlPoint\n','  Object = ControlPoint\n    Ignore = True\n',1);ignored_points+=1
    text=text.replace(block,edited)
(O/'filtered_input.pvl').write_text(text)
(O/'filter_summary.json').write_text(json.dumps({'threshold_native_vector_px':1.5,'new_measures_ignored':changed,'new_points_ignored':ignored_points,'old_network_points_modified':0},indent=2))
print('Ignored new measures',changed,'new points',ignored_points)
