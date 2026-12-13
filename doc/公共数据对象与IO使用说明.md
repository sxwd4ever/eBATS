# 公共数据对象与IO使用说明

日期：2026-12-10。本轮已实现；公共对象格式1.0.0，回路交换入口格式3.0.0。eBATS负责热设计与发布，eBATSC接收设计并独立管理控制设置。

## 1. 已完成的组织

| 位置 | 内容 | 维护责任 |
|---|---|---|
| config/components | 电芯、模块布局、优选冷板、散热器、泵、空冷设计及明确标识的历史设计 | eBATS |
| config/fluids | 25°C参考水/空气物性及来源 | eBATS |
| config/boundaries | 初始温度、规定入口边界、压力、时间步长 | eBATS |
| config/evaluation | 45°C/5 K共同评价标准 | eBATS；边界变更需项目决定 |
| config/models | 冷板、液气散热器、空冷的实现标识、假设和适用范围 | 与模型代码一起验证 |
| config/missions | 任务阶段和巡航冷却窗口，供原案例指标/开关使用 | eBATS |
| config/systems | 完整液冷回路的安装、设计工况、出口策略与核算范围 | eBATS |
| config/schemas | 两端共用的字段、类型、单位、范围及模型标识校验规则 | 随接口维护 |
| cases/各案例/case.json | 对象引用、任务文件引用、案例私有设置与允许的覆盖项 | 相应案例 |
| data/missions/PARK25_1920s.json | 原Excel读取规则与速度折点，不复制生热数组 | 任务来源 |
| eBATSC/tests/MPC_comparison/mpc_settings.json | MPC权重、尺度、更新周期、时域、输入/增量边界及求解器设置 | eBATSC，热设计同步不覆盖 |

冷却开关策略属于case，未混入空冷硬件对象；不支持的模型/物性策略标签通过Schema拒绝，避免只改标签而计算仍走旧方法。冷板对象现在包含热递推之外的板密度、最小间距及盖板质量假设；泵效率与泵质量由泵对象维护，不再同时放入冷板或回路对象。回路名义液流从冷板取得，电芯质量/比热与模块节点分配也不再逐案例手填。热响应接口仍使用原有参数结构，由IO映射得到。

这些文件是可复用的数据对象，不是为单次运行保留的兼容脚本。旧的C0024/review_settings.json已并入C0024/case.json并删除；旧参数快照入口也不再恢复。

## 2. 已接入哪些案例

| 案例/入口 | 当前输入方式 | 保持的实验含义 |
|---|---|---|
| C0003 | case.json引用共同电芯/冷板/材料/泵；扫描范围、首轮参考、第二轮继承与敏感性参考保存在settings | 首轮8 mm参考与旧基准仍保留；不是把所有候选替换为9 mm |
| C0009 | 从公共冷板生成SELECTED_CONDITION；共享Excel任务；CFD期望几何动态读取该冷板 | 实际CFD_source仍为10 mm，继续阻断不匹配验证 |
| C0024 | 从电芯/冷板/流体/散热器/回路装配；定尺寸搜索参考独立保存在reference_design.json | 搜索边界仍以原散热器为基准，不随每次优化漂移 |
| C0010末尾完整回路段 | 读取经过哈希验证的C0024发行包 | 当前G9x3x380完整回路 |
| C0010早期历史段 | history_R02.json显式引用G10x3x380历史冷板和原任务设置 | 不把旧固定入口比较改称当前完整循环比较 |
| C0004/C0008 | 同一电芯、模块、空冷选型、任务读取；各自保存扫描/评价设置 | 保留原扫描范围与全航程冷却条件 |
| C0016 | 共享电芯/模块/任务，但引用独立Park验证空冷对象 | 1.5 m/s、1.25倍直径节距、仅巡航冷却，未改成C0008的2 mm间隙 |
| MATLAB默认冷板与B4 | 使用C0009共同组件对象 | B4已从错误残留的10 mm对齐到9 mm；历史10 mm可显式选择 |
| 完整回路/MPC | 读取同一版热发行包和原Excel；MPC读取本地控制设置 | 仍为10 s更新、18步预测、4步控制、原权重，未重新调优 |

MATLAB的旧Baseline仍使用原模型中的Battery/Power模块生成生热；其对比验证的是同一旧模型下两种热求解后端的一致性。它不是C0009原Excel固定入口工况，因此不要将两者的温度峰值混作同一任务结果。输出sourceIdentity明确标识此范围和模型/库文件哈希。

## 3. Python读取与显式试验覆盖

在eBATS项目根目录、ebats环境中：

```python
from pathlib import Path
from lib.config_io import load_case

root = Path.cwd()
case = load_case(root, 'cases/C0009/case.json')
w = case.objects.coldplate.channel_width_m
m_dot = case.objects.coldplate.nominal_flow_kg_s
```

组件读取不需要启动完整回路、加载任务Excel或调用MATLAB。需要任务时，再调用mission_io.load_excel_mission；需要回路时，用thermal_exchange.read_loop_profile或读取已发布交换包。

C0003声明允许的试验覆盖可以在内存中应用：

```python
trial = load_case(root, 'cases/C0003/case.json', {
    'coldplate': {'channel_width_m': 0.008}
})
```

trial与原对象隔离，不写回共享设计。C0009未声明允许修改冷板几何，同样的覆盖会报错。未知字段、错误对象类型、越界数值或路径逃逸也被拒绝。不使用多层隐式继承或任意深度合并。

原Notebook保留计算函数与结果表结构；case_inputs.py仅将公共对象映射到原BATTERY_PROPS、LIQUID_SETTINGS等输入名称，便于与旧版本逐段核对。

## 4. Python写入及新增版本

组件与case使用独立的校验写入接口，校验成功后通过.pending文件替换目标：

```python
from lib.config_io import load_object, write_object, read_json, write_case

name = 'config/components/coldplate_G9x3x380.json'
record, schema = load_object(root, name)
parameters = dict(record['parameters'])
parameters['channel_width_m'] = 0.0095

write_object(root, 'config/components/coldplate_trial_R02.json', parameters,
             object_type='coldplate', object_id='TRIAL-R02')

profile = read_json(root / 'cases/C0009/case.json')
profile['case_id'] = 'TRIAL'
profile['objects']['coldplate'] = 'config/components/coldplate_trial_R02.json'
write_case(root, 'cases/TRIAL/case.json', profile)
```

以上是API示例，本轮没有发布9.5 mm设计。已审定或被历史结果引用的对象，建议创建新版本文件并显式更新当前case引用，避免原地更改后让历史案例漂移。write_object也支持修改现有文件，但不会自动批准设计或重新生成CFD。

组件物理量采用SI及°C/K，字段后缀和Schema的unit注释注明单位；少数保留的案例扫描/敏感性接口以mm表示，已在其Schema明确标注，沿用原Notebook的显式换算。派生面积、水力直径、流速及热容流率由原模型计算。仍保留的名义空气流量/高度等冗余设计量会做一致性检查。

## 5. 发布与跨项目接收

当前thermal_case.json是一个很小的发行入口，引用C0024的case.json和需要一并冻结的共享案例；不再保存另一套组件参数。manifest记录入口/Schema及其完整数据依赖集合的SHA-256，包含引用的组件、case、Schema、任务定义和原Excel。

在eBATS修改并验证数据后：

```powershell
python -m lib.thermal_exchange publish cases/C0024/exchange
python -m lib.thermal_exchange validate cases/C0024/exchange
python cases/C0024/review_radiator.py
```

发布检查不能替代设计核查。参数变动可能要求重新设计散热器、重新导出同源参考或重新辨识模型；程序不会为通过测试而自动修改这些结果。

在eBATSC项目根目录接收：

```matlab
startup
freeze_c0024_inputs
test_thermal_exchange
export_c0010_reference
```

同步会按相同的项目相对路径复制需要的配置/任务来源，最后更新manifest并校验本地副本。eBATSC/cases中的JSON只是接收的配置，没有复制Python案例程序。运行时不依赖同级eBATS。

普通加载不自动重算哈希，不静默拉取未审核文件；源文件改变后，旧包明确校验失败。Git的-text规则覆盖所有受哈希约束的配置JSON，避免换行符改变造成误报。多文件同步不宣称是目录级原子事务，中断后重新同步即可。

## 6. MATLAB与控制配置IO

config_io.m实现与Python相同的组件/案例解析和Schema子集校验。常用接口：

```matlab
p = ebats_paths;
c = config_io.loadCase(p.root,'cases/C0009/case.json');
parameters = config_io.coldplateParameters(c);
```

btms_parameters与coldplate_pump_parameters分别作为原热模型和泵块的参数构造接口，但已不包含另一套硬编码几何。需要代码生成的旧块通过extrinsic与coder.const在初始化/编译阶段取得数据，不在每个热递推步中解析JSON。变更结构/非可调参数后应重新初始化模型，不能在正在运行的仿真中依赖文件修改即时生效。

本地MPC设置可直接编辑mpc_settings.json，或使用：

```matlab
schema = jsondecode(fileread('tests/MPC_comparison/mpc_settings.schema.json'));
settings = jsondecode(fileread('tests/MPC_comparison/mpc_settings.json'));
config_io.writeSettings('tests/MPC_comparison/mpc_settings.json',settings,schema);
```

btms_mpc_config继续构造控制器运行结构与fmincon选项。35°C控制参考、权重、尺度和时域来自本地JSON；温度/温差共同上限来自热评价对象，温差惩罚阈值仍取5 K。显式传入的迭代次数覆盖会记录实际值。T_MPC已经是数据字段sample_time_s，后续上层寻优可进一步通过独立试验覆盖接入，不应让优化器反复覆写审定配置。

## 7. 识别模型、历史来源与结果证据

RLS两个辨识函数新增训练数据哈希和sourceIdentity输出。如果idRun没有来源身份，记录legacy_source_unverified；不会猜测它来自当前9 mm冷板。旧ARX矩阵未被改名为新几何模型，也未重训；旧AMP/RLS仍属于原案例，不能据此宣称与新回路对齐。

实际CFD几何/文件哈希由data/C0009/CFD_source.json维护，当前10 mm事实未改。C0009期望几何不再硬编码9 mm，而由所选公共对象取得；更换真实CFD后才应更新来源记录并通过对齐检查。

热模型公式仍由两端代码实现。config/models提供受校验的标识/假设/适用域，不将JSON字符串当成可执行表达式，也不允许仅改关联式名称就假称切换了模型。模型/数据接口升级仍需相应代码与共同工况回归。

各主Notebook的Excel写出现在额外保存Input_sources表，记录所用case/组件/Schema/任务/模型文件的SHA-256，原曲线和汇总表结构保持。输出应保存解析后的运行配置、发行manifest和实际覆盖项。完整回路导出、空冷参考导出、Baseline及新增辨识结果已补充来源身份。数值参考中的数组是结果快照；不是公共参数或任务的第二个加载入口。

## 8. 本轮验证与范围

- 新增共享IO测试：对象/字段/类型校验、显式覆盖隔离、校验写入、创建新版本对象与新case、跨案例共享、历史设计身份，以及B4与当前热递推的逐节点一致性。
- C0024定尺寸入口也已重放验证写回IO，仍得到11个可行/7个Pareto样本及同一优选结构；其原几何搜索范围保持，使用当前共享冷板/物性/任务。C0024装配后的全部运行参数与迁移前逐项一致；完整1920 s Python/Simulink回路对照通过，Tmax=38.1751196806°C，最大温差=2.4220487521 K，总等价能耗=72932.3715224 J。
- 旧Baseline已完成1920 s后端对照：20个电池节点、20个冷却液节点最大误差均为0；Python直接调用1921次、回退0次。
- C0003/C0009在G9x3x380、0.045 kg/s、25°C固定入口的代表工况均完成全航程，最高温度约36.3390613312°C、温差约3.0034076981 K，质量和泵耗一致。
- C0004/C0008代表工况V=1.5 m/s、25°C、2 mm间隙结果一致，最高温度约44.7869144343°C、温差约3.5084721021 K。
- C0016原验证案例与Simulink全航程对照通过：电池最大误差约1.9440e-11°C，空气节点约2.9523e-12°C，能量残差约4.0379e-13 W。
- MATLAB发行校验测试通过，拒绝13类未发布/非法数据、未声明覆盖或不完整来源；MPC初始化保持10 s/18/4及原权重。

本轮Python完整回归28项通过。没有重跑整个C0003/C0004参数网格、重新选择冷板、更新真实CFD、重训ARX，或开展整航程MPC调优。可重算明细保存在out/shared_config_migration和eBATSC/log，本文保存需要长期跟踪的结论。没有新增一次性兼容启动脚本。

旧泵块的近似密度/黏度和写死的泵效率也已改为共享对象输入；源码模型及其MATLAB副本均更新。几何与温度结果不受影响，泵耗与公共参考物性保持一致。冻结物性接口遇到at_inlet场景的新入口温度却仍引用旧物性时会拒绝；Python扫描仍按原程序在每个入口温度用CoolProp求值。
