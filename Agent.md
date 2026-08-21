# 中国 O₃–PM₂.₅ 全国季节性 GWR 分析复现说明

本文档记录论文第 3.1 节从原始数据检查、季节聚合、OLS 基准分析、全国 GWR、诊断分析到论文级制图的完整过程。路径和参数以当前项目实际文件为准。

## 1. 研究目标与解释边界

研究目标是分析 2019—2025 年中国 O₃ 与 PM₂.₅ 的全国空间关联及其季节、年份差异，重点比较 2019、2021、2023 和 2025 年。

GWR 用于描述局地关联和空间异质性，不用于证明 O₃ 导致 PM₂.₅ 变化。论文中应使用 spatial association、local relationship、spatial heterogeneity 和 spatially varying coefficient 等表述。当前模型没有加入气象或排放协变量，因此不能把局地系数直接解释为独立化学机制、排放贡献或因果效应。

## 2. 项目结构

~~~text
F:\陈赛赛工作\论文思路\1\
├── Agent.md
├── 03_Code\
│   ├── 00_config.py
│   ├── 01_inspect_data.py
│   ├── 02_preprocess_data.py
│   ├── 03_build_seasonal_dataset.py
│   ├── 04_define_regions.py
│   ├── 05_run_ols.py
│   ├── 06_run_gwr.py
│   ├── 07_gwr_diagnostics.py
│   ├── 08_compare_regions.py
│   ├── 09_plot_gwr_results.py
│   ├── 10_validate_outputs.py
│   ├── 11_make_publication_figures.py
│   ├── _config_loader.py
│   ├── config.yaml
│   ├── environment.yml
│   └── utils\
├── 04_Results\
├── 05_Figures\
│   └── Standard_Map_Source\
└── 2023年地级\
~~~

## 3. 原始数据和安全约束

原始数据目录： G:\ChinaHigh

核心约束：

1. 原始数据只读。
2. 不修改、移动、重命名、覆盖或删除 G:\ChinaHigh 中的文件。
3. 不向 G:\ChinaHigh 写入中间数据或结果。
4. 所有结果写入当前项目的 04_Results 和 05_Figures。
5. 运行前确认工作目录为 F:\陈赛赛工作\论文思路\1\03_Code。
6. 不使用系统 Python，也不把包安装到 Anaconda 根环境。

本次数据检查识别到：

- O₃ 为逐日最大八小时平均浓度（MDA8）；
- PM₂.₅ 为逐日平均浓度；
- 单位为 μg/m³；
- 原始数据带有 scale_factor=0.1；
- 填充值包括 65535；
- 原始网格约为 0.01°，约 3571×6148；
- 全国高分辨率直接运行 16 组 GWR 计算量过大，因此采用 0.25° 聚合。

## 4. 独立 Anaconda 环境

### 4.1 实际环境

项目使用独立环境：

~~~text
环境名：china-o3-pm25-gwr
Python：3.11
实际解释器：D:\anaconada\envs\china-o3-pm25-gwr\python.exe
~~~

必须区分：

~~~text
D:\anaconada\python.exe
~~~

这是 Anaconda 根环境解释器，不是项目环境。

~~~text
D:\anaconada\envs\china-o3-pm25-gwr\python.exe
~~~

这是项目实际使用的干净独立环境解释器。

### 4.2 环境定义

环境文件： F:\陈赛赛工作\论文思路\1\03_Code\environment.yml

主要依赖：

- Python 3.11；
- numpy、pandas、scipy、xarray、netCDF4；
- rasterio、rioxarray、geopandas、shapely、pyproj；
- libpysal、esda、spreg、mgwr；
- statsmodels、matplotlib、seaborn、tqdm、pyyaml；
- pyarrow、openpyxl。

### 4.3 新电脑或新 Anaconda 中重建环境

以下命令仅用于首次创建环境：

~~~powershell
Set-Location 'F:\陈赛赛工作\论文思路\1\03_Code'
conda env create -f environment.yml
conda activate china-o3-pm25-gwr
~~~

如果环境已经存在：

~~~powershell
conda activate china-o3-pm25-gwr
~~~

检查解释器：

~~~powershell
python -c "import sys; print(sys.executable); print(sys.version)"
~~~

输出应指向 D:\anaconada\envs\china-o3-pm25-gwr\python.exe。

如果 conda 命令不可用，应打开 Anaconda Prompt，或初始化 PowerShell；不要因此改用系统 Python。

### 4.4 环境完整性检查

~~~powershell
conda activate china-o3-pm25-gwr
python -c "import numpy,pandas,scipy,xarray,rasterio,rioxarray,geopandas,shapely,pyproj,libpysal,esda,spreg,mgwr,statsmodels,matplotlib,pyarrow; print('imports_ok')"
~~~

空间包优先从 conda-forge 安装，以减少 GEOS、PROJ、GDAL 和 rasterio 的二进制兼容问题。mgwr、rasterio、geopandas 和 esda 可能受 Python、numpy、GDAL 或 PROJ 版本影响。

若环境损坏，先导出当前环境信息，再在明确确认后重建：

~~~powershell
conda activate china-o3-pm25-gwr
conda env export --no-builds > environment_observed.yml
conda deactivate
conda env remove -n china-o3-pm25-gwr
conda env create -f environment.yml
~~~

## 5. 数据检查与季节聚合

首先检查数据结构，不直接把全部高分辨率数据读入内存：

~~~powershell
Set-Location 'F:\陈赛赛工作\论文思路\1\03_Code'
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 01_inspect_data.py
~~~

检查内容包括文件格式、变量名、单位、经纬度、时间范围、分辨率、坐标系、缺失值和填充值。

重点年份：2019、2021、2023、2025。

季节定义：

~~~text
春季：3、4、5月
夏季：6、7、8月
秋季：9、10、11月
冬季：当年1、2、12月
~~~

本项目采用用户确认的同一年冬季定义：

~~~text
冬季2019 = 2019年1月、2月、12月
冬季2021 = 2021年1月、2月、12月
冬季2023 = 2023年1月、2月、12月
冬季2025 = 2025年1月、2月、12月
~~~

这不是“前一年12月加当年1—2月”的跨年气候学冬季。如果以后改用跨年定义，必须同时修改季节聚合脚本、结果文件名、图题和解释文字。

季节平均是 GWR 输入。每个格点在该季节有效日数达到至少 75% 才保留。90% 可作为敏感性阈值，但当前主结果使用 75%。

## 6. 模型设计

### 6.1 主模型

全国网格为基本空间单元：

~~~text
PM₂.₅ᵢ = β₀(uᵢ,vᵢ) + β₁(uᵢ,vᵢ) × O₃ᵢ + εᵢ
~~~

β₁(uᵢ,vᵢ) 表示局地 O₃–PM₂.₅ 空间关联系数。

### 6.2 对照模型

- 全局 OLS：提供全国平均关联基准；
- 单变量 GWR：当前主模型；
- 反向模型 O₃ ~ PM₂.₅：用于方向敏感性分析；
- 暂不加入气象和排放协变量；
- MGWR 预留为将来加入多变量后的扩展，不等同于当前 GWR。

### 6.3 GWR 参数

当前脚本使用自适应邻域的局地加权回归，主核函数为自适应双平方核。带宽候选为 25、50、100、250、500、1000 个邻近格点。通过交叉验证选择带宽，同时输出带宽搜索表。

当前多个组合的最优带宽落在候选下界 25，说明后续应扩展更小候选带宽并检查局地系数稳定性。该结果必须作为诊断信息报告。

## 7. 完整运行顺序

所有脚本均使用独立环境解释器：

~~~powershell
Set-Location 'F:\陈赛赛工作\论文思路\1\03_Code'

& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 01_inspect_data.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 03_build_seasonal_dataset.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 05_run_ols.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 06_run_gwr.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 07_gwr_diagnostics.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 09_plot_gwr_results.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 11_make_publication_figures.py
& 'D:\anaconada\envs\china-o3-pm25-gwr\python.exe' 10_validate_outputs.py
~~~

02_preprocess_data.py、04_define_regions.py 和 08_compare_regions.py 是预留或辅助模块。七大区域只用于 GWR 结果后处理比较，不作为全国主 GWR 的分区边界。

## 8. 脚本功能

| 脚本 | 功能 |
|---|---|
| 00_config.py | 基础配置入口 |
| 01_inspect_data.py | 检查原始数据结构、变量、单位、坐标和缺失值 |
| 02_preprocess_data.py | 预留的预处理入口 |
| 03_build_seasonal_dataset.py | 逐日数据按年份和季节聚合到 0.25°，应用 75% 有效日阈值 |
| 04_define_regions.py | 七大区域定义入口 |
| 05_run_ols.py | 运行 OLS 基准模型 |
| 06_run_gwr.py | 运行主方向和反向方向的自适应局地 GWR |
| 07_gwr_diagnostics.py | 计算 Moran’s I、残差和模型诊断 |
| 08_compare_regions.py | 七大区域后处理比较 |
| 09_plot_gwr_results.py | 输出按年份或季节组织的 GWR 图 |
| 10_validate_outputs.py | 检查结果文件完整性和数值有效性 |
| 11_make_publication_figures.py | 输出 A4 横向 4×4 论文级复合图 |
| utils/io_utils.py | 文件读取和路径辅助 |
| utils/spatial_utils.py | 空间处理辅助 |
| utils/statistics_utils.py | 统计辅助 |
| utils/plotting_utils.py | 绘图辅助 |

## 9. 结果目录和文件

季节数据：

~~~text
04_Results\Seasonal_Data\seasonal_grid_{year}_{season}.parquet
~~~

OLS 结果写入 04_Results\OLS。

GWR 结果写入 04_Results\GWR，主要文件包括：

~~~text
gwr_coefficients_{year}_{season}_PM25_on_O3.parquet
gwr_coefficients_{year}_{season}_O3_on_PM25.parquet
bandwidth_cv_{year}_{season}_{model}.csv
gwr_summary.csv
~~~

诊断结果写入 04_Results\Diagnostics。

绘图原始格点数据写入 05_Figures\Figure_Data：

~~~text
PM25_on_O3_all_grid_data.parquet
PM25_on_O3_all_grid_data.csv
O3_on_PM25_all_grid_data.parquet
O3_on_PM25_all_grid_data.csv
~~~

## 10. 边界文件和论文级制图

早期地图显示曾使用：

~~~text
F:\陈赛赛工作\论文思路\1\2023年地级\地级.shp
~~~

该边界文件为 EPSG:4326，含 372 个要素。它不再作为最终中国版图底图，也不用于将全国 GWR 拆分为地级市模型。

项目曾下载自然资源部标准地图服务系统提供的官方中国全图作为备查资料：

~~~text
比例尺：1∶740万
版式：横版
审图号：GS(2023)2766
~~~

官方文件和 TopoJSON 已下载到：

~~~text
05_Figures\Standard_Map_Source\
├── GS2023_2766_ChinaMap_1-740wan.zip
├── GS2023_2766\中国地图 1∶740万 (界线版 有邻国 无河流 线划(二).jpg
└── chinatopo_h.json
~~~

经检查，官方 TopoJSON 与当前 GWR 经纬度格点的投影配准存在偏移风险。因此，当前最终 Python 绘图脚本切回用户提供的 EPSG:4326 SHP 图层：2023 年地级边界、国家边界和九段线，直接与 GWR 格点叠加。南海小图改为透明、无白色背景和无边框，仅保留相关边界与九段线。

当前最终制图使用的图层：

~~~text
F:\陈赛赛工作\论文思路\1\2023年地级\地级.shp
F:\陈赛赛工作\论文思路\1\国界\国家矢量.shp
F:\陈赛赛工作\论文思路\1\九段线\九段线.shp
~~~

标准地图叠加专题数据后属于编辑或编制后的公开地图产品；投稿、公开展示前仍应由期刊编辑部或单位测绘管理人员确认是否需要送审，不能仅因为使用了标准地图就自动视为免审。

制图脚本：

F:\陈赛赛工作\论文思路\1\03_Code\11_make_publication_figures.py

A4 图为横向 4 行 × 4 列：行是 2019、2021、2023、2025，列是春、夏、秋、冬，子图编号为 (a)—(p)，使用共享色标并同时输出 PNG 和 PDF。

输出目录：

~~~text
05_Figures\Publication_A4\
~~~

主要输出：

~~~text
PM25_on_O3_A4_4x4_coefficient.png
PM25_on_O3_A4_4x4_coefficient.pdf
PM25_on_O3_A4_4x4_local_R2.png
PM25_on_O3_A4_4x4_local_R2.pdf
O3_on_PM25_A4_4x4_coefficient.png
O3_on_PM25_A4_4x4_coefficient.pdf
O3_on_PM25_A4_4x4_local_R2.png
O3_on_PM25_A4_4x4_local_R2.pdf
manifest.json
~~~

当前 A4 版为了消除四列之间的大面积空白，主图纬度范围裁为 18°–54°N，并在每个子图右下角增加 105°–123°E、3°–18.5°N 的南海插图，保留南海信息。主面板使用填充布局而不是严格固定经纬度宽高比，因此地图在水平方向有一定视觉拉伸。如果必须保持严格地理比例，应改用更少列、分组图或投影坐标布局，不能同时要求 4×4、严格比例和零空白。

## 11. 统计与空间诊断

必须保留和解释：

- 缺失值和异常值检查；
- O₃ 与 PM₂.₅ 单位统一；
- 栅格对齐和分辨率统一；
- OLS 全局基准；
- OLS 残差 Moran’s I；
- GWR 带宽搜索；
- 固定与自适应带宽敏感性；
- 核函数敏感性；
- 局地系数和局地 R²；
- 局地显著性及 FDR 多重检验；
- OLS 与 GWR 的 AICc、R²、调整 R² 和残差比较；
- 局地共线性；
- 边界效应和空间样本密度；
- 年份和季节的可比性。

当前结果中 OLS 残差空间自相关较强，GWR 残差空间自相关有所降低但仍可能显著。因此结果应强调空间格局和模型比较，不应把普通显著性直接解释为独立样本意义下的强证据。

## 12. 复现前检查清单

- [ ] 当前目录为 F:\陈赛赛工作\论文思路\1\03_Code；
- [ ] 使用 D:\anaconada\envs\china-o3-pm25-gwr\python.exe；
- [ ] G:\ChinaHigh 存在且只作为输入；
- [ ] 2023年地级\地级.shp 及配套文件存在；
- [ ] 年份为 2019、2021、2023、2025；
- [ ] 冬季为同一年 1、2、12 月；
- [ ] 有效日阈值为 75%；
- [ ] 分析分辨率为 0.25°；
- [ ] 主模型为 PM25 ~ O3；
- [ ] 反向模型为 O3 ~ PM25；
- [ ] 没有把 GWR 结果解释为因果效应；
- [ ] 运行后检查 04_Results、05_Figures 和日志；
- [ ] 不覆盖需要保留的既有结果，必要时使用带日期的备份目录。

## 13. 结果解释边界

当前分析可以支持：

- O₃ 与 PM₂.₅ 局地空间关联的方向和强弱；
- 关联系数在全国范围内的空间异质性；
- 年份和季节之间局地关系格局的比较；
- OLS 与 GWR 对空间异质性的拟合差异；
- 反向模型作为方向敏感性分析。

当前分析不能单独支持：

- O₃ 对 PM₂.₅ 的因果效应；
- 某区域的排放贡献率；
- 光化学过程或气象输送机制的确定性结论；
- 未控制气象和排放条件下的独立污染物作用；
- 将局地系数直接视为化学反应速率或源解析结果。

后续若要讨论形成机制，应加入气象和排放协变量，并考虑空间依赖、时间重复观测、变量尺度差异、空间交叉验证以及敏感性分析。届时可把多变量 GWR 和 MGWR 作为扩展，而不是替换当前单变量全国 GWR 的描述性主结果。
