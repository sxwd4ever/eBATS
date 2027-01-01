# C0004 空冷设计扫描与优选

本文路径除 Markdown 链接外均相对项目根目录。运行环境：conda `pgnn`（Python 3.11、CoolProp、NumPy、pandas、SciPy、Matplotlib、openpyxl）。

## 1. 研究主线

**热源默认约定：Park-1764 s 采用 A2。** 除非用户明确指定，不再使用 Matched 进行新扫描或优选；本轮报告中的 Matched 计算仅用于隔离 Nu 修正影响的历史对照，不作为后续默认输入。

在 Park 任务下比较入口风速与电芯间距，按峰温、电芯均温差、等效能耗三个目标筛选。当前正式结果为 **R08：49 个样本，2 m/s、6 mm 折中点**。历史 R07 四目标结果仅作对照，不替代当前三目标结论。

本轮已按 Xin 指令将 A2＋新 Nu 结果覆盖归档至 R08。旧 Nu / Matched 结果从 Git 提交 `3722151f7039643c3571f821bfe2bb5bba04725c` 追溯，不另存一套正式版本。默认绘图和评分读取 data；outlet_scan 重算只写 out，采用新扫描时必须显式传入新表。详见 [Nu 更新影响报告](../../doc/C0004/C0004R08_Nu_impact.md)。

当前主线为：**明确版本的热性能/能耗表 → 等效能耗与三目标评分 → Pareto 图和优选对照 → 案例报告**。只改图可直接读已评分归档表，不必执行前面的计算。

## 2. 案例结果报告

- [当前 R08 新 Nu＋A2 结果报告](../../doc/C0004/C0004R08_Nu_impact.md)：本次归档结果及排序变化。
- [此前三目标结果报告](../../doc/C0004/C0004_equivalent_energy_results.md)：旧 Nu 历史结论，仅供溯源。
- [R08 正式归档说明](../../data/C0004/R08/README.md)：审批来源、结果范围与复现限制。
- [历史 R07 评估报告](../../doc/C0004/C0004R07_review.md)：历史四目标及联合扫描分析。
- [本轮架构审核说明](../../doc/C0004/architecture_review.md)：程序拆分和数值核验；待人工审核。

## 3. 案例参数配置

| 配置 | 内容与适用范围 |
|---|---|
| [case.json](case.json) | 新热扫描参数；引用电池、20×16布局、空气物性、边界、评价限值、任务和空冷组件 |
| `config/components/air_module_C0004R07.json`、`config/models/air_module_PARK25.json` | 空冷组件与模型设置，由 case.json 引用 |
| `settings.SCAN_VALUES` | 当前为七档风速、五档温度、七档间距，共245点；25°C切片49点用于主线排名 |
| `data/C0004/R08/configuration/resolved_cases.json` | 正式结果的配置快照；与当前可编辑配置分别识别 |
| `data/C0004/R08/source_inputs.json` | 正式输入的路径、哈希与 Git 提交，完整历史复现以此为准 |

**归档 R08 与本轮重算输入不同，不能混淆。** 旧 Nu 归档曾采用 Matched；本次已按明确授权覆盖为新 Nu＋A2，旧输入仍可通过指定 Git 提交追溯。

## 4. 与主线配套的程序集

目录身份固定：本案根目录放当前主线；`history/` 放已被替代但可复查的程序；`scratch/` 只放一次性试算（默认不纳入 Git），输出到 `out/C0004/scratch/`；稳定回归测试放根 `test/`。不得将历史程序误称临时程序，迁移不改变其结果身份。

| 层次 | 程序／主要子程序 | 职责与调用关系 |
|---|---|---|
| 当前人工调图入口 | [plot.ipynb](plot.ipynb) | 读取输入 → 生成底图 → 局部样式 → 确认导出，分单元执行；可反复单独调整字号、坐标轴与图例；与 plot.py 共用绘图及 export_figure，不重算或重新评分 |
| 当前自动重绘入口 | [plot.py](plot.py)：`run()` | 读明确指定的 AC 表，调用 highlights、plot；不重新评分、计算 k_m 或求解液冷 |
| 当前重评分入口 | [evaluate.py](evaluate.py)：`evaluate()`、`sha256()` | 读 R08 表与冻结 k_m，调用 rank，写试算表和来源 |
| 共用评分 | [lib/design_selection.py](../../lib/design_selection.py)：`rank()` | 质量转等效能耗、全候选归一化、非支配标记和 minimax；调用 `cases/C0003/C0003_pareto.py::nondominated_mask()`，只复用算法，不读取 C0003 结果 |
| 共用绘图 | [lib/design_pareto_plot.py](../../lib/design_pareto_plot.py) | `highlights` 选择极值、minimax 和 Park 对照；`design_groups` 建立分组；`draw_groups`、`separate_labels` 绘制和避让；`plot` 组织双子图、导出图片与分组表；`label` 格式化图例 |
| 新热扫描入口 | [outlet_scan.py](outlet_scan.py)：`scan()` → `sweep()` → `export()` | 从配置读取网格，逐点计算，再导出 Excel；不是默认改图入口 |
| 空冷热/供风模型 | [lib/air_outlet.py](../../lib/air_outlet.py)：`AirOutlet`、`summarize()` | 计算风量、两档出口、风扇/推进功率及热响应；复用 `lib/air_resistance.py::AirBank`、`lib/BTMS_model.py` 的换热函数、`lib/lc_loop_full.py::OutletAreaController` |
| 配置与任务读取 | `lib/config_io.py::load_case()`；`lib/lc_loop_full.py::load_liquid_loop_case()` | 后者通过 `lib/thermal_exchange.py::read_loop_profile()` 解析 C0024 共享对象与任务 |

C0037 的 `equivalent_energy.py`、`case_pareto_results.py` 继续调用同一套共用评分/绘图函数；无需为 C0004 单独复制算法。共用样式改动会影响 C0003 的后续重绘。

### 独立运行命令

在项目根目录执行：

```powershell
# 重绘本轮 R08 已生成的三目标结果
python -m cases.C0004.plot

# 对本轮 R08 扫描表评分；不重新运行热模型
python -m cases.C0004.evaluate

# 使用刚重算的新表时，必须显式指定
python -m cases.C0004.evaluate --input out/C0004/R08/AC_49_scanned.csv

# 明确选用试算评分表重绘；不会自动寻找最新 out
python -m cases.C0004.plot --input out/C0004/R08/AC_49_evaluated.csv

# 新热扫描：必须先确认配置、热源与网格
python -m cases.C0004.outlet_scan
```

`evaluate --km-kj-kg 数值` 可显式试算质量敏感度，单位 kJ/kg。未指定时读取归档冻结 k_m；默认热性能来自归档的新 Nu＋A2切片；新扫描需显式传入。

## 5. 计算所需输入与跨案例引用

| 计算任务 | 必需输入 | 跨案例关系及限制 |
|---|---|---|
| 当前默认重绘 | `data/C0004/R08/output/AC_49.csv` | 已归档的新 Nu＋A2 49点评分表；试算图需显式指定 --input |
| 试算表重绘 | `--input` 指定的已评分 CSV | 必须有49个唯一 design 以及绘图所需指标/评分列；由调用者明确选择 |
| 当前重评分 | `data/C0004/R08/output/AC_49_scanned.csv`（或 --input 显式输入），加 `data/C0004/R08/output/equivalent_energy_plot_sources.json` | 只读取来源记录中的 `mass_sensitivity.km_kJ_kg=126.36930625392121`；该系数源于 C0037/C0012 飞机功率模型，不重新运行它们。JSON 中的 LC 与 EPS-NTU 条目不参与本入口 |
| 新热扫描 | `cases/C0004/case.json` 引用的配置，**另读取** `cases/C0024/case.json` 及其系统、任务对象 | C0024 提供任务 time/heat/speed 和共用供风/出口参数；因此不是只靠 C0004 配置即可完整定义。C0004 的扫描温度、风速、间距来自本案配置 |
| 当前任务源文件 | `data/missions/PARK25_1764s.json` → `data/MD05E070207A2  data_power gen_single cell_Liu_20261217.xlsx` 的 `Sheet1/Qbat(W)` | Excel 为单电芯热源；速度阶段由任务 JSON 指定；实际新扫描随 C0024 选择的任务解析，不应仅凭此处文件名假定输入未变 |
| 历史 R07 联合图 | `data/C0004/C0004R06_gap_MOO.xlsx`、`C0004R07_gap_MOO.xlsx`、`C0004R07_all.xlsx`；当前 case.json 中的评价限值 | 前两表读取 Seven gaps、Step 0.01 mm 等指定 sheet；R07 另读 2.25 m_s、2.25 dense。旧表不自动换成本地最新 out |

R08 的审核快照提交见 [正式归档说明](../../data/C0004/R08/README.md)，输入哈希见 source_inputs.json。归档 JSON 中保留的旧 out 路径是历史来源记录，不要求恢复这些临时目录。

## 6. 实际输出及生成程序

本轮主线输出均位于 `out/C0004/R08/`；历史输出仍在 `out/C0004/`。新扫描生成 `scan.xlsx`、`scan.csv`（245点）、`AC_49_scanned.csv`（25°C49点）、`scan_sources.json` 和 `resolved_inputs.json`。标为“已核验”的文件在架构整改时实际生成并检查；其他条目按程序代码列出，不表示本轮重新运行。已有同名 out 文件不自动获得正式身份。

| 输出文件 | 生成程序／函数 | 状态与用途 |
|---|---|---|
| `equivalent_energy_air.pdf`、`.png` | `plot.ipynb` / `plot.py::run` → `design_pareto_plot.plot`、`export_figure` | 已核验；当前三目标双子图 |
| `equivalent_energy_air_groups.csv` | `plot.py::export_figure` → `design_groups` | 已核验；49点分组与变化参数 |
| `equivalent_energy_air_highlights.csv` | `plot.ipynb` / `plot.py` → `highlights`、`export_figure` | 已核验；极值、minimax、Park对照 |
| `plot_sources.json` | `plot.py::export_figure` | 已核验；明确输入哈希、入口与绘图实现哈希 |
| `AC_49_evaluated.csv`、`evaluation_sources.json` | `evaluate.py::evaluate` | 已核验；重新评分及系数/输入来源；不改变热性能 |
| `scan.xlsx`、`scan.csv`、`AC_49_scanned.csv` | `outlet_scan.py::scan/export` | 本轮已重算；归档表不覆盖 |
| `C0004R07_unscreened_surface.pdf`、`.png` | `history/gap_comparison.py::joint_pareto/save` | 已核验；历史四目标图；用 `--surface-only` 只生成此两文件 |
| `C0004R07_unscreened.xlsx`、`..._front.pdf/.png`、`..._performance.pdf/.png` | `history/gap_comparison.py::compare`、`gap_moo.plot_pareto`、`performance` | 完整历史入口还生成这些表/图；本轮未重新生成全部文件 |
| `architecture_validation.json` | 本轮独立命令核对 | 已核验；记录49点评分与归档一致、k_m=0极限和共用函数核查；不是固定生产程序的常规输出 |

正式 R08 文件在 `data/C0004/R08/output/`，现包含新 Nu＋A2的245点扫描、49点评分、图件及来源。归档 Excel 在本次明确授权归档时由当前新表和突出点表汇总，包含 Candidates、Highlights、All_245；日常 plot.py 仍只重绘，不更新归档 Excel。

修改历史 surface 的字体、坐标轴、图例和标记：定位 `history/gap_comparison.py::joint_pareto()`；分辨率定位 `save()`。修改当前三目标图：定位 `lib/design_pareto_plot.py::plot()`。

## 7. 辅助测试、历史/临时计算及其输出

| 程序／记录 | 输入与输出 | 定位 |
|---|---|---|
| `test/test_equivalent_energy.py` | 合成样本；标准 unittest 文本输出，无常规结果文件 | 固定质量/能耗平移不变性、k_m=0极限、减重与节能平衡；`python -m unittest discover -s test -p test_equivalent_energy.py` |
| `history/gap_comparison.py --surface-only` | 第5节历史输入 → 第6节 surface PDF/PNG | 历史结果重绘；不重新求解热模型，不更新其他图或工作簿 |
| `history/gap_moo.py` | R07_all归档表及配置；调用 sweep 重算细间距、2.25m/s与临界风速 | 历史四目标诊断；输出 `C0004R07_gap_MOO.xlsx`、`C0004R07_pareto.pdf/.png`、`C0004R07_minimax.png`；不是纯绘图入口 |
| `history/outlet_maps.py::plot_all` | `data/C0004/C0004R07_all.xlsx` → `C0004R07_combined.pdf/.png`、`..._fan.pdf/.png`、`..._maps.pdf`、`..._4p5.png` | 历史多温度/风速图谱，不替代当前三目标图 |
| `history/C0004_PARK25_AC_1D_SCAN.ipynb`、`history/C0004_PARK25_AC_1D_SCAN_plot.ipynb` | 历史扫描与绘图；具体输入/文件名以各单元设置为准 | 保留旧工作记录，运行前逐项检查；不作为当前主入口 |
| `out/C0004/architecture_validation.json` | 本轮独立核对结果 | 一次性维护核验记录，不是新增研究结果 |
| `out/C0004/*preview*`、`*small*`、旧 R01–R06 图表、`fontlist-v390.json` 等 | 本地历史/预览/缓存残留；部分生产入口未在本轮核定 | 不纳入主线，不凭文件名认定来源，不自动迁移、删除或作为正式结果引用 |

数据流遵守 `data 只读 → out 本地生成 → workspace 送审 → 明确批准后归档`。目录与文档改造不升版、不改写正式结果；对应开发规则已写入项目 AGENTS.md，其他案例仅在后续新建或修订程序时按规则整理。

历史程序迁移前后的名称及命令见 [history/README.md](history/README.md)；临时程序约定见 [scratch/README.md](scratch/README.md)。旧报告中的旧路径保留其历史语境，不增加兼容包装脚本。

本轮可复现 Nu/热源对照：`python -m cases.C0004.nusselt_impact`。程序取归档提交中的旧 Nu 函数，并分别复算旧/新 Nu 与 Matched/A2 条件；输出 `out/C0004/R08/oldNu_A2.csv`、`oldNu_Matched.csv`、`newNu_Matched.csv`、`ranking_comparison.csv` 和 `nusselt_impact.json`。仅在该进程内临时替换旧 Nu，结束后恢复当前函数，不改写公共代码或物理边界。
