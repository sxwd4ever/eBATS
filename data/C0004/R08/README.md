# HP02-C0004R08：A2＋新 Nu 扫描归档

本次按 Xin 明确指令覆盖本 R08 中基于旧 Nu 的结果，不另建版本号。旧 Matched＋旧 Nu 文件可从 Git 提交 `3722151f7039643c3571f821bfe2bb5bba04725c` 取回；不重标旧 CFD 或更改其他案例。

当前为 Park-1764 s / A2 热源 / 修正后的 Park Nu。扫描七风速×七间距×五温度，共245点；25°C的49点用于等效能耗、峰温、电芯均温差等权minimax。最优仍为2 m/s、6 mm，峰温43.357085°C、温差4.288532K；第三至第五名发生重排。详见项目 doc/C0004/C0004R08_Nu_impact.md。

- output/scan.xlsx、scan.csv：245点；AC_49_scanned.csv：49点原始切片；AC_49.csv：已评分正式表。
- output/equivalent_energy_air.xlsx：Candidates、Highlights、All_245；同名前缀的PDF/PNG及CSV为本次新图和分组/突出点。
- configuration/resolved_cases.json：本次实际解析输入；source_inputs.json：源文件与代码哈希；manifest.json：当前包的文件清单。不是旧跨案例交付的配置快照。
- output/nusselt_impact.json、ranking_comparison.csv：本次明确要求的Nu影响对照；Matched仅为历史对照，不是默认输入。

默认重绘读取本归档，输出到out/C0004/R08；重评分默认读取本归档的AC_49_scanned.csv。重新扫描后需显式指定out的新表传给evaluate，再显式传给plot，防止“重算”和“归档重绘”混用。

程序不重复打包。归档整理时实际代码尚有未提交修改，source_inputs.json记录其文件哈希；需将这些代码与本归档一同提交，以包含本包的提交作为可取回版本，不将working_tree_base_commit误当作生成代码版本。没有代为提交Git。
