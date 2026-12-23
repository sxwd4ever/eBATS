# C0004 空冷评价入口

在项目根目录激活 conda `pgnn`。当前三目标策略和 49 点 Pareto 图使用 [C0037 的完整依赖顺序](../C0037/C0037.md)，图表写入 `out/C0004/`；固定结果说明见 [C0004 三目标报告](../../doc/C0004/C0004_equivalent_energy_results.md)。

`python -m cases.C0004.outlet_scan` 重算扫描，生成 `out/C0004/C0004R07_all.xlsx`。`python -m cases.C0004.gap_moo` 使用 data 中原扫描表作历史基准，生成 `out/C0004/C0004R07_gap_MOO.xlsx` 及同轮图；它保留历史四目标和补充风速方法，不替代当前三目标选择规则。

程序不覆盖原 data 表。其他历史分析默认继续读取明确指定的旧表，不自动以本机最新 out 文件替换输入。旧 notebook 执行前仍须逐项检查写入位置。候选整理以执行卡为准，不自行分配版本。
