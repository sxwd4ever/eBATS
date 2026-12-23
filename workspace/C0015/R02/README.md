# C0015R02 液冷 CFD 结果交付说明

项目 HP02，提交人 Liu Mingxin，审核人 Xin，截止日期 2026-12-24。本次整理的是 1,764 s PARK25 任务中 3 号和 79 号电芯的端面温度，当前为本地候选成果。见 [C0015R02 执行卡](../../../doc/C0015/C0015R02_task.md)。

## 本次实际工况

- Fluent case 为 `finallc.cas.h5`。文件由 Fluent 22.1 Build 10213 保存，瞬态时间步长为 1 s。计算域包含 80 个电芯固体域、冷板、垫片及 7 条并联水道，网格共 3,305,976 个单元。
- 由进、出口网格面坐标核对，单通道宽 8 mm、高 3 mm，两端间距 400 mm。每个入口均设置 0.1044 m/s。按水密度 998.2 kg/m³ 和入口截面积折算，单通道约 0.00250 kg/s，7 通道计算域合计约 0.0175 kg/s，对应完整 28 通道冷板约 0.0700 kg/s。此为按边界设定折算的流量。
- 7 个入口均挂接 `c0015r02_water_inlet_temp`。源文件 `C0015R02_dynamic_water_inlet_temperature.c` 中的 1,764 个入口温度与 [下发时序](input/boundary_schedule.csv) 逐点一致，由 25.00 °C 起，最高为 29.06 °C。
- 电芯能量源挂接原电热 UDF `battery_heat_source`，源文件为 `PARK25_1764s_udf.c`。执行卡的 1D 对照采用预先导出的 A2 发热时序。比较两者温度误差前，还需核对每秒发热量。
- 正式上游为 `HP02-C0003R09`，归档位置为 `data/C0003/R09/`。下发输入的文件大小和 SHA-256 均已按 [输入清单](input/manifest.json) 核对，归档清单与 [上游发布说明](input/source_release.json) 一致。输入说明里的待审状态是准备时的记录。

## 温度结果

| 文件 | 内容 | 单位 |
| --- | --- | --- |
| [bat3max-rfile.out](results/bat3max-rfile.out)、[bat3min-rfile.out](results/bat3min-rfile.out) | 3 号电芯顶面、底部垫片接触面面积平均温度 | K |
| [bat79max-rfile.out](results/bat79max-rfile.out)、[bat79min-rfile.out](results/bat79min-rfile.out) | 79 号电芯顶面、底部垫片接触面面积平均温度 | K |
| [cell_endface_temperatures_bat3_bat79.csv](results/cell_endface_temperatures_bat3_bat79.csv) | 两个监测电芯的端面面积平均温度，按时刻和电芯编号记录 | °C |

四份报告与原始导出逐字节一致。每条曲线均覆盖 0–1,764 s，共 1,765 个采样点。CSV 逐点与原报告的温度换算一致，且原报告末步温度与 case 保存的四个对应监视值一致。文件名中的 `max` 和 `min` 指上述两个监视面。3 号、79 号电芯的顶面温度峰值分别为 41.47 °C 和 43.37 °C，均出现在 1,763 s。

## 自检与待补

- 执行卡的 16 项 RequiredFiles 中，目录已具备 README 和 4 个下发输入文件。尚缺几何、求解设置、原件清单、全域温度和全部电芯均温、流动及守恒数据、数值检查、两张对照图和审核报告。当前端面温度可用于对照对应位置的温度。
- 实际运行机器、运行或启动命令、对应程序提交、配套 data 文件及原件的共享取回凭据待补。计算和复算的临时输出放在 `out/C0015/`。
