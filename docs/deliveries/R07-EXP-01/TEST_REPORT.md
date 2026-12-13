# R07-EXP-01｜真实验证报告

## 最终软件回归

- 命令：`python -m unittest discover -s tests -v`
- 实际宿主：Windows，现有 Python 执行程序；未安装或升级软件。
- 结果：**Ran 152 tests，OK，退出 0**；本轮最终记录为 `full-regression-fix1`，测试主体 8.148 秒，命令包装总时长 8.812 秒。
- 原验收 117 项全部保留；新增 35 项：E10／同源语义 7 项、F02 2 项、结构化需求／候选／Provider 15 项、双支路原生回读 3 项、R07 流程 8 项。
- FakeAdapter 和 MockProvider 只验证离线调度及接口，不作为真实 EDA 或模型证据。完整 stdout/stderr、退出码和 UTF-8 阅读视图保存在交付命令证据中。

## 真实 KiCad 数字样机

工具：既有 KiCad CLI 10.0.8，CLI SHA-256 `852a4dea194f72a2293a7f8ea000c386074939efe61d8dcd2c25bfb32bf228d9`。每次操作超时上限 120 秒。

|检查|实际结果|
|---|---|
|候选准入|限定中文／英文请求可解析；未批准、缺字段、冲突及 MCU／接口越界拒绝|
|原生结构|J1、R1、D1、R2、D2；+5V、GND、LED_A1、LED_A2；两个独立串联限流支路|
|ERC|通过，完整严重级别，0 忽略、0 排除、0 违规|
|DRC＋schematic parity|通过，完整严重级别，violations／unconnected_items／schematic_parity 均为空|
|XML 网表|5 个组件、4 个网络、10 个引脚映射，MPN／封装／LED 极性一致|
|持久化回读|两层、50×16 mm 中心线板框、实际焊盘签名、钻孔、网络、走线及库绑定一致|
|实际导出|15 项 KiCad 输出均生成并回读；导出后项目／库／CLI 摘要未变化|
|派生预览|BLOCKED：没有获批 PDF 转换器，schematic.png 与 layout.png 未生成|

## 真实正负例和缺陷闭环

首次 DRC 发现 GND 穿过 D1 阳极，报告 shorting_items 和 solder_mask_bridge，未导出。将第二回路段绕开阳极后复验通过。独立回读又发现坐标格式化造成两个端点 0.0005 mm 偏差，修正序列化后，真实工具及独立回读均通过。这些属于确定性工程修复，不是 AI 整改。

隔离负例仅把 D2 阴极焊盘从 GND 改到 +5V，原正向工程摘要不变。实际 KiCad DRC＋parity 返回 **5**：3 errors、1 warning、0 excluded、0 ignored；完整工作流返回 **FAIL/1**，无 exports。未批准请求实际返回 **REVIEW_REQUIRED/4**，无原生工程或导出。

## 未通过／未执行边界

- 没有获授权的产品内部设计模型，调用 0 次、新增费用 0；只有 DETERMINISTIC 和 MOCK 接口证据，没有 MODEL_OBSERVED。
- 没有实物亮度、热、光学、成品孔、装配、线束或 EMC 验证；G-KNOW／E07 保持 UNKNOWN。
- 没有恢复 Windows 全自动 17/17；中央补充不回写原结果。
- 最终候选 commit/tree/parent/diff/PR 见交付回执，不能以本报告代替远端回读或中央验收。
