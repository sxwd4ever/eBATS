# C0012 与共享 Power 模块的来源核对

用户提供 C0012R00 计算验证报告，并确认它与 MATLAB 程序匹配。最初外部路径无法访问，现已从 doc/C0012 的副本提取正文并检查图 3、图 4。报告研究 1920 s 任务，称阶段平均功率最大偏差为 5.87 kW、2.09%。报告效率与当前共享库存在版本差异，详见 [C0037 更新评估](C0037_review.md)。原文档保留不改。

只读检查 eBATSC/lib/simulink/Power.slx，SLX 内有 47 段 MATLAB Function，包含任务轨迹、升力分担、旋翼功率、前向功率及阶段选择。它是现有物理功率模型。此前仅检查当前 MPC 的冻结 Excel 输入链，遗漏了共享库，不能据此认为仓库没有合适的整机模型。

已从原 XML 核对到以下数值与公式。

|模块|实现|
|---|---|
|Wing_Lift_Coefficient|机翼面积 21.114327272727273 m²，CL = L/(qS)|
|Induced_Drag_Coefficient|AR = 11，Oswald 系数 0.80，CDi = CL²/(πeAR)|
|Zero_Lift_Drag_Coefficient|基础 CD0 = 0.026619542307867682，巡航增加 0.0035|
|Hover_Induced_Velocity|4 个半径 1.95 m 旋翼，vi = sqrt(T/(2ρA))|
|Lift_Electrical_Power_Conversion|升力电机效率 0.92、ESC 效率 0.95|
|Acceleration_Force_Calculation|总质量 3175 kg，正加速度计 ma，负加速度取零|

这套模块与 C0037 的恒定升阻比 6 明显不同。其 CD0、诱导阻力和实际升力共同确定升阻比，旋翼诱导速度也由实际推力求得。将它用于质量扰动时，需要识别所有写死的 3175 kg 位置及其信号来源，冻结轨迹和效率，确认每个重量相关量均响应同一质量扰动。先复现 C0012，再计算导数。

eBATSC/doc/model/共享Power与Battery模块.md 记录共享库从旧副本提取，baseline、flow_strategy、linearization、mdot_scan、MPC_comparison、RLS 等模型使用库链接。文档报告迁移前后 1920 s 热模型基准在 1e-10 容差内一致。该结果验证库迁移一致性，不能替代 C0012 对 Park 功率的独立核验。当前完整回路 MPC 仍使用冻结任务输入，这与存在共享整机物理功率模块并不冲突。

后续已在 eBATS 建立 C0012 的源代码公式回放，并更新 C0037 的敏感度与 MOO 结果。本轮没有修改 eBATSC。当前实现尚未与原 MATLAB 时间序列直接对照，报告中的验证误差不直接转移到新实现。
