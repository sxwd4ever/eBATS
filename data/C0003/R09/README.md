# HP02-C0003R09 正式结果

ProjectID: HP02；CaseID: C0003；RevID: R09；Owner/审核人: Xin。

## 审核及来源

Xin 已在对话明确要求将三个案例关键成果归入 data，并以 Git 保存程序。批准的精简范围为 output 全部文件、配置、输入来源、环境、自检及本说明，不保存重复源码。审核快照 Commit：`a981f1650ac0a6d49312e9d8d49f4ecab606a6a5`；原快照为 `workspace/C0003/R09/`，完整历史内容可通过该 Commit 取回。原待审 manifest 的校验值见 source_inputs.json。

代码与原始输入也由该 Commit 固定。当前工作树的后续路径维护不等同该计算版本；归档操作 Commit 将由提交时确定，不能在本文件预填。Git 中的工作区快照不是本目录的运行依赖。

## 关键结果与范围

液冷三目标优选为 28 通道、70 g/s、G8x3x400；空冷为 2 m/s、6 mm；k_m=126.36930625392121 kJ/kg。温度单位 °C、温差 K、质量 kg、任务能耗 kJ。每组按 Eeq、峰温、电芯均温差极差归一化后取 minimax；原始数据、评分和图表见 output。

液冷为 A2 热源和现有固定散热器，空冷为既有 Matched 样本，不能据此直接比较两者绝对系统能耗。C0037 的 mass_sensitivity_summary.json 和 sensitivity.xlsx 含历史 lambda 诊断，现行策略见 equivalent_energy_summary.json 和 ranking.xlsx。

配置快照在 configuration/resolved_cases.json；其中共享组件可能仍是历史 G8x3x410，实际选定几何/流量以样本表为准。source_inputs.json 记录实际输入相对路径、字节哈希及代码版本；原始输入已由 Git 固定，不重复复制整套工程。

## 复现与验证

当前程序默认从这三个归档版本读取，试算和重绘只写 out。`python -m cases.C0037.equivalent_energy --rerank` 可从正式热表重新评分；`python -m cases.C0037.case_pareto_results` 可重绘。

复现审核时的完整代码版本：运行 `python tools/reproduce_archived_results.py --work-dir out/C0037/archive_replay`；目标目录须尚不存在。该工具从上述 Git Commit 取回实际程序和原始输入，在独立 out 副本复算，不修改本归档。采用已有热表重新评分，不是全部重跑热扫描。

原独立复算报告见 verification.json；三项已有热源/历史参考差异见 validation.json，不据归档宣称所有测试通过。正式读取时应核对 manifest.json；已归档错误通过独立审核记录和新版本修正，不覆盖本目录。
