# R07-EXP-01｜集中交接

## 结果

本轮从固定 PR10 `34255bcf057ead5c87a33dc935c51c662a9bd39e` 续作，保留 R06 `PARTIAL_HOLD`。交付为 R07 探索候选，不是正式阶段晋升、中央验收或生产批准。

- **已完成**：F01、F02、E10 及同源语义修复；严格双 LED 请求准入；Circuit v1 伴随候选／知识／来源／Provider 契约；五器件四网络非固定原生工程；真实 ERC、DRC＋parity、XML、持久化回读；15 项真实导出及回读；错误网络真实负例；导出后依赖复核。
- **最终回归**：Windows `python -m unittest discover -s tests -v`，152/152，退出 0。原 117 项保留，新增 35 项适用回归。
- **模型**：未获具体产品设计模型授权，未调用，`calls=0`、`actual_cost=0`。本轮为 `DETERMINISTIC`；MOCK 仅用于离线接口测试，未标为 `MODEL_OBSERVED`，不宣称完整 AI 自主设计或 AI 整改。
- **保留阻塞**：本机没有获批 PDF 转换器，`schematic.png`、`layout.png` 未生成，G-EXPORT 保持 BLOCKED。E01、E07、G-KNOW 及历史未关闭项保持原状。

## 真实修复

首次正向 DRC 检出 GND 穿过 D1 阳极，产生短路与阻焊桥接；改为绕开阳极后，真实 ERC、DRC＋parity、XML 和回读通过。独立回读另检出两处走线端点被默认数字格式截短 0.0005 mm，已用高精度序列化修正并复验。两项均为确定性工程修复，不是模型自主整改。

隔离反例只将 D2 阴极的 PCB 网络由 GND 改为 +5V。真实 DRC＋parity 退出 5，包含 3 个 error、1 个 warning、0 exclusion、0 ignored；完整入口返回 FAIL/1，未创建 exports。正向源工程未改动。

## 工程边界

复用现有 Circuit v1、结构审查、KiCad 适配器、原生低层符号读取和命令记录能力；未改写固定三器件模板／回读／导出／适配器／IR schema。新原生检查按候选验证五器件、四网络、十个引脚、库焊盘签名、极性、板层、动态板框及实际走线。

真实数值和未知项见 `CALCULATIONS.json`、`KNOWLEDGE.md`；门禁对照见 `GATE_PRESERVATION_MATRIX.json`；实际 commit/tree/PR 与 ZIP 校验以外层回执和内层 GitHub／manifest 记录为准。
