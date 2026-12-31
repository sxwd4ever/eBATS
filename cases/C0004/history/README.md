# 历史研究程序

从案例根目录迁入，原文件名保持不变。只修复迁移所需的项目根路径和导入；不是删除研究记录或重新批准历史结果。

| 原根目录文件 | 当前运行方式／用途 |
|---|---|
| gap_comparison.py | `python -m cases.C0004.history.gap_comparison --surface-only`：重绘历史四目标 surface；不带参数则生成全部历史对照 |
| gap_moo.py | `python -m cases.C0004.history.gap_moo`：历史细间距、扩展风速、临界风速计算；会重算热模型 |
| outlet_maps.py | `python -m cases.C0004.history.outlet_maps`：历史多温度/风速图谱 |
| C0004_PARK25_AC_1D_SCAN.ipynb | 原历史扫描记录，运行前检查单元输入和写入位置 |
| C0004_PARK25_AC_1D_SCAN_plot.ipynb | 原历史图谱 Notebook，调用迁移后的 outlet_maps |

生成结果仍写 `out/C0004/` 的既有历史文件名。当前三目标人工绘图使用上级 `plot.ipynb`，不要以本目录程序替代当前选择方法。旧报告中的旧入口可按本表查找；未保留同名包装脚本。
