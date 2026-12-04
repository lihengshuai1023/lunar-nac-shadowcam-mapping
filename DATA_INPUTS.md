# 输入资料

## 主流程读取的资料

| 输入 | 格式与内容 | 用途 |
| --- | --- | --- |
| 官方校正ShadowCam影像 | `M...SC.cub`，本案例8景 | 清理像元、加载拍摄几何、参与匹配与平差 |
| PDS标签 | `M...SC_official_label.xml` | 时间、产品与校正文件信息 |
| NAC DOM | `region10km_DOM_1m_float32.tif` | 位置参考及受光区细节 |
| LOLA形状模型 | `ldem_128ppd_Mar2011_clon180_radius_pad.cub` | 相机射线和月面求交 |
| SPICE | KPLO的CK、SPK、PCK、TSPK、FK、IK、SCLK、IAK | 姿态、轨道、仪器和时间 |
| 基础控制网及CUB | 23景基础资料 | 连接网、相机初值和基础匹配关系 |
| 区域和融合参数 | 项目附带的掩膜、矩阵和权重 | 10 km案例的覆盖检查及局部融合 |

8景输入为 `M016603040SC`、`M018950694SC`、`M023623631SC`、`M034935182SC`、`M056296395SC`、`M056649892SC`、`M060955242SC`、`M065861670SC`。其中 `M056649892SC` 未取得可靠连接，制图选用其余7景和基础23景。

## 参考资料目录

`seed_workspace` 中至少需要：

```text
outputs/
  NAC_ShadowCam_auto_BA/
    NAC_reference_10m.tif
    DOM_2m/NAC_reference_2m.tif
    自动匹配点_含检查点.json
  NAC_ShadowCam_23scene_2m/
    camera_solution.json
    scene_products.json
    adjusted_cubs/                     23景相机工作CUB
    DOMs/                             23景2m DOM
    valid_ShadowCam_scene_count_2m.tif
    NAC_ShadowCam_23scene_mosaic_2m.tif
  NAC_ShadowCam_official_candidates/
    M...SC_official_label.xml
work/
  supplement/prior_solved.pvl
```

`import-seed` 导入两套输出资料，并把先验网和标签链接到计算目录。JSON中的已知工作目录引用会在导入时调整。

若从基础连接网准备，`seed_camera_project` 中需要：

```text
outputs/ShadowCam_full23_jigsaw/
  jigsaw_final.net
  adjusted_fullframe_cubes.lis
  adjusted_cubs/M...SC.cub
work/full_jigsaw/arcgis/target_10m.cub
```

`.lis` 中每行的CUB路径需在当前机器有效。`seed_doms` 为对应的23景 `M...SC_jigsaw_LOLA_10m.tif`。

## ISIS数据区

```text
isisdata/
  base/dems/ldem_128ppd_Mar2011_clon180_radius_pad.cub
  kplo/kernels/
    ck/ spk/ tspk/ pck/ fk/ ik/ sclk/ iak/
```

预处理程序按拍摄日期查询USGS ISIS数据存储中的CK、SPK，并使用配置的数据区。其余仪器、时钟、月球定向和LOLA文件需准备在相应目录。

## 项目附带的小型案例参数

| 文件 | 初始化后的位置 | 内容 |
| --- | --- | --- |
| `case_official_candidates.json` | `outputs/NAC_ShadowCam_official_candidates/initial_candidates.json` | 8景官方产品及预览、标签URL |
| `case_rim_mask_2m.tif` | `outputs/NAC_ShadowCam_rim_coverage/rim_check_mask_2m.tif` | 坑缘检查区域 |
| `case_rim_diagnosis.json` | `outputs/NAC_ShadowCam_rim_coverage/rim_diagnosis.json` | 区域定位矩阵和覆盖诊断 |
| `case_detail_affine.json` | `work/seam_revision/screenshot_affine.json` | 局部截图到地图的变换 |
| `case_blend_weight_300m.parts.json` | `work/seam_revision/blend_300.npz` | 本案例局部融合权重 |

这些参数对应固定的月球南极10 km区域。更换地区时，重新生成掩膜和权重。诊断截图由配置提供；主镶嵌在未提供坑缘截图时跳过截图对比图生成。

NAC投影定义应先与产品资料核对。参考案例使用南极立体投影、中央经线0°、月球球半径1737400 m，具体格网见 [EXPERIMENT.md](EXPERIMENT.md)。

融合权重按分片保存，`init` 会核对指纹并自动还原为 `blend_300.npz`。
