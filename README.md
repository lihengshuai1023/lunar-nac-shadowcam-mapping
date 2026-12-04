# NAC 与 ShadowCam 月球极区联合制图工具

**lunar-nac-shadowcam-mapping** 保存月球南极 NAC 参考约束、ShadowCam 自动匹配、jigsaw 平差、正射镶嵌及细节处理程序。按处理步骤命名，方便回查和继续使用。

NAC 提供受光区纹理和地图参考位置；ShadowCam 提供暗区影像。程序先在匹配和控制网中建立位置联系，调整 ShadowCam 相机，再生成 DOM，与 NAC 完成亮度协调和拼接。

## 从哪里开始

| 需要做的事 | 看这里 |
| --- | --- |
| 安装、配置并按顺序执行 | [USAGE.md](USAGE.md) |
| 查某个程序的作用和运行方法 | [PROGRAMS.md](PROGRAMS.md) |
| 准备影像、控制网和 SPICE 数据 | [DATA_INPUTS.md](DATA_INPUTS.md) |
| 理解匹配、平差与镶嵌原理 | [ALGORITHMS.md](ALGORITHMS.md) |
| 查看参考实验结果和适用范围 | [EXPERIMENT.md](EXPERIMENT.md) |
| 查看整理后的测试情况 | [VALIDATION.md](VALIDATION.md) |

项目包含 **45 个处理与辅助程序**：Python、Bash 和两个 ISIS C++ 坐标工具。另附 10 km 参考案例的少量掩膜、定位矩阵和融合权重。完整 CUB、NAC DOM、LOLA 数据及大型控制网按[输入清单](DATA_INPUTS.md)自行准备。

## 快速使用

```bash
git clone https://github.com/lihengshuai1023/lunar-nac-shadowcam-mapping.git
cd lunar-nac-shadowcam-mapping
conda env create -f environment.yml
conda activate lunar-mapping
cp config.example.toml config.toml
```

编辑 `config.toml`，填写工作目录、ISIS、ISISDATA、NAC、校正 CUB 和基础控制网资料的位置。路径集中在这一份配置中。

```bash
python run.py list
python run.py init
python run.py import-seed
python run.py check --stage prepare
python run.py run prepare --dry-run
```

`list` 查步骤；`init` 安装工作副本；`import-seed` 导入基础资料；`check` 检查环境和输入；`--dry-run` 只显示即将执行的命令。

主流程按顺序执行：

```bash
python run.py run prepare
python run.py run matching-maps
python run.py run match
python run.py run merge
python run.py run compile
python run.py run network
python run.py run solve-initial
python run.py run filter
python run.py run solve-final
python run.py run apply
python run.py run evaluate
python run.py run project
python run.py run mosaic
python run.py run blend
python run.py run enhance
```

从基础控制网开始处理的顺序见 [USAGE.md](USAGE.md#从基础控制网准备参考资料)。

## 常用程序速查

| 阶段 | 程序 | 得到什么 |
| --- | --- | --- |
| 预处理 | [prepare_shadowcam.py](programs/prepare_shadowcam.py) | 清理像元、关联拍摄信息的 CUB |
| 地图匹配图 | [project_matching_maps.py](programs/project_matching_maps.py) | 统一格网的 4 m 地图影像 |
| 自动匹配 | [match_shadowcam_features.py](programs/match_shadowcam_features.py) | 景间对应及轨迹 |
| NAC参考与轨迹整理 | [merge_tracks_with_nac.py](programs/merge_tracks_with_nac.py) | 多景轨迹、NAC对应点 |
| 建网 | [build_control_network.py](programs/build_control_network.py) | 带NAC先验位置和权重的控制网 |
| 平差 | [solve_bundle.sh](programs/solve_bundle.sh) | jigsaw网络、残差、相机改正H5 |
| 异常量测处理 | [filter_bundle_outliers.py](programs/filter_bundle_outliers.py) | 筛选后的控制网 |
| 正射 | [project_shadowcam_dom.py](programs/project_shadowcam_dom.py) | 30景独立2 m DOM |
| 镶嵌 | [mosaic_nac_shadowcam.py](programs/mosaic_nac_shadowcam.py) | 联合DOM、覆盖及来源图 |
| 局部融合 | [blend_rim_details.py](programs/blend_rim_details.py) | 坡面细节和连续接缝 |
| 清晰度 | [enhance_dom_clarity.py](programs/enhance_dom_clarity.py) | 2 m增强图及保留NAC细节的1 m格网图 |

## 输出位置

所有计算写入配置的 `workspace`：

```text
workspace/
  work/                             匹配轨迹、几何工具、模板和中间文件
  outputs/
    NAC_ShadowCam_supplement/        控制网、平差、独立2m DOM、联合镶嵌
    NAC_ShadowCam_seam_revision/     局部来源融合及替换权重
    NAC_ShadowCam_clarity/           2m增强与1m格网成果
```

最终常用文件：

```text
outputs/NAC_ShadowCam_clarity/NAC_ShadowCam_30scene_clarity_2m.tif
outputs/NAC_ShadowCam_clarity/NAC_ShadowCam_nativeNAC_clarity_1m_grid.tif
outputs/NAC_ShadowCam_supplement/final_quality_summary.json
```

## 参考案例与使用条件

参考案例为2026年11月21—22日的月球南极10 km×10 km实验：31景参加筛选、30景制图，输出2 m DOM。程序中的区域、景号、阈值和局部权重保留了这次实验设置。

更换区域时，需要同步调整格网、场景列表、先验网络和局部掩膜；具体位置列在 [EXPERIMENT.md](EXPERIMENT.md)。NAC提供本次位置参考，LOLA提供正射表面。1 m格网成果保留NAC的1 m细节，ShadowCam内容来自2 m DOM。

相机改正由 `apply` 单独应用一次；再次平差请在新的工作目录使用求解前的CUB。入口会检查重复应用，并保留用户修改过的工作程序。

## 软件与资料

运行环境以Linux、Python 3.13、ISIS 10、GDAL、OpenCV、NumPy和Qt6为基础。C++工具需要ISIS开发头文件与 `g++`。依赖说明见 `environment.yml` 和 [USAGE.md](USAGE.md)。

- [USGS ISIS安装文档](https://astrogeology.usgs.gov/docs/how-to-guides/environment-setup-and-maintenance/installing-isis-via-anaconda/)
- [USGS ISIS项目](https://github.com/DOI-USGS/ISIS3)
- [ShadowCam官方产品目录](https://pds.shadowcam.im-ldi.com/)

代码采用 [MIT许可证](LICENSE)。影像、SPICE核、LOLA数据和第三方软件遵循各自的数据及软件条款。
