# C0017 运行入口与历史来源

本说明只记录现有入口，不登记审批状态、Owner 或目标版本。CaseID、历史 ResultID 的含义及当前可写范围以管理员主卡和执行卡为准。

在仓库根目录使用 conda `pgnn`（Python 3.11.14）。notebook 从上到下执行，默认结果写入 `out/C0017/`。原输入和历史归档保留在 data。历史绘图入口仍读取其指定的 data 表，不会自动切换到新试算结果。

现有 notebook：

- [C0017R00_plot.ipynb](C0017R00_plot.ipynb)
- [C0017R00_ZHANG24_LC_THERM_1D_VAL.ipynb](C0017R00_ZHANG24_LC_THERM_1D_VAL.ipynb)

规则见[项目入口](../../README.md)及[历史路径映射](../../doc/shared/历史路径映射.md)。固定文档和图只按授权更新；试算不写 data，不发布 exchange，不创建目标版本。

## Axial-node sensitivity

Owner for this task: Sui Xin. Assigned TargetRevID: R01.

```powershell
python -m cases.C0017.node_sensitivity --target-rev R01 --owner "Sui Xin"
```

Run from the eBATS root using conda `pgnn`. Results are written only to
`workspace/C0017/R01/node_sensitivity/` for review, not to `data/`.
Use `--trial` instead of `--target-rev` for validation under `out/C0017/node_sensitivity/`.
`--overwrite` explicitly replaces an existing local result set; do not use it on a fixed submitted snapshot.

The independent `lib/node_sensitivity.py` runs the case callback at 4, 8, 16, 32,
64 and 128 nodes and compares the complete hot-end, cold-end and simultaneous
temperature-difference histories. All three changes must be below 0.1 K when
doubling a node count. This does not verify time-step independence or radial resolution.

Outputs: `summary.csv`, `histories.csv`, `refinement.csv`, `metadata.json`, `README.md`.
The metadata includes geometry, input/source hashes, environment, actual command
and Git state. Plotting is handled by `Paper_eBATS/Python/node_sensitivity.ipynb`.

This sweep retains the original 15-cell/20-segment map, 1200 s heat profile, direct contact and pass-entry correlation with its existing 1.20 correction.

## 当前归档输入

已按2027-01-01授权将本次节点敏感性数据归档至 `data/C0017/R01/node_sensitivity/`。正式绘图/分析读取该目录；重新试算请使用 `python -m cases.C0017.node_sensitivity --trial`，不自动重建已归档目标的workspace包。当前卡片版本和任务状态仅在Obsidian维护。
