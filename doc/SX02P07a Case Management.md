# 项目级数据案例命名规范与 Case 管理说明

## 0. 升级历史

| 时间         | 内容                                                                        |     |
| ---------- | ------------------------------------------------------------------------- | --- |
| 2026-07-07 | 基于同Chatgpt的讨论，生成初始版本                                                      |     |
| 2026-07-09 | 结合项目 [[HP02 eVTOL Battery Thermal Management]] 实际情况微调结构、调整错误，并发布给学生实验学习   |     |
| 2026-08-01 | 在结果文件名中增加 `ASP` 字段，用于表示案例主要研究的特性类别；补充 `UNSP` 和 `INTG` 的解释及缺失 `ASP` 时的解读规则 |     |
| 2026-10-14 | 将主注册表由 Excel 迁移为 Obsidian Case 卡片与 Base；增加版本合并、案例关系、卡片交接和动态显示名称规则         |     |
| 2026-12-22 | 按案例下发与审批，统一临时、候选和正式路径。配套 [[SX02P07b Project Directory Convention]]        |     |
| 2026-12-22 | 明确同一案例只保留一个在制目标号，归档前反复修改不升版。                                              |     |
| 2026-12-22 | 按角色明确下发、开发、提交、审核和归档职责，纳入 Codex。                                           |     |

相关文件：

- [[14 Case_Template_Simple]]：Case 卡片模板；
- [[CaseRegistry.base]]：Case 浏览与管理视图。

> [!note]
> 为保持既有案例和结果链接稳定，继续采用四位 `CaseID`（如 `C0008`）和两位 `RevID`（如 `R01`），不再缩短既有编码。

## 1. 适用范围

本规范用于管理单一项目内部产生的数据案例文件，包括但不限于：

- 文献数据；
- CFD 仿真结果；
- 0D / 1D 模型结果；
- eps–NTU sizing 计算结果；
- 实验原始数据；
- 实验处理后数据；
- 参数扫描结果；
- 论文图表数据；
- 开发人员提交的中间结果与最终结果。

本规范采用“项目级 Case Registry”的思想。每个项目维护一组 Obsidian Case 卡片，而不是所有项目共用一个全局注册表。

每个 Case 对应一张 Markdown 卡片；同一 Case 的多个 Revision 合并记录在同一张卡片中。卡片 YAML 属性构成结构化主记录，Obsidian Base 用于浏览、筛选和管理这些卡片。

---

## 2. 与目录规则的关系

本规范定义身份、版本及审核依据。文件放置、外部数据接收和归档按 [[SX02P07b Project Directory Convention]] 执行。开发人员按案例号和版本操作；项目归属由案例管理员预填。

### 2.1 角色与人员分工

按本次操作判断权限。一个人可以兼任多个角色，开发人员不因兼任其他角色而免除交付要求。

| 角色 | 职责 | 默认承担者 |
|---|---|---|
| 案例管理员 | 分配 CaseID 和目标号，下发执行卡，回收交付，核对归档凭据并维护主卡 | Xin |
| 开发人员 | 编写程序、计算、自检、整理候选结果，填写工作日志和交接说明 | Xin、参与案例的学生及 Codex |
| 提交人（Owner） | 汇总开发人员的成果，确认清单，提交指定快照并跟进退回事项 | 每案每轮指定一名人类开发人员，Xin 或指定组员 |
| 审核人 | 按验收条件复核指定快照，记录批准、退回或撤销批准的决定 | Xin |
| 归档员 | 按批准记录入库、复现核验、保留凭据并按规定清理候选区 | Xin 或明确授权的人员 |

项目 README 记录默认分工，执行卡正文仅写本轮参与者及分工变更，不新增必填 YAML 字段。Codex 是开发人员，可协助自检，不担任 Owner、审核人、归档员或案例管理员。使用 Codex 的提交人负责核实和交付结果。

**本人开发示例：** Xin 先下发并留存执行卡，填写 `Owner: Xin`，与 Codex 共同开发。Xin 作为提交人固定候选快照，再以审核人身份逐项核验并单独记录结论，注明本人兼任提交人。批准后履行归档及登记手续。无需向自己发送文件，但不得省略任何记录，也不得直接把运行结果写入 data。

## 3. 项目级 Case Registry 原则

每个项目维护一组 Case 卡片。Case 卡片是需要人工维护的主记录；Base 只是读取卡片属性形成的动态视图，不保存第二份业务数据。

不建议建立所有项目共用的超大注册表。不同项目可以重复使用 `C0001`、`C0002` 等 `CaseID`，跨项目唯一性由 `ProjectID + ResultID` 保证。

例如：

```text
ProjectID = HP02
CaseID = C0008
LatestRevID = R01
LatestResultID = C0008R01
ProjectResultID = HP02-C0008R01
```

其中：

- `CaseID` 在项目内部唯一；
- `ResultID` 在项目内部唯一；
- `ProjectResultID` 在所有项目范围内唯一。

`LatestRevID`、`LatestResultID` 和 `ProjectResultID` 始终指向该 Case 最新入库版本，首版入库前留空。

### 3.1. 一个 Case 对应一张卡片

Case 卡片采用稳定文件名：

```text
[ProjectID][CaseID].md
```

例如：

```text
HP02C0008.md
```

卡片文件名包含ProjectID，便于跨项目分享、定位案例。 

卡片文件名不包含 `RevID`。当案例从 `R00` 更新到 `R01` 时，继续更新同一张 `HP02C0008.md`，而不是另建卡片。这样可以保持 Obsidian 链接和案例关系稳定，并避免 Base 中同一 Case 出现多行。

每个 Revision 仍对应独立的 `ResultID` 和结果文件。各 Revision 在卡片的 `Results and Revisions` 表中连续记录。

---

### 3.2. YAML 属性与卡片正文

Case 卡片的 YAML 属性用于 Base 浏览、筛选和关系检索。推荐字段如下：

| 字段 | 含义 | 填写要求 |
|---|---|---|
| `type` | 卡片类型 | 固定为 `case` |
| `CaseID` | 案例编号 | 必填，项目内唯一 |
| `ProjectID` | 项目编号 | 必填 |
| `Scenario` | 场景或来源 | 必填，见 [[#4.2. SCN]] |
| `Object` | 研究对象或方案 | 必填，见 [[#4.3. OBJ]] |
| `Aspect` | 主要研究特性 | 必填，见 [[#4.4. ASP]] |
| `Method` | 模型或数据层级 | 必填，见 [[#4.5. METHOD]] |
| `USE` | 案例主要用途 | 必填，见 [[#4.6. USE]] |
| `Status` | Case 当前状态 | 必填 |
| `LatestRevID` | 最新入库 Revision | 首次入库后必填 |
| `LatestResultID` | 最新入库 ResultID | 首次入库后必填 |
| `DataPackageID` | 关联数据包 | 可为列表 |
| `ProjectResultID` | 跨项目唯一结果编号 | 建议填写 |
| `UpstreamCases` | 上游 Case | 使用 Obsidian 链接列表 |
| `SourceResults` | 直接来源 Result | 需要精确到版本时填写 |
| `Parameters` | 关键参数或参数集 | 按需填写 |
| `FigureIDs` | 关联图件 | 按需填写 |
| `ScriptVersion` | 关联脚本版本 | 按需填写 |
| `UsedInPaper` | 是否用于论文 | 布尔值 |
| `Owner` | 本轮唯一的人类提交人 | 分发时填写 |
| `CheckoutDate` | 卡片分发日期 | 分发时填写 |
| `ReturnDue` | 计划回收日期 | 按需填写 |
| `CheckedDate` | 审核日期 | 回收审核后填写 |
| `Created` | Case 创建日期 | 由模板生成 |
| `Updated` | 最近更新日期 | 每次实质更新时修改 |

卡片正文各部分的职责如下：

```text
Case Summary：简述研究对象、目标、方法和预期结果；
Work Log：按时间或任务层级记录执行过程；
Results and Revisions：记录同一 Case 的各个结果版本；
Decisions：记录重要判断、原因及影响；
Handover：记录开发人员本次交回内容和待审核事项。
```

---

### 3.3. Case 状态

`Status` 表示整个 Case 当前所处状态，而不是某个历史 Revision 的状态。

| 状态 | 含义 |
|---|---|
| `planned` | 已登记，尚未开始 |
| `working` | 正在执行或更新 |
| `accepted` | 已审核接受，可供后续使用 |
| `suspended` | 暂停，保留恢复可能 |
| `obsolete` | 已被替代或不再使用 |

历史 Revision 的状态记录在 `Results and Revisions` 表中。

---

### 3.4. 管理边界

案例管理员在个人 Vault 保留工作分配关系，不向执行卡、共享文档、路径或核验报告传递内部任务编码。仓库 README 说明运行方法，case.json 是程序配置，均不代替主卡。

### 3.5. 数据包

外发包可由案例管理员在主卡选填 DataPackageID。打包从已确认版本提取，保留相对路径；不另建可编辑注册表。

### 3.6. 案例关系

案例关系采用“下游指向上游”的方式记录：

```text
当前 Case → UpstreamCases
```

例如，在 `HP02C0008.md` 中：

```yaml
UpstreamCases:
  - "[[HP02C0004]]"
```

表示 `C0008` 基于、引用或继承自上游案例 `C0004`。该关系只在下游卡片中记录一次；Obsidian 链接和反向链接可提供反向检索，无需重复维护下游字段。

`UpstreamCases` 默认建立在 Case 层面，并在 Base 中代表各 Case 的最新状态。如果关系必须精确到某个结果版本，再填写 `SourceResults`：

```yaml
SourceResults:
  - C0004R01
```

- `UpstreamCases` 用于构建稳定的案例关系网；
- `SourceResults` 用于说明计算或数据来源的准确版本；
- 一般关系只需填写 `UpstreamCases`，需要复现时再补充 `SourceResults`。

---

### 3.7. 不维护二级 manifest 的原则

日常工作只维护 Case 卡片，不再同步维护 `case_index.xlsx` 或任务级可编辑 manifest。

如果任务数据包需要外发、归档或提交，可以从 Base 筛选并导出 CSV，或生成只读 manifest 快照。

```text
会变化的信息只维护在 Case 卡片中；
Base 是动态视图，不保存第二份业务数据；
manifest 只作为导出快照，不作为主记录。
```

---

### 3.8. 案例管理员下发与开发人员回交

一项工作可涉及多个案例。案例管理员给出共同目标、仓库及基线、运行环境、输入样例、验收指标和截止时间。每个可写案例发一张执行卡，留存下发快照；只读输入只给版本和位置。每个可写案例每轮只指定一名人类提交人。分配表可附在 doc/shared 的综合说明中。

| 示例角色 | 版本 | 路径 |
|---|---|---|
| 只读参考 | C0024R02 | `data/C0024/R02/` |
| 散热器设计 | C0024R03 | `workspace/C0024/R03/` |
| 下游性能评价 | C0025R01 | `workspace/C0025/R01/` |

下游若指定使用 C0024R03，先等其归档到 `data/C0024/R03/`，不能把未审文件当正式输入。每个案例单独验收。

#### 3.8.1. 执行卡示例（案例管理员预填）

从主卡提取以下字段，不复制私人记录。TargetRevID 和 RequiredFiles 为下发临时字段。首版目标 R00，三个最新结果字段为空；只交日志则目标留空、清单为 []。

```yaml
---
type: case
ProjectID: HP02
CaseID: C0024
LatestRevID: R02
LatestResultID: C0024R02
ProjectResultID: HP02-C0024R02
TargetRevID: R03
Scenario: PARK25
Object: LC
Aspect: THERM
Method: 1D
USE: SIZ
Status: working
Owner: 开发者甲
CheckoutDate: 2026-12-22
ReturnDue: 2026-12-29
RequiredFiles:
  - case.json
  - radiator_candidates.csv
  - radiator_design_check.json
  - radiator_mission_comparison.json
  - README.md
---
```

正文示例（发出前替换尖括号内容，示例分类和指标以实际下发为准）：

```markdown
## 本次工作
- 开发人员：开发者甲、Codex；提交人：开发者甲；其余角色按项目 README。
- 目标：比较候选散热器，说明筛选依据和推荐设计。
- 参考：data/C0024/R02/；公共工况：data/missions/PARK25/v01/。
- 仓库及基线：<地址、Commit>；入口：cases/C0024/size_radiator.py。
- 输出：out/C0024/；交付：workspace/C0024/R03/。
- 验收：候选编号可跨表核对，列出换热量 W、压降 Pa、质量 kg，
  标明不满足约束的工况；设计限值与复算容差：<填写>。
## Work Log
- [ ] 核对来源、入口和写入位置；按日期追加过程与异常。
## Handover
- 实际输入版本及差异：
- 主要结论与未解决问题：
- 程序 Commit、运行命令与环境：
- 候选 Commit 与链接或交付包校验值：
- 自检结果、外部数据位置与校验值：
```

开发人员只更新日志和交接内容，不改案例管理员预填字段。发现冲突先反馈，不自行换号。

### 3.9. Git 提交与正式入库

程序在 `cases/{CaseID}/`，案例说明在 `doc/{CaseID}/`。计算写入 `out/{CaseID}/`，不纳入 Git。按清单整理至 `workspace/{CaseID}/{TargetRevID}/`，清单路径相对于候选根目录。多次 Commit 可对应一个 Revision。审核人批准指定快照后，由归档员新增 `data/{CaseID}/{RevID}/`，其中 RevID 取获批的目标号。目录内可用简短名称，独立发布按第 4 节。

归档核对成功后执行第 5.2 节。退回不升版，不改变已归档记录。仅日志更新不生成新结果。审批和清理细则见 [[SX02P07b Project Directory Convention]]。

### 3.10. 核验程序依据（部署前人工执行）

开发人员检查执行卡及交付文件；审核人对照保留的下发快照、主卡、仓库和正式数据区。

| 字段或证据 | 检查与处理 |
|---|---|
| ProjectID、CaseID、Owner | 卡名、提交人及可写范围与下发一致；不符退回 |
| LatestRevID、LatestResultID、ProjectResultID | 与主卡及编号组合一致，首版允许同时为空；冲突暂停 |
| TargetRevID | 与下发一致且未入库；复用 workspace 中唯一匹配的候选目录。多号、错号或 data 中目标已存在时暂停并请案例管理员核对，不自动跳号或覆盖 |
| RequiredFiles | 推导候选目录，逐项核对大小写、非空、指定提交中可取回，拒绝绝对路径与越级路径；外置文件核对凭据，额外项不自动归档 |
| Scenario、Object、Aspect、Method、USE | 与下发值及项目字典一致；独立文件名按第 4 节核对 |
| UpstreamCases、SourceResults、ScriptVersion | 审核人将实际来源和程序提交与指定输入核对，不能沿用旧版来源；无法取回时暂停 |
| ReturnDue、Handover | 逾期提示；缺交接凭据退回。仅日志卡跳过新结果检查 |

异常报告列案例号、版本、实际值、期望值和修正位置。审核人另审工况、单位、结论及复现情况；程序通过不能代替审批。

---

## 4. 结果文件命名规则

独立发布的项目结果文件采用如下格式（目录内文件见第 3.9 节）：

```text
[RESULTID]_[SCN]_[OBJ]_[ASP]_[METHOD]_[USE].[ext]
```

其中：

```text
RESULTID = CaseID + RevID
```

示例：

```text
C0007R00_PARK25_LC_THERM_1D_SIZ.csv
```

含义：

```text
案例 C0007，版本 R00，适用于 PARK25 场景，研究对象为液冷BTMS方案，主要关注热特性，采用1D模型，案例用于初步Sizing并确定参数初值
```

各字段具体参见以下各个小节


### 4.1. RESULTID

`RESULTID` 是文件级结果编号，放在文件名首位。

格式：

```text
C0007R00
```

拆分为：

```text
CaseID = C0007
RevID = R00
```

规则：

1. `CaseID` 采用 `C` + 四位数字；
2. `Revision` 采用 `R` + 两位数字；
3. 文件名中合并为 `ResultID`；
4. `R00` 为首个登记版本，后续依次使用 `R01`、`R02`；
5. Case 卡片 YAML 分别保留 `CaseID`、`LatestRevID` 和 `LatestResultID`；
6. 同一研究目标下的修正或重算沿用 `CaseID`；未归档时沿用同一 `TargetRevID`，不因修改次数增加 Revision；
7. 研究目标或案例语义发生实质变化时才建立新 Case；
8. 论文引用或正式归档沿用获批目标号，不为标记“最终版”另跳至 `R99`。已归档的历史编号保持不变。

---

### 4.2. SCN

`SCN` 表示场景、来源或项目数据源。

示例：

| 代码 | 含义 |
|---|---|
| `PARK25` | Park eVTOL 场景 |
| `ZHANG24` | Zhang 液冷验证场景 |
| `SELF26` | 本课题组自定义 2026 场景 |
| `LAB26` | 2026 年实验室数据 |
| `MEB26` | 2026 年微通道沸腾实验数据 |

---

### 4.3. OBJ

`OBJ` 表示研究对象、测试对象或散热方案。

示例：

| 代码 | 含义 |
|---|---|
| `AC` | air cooling |
| `LC` | liquid cooling |
| `APCM` | air–PCM cooling |
| `LPCM` | liquid–PCM cooling |
| `HPPC` | hybrid pulse power characterization |
| `MEB` | microbubble emission boiling |
| `MCHS` | microchannel heat sink |

---

### 4.4. ASP

`ASP`（Aspect）表示案例针对研究对象所主要关注或计算的特性类别。

它用于回答“研究该对象的哪一方面”，并与其他字段区分：

- `OBJ` 表示研究对象；
- `ASP` 表示该对象的主要研究特性；
- `METHOD` 表示模型、数据来源或处理层级；
- `USE` 表示案例的主要用途。

示例：

| 代码      | 含义                                           | 典型内容               |
| ------- | -------------------------------------------- | ------------------ |
| `CONF`  | configuration and sizing characteristics     | 构型、规模、容量、功率和电压匹配   |
| `ELEC`  | electrical characteristics                   | SOC、电压、电流、内阻和ECM参数 |
| `HGEN`  | heat-generation characteristics              | 发热率、体积热源和分阶段热负荷    |
| `THERM` | thermal characteristics                      | 温度、温差、换热量和热阻       |
| `HYD`   | hydraulic/flow characteristics               | 流量、流速、压降和流量分配      |
| `MASS`  | mass characteristics                         | 电池包或热管理系统质量        |
| `ENER`  | energy and power-consumption characteristics | 泵功、风机功和寄生能耗        |
| `CTRL`  | control characteristics                      | 控制量、跟踪误差和控制器性能     |
| `INTG`  | integrated characteristics                   | 同时涉及多类特性的系统级综合分析   |
| `UNSP`  | unspecified aspect                           | 主要研究特性未指明或暂时无法判断   |

`UNSP` 与 `INTG` 的含义不同：

- `UNSP` 表示特性类别信息缺失，并不表示该案例必然研究多种特性；
- `INTG` 表示已经明确判断该案例属于多特性综合分析，不能合理归入单一特性类别。

对于文件名中缺失 `ASP` 的已有案例，通常将其解释为 `ASP = UNSP`。例如：

```text
C0007R00_PARK25_LC_1D_SIZ.csv
```

应解读为：

```text
RESULTID = C0007R00
SCN = PARK25
OBJ = LC
ASP = UNSP
METHOD = 1D
USE = SIZ
```

即该案例采用1D模型对PARK25场景中的液冷BTMS方案进行初步Sizing，但文件名未明确说明主要关注的特性类别。

新建案例原则上应显式填写 `ASP`。`UNSP` 主要用于解读缺失 `ASP` 的已有案例，或登记暂时无法判断主要特性的案例。

---

### 4.5. METHOD

`METHOD` 表示模型、数据来源或数据处理层级。

示例：

| 代码        | 含义                         |
| --------- | -------------------------- |
| `LIT`     | literature data            |
| `EXP`     | experimental data          |
| `RAW`     | raw data                   |
| `PROC`    | processed data             |
| `FIGDATA` | figure data                |
| `CFD`     | CFD simulation             |
| `0D`      | zero-dimensional model     |
| `1D`      | one-dimensional model      |
| `EPSNTU`  | eps–NTU sizing calculation |

### 4.6. USE

`USE` 表示当前数据案例的主要用途

示例：

| 代码        | 含义                         |
| --------- | -------------------------- |
| `VAL` |	model validation |
| `SIZ`	| preliminary sizing |
| `EVAL`	| single-case performance evaluation |
| `CMP`	|	comparison among multiple cases 	|
| `SCAN` |	parameter scanning	|
| `SENS` | 	sensitivity analysis 	|

---

### 4.7. Case 卡片名称与 Base 显示名称

Case 卡片本身采用稳定文件名：

```text
[ProjectID][CaseID].md
```

`CaseRegistry.base` 通过 YAML 属性生成可点击的完整显示名称：

```text
[CaseID][LatestRevID]_[SCN]_[OBJ]_[METHOD]_[USE]
```

例如：

```text
C0008R01_PARK25_AC_1D_EVAL
```

该显示名称实际链接到 `HP02C0008.md`。当 `LatestRevID` 或其他属性更新后，Base 中的名称自动变化，无需重命名卡片。

`Aspect` 在 Base 中作为独立列显示，以保持案例链接简洁。Base 显示名称用于浏览和定位，不替代结果文件的正式命名；结果文件仍采用：

```text
[RESULTID]_[SCN]_[OBJ]_[ASP]_[METHOD]_[USE].[ext]
```

---

## 5. 新建与更新 Case 的操作规则

### 5.1. 新建 Case

1. 确认研究目标不能作为现有 Case 的新 Revision；
2. 分配项目内下一个可用 `CaseID`；
3. 使用 [[14 Case_Template_Simple]] 创建 `[ProjectID][CaseID].md`；
4. 填写必需的 YAML 属性；
5. 首次下发预留 `R00`，未验收前最新编号留空；
6. 首次验收归档后按第 5.2 节登记首条记录；
7. 如有来源案例，在 `UpstreamCases` 中建立链接。

### 5.2. 在制迭代与归档登记

> [!important] 一个 CaseID 同时最多有一个在制 TargetRevID
> 首次交付使用 R00。此后，只有审核人确认当前结果、归档核验通过并完成主卡登记，案例管理员才可在下次确需交付新结果时指定下一号。归档本身不自动开启下一版。

开发人员 以执行卡为准。验证、调试、小改、整体重写、反复计算、退回补交和多次 Git 提交均沿用当前目标号。过程写入工作日志或 Git，不逐次追加正式版本记录。送审后如需修改，保留原快照，由提交人撤回送审或由审核人撤回批准，以同号新快照重新送审。仅更新日志不启用新号。

例如，C0024 已入库 R02，正在制作 R03。即使重写模型并三次送审，LatestRevID 仍为 R02。审核人确认并完成归档后才登记 R03；若无新交付，TargetRevID 留空，不预建 R04。

每次归档核验通过后，仅执行一次以下登记：

1. 保持 `[ProjectID][CaseID].md` 文件名不变；
2. 在 `Results and Revisions` 表中追加记录；
3. 更新 `LatestRevID`、`LatestResultID` 和 `ProjectResultID`；
4. 更新 `Status`、`Updated` 及必要的来源信息；
5. 记录本版实际 SourceResultID、ScriptVersion 和归档位置，独立发布文件使用新的 `ResultID`；
6. 记录审核人、日期、批准快照及归档凭据，更新 SourceResults、ScriptVersion 和 CheckedDate；清空 CheckoutDate、ReturnDue、TargetRevID、RequiredFiles。Base 随主卡更新。

### 5.3. 新 Case 与新 Revision 的边界

以下情况通常建立新 Case：

- 研究问题或主要目标发生实质变化；
- 研究对象、场景或主要用途改变，使原 Case 的语义不再成立；
- 新结果需要在案例关系网中作为独立节点管理。

以下情况通常沿用原 Case。已有在制目标时合并至该目标；没有在制目标且确需替代已归档结果时，按第 5.2 节由案例管理员下发新号：

- 修正模型、参数、网格或边界条件；
- 更新输入数据或脚本版本；
- 对同一研究目标重新计算；
- 根据审核意见修订同一结果。

---

## 6. 核心规则总结

最终规则如下：

```text
项目级 Obsidian Case 卡片是唯一主记录；
按任务下发、按案例提交、按版本归档；同一案例归档前不升版，Commit 不等于 Revision；
开发人员只向候选区交付结果，审核人批准、归档员核验入库后由案例管理员更新主卡；
每个 Case 只建立一张 [ProjectID][CaseID].md，多个 Revision 合并记录；
YAML 属性保存结构化信息，执行过程记录在卡片正文；
CaseID 和 ResultID 在项目内部唯一；
跨项目唯一性由 ProjectID + ResultID 保证；
案例关系默认在 Case 层面记录为“下游 → 上游”；
需要精确复现时，再用 SourceResults 指明上游 ResultID；
Base 默认每个 Case 只显示最新 Revision；
Base 链接显示为 [CaseID][LatestRevID]_[SCN]_[OBJ]_[METHOD]_[USE]；
独立发布结果文件名采用 [RESULTID]_[SCN]_[OBJ]_[ASP]_[METHOD]_[USE].[ext]；
已有案例名称缺失 ASP 时，通常按 ASP = UNSP 解读；
开发人员按案例和版本提交，不使用内部任务编码；
DataPackageID 不写入结果文件名，只写入 Case 卡片 YAML；
Excel 不再作为日常主注册表，仅可作为导出快照；
manifest 不作为日常维护文件，只作为归档或外发快照。
```
