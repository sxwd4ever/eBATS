# C0026 飞行任务与电热核查入口

在项目根目录激活 conda `pgnn` 后，可分别运行：

```powershell
python -m cases.C0026.mission_kinematics
python -m cases.C0026.flight_profile
python -m cases.C0026.park_coupling
```

人工数字化来源保留在 `doc/C0026/Park2025_Fig10_audit.xlsx`，既有任务输入仍在 data。新核查表和图片只写 `out/C0026/`。

flight_profile 生成 `out/C0026/missions/` 内的任务 Excel、引用该草稿的 JSON、UDF 和阶段配置草稿，并就地核验。它不覆盖 data/missions、config/missions 或当前案例输入。park_coupling 继续核查已指定的 data 任务，不自动改用草稿。

任务草稿如需正式使用，须另按执行卡送审并由归档员接收；本入口不发布、不同步 eBATSC。旧 notebook 仍须在运行前检查写入路径。
