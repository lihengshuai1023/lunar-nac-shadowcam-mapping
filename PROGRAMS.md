# 程序索引

全部程序按用途分组。主流程优先使用 `python run.py run 阶段名`；辅助程序使用 `python run.py program 文件名`。具体输入准备见 [DATA_INPUTS.md](DATA_INPUTS.md)。

## 预处理

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [prepare_shadowcam.py](programs/prepare_shadowcam.py) | 校正CUB清理、按拍摄时间选择SPICE核、加载LOLA形状模型。 | `work/official_rim_search/prepare_supplement.py` |
| [project_matching_maps.py](programs/project_matching_maps.py) | 统一4 m匹配格网，cam2map投影并导出GeoTIFF。 | `work/official_rim_search/project_matching.py` |

## 主流程

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [match_shadowcam_features.py](programs/match_shadowcam_features.py) | SIFT和FLANN匹配、RANSAC筛选、相关精化与轨迹合并。 | `work/supplement/build_matches.py` |
| [merge_tracks_with_nac.py](programs/merge_tracks_with_nac.py) | 10 m粗匹配、NAC对应点与多景轨迹整理。 | `work/supplement/augment_coarse.py` |
| [build_control_network.py](programs/build_control_network.py) | 反算Sample/Line，写入NAC三维先验及权重，生成PVL控制网。 | `work/supplement/create_network.py` |
| [solve_bundle.sh](programs/solve_bundle.sh) | 控制网转换及jigsaw平差，输出网络、残差和H5。 | `work/supplement/solve.sh` |
| [filter_bundle_outliers.py](programs/filter_bundle_outliers.py) | 筛除超过1.5像元的景间量测及量测不足的点。 | `work/supplement/filter_trial.py` |
| [evaluate_bundle.py](programs/evaluate_bundle.py) | 量测残差、独立NAC检查位置和DOM位置统计。 | `work/supplement/evaluate_final.py` |
| [project_shadowcam_dom.py](programs/project_shadowcam_dom.py) | 改正相机逐景生成2 m DOM，检查窗口边缘并补齐统一格网。 | `work/supplement/project_final.py` |
| [mosaic_nac_shadowcam.py](programs/mosaic_nac_shadowcam.py) | 像元质量筛选、照明归一化、来源选择、150 m羽化与覆盖统计。 | `work/supplement/mosaic_final.py` |
| [blend_rim_details.py](programs/blend_rim_details.py) | M056/M060局部细节融合，保存替换比例及来源。 | `work/seam_revision/final_blend.py` |
| [enhance_dom_clarity.py](programs/enhance_dom_clarity.py) | 有界多尺度增强，输出2 m及保留NAC细节的1 m格网影像。 | `work/clarity/optimize.py` |

## 几何工具

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [map_back.cpp](programs/map_back.cpp) | 南极地图XY转换到ISIS相机Sample/Line及月面XYZ。 | `work/supplement/map_back.cpp` |
| [image_rays.cpp](programs/image_rays.cpp) | ISIS相机像元对应的月面交点及航天器位置，供DOM独立检查使用。 | `work/supplement/image_rays.cpp` |

## 选片

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [fetch_official_previews.py](programs/fetch_official_previews.py) | 按官方URL读取地图预览裁片并获取PDS XML标签。 | `work/official_rim_search/fetch_previews.py` |
| [analyze_official_previews.py](programs/analyze_official_previews.py) | 候选影像覆盖与局部预览比较。 | `work/official_rim_search/analyze_previews.py` |
| [rank_shadowcam_catalog.py](programs/rank_shadowcam_catalog.py) | 按缺口覆盖、质量、观测角和光照方向筛选官方目录。 | `work/rim_coverage/rank_catalog.py` |
| [screen_local_cubes.py](programs/screen_local_cubes.py) | 本地CUB快速投影及覆盖检查。 | `work/rim_coverage/screen_local_cubes.py` |

## 诊断

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [locate_rim_from_screenshot.py](programs/locate_rim_from_screenshot.py) | 把截图定位到地图，创建坑缘检查掩膜并统计覆盖。 | `work/rim_coverage/locate_and_check.py` |
| [check_rim_registration.py](programs/check_rim_registration.py) | 局部匹配检查NAC与ShadowCam的几何吻合。 | `work/rim_coverage/check_registration.py` |
| [diagnose_rim_sources.py](programs/diagnose_rim_sources.py) | 定位接缝截图，比较各单景在问题区域的清晰度和亮度。 | `work/seam_revision/diagnose.py` |
| [compare_rim_sources.py](programs/compare_rim_sources.py) | 估计候选来源的照明场、纹理和过曝距离，保存缓存。 | `work/seam_revision/test_sources.py` |
| [build_rim_blend_weights.py](programs/build_rim_blend_weights.py) | 比较150/300/450/600 m过渡区域，生成局部替换权重。 | `work/seam_revision/test_blend.py` |
| [compare_blend_weights.py](programs/compare_blend_weights.py) | 查看各过渡宽度的局部效果。 | `work/seam_revision/view_blend.py` |
| [compare_rim_tones.py](programs/compare_rim_tones.py) | 比较坑缘照明归一化设置。 | `work/supplement/test_rim_tone.py` |
| [prepare_registration_check.py](programs/prepare_registration_check.py) | 准备NAC与ShadowCam配准检查数据。 | `work/registration_check/prepare.py` |
| [probe_registration_correlation.py](programs/probe_registration_correlation.py) | 局部相关检查纹理位移。 | `work/registration_check/correlation_probe.py` |
| [refine_registration_probe.py](programs/refine_registration_probe.py) | 进一步精化局部相关位移。 | `work/registration_check/refine_probe.py` |
| [build_registration_trial.py](programs/build_registration_trial.py) | 对比坐标定义与局部几何偏移。 | `work/registration_check/build_trial.py` |
| [inventory_local_rasters.py](programs/inventory_local_rasters.py) | 列出配置数据目录中的栅格与投影信息。 | `work/registration_check/inventory_volume.py` |
| [check_raster_products.py](programs/check_raster_products.py) | 检查配置数据目录内成果的格网及有效值。 | `work/registration_check/check_final_products.py` |

## 参考网

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [prepare_nac_reference.py](programs/prepare_nac_reference.py) | 准备NAC参考图及23景匹配影像，读取基础控制网。 | `work/nac_auto_example/prepare_inputs.py` |
| [match_nac_control_points.py](programs/match_nac_control_points.py) | 自动匹配NAC参考点、留出检查点，构建NAC约束控制网。 | `work/nac_auto_example/match_and_build.py` |
| [solve_reference_bundle.sh](programs/solve_reference_bundle.sh) | 内部平差与NAC约束平差方案。 | `work/nac_auto_example/solve.sh` |
| [evaluate_reference_bundle.py](programs/evaluate_reference_bundle.py) | 基础NAC约束控制网与内部网的结果比较。 | `work/nac_auto_example/evaluate.py` |
| [project_two_scene_example.py](programs/project_two_scene_example.py) | 两景相机改正工作副本及10 m检查投影。 | `work/nac_auto_example/project_example.py` |
| [visualize_reference_matches.py](programs/visualize_reference_matches.py) | 绘制NAC自动匹配控制点和检查点示意。 | `work/nac_auto_example/visualize.py` |
| [project_seed_dom.py](programs/project_seed_dom.py) | 23景相机工作副本改正与2 m DOM生成。 | `work/nac_mosaic/project_all23.py` |
| [mosaic_seed_dom.py](programs/mosaic_seed_dom.py) | 23景与NAC的加权镶嵌及覆盖、来源统计。 | `work/nac_mosaic/mosaic_all23.py` |
| [mosaic_two_scenes.py](programs/mosaic_two_scenes.py) | 两景DOM和NAC的试验融合。 | `work/nac_mosaic/build_mosaic.py` |
| [prototype_dom_fusion.py](programs/prototype_dom_fusion.py) | 小尺寸亮度与羽化融合示例。 | `work/nac_mosaic/prototype.py` |
| [project_reference_dom_2m.py](programs/project_reference_dom_2m.py) | 补全两景2 m DOM和2 m NAC参考的生成步骤，供23景投影与镶嵌使用。 | `work/nac_auto_example/project_reference_dom_2m.py` |

## 归档

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [export_mapping_results.py](programs/export_mapping_results.py) | 汇总30景DOM、控制网、质量记录及相关程序。 | `work/supplement/publish_final.py` |
| [export_blend_results.py](programs/export_blend_results.py) | 汇总局部融合、来源和权重成果。 | `work/seam_revision/publish_revision.py` |
| [export_clarity_results.py](programs/export_clarity_results.py) | 汇总清晰度处理成果、NAC细节图和检查结果。 | `work/clarity/archive.py` |

## 案例参数

| 文件 | 作用 | 工作目录中的位置 |
| --- | --- | --- |
| [case_official_candidates.json](programs/case_official_candidates.json) | 10 km参考实验的选片资料、检查区域或局部融合参数。 | `outputs/NAC_ShadowCam_official_candidates/initial_candidates.json` |
| [case_rim_mask_2m.tif](programs/case_rim_mask_2m.tif) | 10 km参考实验的选片资料、检查区域或局部融合参数。 | `outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif` |
| [case_rim_diagnosis.json](programs/case_rim_diagnosis.json) | 10 km参考实验的选片资料、检查区域或局部融合参数。 | `outputs/NAC_ShadowCam_rim_coverage/rim_diagnosis.json` |
| [case_detail_affine.json](programs/case_detail_affine.json) | 10 km参考实验的选片资料、检查区域或局部融合参数。 | `work/seam_revision/screenshot_affine.json` |
| [case_blend_weight_300m.parts.json](programs/case_blend_weight_300m.parts.json) | 10 km参考实验的选片资料、检查区域或局部融合参数。 | `work/seam_revision/blend_300.npz` |

## 辅助程序的前置关系

- 官方选片：坑缘检查区域 → `rank_shadowcam_catalog.py` → `fetch_official_previews.py` → `analyze_official_previews.py`。
- 接缝诊断：30景DOM与截图 → `diagnose_rim_sources.py` → `compare_rim_sources.py` → `build_rim_blend_weights.py`。
- 局部融合：`blend_300.npz`、单景DOM与联合图 → 主流程 `blend`。案例参数已经随项目提供。
- 归档程序读取配置中的 `publish_dir` / `export_dir`，其子目录保留实验中的成果分类。
- 几何工具使用固定的南极投影公式，像元起点约定见 [ALGORITHMS.md](ALGORITHMS.md)。

## 整理对应关系

`program_manifest.json` 记录公开文件名、工作副本位置、用途和来源指纹。算法保留实际实验做法，文件系统路径通过 `project_config.py` 读取。`project_reference_dom_2m.py` 将当时分步执行的2 m投影和导出整理成独立程序。
