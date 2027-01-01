# C0016 换热与 CFD 复核入口

在项目根目录激活 conda `pgnn` 后运行 `python -m cases.C0016.park_validation` 或 `python -m cases.C0016.inlet_sensitivity`。

CFD 原始文件、历史验证表和任务输入保持在 data。新增表格及复核图片写入 `out/C0016/`，不覆盖历史数据或 doc 固定图片。inlet_sensitivity 继续读取 data 中原 C0016R01 表进行历史对照，不自动采用新生成的临时表。

本次仅调整输出路径，历史热源、入口条件和关联式的适用范围以对应报告为准。旧 notebook 执行前检查写入位置；正式交付按执行卡整理。

## 当前R05正式输入

1D工作簿为 `data/C0016/R05/output/C0016R05_PARK25_AC_THERM_1D_VAL.xlsx`，CFD为 `data/C0011/R02/results/{avg,max,min}.out`。当前两个Notebook已改为上述正式读取路径；计算Notebook的新结果只写out/C0016，不直接覆盖归档。park_validation/inlet_sensitivity仍是历史方法诊断，不能作为R05正式复现入口。管理日志及任务状态只在Obsidian案例卡维护。
