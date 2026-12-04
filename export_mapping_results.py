from project_config import get_paths
PATHS = get_paths()
from pathlib import Path
import subprocess,shutil,json,hashlib,csv
R=Path(str(PATHS.workspace));O=R/'outputs/NAC_ShadowCam_supplement';W=R/'work/supplement'
D=Path(str(PATHS.publish_dir));P=D/'10_新增影像联合平差与补边_20261122'
quality=json.loads((O/'final_quality_summary.json').read_text());summary=json.loads((O/'mosaic_summary.json').read_text());network=json.loads((O/'network_build_summary.json').read_text());prep=json.loads((O/'preprocessing_summary.json').read_text());filt=json.loads((O/'filter_summary.json').read_text())
assert len(prep['ready'])==8 and not prep['errors'];assert summary['scene_count']==30
assert not P.exists(),P
P.mkdir()
records=[]
def cp(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if src.is_dir():shutil.copytree(src,dst,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    else:subprocess.run(['cp','--reflink=auto','--preserve=timestamps',str(src),str(dst)],check=True)
    records.append({'source':str(src),'archive':str(dst.relative_to(P))})
main='NAC_ShadowCam_30scene_rim_mosaic_2m.tif'
for src,name in [(main,'NAC_ShadowCam_补景后30景镶嵌DOM_2m.tif'),('mosaic_preview.png','补景后镶嵌DOM_预览.png'),('before_after_user_rim.png','你指出的边缘_补景前后对比.png'),('before_after_whole.png','全区_23景与30景对比.png')]:cp(O/src,P/'01_最终镶嵌结果'/name)
cp(O/'DOMs_2m',P/'02_30景独立2mDOM')
for name in ['valid_scene_count_2m.tif','new_scene_count_2m.tif','dominant_source_2m.tif','ShadowCam_alpha_2m.tif','rim_gap_change_2m.tif','source_index.json','mosaic_summary.json','scene_products.json']:
    cp(O/name,P/'03_覆盖与影像来源'/name)
cp(R/'outputs/NAC_ShadowCam_rim_coverage/rim_check_regions.geojson',P/'03_覆盖与影像来源/原截图近似检查范围.geojson')
for name in ['trial0','trial1']:cp(O/name,P/'04_联合平差与质量'/name)
for name in ['combined_input.pvl','combined_input.net','filtered_input.pvl','filtered_input.net','network_build_summary.json','filter_summary.json','native_new_ties.json','new_nac_training_points.json','new_nac_check_points.json','new_NAC_check_details.json','final_quality_summary.json','accepted_solution.json','pair_match_summary.json','coarse_match_summary.json','feature_track_summary.json','combined_track_summary.json','all_images.lis','apply_final.log','apply_final.pvl']:
    cp(O/name,P/'04_联合平差与质量'/name)
cp(O/'preprocessing',P/'05_新增影像预处理/逐景记录');cp(O/'preprocessing_summary.json',P/'05_新增影像预处理/预处理汇总.json')
for src in (R/'outputs/NAC_ShadowCam_official_candidates').glob('*_official_label.xml'):cp(src,P/'05_新增影像预处理/官方校验标签'/src.name)
for src in [R/'work/official_rim_search/prepare_supplement.py',R/'work/official_rim_search/project_matching.py']+list(W.glob('*.py'))+list(W.glob('*.sh'))+list(W.glob('*.cpp')):
    if src.name in ['BundleAdjust.cpp','test_rim_tone.py']:continue
    cp(src,P/'06_处理脚本'/src.name)
cp(O/'projection_logs',P/'07_2m正射投影记录')
area=summary
notes=f'''新增 ShadowCam 预处理、联合平差与边缘补充成果（2026-11-22）

先打开：
01_最终镶嵌结果/NAC_ShadowCam_补景后30景镶嵌DOM_2m.tif
01_最终镶嵌结果/你指出的边缘_补景前后对比.png

本轮完成内容
输入目录：{D/'补充shadowcam'}
8 景均通过官方 XML 中的 MD5 校验。
SC.cub 已是官方辐射校正产品，因此不重复辐射定标。
对工作副本进行负值/特殊无效值清理，补齐匹配时段的 CK、SPK，显式指定 SPICE 核，
附加相机信息并保持统一的 LOLA 月球半径形状模型。
过曝像元及边缘在匹配和镶嵌时单独筛选；原始下载文件保留原样。
匹配采用亮度归一化、粗细两级 SIFT、RANSAC、局部相关精化、跨景轨迹合并和抽稀。
匹配位置回算成原始 CUB 的 Sample/Line，再进入 ISIS 控制网，不是把地图像素直接当相机量测。
原图—地图往返的最大数值闭合误差约 {network['roundtrip_error_max_m']:.6f} m；这只是坐标变换一致性检查，不是地理定位精度。

影像采用情况
原 23 景 + 7 景新增，共 30 景参与联合平差并重新生成 2 m DOM：
{', '.join(network['new_images'])}
M056649892SC 已完成校验、清理和相机初始化；因信号过弱、未能建立可靠连接，
不纳入本次平差及最终镶嵌。未用其他影像生成内容代替它。

控制网与平差
保留原有 NAC 参考约束，加入 {network['new_native_tie_points']} 个新同名点、
{network['new_nac_controls']} 个新增 NAC 约束点，并留出 {network['new_nac_checks']} 个新 NAC 对应位置作检查。
首轮收敛后，标记 {filt['new_measures_ignored']} 条高残差新量测、{filt['new_points_ignored']} 个不足有效观测的新点，复算正常收敛。
原有连接量测保持，不通过删除旧网络来掩盖新增匹配问题。
最终方案为 trial1；输入是 filtered_input.net，输出为 trial1/solved.net。
相机改正为 trial1/run__adjustment_out.h5，已应用到新的 30 景工作副本。
调整了相机指向和地面点位置，航天器位置保持，未重建 DEM。

结果检查（均不是独立绝对精度）
原有网络量测残差向量 RMS：{quality['residual_vector_pixels']['old_network']['rms']:.3f} 原图像素。
新增同名点量测残差向量 RMS：{quality['residual_vector_pixels']['new_ties']['rms']:.3f} 原图像素；
P95：{quality['residual_vector_pixels']['new_ties']['p95']:.3f}，最大：{quality['residual_vector_pixels']['new_ties']['max']:.3f}。
原 11 个 NAC 留出位置：平面偏差中位数 {quality['old_NAC_withheld_planar_m']['median']:.2f} m，
最大 {quality['old_NAC_withheld_planar_m']['max']:.2f} m。
新 31 个 NAC 留出位置：由改正后相机射线与既有 LOLA 模型相交检查，
偏差中位数 {quality['new_NAC_withheld_DOM_planar_m']['median']:.2f} m，RMS {quality['new_NAC_withheld_DOM_planar_m']['rms']:.2f} m，
P95 {quality['new_NAC_withheld_DOM_planar_m']['p95']:.2f} m，最大 {quality['new_NAC_withheld_DOM_planar_m']['max']:.2f} m。
新旧检查口径不同，不能把它们混成同一精度数字。M018950694SC 只有两个新留出位置，
其中存在约 14 m 偏差；该景及依赖它较多的 M016603040SC 在补边融合中降低优先级。
全套逐景与逐点统计见 final_quality_summary.json、new_NAC_check_details.json。

边缘数据覆盖变化
沿用截图圈出的近似边缘带约 {area['rim_area_km2']:.6f} km²，这不是用户精确勾出的缺口边界。
旧 23 景在该带中缺少通过亮度规则的像元面积：{area['previous_missing_rim_km2']:.6f} km²。
本次剩余：{area['current_missing_rim_km2']:.6f} km²。
原缺口获得新增有效覆盖比例：{area['recovered_previous_rim_gap_percent']:.3f}%。
本次检查带内通过规则的 ShadowCam 覆盖比例：{area['rim_with_usable_data_percent']:.3f}%。
整个 10 km 范围内，NAC 亮度 <0.024 的暗区候选缺少有效 ShadowCam 的面积：
旧版 {area['previous_missing_dark_km2']:.6f} km²，本次 {area['current_missing_dark_km2']:.6f} km²。
暗区阈值是经验影像筛选，并非正式永久阴影区分类。
有数据覆盖、图像接缝顺畅和定位精度是三类不同检查，不能互相替代。

镶嵌显示处理
NAC 保留受光区，ShadowCam 提供暗区细节。每像元从有效影像中择优融合，
边缘检查带优先采用新增 M023623631SC、M056296395SC 等较可靠的补充数据。
原坑底已有有效影像的区域降低新增影像的替换优先级。
对边缘的照明归一化改用引导式低频场，减轻普通高通处理在强亮暗边界产生的暗晕；
同时调整暗区置信权重并以约 150 m 羽化，避免已存在的数据被过度压暗。
没有在镶嵌阶段额外移动图像，也没有合成不存在的地形纹理。
主图像元为 0～1 的显示亮度，不再是原始定量 I/F；单景 DOM 保留原辐射像元数值。

格式与使用
5000×5000，2 m，10 km×10 km，Float32。
南极立体投影，中央经线 0 度，球半径 1737400 m。
X=19500～29500 m，Y=-26000～-16000 m；单景未覆盖部分为 NoData=-32768。
主图已建金字塔，GIS 中可设置灰度 0～1。
2 m 是像元间距，不等于 2 m 绝对定位精度。
NAC 原始投影标签仍待独立核实，本次延续既有候选定义；LOLA 形状模型不变。

目录
01_最终镶嵌结果：最新主图、预览、同位置前后对比。
02_30景独立2mDOM：30 景均用本次相机改正重新投影，旧 23 景也已更新。
03_覆盖与影像来源：景数、来源编号、混合权重、近似边缘补齐变化与统计。
04_联合平差与质量：输入控制网、最终网络、相机改正、原始报告、检查点、匹配统计。
05_新增影像预处理：官方校验标签、逐景 MD5、掩膜与相机初始化记录。
06_处理脚本：本轮脚本；保留原绝对工作路径，重运行会写原工作目录，不自动更新本归档。
07_2m正射投影记录：逐景 cam2map 参数、范围/格网和裁剪边缘检查。

旧 23 景成果保留在汇总目录 01_最终镶嵌DOM，可作对照。
大体积相机 CUB 工作副本与中间数据位于：{O}
原始下载 CUB 仍在“补充shadowcam”，未改动。绝对路径脚本所依赖的数据继续保留原位置。
'''
(P/'00_本轮成果说明.txt').write_text(notes)
(P/'01_最终镶嵌结果/文件说明.txt').write_text(notes)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
    return h.hexdigest()
hashes=[]
for src,dst in [(O/main,P/'01_最终镶嵌结果/NAC_ShadowCam_补景后30景镶嵌DOM_2m.tif')]+[(p,P/'02_30景独立2mDOM'/p.name) for p in (O/'DOMs_2m').glob('*.tif')]:
    digest=sha(src);assert digest==sha(dst);hashes.append({'file':str(dst.relative_to(P)),'sha256':digest})
assert len(hashes)==31
(P/'关键影像校验.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2));(P/'归档记录.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
index=D/'00_成果目录与使用说明.txt';text=index.read_text();index.write_text('最新补景成果请先看：10_新增影像联合平差与补边_20261122/00_本轮成果说明.txt\n\n'+text+'\n10_新增影像联合平差与补边_20261122\n  新增 8 景均已预处理，7 景通过连接筛选，与原 23 景组成 30 景联合平差并重新生成 2 m DOM。\n  最新镶嵌、边缘前后对比、30 景单景成果、预处理与平差检查记录都在此目录。\n')
manifest=D/'整理记录.json';a=json.loads(manifest.read_text());a.append({'action':'copy','source':str(O),'destination':str(P),'note':'Selected final products and reproducibility records; CUB work copies remain in workspace.'});manifest.write_text(json.dumps(a,ensure_ascii=False,indent=2))
(O/'published_location.txt').write_text(str(P))
print('Published',P,'verified images',len(hashes),flush=True)
