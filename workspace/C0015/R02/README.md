# C0015R02 CFD 输入准备区

Owner: Liu Mingxin；截止日期：2026-12-24。执行任务卡见 [任务卡](../../../doc/C0015/C0015R02_task.md)。

本目录已补充 C0015R02 液冷 CFD 的端面温度结果，尚未送审。`results/` 收录 3 号和 79 号电芯的四份 Fluent 原始报告，以及整理后的 `cell_endface_temperatures_bat3_bat79.csv`。温度为顶面和底部垫片接触面的面积平均值，覆盖 0–1764 s。原始报告使用 K，CSV 使用 °C。

学生从此处只读输入，计算过程放在 `out/C0015/`。完成后在同一目标目录补齐任务卡 RequiredFiles 并交 Xin 审核。

上游 C0003R09 正待 Xin 审核，SourceCandidates 不等同正式 SourceResults。正式 CFD 运行和正式对比须等待上游获批归档并核对输入校验值；前期可检查 CAD、网格、边界加载和监视器，相关试算必须标注为未审输入试算。

boundary_schedule.csv 按 [start_s,end_s) 逐段恒定，温度单位 °C，Fluent 如要求 K 必须加 273.15。heat_W_cell 是每个电芯功率，heat_W_m3 是按圆柱体体积换算的体积源，不能再乘模组数量。

input/manifest.json 固定准备输入的来源及字节；学生不得静默改写。上游有变更时先联系 Xin，保留旧快照再重新下发。

## 上游已发布

上游已正式归档，见 [源发布说明](input/source_release.json)。原曲线与从正式源重新导出的文件逐字节一致，输入内容未变。原文的“待上游审核”说明反映准备时状态，现以本补充通知及任务卡末节为准。
