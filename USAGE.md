# 安装与执行

## 1. 安装环境

在Linux中安装Conda或Miniforge，然后执行：

```bash
conda env create -f environment.yml
conda activate lunar-mapping
```

环境文件记录本次使用的ISIS 10、GDAL 3.12、OpenCV 4.12和Python 3.13系列。ISIS数据区另行配置，包含KPLO核文件和LOLA形状模型。安装渠道及数据区管理参见 [USGS安装文档](https://astrogeology.usgs.gov/docs/how-to-guides/environment-setup-and-maintenance/installing-isis-via-anaconda/)。

## 2. 配置路径

```bash
cp config.example.toml config.toml
```

编辑 `config.toml`。相对路径以配置文件所在位置为起点；绝对路径、中文和空格路径也可以使用。

| 字段 | 填什么 |
| --- | --- |
| `workspace` | 单独的计算工作目录 |
| `seed_workspace` | 包含参考NAC、基础23景DOM和先验网的实验资料目录 |
| `seed_camera_project` | 包含基础CUB、连接网和10 m地图模板的相机资料目录 |
| `raw_cubes` | 本案例8景官方亮度校正CUB所在目录 |
| `seed_doms` | 基础23景10 m DOM目录，用于参考网阶段 |
| `nac_dom` | 1 m NAC DOM文件 |
| `isis_root` | 安装ISIS的Conda环境目录 |
| `isis_data` | 包含 `kplo`、`base/dems` 的ISIS数据目录 |
| `rim_screenshot` / `detail_screenshot` | 两处坑缘诊断截图 |
| `font` | 用于中文预览图的字体 |
| `projection_workers` | 投影并行数，默认2 |

`config.toml` 属于本机配置，已在 `.gitignore` 中排除。也可以使用其他配置：

```bash
python run.py --config config.local.toml list
python run.py --config config.local.toml init
```

## 3. 初始化并导入参考资料

已有参考NAC、23景DOM和先验网时：

```bash
python run.py init
python run.py import-seed
python run.py check --stage prepare
```

`init` 把程序和案例参数安装到 `workspace` 的对应位置，保留已修改的工作程序。`import-seed` 复制小型JSON元数据并调整其中的工作路径，大型基础影像以符号链接提供给主流程读取；基础资料目录需继续保留。输入结构见 [DATA_INPUTS.md](DATA_INPUTS.md)。

## 4. 主处理流程

| 顺序 | 执行命令 | 作用和主要结果 |
| --- | --- | --- |
| 1 | `python run.py run prepare` | mask清理，spiceinit加载SPICE和LOLA；输出initial_cubs |
| 2 | `python run.py run matching-maps` | cam2map生成共同4 m匹配图 |
| 3 | `python run.py run match` | 特征匹配、RANSAC与局部相关，输出tracks_4m.json |
| 4 | `python run.py run merge` | 合并粗匹配和NAC对应，输出tracks_all.json与nac_gcps_all.json |
| 5 | `python run.py run compile` | 用g++编译两个ISIS C++坐标工具 |
| 6 | `python run.py run network` | 生成combined_input.pvl和all_images.lis |
| 7 | `python run.py run solve-initial` | 转换控制网并执行jigsaw，输出trial0 |
| 8 | `python run.py run filter` | 根据残差生成filtered_input.pvl |
| 9 | `python run.py run solve-final` | 复算得到trial1/run__adjustment_out.h5 |
| 10 | `python run.py run apply` | 对工作CUB应用相机改正一次 |
| 11 | `python run.py run evaluate` | 残差及独立NAC检查，输出accepted_solution.json |
| 12 | `python run.py run project` | 30景2 m DOM |
| 13 | `python run.py run mosaic` | NAC与ShadowCam加权镶嵌 |
| 14 | `python run.py run blend` | 按案例权重进行局部坡面融合 |
| 15 | `python run.py run enhance` | 2 m增强图和保留NAC细节的1 m格网图 |

先检查输入或预览实际命令：

```bash
python run.py check --stage network
python run.py run solve-final --dry-run
```

一次执行一个阶段便于检查结果。完整影像计算需要较多磁盘空间和内存；可先将 `projection_workers` 设为1。

## 5. 单独运行辅助程序

辅助程序通过同一个入口获得配置和工作目录：

```bash
python run.py program rank_shadowcam_catalog.py --dry-run
python run.py program rank_shadowcam_catalog.py
python run.py program diagnose_rim_sources.py
```

文件名和前置资料见 [PROGRAMS.md](PROGRAMS.md)。C++工具先用 `run compile` 编译；JSON、TIFF和NPZ是案例参数。

## 从基础控制网准备参考资料

只有基础23景相机CUB、其连接网、10 m DOM和NAC时，先执行：

```bash
python run.py init
python run.py run reference-prepare
python run.py run reference-match
python run.py run reference-solve
python run.py run reference-project-two
python run.py run reference-dom-2m
python run.py run reference-project
python run.py run reference-mosaic
python run.py run reference-network
```

`reference-project-two` 生成两景相机工作副本和10 m检查图；`reference-dom-2m` 补齐两景2 m DOM和2 m NAC参考。`reference-project` 完成23景2 m DOM；`reference-network` 导出 `prior_solved.pvl`。

接着获取案例选片的官方标签和地图预览：

```bash
python run.py program fetch_official_previews.py
```

准备好8景校正CUB后，从主流程的 `prepare` 继续。基础资料已经导入时，可直接使用主流程。

## 6. 查看成果

```bash
gdalinfo workspace/outputs/NAC_ShadowCam_clarity/NAC_ShadowCam_30scene_clarity_2m.tif
gdalinfo workspace/outputs/NAC_ShadowCam_clarity/NAC_ShadowCam_nativeNAC_clarity_1m_grid.tif
```

GIS中使用灰度0～1查看最终镶嵌，检查坑缘、暗区及接缝。单景DOM保留投影后的亮度，联合镶嵌采用显示亮度归一化。

## 7. 再次平差

再次求解时，更换 `workspace` 并重新初始化，准备求解前的工作CUB。`apply` 会留下应用记录；同一工作目录中再次建网、求解或应用改正会被入口拦截。

`project` 等步骤读取完成记录并跳过已有成果。更换相机解、格网或影像时，也使用新的工作目录，保持输出和输入方案一致。
