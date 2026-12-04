from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
from osgeo import gdal
import json,subprocess,hashlib,numpy as np
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_seam_revision';I=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/seam_revision'
D=Path(str(PATHS.publish_dir));P=D/'11_边缘影像重选与镶嵌优化_20261122'
assert not P.exists();P.mkdir()
files={'NAC_ShadowCam_30scene_rim_mosaic_2m.tif':'NAC_ShadowCam_30景镶嵌DOM_2m_边缘优化版.tif','mosaic_preview.png':'全图预览.png','before_after_user_detail.png':'本次截图位置_优化前后.png','before_after_original_rim.png':'整段坑缘_优化前后.png','before_after_whole.png':'全区_优化前后.png','dominant_source_2m.tif':'主来源编号_2m.tif','source_index.json':'来源编号对应表.json','donor_weight_2m.tif':'局部替换权重_2m.tif','mosaic_summary.json':'覆盖统计.json','ShadowCam_alpha_2m.tif':'ShadowCam融合权重_2m.tif'}
for src,name in files.items():subprocess.run(['cp','--reflink=auto',str(O/src),str(P/name)],check=True)
for src,name in [('source_montage.jpg','截图位置_各景原始亮度对比.jpg'),('normalized_candidates.jpg','截图位置_新增7景细节对比.jpg')]:
 subprocess.run(['cp',str(W/src),str(P/name)],check=True)
(P/'处理脚本').mkdir()
for s in W.glob('*.py'):subprocess.run(['cp',str(s),str(P/'处理脚本'/s.name)],check=True)
subprocess.run(['cp',str(W/'screenshot_affine.json'),str(P/'处理脚本')],check=True)
new=gdal.Open(str(O/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif'));old=gdal.Open(str(I/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif'))
a=new.ReadAsArray();b=old.ReadAsArray();assert new.GetGeoTransform()==old.GetGeoTransform() and a.shape==(5000,5000) and np.isfinite(a).all()
changed=np.abs(a-b)>.01
stats={'changed_display_gt_0.01_km2':float(changed.sum()*4/1e6),'same_camera_solution':True,'same_DOM_grid':True,'new_imagery':False}
(P/'本轮检查.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2))
text='''边缘源影像重选与镶嵌微调试验（2026-11-22）

主图：NAC_ShadowCam_30景镶嵌DOM_2m_边缘优化版.tif
先看：本次截图位置_优化前后.png、整段坑缘_优化前后.png

问题与本轮处理
上一版采用的“可用像元”是亮度区间/特殊值规则，不是影像细节质量保证。
截图中平滑斑块及条带在单景正射图中也能看到；来源重选未充分避开这些缺陷。
逐景对比发现 M023623631SC 临近数值过曝区仍有宽范围的模糊亮晕，
M018950694SC 同样有过曝邻域问题；M034935182SC、M065861670SC 存在明显线纹/条带。
最终采用连续局部融合，避免前一轮按分数择优切换带来的明显新接缝：
以原坑缘近似检查带向外扩展约300m、再按100m尺度平滑作为局部范围。
依据M023数值过曝像元距离，在1000～1800m内逐渐减弱替换权重；
数值过曝仍以I/F>=0.2标记。距离为地面投影距离，参数是本区域目视选定的经验值。
替换来源为M056296395SC(85%)和M060955242SC(15%)，均使用原生2m DOM像元，
对其采用引导式照明归一化；权重场可在较粗格网上计算，源影像未降至4m再放大。
要求两景像元同时处于0.0015～0.2有效区间，并在其覆盖边缘150m内羽化。
依据NAC平滑亮度0.035～0.055逐渐减弱替换，保留明亮区域原有细节。
为防止清晰坑底被弱纹理/噪声替代，在10m权重格网上先按4m尺度抑制像元噪声，
以约32m局部标准差比较替代来源与上一版；
门控=clip((替代对比度/(原对比度+0.005)-0.5)/0.5,0,1)，按20m平滑后乘入权重。
此外保留上一版约100m尺度的宽缓亮度场，只替换观察到的局部细节：
替代细节图=两景归一化融合图 + 原版低频场 - 两景融合低频场。
局部图像=上一版×(1-替换权重)+替代细节图×替换权重。
源影像采用有界对数细节归一化，强度尺度0.12；没有合成、绘制地貌纹理。
上述处理减轻模糊斑块和线纹混入；不同照明条件下的细节/噪声差异仍存在。
不能将该显示优化理解成恢复了原本没有记录的地表信息。
局部替换权重_2m.tif记录0～1替换比例；来源编号图仅是简化的主来源组标签，
当替换权重大于0.5时标为M056组，不表示该像元100%来自M056。
完整来源关系需同时使用上一版镶嵌、局部替换权重、两景固定比例及低频场说明。
本轮试验中较差的按分数择优版本留在工作脚本中供追溯，最终执行脚本是final_blend.py。

范围与限制
30景单景DOM、相机平差、地形模型、2m格网均沿用上一版；本轮仅修改镶嵌权重。
覆盖统计没有因此新增影像覆盖；有数据覆盖不等于细节清晰或接缝消失。
目视复核：右上平滑斑块获得一些坡面细节，宽大暗斑仍可辨认；原有线纹及下方暗斑未完全消除。
本版是保守微调试验，未达到两处缺陷彻底消失的效果，不应称为无缝最终成果。
更彻底改善需要对应坡面具有更好信噪比、合适曝光且缺少条带的原始观测。
部分源影像受过曝、条带及不同照明条件限制，局部仍残留亮度/纹理过渡。
主图为0～1显示灰度，不是定量I/F产品；2m像元间距不代表2m定位精度。
NAC候选投影定义、既有LOLA形状模型及精度限制同上一版。
5000×5000，2m，10km×10km；南极立体投影，中央经线0度，球半径1737400m。
GIS可设置灰度显示0～1；已经建立4层金字塔。

数据溯源
本轮不重复平差、预处理，原始CUB保留。
30景独立DOM、联合平差、全部预处理与质量记录：
../10_新增影像联合平差与补边_20261122
上一版镶嵌仍保留在其01_最终镶嵌结果内。
本轮工作目录：'''+str(O)+'''
处理脚本保留绝对工作路径；重运行会写工作目录，不会更新此归档副本。
'''
(P/'00_本轮说明.txt').write_text(text)
main=P/files['NAC_ShadowCam_30scene_rim_mosaic_2m.tif']
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
x=sha(main);assert x==sha(O/'NAC_ShadowCam_30scene_rim_mosaic_2m.tif');(P/'主图SHA256.txt').write_text(x+'  '+main.name+'\n')
index=D/'00_成果目录与使用说明.txt';index.write_text('最新边缘镶嵌优化版：11_边缘影像重选与镶嵌优化_20261122/00_本轮说明.txt\n\n'+index.read_text())
manifest=D/'整理记录.json';j=json.loads(manifest.read_text());j.append({'action':'copy','source':str(O),'destination':str(P),'note':'Same 30-image bundle and native DOMs; localized continuous source blend with broad feather; no geometry changes.'});manifest.write_text(json.dumps(j,ensure_ascii=False,indent=2))
print('Published',P,stats,flush=True)
