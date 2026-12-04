from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import subprocess,json,hashlib
from osgeo import gdal
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_clarity';D=Path(str(PATHS.publish_dir));P=D/'12_清晰度优化与原生NAC细节保留_20261122'
assert not P.exists();P.mkdir()
files={'NAC_ShadowCam_nativeNAC_clarity_1m_grid.tif':'NAC与ShadowCam镶嵌DOM_清晰度优化_1m格网.tif','NAC_ShadowCam_30scene_clarity_2m.tif':'NAC与ShadowCam镶嵌DOM_清晰度优化_2m.tif','compare_NAC_sunlit.png':'01_NAC受光区_同范围前后对比.png','compare_ShadowCam_floor.png':'02_ShadowCam坑底_同范围前后对比.png','compare_rim.png':'03_坑缘_同范围前后对比.png','compare_user_screenshot.png':'04_用户截图位置_前后对比.png','preview.png':'全图预览.png','quality_checks.json':'质量检查.json'}
for src,name in files.items():subprocess.run(['cp','--reflink=auto',str(O/src),str(P/name)],check=True)
(P/'处理脚本').mkdir();subprocess.run(['cp',str(R/'work/clarity/optimize.py'),str(P/'处理脚本')],check=True)
# Preserve the previously external-only original 1m NAC so future work is reproducible.
original=D/'03_NAC参考影像/NAC_原始1m_DOM_原标签.tif'
if not original.exists():subprocess.run(['cp','--reflink=auto',str(PATHS.nac_dom),str(original)],check=True)
notes='''清晰度优化与原生NAC细节保留（2026-11-22）

推荐先打开：NAC与ShadowCam镶嵌DOM_清晰度优化_1m格网.tif
对比：01_NAC受光区_同范围前后对比.png，02_ShadowCam坑底_同范围前后对比.png。
各对比图使用相同空间范围、显示比例和0～1灰度，没有分别拉伸。

本轮做了什么
1. 原1m NAC已恢复可访问；使用其真实10000×10000像元，恢复受光区原生细节。
2. 沿用30景联合平差、既有2m ShadowCam DOM、上一轮局部来源优化及融合权重。
3. 采用受限的细节增强：0.85像素细节项扣除0.0015灰度阈值，
   并辅以2.5像素细节项；根据局部结构与ShadowCam权重调整强度。
   增强量逐像元限制在±0.025以内，以减轻低信号区域噪声和亮边放大。
4. 1m格网版以原生1m NAC显示分量替换上一版插值得到的NAC分量；
   保留改正后的ShadowCam贡献。ShadowCam仍以现有2m DOM双线性插值，
   本轮没有从CUB重新生成1m ShadowCam正射图，也没有产生额外ShadowCam分辨能力。
5. 未使用生成式补图或超分辨模型；没有新建地貌纹理，没有改动相机或DEM。

结果与限制
NAC受光区小坑与坡面细节改善较明显；ShadowCam暗区主要是适度增加已有细节对比度。
此前两处平滑斑块、部分线纹仍未消除。源数据缺少清晰细节的位置无法靠锐化恢复。
1m格网不代表整图具有1m真实分辨率，也不代表1m定位精度。
主图是0～1显示灰度，非定量I/F。此前候选NAC投影及LOLA模型精度限制保持。
2m版本可用作原格网对照；旧版图像均保留。

空间范围和格式
1m格网版10000×10000；2m版5000×5000；均为Float32、无损DEFLATE压缩。
X=19500～29500m，Y=-26000～-16000m，10km×10km。
南极立体投影，中央经线0度，球半径1737400m，延续既有候选定义。
均有显示金字塔；GIS建议用0～1灰度，在1:1像元比例查看细节。
全图缩略图用于浏览，不能用于判断细微清晰度变化。

数据与复现
原1m NAC已额外保存在 ../03_NAC参考影像/NAC_原始1m_DOM_原标签.tif。
该副本保留原文件标签，原始投影标签仍待核实，勿直接按原标签与成果叠合。
主图使用的是此前候选投影定义。单景DOM及平差记录见第10目录；上一轮微调见第11目录。
处理脚本包含绝对工作路径，重运行会写工作输出目录，不会自动更新本归档。
'''
(P/'00_成果说明.txt').write_text(notes)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
records=[]
for src,name in files.items():
 if src.endswith('.tif'):
  digest=sha(O/src);assert digest==sha(P/name);d=gdal.Open(str(P/name));assert d.GetRasterBand(1).GetOverviewCount()==5;records.append({'file':name,'sha256':digest,'size':[d.RasterXSize,d.RasterYSize],'geotransform':d.GetGeoTransform()})
assert sha(original)==sha(Path(str(PATHS.nac_dom)))
(P/'关键成果校验.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
index=D/'00_成果目录与使用说明.txt';index.write_text('最新清晰度优化版：12_清晰度优化与原生NAC细节保留_20261122/00_成果说明.txt\n\n'+index.read_text())
m=D/'整理记录.json';j=json.loads(m.read_text());j.append({'action':'copy','source':str(O),'destination':str(P),'note':'Native 1m NAC component restored; bounded display enhancement; ShadowCam still 2m DOM input.'});m.write_text(json.dumps(j,ensure_ascii=False,indent=2));print('Archived',P,flush=True)
