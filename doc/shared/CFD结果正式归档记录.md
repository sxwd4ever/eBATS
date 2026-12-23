# C0014R01、C0015R02 正式归档记录

Xin 已在对话明确审核通过并授权归档、更新读取路径、清空本轮 workspace。提交内容已合并并 rebase 到当前 LC_update；交付快照 Commit 为 `08ba72fee5990349b22a60702b4adbae4c2f9566`。本记录为开发/归档交接，不代为修改私人主卡或虚构审批签字。

- [C0014R01 正式数据](../../data/C0014/R01/README.md)：10 个文件。
- [C0015R02 正式数据](../../data/C0015/R02/README.md)：12 个文件。

保存原始 Fluent 报告、整理 CSV、下发边界、1D 基准、来源说明及学生 README。新增 manifest 固定文件、来源 Commit 和审核范围；学生 README 原内容保留并追加归档通知。未增加程序副本，代码与原交付通过 Git 取回。其余文件逐字节迁移，未修改数值。

正式读取命令：`python tools/compare_selected_cfd.py`。对照图、逐秒数据与差异表写入 `out/C0009/selected_cfd_comparison`，和迁移前临时对照的所有指标完全一致。AC 仍为固定 2 m/s、30 电芯的体积均温；LC 是 7 通道/80 电芯子域的端面面积均温。热源逐秒等价性、AC case/data 末步 0.50 K 差异及其他交付缺项保留披露，不据归档认定全域极值或严格模型验证已完成。

现有 C0008/C0009 历史 notebook 保留原工况身份，新的正式结果通过上述入口读取，避免把面积平均冒称体积均温、把旧几何重标新几何。无需改变模型、config 或 exchange。

归档前工作区已有两份历史空冷 max/min.out 的未提交修改，均保持原样。迁移前记录的所有历史 data 文件哈希复核一致。工作树未执行 commit、reset 或 checkout；未修改 eBATSC。

核验通过后仅清理 workspace/C0014/R01、workspace/C0015/R02；完整提交仍可在上述 Commit 取回。私人主卡的正式版本登记由 Xin 完成，未创建下一目标版本。

最终检查：192 个既有 data 文件保持原哈希，59 个 Python 文件及 172 个 notebook 代码单元语法通过，两个正式归档清单完整性通过。归档文件不会被 Git 忽略；当前代码/文档差异检查通过。全工作树 diff 检查仍会报告两份事先已修改历史 .out 的 CRLF 行尾，本轮未改动或格式化它们。
