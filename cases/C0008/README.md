# C0008 优选空冷方案的1D—CFD验证

## 1. 研究主线

对 C0004R08 新 Nu＋A2 优选点（2 m/s、6 mm、25°C、Park-1764s）重算1D，并比较 data/C0014/R01 中已归档的新 CFD。Xin 已确认 max/min 为最高、最低电芯体积均温，热源为 A2；不是全域节点极值。原 C0008.md 为旧管理/研究记录，不作为本轮数值配置。

## 2. 结果报告

[本轮技术报告](../../doc/C0008/C0008_new_C0014_comparison.md)；输出在 out/C0008，CFD已归档，C0008R02比较结果仍为out试算，不修改data或登记验收状态。

## 3. 参数配置

[case.json](case.json)引用1764s任务、阶段和新对象 `config/components/air_module_C0008R02.json`。旧 `air_module_selected.json` 的1.5m/s、2mm配置保留历史身份，不重标为新设计。计算时核对本案参数与C0004正式最优点一致。

## 4. 主线程序

|入口／函数|职责|
|---|---|
|[compare_cfd.py](compare_cfd.py)：run|本地1D重算、CFD读取、逐秒与阶段指标、原风格绘图；不再调用旧 selected_validation.run 的 AC 分支|
|原 EVAL / plot Notebook 的首个当前模式单元|调用本地run；False保留历史单元，不混用旧图和新输入|
|lib/air_outlet.py：AirOutlet|当前Nu、任务热源及两档出口下的空冷热响应；固定2m/s热边界补充对照|
|lib/selected_validation.py：checked_archive/read_report|只复用归档完整性与CFD时间/单位读取，不使用其历史Matched计算链|
|lib/validation_plot_style.py|复用两案已有阶段柱、双轴、字体、标记和PNG/PDF输出风格|

```powershell
python -m cases.C0008.compare_cfd
python -m cases.C0008.compare_cfd --no-plots
```

可用 `--cfd-dir` 显式指定同结构的候选目录；可使用归档根目录（results下的报告）或显式候选目录；须有max.out、min.out及C0014R01.md，不自动选择最新文件或回退旧归档。

## 5. 输入与跨案例引用

- `data/C0004/R08/manifest.json`、`output/AC_49.csv`：新Nu/A2已归档最优点，先检查归档哈希再重算核对峰温和温差。
- `data/C0014/R01/results/max.out`、`min.out`及上级`C0014R01.md`：本次正式CFD，1765行、0–1764s；K转°C，使用共同整秒，不平移或补造曲线。
- `cases/C0024/case.json`解析任务Excel、速度及供风策略；实际原Excel为A2，不用Matched。source JSON记录任务定义和热源哈希。
- BASE仅作同任务同A2下1.5m/s、5mm对照，不直接复用旧1920s温度历史。

## 6. 输出与生成程序

以下前缀均为 `out/C0008/C0008R02_PARK25_AC_THERM_1D_EVAL`，由本地compare_cfd.run生成：

|后缀|内容|
|---|---|
|`_aligned.csv`|逐秒1D、CFD冷热侧、各自温差、同步偏差、固定2m/s补充计算和BASE|
|`_metrics.csv`|热端、冷端、温差的峰值、偏差、RMSE和最大同步偏差|
|`_stage_end.csv`|当前任务八阶段末值|
|`_sources.json`|源哈希、输入确认、观测量定义、流速范围及守恒检查|
|`_COMBINED_COMPARE.png/.pdf`|原阶段末对照风格|
|`.png/.pdf`|全任务冷热侧及温差图；具体导出名称见绘图函数|

R02沿用原代码的开发标识，本轮不自行增加版本号或登记主卡。最终送审/归档以Obsidian中的目标与明确授权为准。

## 7. 辅助与历史

固定2m/s计算仅用于隔离实际供风与CFD固定入口速度的差异，不更改C0004优选或能耗。历史Notebook单元与旧C0014正式参考保留，不自动替代新候选。新入口未改C0009及液冷验证。
