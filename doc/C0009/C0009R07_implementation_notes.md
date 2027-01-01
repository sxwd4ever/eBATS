> 历史技术实现说明；不是当前任务状态。当前程序与输入以案例README和Obsidian案例卡为准。

# C0009R07 代码与绘图更新说明

使用正式归档的选型结果和 CFD 报告，不修改 data 或已有物理模型。CLI 为 `python -m cases.C0009.compare_cfd`；原 EVAL/plot notebook 默认 `USE_ARCHIVED_COMPARISON=True`，从新增首个代码单元开始顺序运行。设为 False 执行保留的历史源代码，notebook 内已存输出仍属于原历史执行，未重标为新结果。

原有绘图布局、字体、双轴、阶段柱、配色、阴影、三角标记及600 dpi PNG/PDF保留；时间阶段改为指定1764 s任务。共享样式在 lib/validation_plot_style.py，数据准备在 lib/selected_validation.py。绘图前校验正式清单哈希、原始监视器与CSV一致性及时间网格，不自动丢弃重复时间或外推。

BASE使用同热源/同任务参考设计重放，具体配置记录在 sources.json。AC为1.5 m/s、5 mm参考设计；LC为EPS-NTU G8x3x380、20通道及既有BASELINE_CASE总流量，不复用旧1920 s温度轨迹。

当前仅为诊断对照：AC的固定CFD入口/缩小域/发热UDF，LC的端面面积均温及未独立确认的发热量，仍不能支持严格同工况验证。程序保持diagnostic_only状态；不能将数据加载或绘图成功称为任务卡全部验收通过。

输出目录 out/C0009：

- [阶段综合图](../../out/C0009/C0009R07_PARK25_LC_THERM_1D_EVAL_COMBINED_COMPARE.png)
- [全任务温度图](../../out/C0009/C0009R07_PARK25_LC_THERM_1D_EVAL.png)
- 同名PDF、逐秒aligned.csv、阶段stage_end.csv、metrics.csv及sources.json。

已执行四个EVAL/plot notebook的默认路径，全部成功；3项新测试通过，覆盖K/°C、重复时间拒绝、正式观测量回归、阶段端点和诊断状态。执行前后214个data文件哈希一致；没有更新固定评审图片或正式归档。

## 电芯均温口径补充

除原节点极值图外，默认入口新增 CELL_MEAN 阶段图与温度/温差双轴时序图。定义：bar(T_i)=sum_z(T_i,z)/N_z（当前64个均匀轴向节点）；CFD bar(T_i)的估计=(top_i+bottom_i)/2；DeltaT_bar=max_i bar(T_i)-min_i bar(T_i)。CFD仅对两只已监测电芯作估计，保留原统计局限。

- [均温与电芯间温差图](../../out/C0009/C0009R07_PARK25_LC_THERM_1D_EVAL_CELL_MEAN.png)
- [均温阶段综合图](../../out/C0009/C0009R07_PARK25_LC_THERM_1D_EVAL_CELL_MEAN_COMBINED_COMPARE.png)

1D的均温差从归档20个流向位置的电芯节点均值计算，并与原 cell_mean_spread_K 核对。基准设计仅增加观测输出，原轴向积分方程不变；同一模型可选返回逐电芯均温。最大 DeltaT_bar：1D 0.91084864 K，CFD估计2.33345135 K。任务末时1D冷热均温分别41.6438/40.7329 °C，CFD估计40.1494/37.8160 °C。新温度均值定义下的高温偏差也不能与原节点/端面高温曲线约0.19 K的差直接等同。
