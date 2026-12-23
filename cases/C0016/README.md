# C0016 换热与 CFD 复核入口

在项目根目录激活 conda `pgnn` 后运行 `python -m cases.C0016.park_validation` 或 `python -m cases.C0016.inlet_sensitivity`。

CFD 原始文件、历史验证表和任务输入保持在 data。新增表格及复核图片写入 `out/C0016/`，不覆盖历史数据或 doc 固定图片。inlet_sensitivity 继续读取 data 中原 C0016R01 表进行历史对照，不自动采用新生成的临时表。

本次仅调整输出路径，历史热源、入口条件和关联式的适用范围以对应报告为准。旧 notebook 执行前检查写入位置；正式交付按执行卡整理。
