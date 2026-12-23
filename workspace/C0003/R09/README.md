# HP02-C0003R09 待审核候选

ProjectID: HP02  
CaseID: C0003  
TargetRevID: R09  
Owner: Xin  
审核状态：待 Xin 审核；本包不是正式 data 归档。

用户已在对话确认以上目标号、ProjectID 和 Owner，本包据已提供的交付清单整理。不修改私人主卡或 LatestRevID，不将既有文件名推定为已批准结果。

## 内容与结果

output 是本案例筛选的结果文件，保留原文件名以维持来源对应关系。input/project 是实际代码、配置和必要输入的只读快照；input/replay_tables 是本轮已有热计算表，不是正式上游归档。展开配置见 input/resolved_cases.json，应用具体通道数、流量及几何以样本表为准，不将共享 case.json 中历史冷板误称为新优选配置。

三目标为 Eeq、峰温、电芯均温差，各样本组内极差归一化，等权 minimax；Eeq=E_BTMS+k_m*(m-min(m))。k_m=126.36930625392121 kJ/kg。液冷首轮 28 通道、70 g/s，几何 G8x3x400；空冷 2 m/s、6 mm。液冷原始热表为 A2 和固定现有散热器；空冷为既有 Matched 样本。二者不能据此直接进行绝对系统能耗比较。

C0037 的 sensitivity.xlsx/summary.json 同时保留历史 lambda 方法诊断，它不代表本轮三目标优选；现行三目标以 equivalent_energy summary 和 ranking 为准。全部样本与排位随交付保存。

## 来源和版本

程序基线 Commit: `bd3f30207e4ab33fe670f6c68ee53d0315076d7c`。工作树包含未提交修改；实际运行代码在 input/project 中逐文件固定，input/code_changes.patch 保存已跟踪文件相对 HEAD 的差异，不能仅 checkout 该 Commit 就声称与本包一致。快照同时包含必要的未跟踪源码。原始 out 的路径记录在 manifest 的 source 字段，不作为唯一复现依据。

历史来源包括 C0003R08 几何目录、C0004R07 两张扫描表、C0012 功耗公式来源、C0024R03 对象和任务源。所述 ResultID 是历史来源标识，本包不证明其已履行新流程审批。SourceResults 正式登记以管理员主卡为准。其他本轮候选不作为已归档上游；每包携带独立复核所需输入，单独审核。

## 复现和自检

在 eBATS 根目录使用 pgnn（版本见 environment.json）：

```powershell
python tools/reproduce_review_candidate.py workspace/C0003/R09 --work-dir out/C0003/review_R09
```

目标复算目录必须尚不存在。程序先校验本包清单和 SHA-256，再将 input/project 复制到 out 的独立目录，将 replay_tables 放入该副本 out，依次执行质量敏感度、功耗验证、三目标重排和 Pareto 绘图。命令及预期优选见 manifest。不会改写本候选、正式输入或发布接口。

该复现使用已有 36+100+49 点热表重新评价，并重算功耗及绘图中的 eps-NTU 参考响应，不是全量重跑热扫描。全量重算应在复算副本运行 `python -m cases.C0037.fixed_radiator` 和 `python -m cases.C0037.equivalent_energy`，按原运行说明执行，不能据此更新送审快照。

## 未决项与审核边界

validation.json 披露三项已有输入/参考不一致：C0024 设计负荷、C0009 热源比较和旧 Simulink 参考。测试并非全部通过。本包未修改模型公式、data、config 或 exchange 来消除这些差异。是否影响本轮可接受结论由审核人判断。

审核时核对样本数、优选身份、各指标单位及来源；检查复算报告的实际数值差异，不自行扩大原有容差。确认适用范围和未决项后，由 Xin 单独记录批准或退回决定。送审后如需修改，应先撤回本快照并沿用同号新快照，不直接覆盖本包。

manifest 是本次送审的只读文件快照，不是另一套日常案例登记表。RequiredFiles 为 manifest 列出的全部文件及 manifest.json 自身。Git 尚未提交/推送；离线包校验值另列在 doc/shared 的交付记录。不得将已解包后有变动的工作目录当作原送审快照。

## 审核入口与本包复算结果

[首轮图](output/equivalent_energy_operating.png)、[几何图](output/equivalent_energy_geometry.png)、[首轮全表](output/equivalent_energy_operating.xlsx)、[几何全表](output/equivalent_energy_geometry.xlsx)。

[独立复算报告](checks/verification.json)：从本包快照生成独立副本执行全部四步，185 个已存热表样本的评分数值最大差为 0，非支配成员、排名和优选身份保持一致，k_m 不变。复算日志保存于 checks/01.txt 至 checks/04.txt。该检查不代表完整热扫描或全部测试通过。

仓库 .gitattributes 保留工作区快照的原始字节，避免 Git 换行转换破坏清单校验值。
