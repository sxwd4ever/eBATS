# C0002 运行入口与历史来源

本说明只记录现有入口，不登记审批状态、Owner 或目标版本。CaseID、历史 ResultID 的含义及当前可写范围以管理员主卡和执行卡为准。

在仓库根目录使用 conda `pgnn`（Python 3.11.14）。notebook 从上到下执行，默认结果写入 `out/C0002/`。原输入和历史归档保留在 data。历史绘图入口仍读取其指定的 data 表，不会自动切换到新试算结果。

现有 notebook：

- [C0002R00_PARK25_LC_1D_VAL.ipynb](C0002R00_PARK25_LC_1D_VAL.ipynb)
- [C0002R01_PARK25_LC_1D_VAL.ipynb](C0002R01_PARK25_LC_1D_VAL.ipynb)
- [C0002R01_Plot.ipynb](C0002R01_Plot.ipynb)

规则见[项目入口](../../README.md)及[历史路径映射](../../doc/shared/历史路径映射.md)。固定文档和图只按授权更新；试算不写 data，不发布 exchange，不创建目标版本。
