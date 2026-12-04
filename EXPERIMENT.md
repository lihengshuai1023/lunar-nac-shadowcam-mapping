# 10 km参考实验

## 数据与格网

实验时间为2026年11月21—22日。月球南极区域覆盖：

- X：19500～29500 m。
- Y：−26000～−16000 m。
- 南极立体投影，中央经线0°，地图球半径1737400 m。
- 4 m匹配图：2500×2500。
- 2 m DOM：5000×5000，仿射变换 `(19500,2,0,-16000,0,-2)`。
- 1 m展示图：10000×10000。

场景及机器可读结果见 [case_summary.json](case_summary.json)。

## 结果

| 指标 | 数值 |
| --- | --- |
| 参与筛选 / 制图 | 31景 / 30景 |
| 输入网点 / 有效网点 | 4132 / 4119 |
| NAC参考约束点 | 160 |
| 全网重投影残差RMS | 约0.230个相机影像像元 |
| DOM留出检查 | 31处，RMS约4.03 m |
| 暗区候选有效覆盖 | 约98.91% |
| 成果 | 30景2 m DOM，2 m增强图，1 m格网联合图 |

位置统计相对于本次NAC参考。2 m表示像元间距；NAC坐标定义、LOLA表面和地形都会影响定位结果。暗区候选按影像亮度筛选，与正式PSR分类不同。

## 换区域时修改的位置

路径在 `config.toml` 中设置。下列区域和数据设置随任务调整：

| 内容 | 程序位置 |
| --- | --- |
| 南极投影转换、半径和中央经线 | map_back.cpp、match_nac_control_points.py、build_control_network.py |
| 范围、格网起点和尺寸 | project_matching_maps.py、project_shadowcam_dom.py及镶嵌程序 |
| 基础场景与连接候选 | match_shadowcam_features.py、merge_tracks_with_nac.py |
| 8景输入计数 | config.toml的profile_input_scenes |
| 平差先验和残差阈值 | solve_bundle.sh、filter_bundle_outliers.py |
| 亮度范围、羽化宽度、来源优先级 | mosaic_nac_shadowcam.py |
| 局部来源及85%/15%比例 | blend_rim_details.py |
| 局部区域和权重 | 坑缘掩膜、定位矩阵、case_blend_weight_300m.npz |
| 细节增强和NAC显示范围 | enhance_dom_clarity.py |

本项目服务参考案例的回查和继续处理。算法、数据依赖和区域参数分别列出，便于逐项迁移到其他实验。
