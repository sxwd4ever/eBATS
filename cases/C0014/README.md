# C0014 CFD 更新任务入口

执行卡：[HP02-C0014R01](../../doc/C0014/C0014R01_task.md)。Owner 为 Liu Mingxin，截止 2026-12-24。按任务卡准备、计算并交 Xin 审核；案例版本由管理员指定，不根据历史目录猜测审批状态。

下发输入见 [workspace/C0014/R01/input](../../workspace/C0014/R01/input)。目前仅为输入准备区，尚无新 CFD 结果。正式计算等待上游通过审核归档及输入核对；前期几何/网格准备可先行。

输入导出实现为 `python tools/prepare_cfd_task_inputs.py C0014`，从冻结的 1D 候选读取并校验，在 out/C0014/task_inputs 重算边界与参考，不写 workspace；下发 input 快照不得由学生静默覆盖。Fluent 开发文件/journal/UDF 放本目录，临时输出放 out/C0014，按卡片 RequiredFiles 交同一目标目录。
