# eBATS

eBATS 负责电池热管理系统的空冷、液冷冷板及液气散热器设计、验证和性能评价。eBATSC 接收冻结的热设计开展控制研究。项目简称为 eBATS；正式 ProjectID 以Obsidian主卡及案例管理员的离线任务摘要为准。

Xin负责目标、版本指定及人工审核；Xin、学生及Codex按授权开发，每轮指定一名人类Owner。Codex默认协助送审整理，并在获批后执行data原位冻结、引用核验及Obsidian主卡更新。个人Vault和主卡不复制到本仓库。

## 开始工作

先读 [AGENTS.md](AGENTS.md)、[案例管理规范](<doc/SX02P07a Case Management.md>)和[目录规范](<doc/SX02P07b Project Directory Convention.md>)，再读[具体案例的说明](doc/shared/案例入口索引.md)和主卡／离线任务摘要。代码提交不代表结果已审批、归档或升版。

| 位置 | 用途 |
|---|---|
| `config/`、`lib/` | 共享参数、数据结构、模型和读写实现 |
| `cases/Cxxxx/` | 案例程序、case.json 和就近运行说明 |
| [doc/](doc/README.md) | 人工报告、固定插图及规范 |
| [doc/shared/](doc/shared/README.md) | 跨案例说明、历史位置映射和交付模板 |
| `out/Cxxxx/` | 可重算输出，不纳入 Git，不能作为正式结果引用 |
| `data/` | 指定目标版本原位送审，获批后冻结；已有公共输入和冻结版本默认只读，状态查Obsidian |
| `demo/`、`test/`、`SUAVE/` | 示例、测试和原有飞机设计入口 |
| `tools/` | 项目维护工具 |

新交付直接整理至`data/{CaseID}/{TargetRevID}/`；批准快照核验通过后在原位置冻结并登记主卡，不搬文件、不因审核改变路径。LatestRevID只指向已批准冻结版本，data目录存在不表示通过。workspace退出新流程，不预建下一版本目录。旧平铺文件保留原路径，其编号不作为审批凭据，见[历史位置映射](doc/shared/历史路径映射.md)。

## 开发协调

离线下发任务 → 开发者通过消息通知完成待审核（附提交SHA、data路径和清单）→ Xin审核 → Codex核对批准快照、原位冻结并更新主卡。代码在原开发目录由Git保存，不附程序快照；无需为每项文件更新单独建任务卡。模板见[离线任务与通知](doc/shared/交付说明模板.md)。未明确要求Git提交时，Codex准备改动供Xin提交，不自行推送。

## 环境与运行入口

使用已有 conda `pgnn` 环境，包含 numpy、pandas、scipy、matplotlib、openpyxl 和 CoolProp。激活环境后，在仓库根目录运行模块。用户确认的 Python 路径为 `C:/Users/admin/.conda/envs/pgnn/python.exe`。环境的准确版本应随每次交付记录；用户本机与当前工具进程均已核验 Python 3.11.14、CoolProp 7.2.0，numpy、pandas、scipy、matplotlib、openpyxl 均导入成功。

```powershell
conda activate pgnn
python -m cases.C0037.mass_energy
python -m cases.C0037.validate_power
```

以上复算质量敏感度及历史赋权诊断，输出在 `out/C0037/`。当前三目标评价和 Pareto 绘图的完整依赖顺序见 [C0037 运行说明](cases/C0037/C0037.md)。C0003、C0004 的报告入口见 [doc 索引](doc/README.md)。一般试算不更新固定图、公共配置或发布接口。

cases 内已识别的 notebook 结果写入已改到 out，移除了向 data 自动复制计算结果的步骤；输入读取及已显示的历史输出保留。test、demo、SUAVE 中的历史研究入口尚未统一改造，运行前仍须检查写入路径。不可重采的实验原件立即保留及独立备份，不经过 out。

## 数据与跨仓库边界

数据根目录为本仓库 `data/`。当前计算引用的公共任务批次和源文件由 case.json 及其引用图确定；已有公共文件保持原路径，新批次经确认后按目录规范入库。大型外置数据须由执行卡或归档凭据提供位置、版本、大小、访问办法及校验值，本仓库不保存访问密钥。

C0024 当前任务入口为 `data/missions/PARK25_1764s.json`，原始采样保留在 Excel。`cases/C0024/exchange/` 为受控发布接口，其 schema、SHA-256 清单及 Git `-text` 属性保留。只有明确授权发布或同步时才更新接口及 eBATSC；本次目录整理没有执行同步。

目录变更的范围和检查记录见[目录整理说明](doc/shared/目录整理说明_20261222.md)。

## 已审核结果

- [C0003R09 液冷三目标优选](data/C0003/R09/README.md)
- [C0004R08 空冷三目标优选](data/C0004/R08/README.md)
- [C0037R01 质量敏感度与等效能耗方法](data/C0037/R01/README.md)

程序默认从上述确定版本读取，试算只写 out；源码及完整审核快照由 Git a981f165 固定，归档不重复保存工程源码。
