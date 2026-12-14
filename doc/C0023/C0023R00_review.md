# C0023R00 熵热拟合参数敏感性审核报告

日期：2026-12-13。

## 1. 已完成的分析

独立脚本：[entropy_sensitivity.py](../../cases/C0023/entropy_sensitivity.py)；参数：[settings.json](../../cases/C0023/settings.json)。

已完成公式级参数敏感性，以及复用C0003优选冷板的33组配对温升实验，详见第8节。采用原Excel生热作为名义热源，扰动项使用一维基准温度轨迹计算；不要求复现旧CFD温度历史。尚未进行AC比较、完整回路或连续临界扰动搜索。

## 2. 已确认的三次项基准与原文排版差异

已视觉核对Park原文第6页：58.206乘SOC的指数印为4，与前一项重复。并非文本提取问题。

印刷式：

beta=1e-3*(-36.827*s^6+109.94*s^5-119.77*s^4+58.206*s^4-13.498*s^2+2.4143*s-0.3405)，单位V/K。

2026-12-13用户确认：学生生成现有任务Excel时使用58.206*s^3。因此C0023以三次项公式为正式分析基准。此确认针对项目实际计算，不代表已获得Park作者的勘误。两种公式在SOC=0.75附近的最大差为6.138914 mV/K，远大于小幅系数扰动，这一差异仅作为来源排版核查，不视为实际任务的不确定性范围。

来源：[Park论文DOI](https://doi.org/10.1016/j.apenergy.2024.124567)，本机原文：D:/Literature_Zotero/storage/AUVEQLEX/Park et al. - 2025 - Refined air-cooled battery sizing process for conceptual design of eVTOL aircraft.pdf。

## 3. 系数敏感性

按已确认三次项基准，保留六次至零次的七个系数。印刷式不参与参数敏感性统计。SOC范围0—1，共1001点。每个系数单独变化±1%，其他项不变。

对于beta=1e-3*sum(a_i*s^p_i)，有：

- d(beta)/d(a_i)=1e-3*s^p_i。
- d(q_rev)/d(a_i)=-I*T*1e-3*s^p_i。

七系数×两种扰动，共14行系数扰动摘要。系数是按mV/K数值输入，输出beta为V/K，温度K。

图中参考I=1 A、T=298.15 K仅用于把导数换算为易读的W，不是本项目任务电流或温度轨迹。SOC=1时，-119.77项独立变化1%产生约0.357094 W的可逆热变化；109.94项对应约0.327986 W。由于各项相互抵消，逐系数相同比例扰动容易大幅改变小净值。不能把这些独立扰动叠加为实验置信带。

## 4. 幅值与偏移情景

beta*=a*beta+b。幅值设0、0.8、0.9、1、1.1、1.2；偏移设-0.05、0、+0.05 mV/K。已确认基准共18种情景。范围只是可编辑的工程敏感性设置，不是文献给出的公差、概率分布或统计置信区间。

b=0时a=0是无可逆热情景；b非零时不能称为无可逆热。

![C0023系数和幅值敏感性](assets/C0023R00_sensitivity.png)

左图比较公式形式；中图仅显示已确认三次项基准下的独立1%扰动，纵轴是在1 A、298.15 K下的热功率绝对变化；右图显示已确认三次项基准下的幅值变化。基准系数、幅值/偏移数据及独立的公式来源比较均存入out/C0023的CSV。

## 5. 结果文件与验证

- soc_curves.csv：SOC与全部曲线情景。
- coefficient_sensitivity.csv：14行逐系数扰动结果。
- functional_scenarios.csv：18行幅值/偏移摘要。
- summary.json：执行状态、输入与代码SHA-256、传播状态。
- 固定[汇总快照](assets/C0023R00_summary.json)随报告保存；详细结果可由脚本重算。

完成两公式解析Jacobian与中心差分一致性检查。使用自动删除的合成任务夹具验证零扰动保持原生热、偏移项符号与mV/K→V/K换算、去除熵热计算及区间积分。合成夹具未作为实际任务结果保存。图像已检查标签及显示。

## 6. 后续数据要求

现有任务Excel的三次项已确认，不需要因指数问题重算。现已从UDF恢复I(t)、SOC(t)，后续仍需与Excel对应的T(t)及原始生热生成/极化状态更新信息。当前Excel只提供总生热，不能唯一反演这些状态。

脚本已提供显式任务状态导入和冻结状态下的生热配对传播接口；导入必须选择匹配的公式。现在已经接入C0003冷板组件一维模型；AC比较、完整回路与连续临界扰动搜索仍未开展。

补充：印刷式中两个四次项只能以系数之和辨识，不能从拟合数据分别识别这两个系数。印刷式只用于展示来源差异，不再逐项扰动。正式敏感性分析使用已确认的三次项基准。


## 7. UDF任务输入补全（2026-12-13）

用户提供test.c，归档为data/C0023/battery_heat_source_reference.c；原件未修改。settings.json保存从g_crate_schedule解析的分段，容量3 Ah，初始SOC=1。来源SHA-256记录于结果摘要。

I(t)=3*C_rate(t) A；SOC(t)=1-sum[C_rate*已执行时长]/3600。区间左闭右开，与UDF一致，不在阶段边界平滑电流。

| 阶段时间s | C-rate | 单电芯电流A |
|---|---:|---:|
| 0—6 | 3.6 | 10.8 |
| 6—36 | 3.0 | 9.0 |
| 36—180 | 1.5 | 4.5 |
| 180—1560 | 1.0 | 3.0 |
| 1560—1704 | 0.36 | 1.08 |
| 1704—1734 | 2.0 | 6.0 |
| 1734—1914 | 4.0 | 12.0 |
| 1914—1920 | 4.0 | 12.0 |

任务消耗2.1362 Ah，末SOC=0.2879333333。1920 s处UDF电流切为0，SOC保持不变。程序输出1921个边界点，但只积分前1920个区间；已通过SOC差分与电流积分一致性检查。

新增结果：mission_current_soc.csv、reference_reversible_heat.csv、scheduled_reference_scenarios.csv（18种）、scheduled_reference_coefficients.csv（14种）。另存任务状态固定快照于assets/C0023R00_mission_current_soc.csv。

以25°C固定参考温度计算，任务可逆热累计为-226.709554 J/cell。这里的温度为敏感性参考，不是Excel生成时的CFD温度，也不是重新测得的数据；不得将该值当作230.01 J/cell的精确复现。固定25°C参考分析与新增一维配对分析分开保存；第8节采用实际一维基准温度计算扰动，不沿用固定25°C熵热。

UDF温度来自C_T(c,t)，随空间与时间变化，R0、RTh及UDM中的VTh也依赖该历史。因此任务倍率和SOC能准确重建，但不足以逐点复现原Excel。后续应提供与导出生热对应的温度/空间平均规则，并检查CURRENT_TIME取样及EXECUTE_AT_END极化状态更新时序。

## 8. C0003优选冷板的一维配对温升实验

### 8.1 已冻结的比较条件

直接读取cases/C0003/case.json及其共享对象：G9×3×380 mm、32流道、0.045 kg/s、20节点、初温/固定入口25°C、1 s时间步。保持当前单组件模型：未引入TIM、两节点电芯、液气散热器或MPC。任务电流与SOC来自第7节UDF；名义总生热仍为原Excel的Qbat(W)。

先用coldplate_step完成原Excel基准轨迹T0_i(t)，再对每个节点计算：

q*_i(t)=q_Excel(t)-I(t)*[T0_i(t)+273.15]*[beta*(SOC(t))-beta0(SOC(t))]。

扰动项冻结基准温度，不使用被扰动轨迹反馈至电阻、电压或熵热项。这样零扰动严格复现原模型，比较只归因于指定熵热曲线变化，是条件于现有基准的敏感性实验，不是从UDF重建完整电热耦合模型。

特别说明：a=0,b=0在这里表示抵消“一维基准温度下估计的名义可逆热”。原Excel采用的CFD温度未复现，因此不能将其宣称为精确重建原CFD的纯不可逆热时序。

不修改核心库。为传入逐节点不同热源，案例内调用现有标量coldplate_step的单段形式，段长取原长度/20，保留原流量和每段电芯数，沿液流顺序传递出口温度。其均匀热源结果已与原20节点接口核对。

### 8.2 主要结果

| 情景 | 最高温度°C | 最大电芯间温差K |
|---|---:|---:|
| 原Excel基准 | 36.339061 | 3.003408 |
| 熵热幅值0.8，偏移0 | 36.520125 | 3.075545 |
| 熵热幅值1.2，偏移0 | 36.157998 | 2.931271 |
| 抵消基准温度下的可逆热 | 37.244379 | 3.364092 |

最后一项使峰值温度增加0.905318 K、最大温差增加0.360685 K；单节点任意时刻的最大绝对差为1.089190 K。全任务按16个电芯/节点加权平均的新增生热为228.276618 J/cell，不与230.01 J/cell的CFD后处理数值强制对齐。

33组运行包含原基准、14个单系数情景及18个幅值/偏移情景（其中a=1,b=0与基准重复，用于零扰动检查）。在本次离散扰动范围内，最高温度范围35.577626—37.824751°C，峰值温差范围2.758557—3.536806 K，全部满足45°C及5 K。这不是统计置信区间，也不能推断未考查的扰动仍然可行。

![一维配对温升及20节点差异](assets/C0023R00_thermal_sensitivity.png)

右图每条线代表一个电池位置节点的温度差，不是单电芯内部温度分布。

### 8.3 文件与验证

- thermal_scenarios.csv：33情景峰值、温差、裕量与热量变化。
- thermal_node_differences.csv：每情景20节点的最大绝对差、RMSE和末时刻差。
- thermal_histories.npz：1921个时刻的全部节点温度与情景名称。
- thermal_sources.json：共享配置、模型、任务定义和原Excel的SHA-256。

详细输出在out/C0023；本报告保存固定表格与图像快照。零扰动和重复基准重现原20节点结果；最大单步能量平衡残差5.98e-11 J。复用的模型未改动，无一次性脚本残留。

## 9. 条件性预测变化范围与不确定性分析的使用方式

### 9.1 需要区分的三个输出

定义温度轨迹差dT_i(t)=T*_i(t)-T0_i(t)。分别报告：

- 峰值温度差：max(t,i)T*_i(t)-max(t,i)T0_i(t)。
- 峰值电芯间温差之差：max(t)[max(i)T*_i-min(i)T*_i]减去名义值。
- 全轨迹最大绝对差：max(t,i)|dT_i(t)|。

前两项是工程评价指标的变化，第三项描述整个时间历程的偏离。三者不能互换；尤其不能用全航程峰值变化很小来证明所有时刻的温度误差都很小。

### 9.2 本次计算得到的条件包络

| 扰动组 | 峰值温度变化范围K | 峰值温差变化范围K | 全节点/时刻最大绝对温度差K |
|---|---:|---:|---:|
| 仅幅值a=0.8—1.2的已考查取值，b=0 | -0.181064至+0.181064 | -0.072137至+0.072137 | 0.217838 |
| 仅偏移b=-0.05/0/+0.05 mV/K，a=1 | -0.580372至+0.580372 | -0.172713至+0.172713 | 0.580372 |
| 幅值与偏移联合，排除a=0压力测试 | -0.761436至+0.761436 | -0.244850至+0.244850 | 0.761436 |
| 单个系数独立±1% | -0.429423至+0.429423 | -0.171612至+0.171612 | 4.201251 |
| 抵消基准温度下的可逆热，a=0,b=0 | +0.905318 | +0.360685 | 1.089190 |

来源：脚本直接生成的sensitivity_envelopes.csv；[固定快照](assets/C0023R00_sensitivity_envelopes.csv)。范围来自本次离散情景，不是对全部可能参数的无条件界限。

独立系数扰动的4.201251 K发生于a4相对变化-1%、t=180 s、节点20，此时温度低于名义值。该情景最小净生热为-1.166709 W/cell，说明高阶项抵消被扰动后可产生很强的吸热情景。脚本没有裁剪负热量，也没有把该情景宣称为真实电芯的可实现误差；它是对独立系数扰动解释方式的提醒。相同情景的全航程峰值只变化-0.376923 K，因为全航程最高温发生于别的时刻。

### 9.3 如何纳入误差源清单

可将本项登记为“熵热参数迁移的条件敏感性”，并以a=0.8—1.2、b=±0.05 mV/K为明确声明的工程考查域。在该域的已计算情景中，峰值温度最大变化0.761436 K，峰值温差最大变化0.244850 K。

若论文采用记号U_T和U_DeltaT，应明确写成条件性敏感性裕量，例如U_T,sens=0.761436 K、U_DeltaT,sens=0.244850 K；不能称为95%置信区间、标准不确定度或已测得的30Q迁移误差。这两个数不涵盖TIM、内部导热、换热关联式、任务输入或CFD数值误差。

上述扰动域尚无30Q实验或系数协方差支撑，不能由本次输出反推其真实概率或覆盖率。幅值/偏移、逐系数扰动和去除熵热都作用于同一误差源，不能当作三个独立误差项平方和开根号。后续若使用情景组合，也应在同一组物理假设下统一传播。

### 9.4 可以与不可以形成的结论

可以：在当前25°C固定入口、0.045 kg/s、G9×3×380冷板和规定任务下，所考查的熵热扰动均未改变45°C、5 K限制下的可行性判断。联合幅值/偏移组的最小温度裕量7.899503 K、最小温差裕量1.751742 K。33组全部情景中的最小裕量分别为7.175249 K和1.463194 K。

不可以：断言21700曲线代表30Q的真实误差只有±0.761436 K；断言全部瞬态误差均小于1 K；外推至空冷、TIM更新后的模型、完整液冷回路或其他任务；据此声称AC/LC排序已经通过不确定性验证。

## 10. Rebuttal建议答复

以下为可编辑的英文答复草稿。对应本文熵热系数跨型号使用问题；尚未填写修订稿章节/页码，避免声称已经修改论文。建议附第9.2表或其精简版。

> We thank the reviewer for highlighting the uncertainty associated with using an entropy-coefficient correlation obtained for a different cell. We agree that following the Park–Lee formulation does not establish its quantitative validity for the Samsung INR18650-30Q cell. We therefore retained this formulation as the nominal model and performed a conditional sensitivity analysis to assess whether changes in the reversible-heat term affect the thermal feasibility of the selected liquid-cooled design.
>
> We also searched for entropy data specific to the 30Q cell and for related 18650 cells. Peskar et al. (2023), *Progress Towards a Coupled Electro-thermo Battery Emulator*, describes temperature-dependent OCV characterization of the 30Q, but does not tabulate a complete entropy-coefficient correlation. We inspected 27 processed 30Q HPPC files from the public ARTS-Laboratory repository. These files lack timestamps needed to verify relaxation duration; the apparent OCV-temperature slopes were also protocol dependent. They were therefore not used as equilibrium entropy coefficients. Bakker's TU Delft thesis provides Samsung 33G results, while Serik et al. (2024, DOI: 10.1016/j.heliyon.2024.e37654) and Wojtala et al. (2022, DOI: 10.1149/1945-7111/ac87d1) report entropy measurements for other 18650 cells. These are useful methodological and comparative sources, but transferring them would introduce another cell-specific assumption rather than independently validate the 30Q correlation. We therefore retained the Park–Lee baseline and explicitly quantified conditional sensitivity instead of presenting an unverified replacement as more accurate. The detailed source assessment is available in the accompanying C0023 review report; final manuscript reference numbers and locations will be supplied when the revision is assembled.
>
> The analysis used the selected 32-channel cold plate (9 × 3 × 380 mm), a coolant flow rate of 0.045 kg/s, and initial and coolant-inlet temperatures of 25°C over the 1920 s mission. The original heat-generation file was retained as the nominal input. Perturbations were calculated as delta q_i(t) = -I(t) T0_i(t) delta beta(SOC(t)), using the nominal one-dimensional node temperatures in kelvin. The perturbed heat inputs were then propagated through the same thermal model. Electrical parameters and boundary conditions were unchanged. This paired analysis isolates sensitivity to the entropy correlation without claiming to reconstruct a fully coupled CFD electrothermal simulation.
>
> Scaling the entropy coefficient by factors from 0.8 to 1.2 produced changes of up to 0.181 K in peak temperature and 0.072 K in peak cell-to-cell temperature spread. Adding an offset of up to ±0.05 mV/K to these scaling scenarios increased the corresponding maximum changes to 0.761 K and 0.245 K. All evaluated scenarios remained below 45°C and 5 K. As a separate stress test, cancelling the reversible heat estimated at the nominal one-dimensional temperatures increased peak temperature by 0.905 K and peak spread by 0.361 K.
>
> We also examined individual ±1% polynomial-coefficient perturbations. These produced peak-temperature changes of up to 0.429 K, but a transient node-temperature deviation reached 4.201 K because the polynomial terms partially cancel. We therefore distinguish changes in mission-level peak metrics from deviations over the complete temperature histories, and do not conclude that all transient predictions are insensitive to coefficient changes.
>
> The perturbation ranges are engineering sensitivity assumptions, not experimentally established uncertainty distributions for the 30Q cell. Accordingly, these results support robustness of the feasibility classification within the evaluated conditions, rather than providing a statistical confidence interval or independently validating the transferred correlation. Cell-specific entropy measurements remain necessary to quantify the actual transfer uncertainty. Effects of internal temperature gradients and the thermal interface material are addressed separately and are not included in this sensitivity envelope.

建议中文总结：本次分析使审稿答复从“沿用已有文献公式”推进为“承认跨型号适用性限制，并定量检验结论对公式扰动的敏感程度”。结论应落在特定工况和所考查扰动域内的可行性稳健，而非对真实生热模型绝对准确性的证明。

## 11. 18650熵热资料检索、核查与采用决定

本节汇总2026-12-11至2026-12-13的针对性检索，不是系统综述，也不声称公开领域不存在可用的30Q数据。主要关键词包括30Q/INR18650-30Q与entropy、entropic coefficient、dOCV/dT及18650 entropy dataset。核查路径为论文方法、公开目录、处理后数据与本机计算。来源访问状态会变化；实际使用的27文件仍以先前冻结revision及SHA清单为准。

### 11.1 找到的来源及为何未直接替换名义基准

| 编号 | 文献或数据源 | 找到的内容与核查位置 | 本次采用决定与原因 |
|---|---|---|---|
| L1 | Peskar J., Downey A.R.J., Khan J., Booth K. (2023), *Progress Towards a Coupled Electro-thermo Battery Emulator*, IEEE ESTS，[全文](https://cse.sc.edu/~adowney2/publications/peer_reviewed_conference/Peskar2023ProgressTowardsCoupled.pdf) | 同型号30Q；第2页§II.A描述多温度OCV、HPPC与温度导数拟合 | 方法直接相关；短篇没有完整可复用的熵热系数表及专项不确定度。整体温升验证不能单独识别熵热误差；未直接替换 |
| L2 | [ARTS-Laboratory 30Q公开数据仓库](https://github.com/ARTS-Laboratory/Dataset-electro-thermal-mechanical-characterization-for-Samsung-30Q) | dataset-1为2023年20°C资料；dataset-2为2025年3电芯×3温度×3协议，共27文件；dataset-3尚无相应HPPC时序 | dataset-1单温度不足以求温度导数；dataset-2无时间列，不能核验松弛时长/速率，SOC对齐精度未证实且表观斜率受协议影响；不能把它视为2023论文原始多温度实验或平衡熵热测量 |
| L3 | Tristan Sidney Bakker, *Battery Pack Thermal Behaviour Modelling for General Aviation Electric Aircraft: A Case Study*, TU Delft硕士论文，[全文](https://repository.tudelft.nl/file/File_66ff2fa1-c7a8-4854-a214-e4e027687885) | Samsung INR18650-33G；§6.2.3、图6.13、附录A.2.2比较专门熵热测试与PCCT提取方法 | 不同型号；作者指出电压松弛影响并建议延长静置。属于可参考的识别方法和潜在跨型号情景，尚未证明其优于Lee曲线代表30Q；本次没有将图像读数当作精确系数表 |
| L4 | Serik Y., Adair D., Bakenov Z., Uzakbaiuly B. (2024), *Entropy profile of NCR 18650 cylindrical cell at various states of health*, Heliyon 10, e37654，[DOI](https://doi.org/10.1016/j.heliyon.2024.e37654) | Panasonic NCR18650、NCA、3.2 Ah；电位法及加速测量方法，不同SOH熵曲线；§2、§3及图6 | 有真实18650熵测量，不能称其无效；但不是30Q，老化状态影响曲线。文中SOC模型拟合系数不能误当作beta(SOC)多项式系数。需要核对SOH、单位和曲线提取，作为潜在迁移情景，未直接替换 |
| L5 | Wojtala M. et al. (2022), *Entropy Profiling for the Diagnosis of NCA/Gr-SiOx Li-Ion Battery Health*, J. Electrochem. Soc. 169, 100527，[DOI](https://doi.org/10.1149/1945-7111/ac87d1)，[机构公开页](https://eprints.gla.ac.uk/276980/) | Samsung INR18650-35E，NCA/Gr-SiOx，关注熵曲线、滞回与健康状态 | 属于不同电芯及电极配方；可以支撑方法与配方/老化敏感性讨论，不能因为同为三星18650便认为其是30Q实测曲线；本次未做数字化替代仿真 |
| L6 | Lee N., Choi J., Lee J., Shin D., Um S. (2023), *Prognostic analysis of thermal interface material effects on anisotropic heat transfer characteristics and state of health of a 21700 cylindrical lithium-ion battery module*, J. Energy Storage 72, 108594，[DOI](https://doi.org/10.1016/j.est.2023.108594) | 本研究既有来源；§2.3.2、图6说明电位法、温度台阶与松弛条件，21700 NCA实验 | 有明确实验来源，保留为名义参考；承认不同电芯的迁移偏差尚未标定，不能因测量详尽就宣称适用于30Q |
| L7 | Park J., Jeong T., Yee K. (2025), *Refined air-cooled battery sizing process for conceptual design of eVTOL aircraft*, Applied Energy 377, 124567，[DOI](https://doi.org/10.1016/j.apenergy.2024.124567) | §2.2.2、式11/12，将Lee数据回归并用于电热计算 | 本项目沿用链路，不是30Q熵热独立实验。用户已确认Excel用58.206*SOC^3；重复四次印刷式只作来源问题记录 |

L3—L5的“未采用”不意味着这些实验不可信或今后不能使用，而是本次没有足够依据将其替代视为准确性提升。没有完整重拟合、重新测量或使用这些曲线重跑AC/LC，不能写成完成了多种实验曲线交叉验证。

### 11.2 同型号30Q数据的定量核查摘要

详细证据：[30Q数据质量核查报告](../uncertainty/30Q熵热数据核查_20261211.md)，包括原始来源SHA清单和计算图。

- 冻结revision：464547e199a87e7e1266f90c02244b3d3ab83563。
- 27文件中提取540个长行数休止段，得到162个三温度表观斜率。
- 表观斜率范围-0.1923—2.5542 mV/K；同电芯同SOC跨协议最大差2.1391 mV/K；最大三温度拟合残差8.711 mV。
- 无时间列，末段块间漂移0.910 mV不能换算为mV/min。没有据此设置物理熵热上下界、概率分布或30Q置信区间。

结论为“当前文件不满足本研究直接识别平衡熵热系数的证据要求”，而不是“公开数据不可信”。这些诊断值不能用来证明Lee与30Q实际差多少。

## 12. 不确定性来源登记与下一步边界

本项统一编号UQ-ENT-01；可复用记录见[不确定性来源登记](../uncertainty/不确定性来源登记.md)。登记值来自第9节已生成包络，不新增独立误差项。

后续转入电芯内部传热与TIM时，应保持同一名义任务，并分别考查：原集总电芯/理想接触、集总电芯+TIM、分区电芯/理想接触、分区电芯+TIM。前述四种模型差异属于修正与交互检验，不能直接作为四个独立随机误差。TIM名义配置沿用已确认方案，内部传热模型等待学生的CFD证据后确定；本次未更改物理模型或为这些新因素填写假定误差值。
