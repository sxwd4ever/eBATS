# C0014：优选空冷方案的CFD数据

当前正式结果为 [C0014R01](../../data/C0014/R01/README.md)，对应 C0004R08 新Nu/A2优选点：2 m/s、6 mm、初温/入口25°C、Park-1764s、单列周期域。max/min为最高/最低电芯体积均温，个别电芯ID与原生Fluent设置未提交，不沿用旧30电芯域及bat.1/bat.30标识。

## 输入与结果

- [参数说明](../../data/C0014/R01/input/input_specification.json)及[1D参考](../../data/C0014/R01/input/reference_1d.csv)：当前已知工况与C0008重现的参考曲线；1D两档供风与CFD固定入口的差别见比较报告。
- [结果目录](../../data/C0014/R01/results)：原始max.out/min.out及无虚构电芯ID的cell_mean_temperatures.csv。
- 上游归档：data/C0004/R08；热源为C0024任务定义引用的A2。

## 程序与复查

- 当前主线比较：`python -m cases.C0008.compare_cfd`，写out/C0008，详见[C0008说明](../C0008/README.md)。
- 汇总诊断：`python tools/compare_selected_cfd.py`，只写out/C0009/selected_cfd_comparison，已更新为当前C0014数据列与观测定义。
- 输入重建工具：`python tools/prepare_cfd_task_inputs.py C0014`，按归档哈希检查后仅写out/C0014/task_inputs；不覆盖现有CFD，不将1D可变供风重标为CFD固定入口。

旧同版本R01包应通过归档说明所列Git提交整体取回，不能与当前CFD拼接。案例管理、任务状态和审核登记统一在Obsidian Case Cards；本目录仅保存技术实现与复现说明。
