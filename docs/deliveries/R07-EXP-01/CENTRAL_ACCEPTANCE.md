# R07-EXP-01 中央独立验收及冻结归档

状态：USER_APPROVED_ARCHIVE / R07_EXPERIMENT_PARTIAL_ACCEPTED / R06_PARTIAL_HOLD / PRODUCTION_READY_FALSE。仅同步中央结论，保留原报告及工程候选，不授权阶段晋升、模型调用或合并。

## 固定输入及制品

工程 [PR #12](https://github.com/yangxb40-spec/ai-pcb-agent/pull/12) 2c2a5cd63062502ec7b186fb672ad322bc018839；Tree b81da68dc7adc5efa19e9d914d9d95771c110d78；父 PR10 34255bcf057ead5c87a33dc935c51c662a9bd39e；main de929ff8c3355e4c5df68cedbd524dcaa0ad50c9。冻结 [治理规范](https://github.com/yangxb40-spec/ai-pcb-agent/blob/21282389647ae7123fd499156c31518d168bb5f5/docs/governance/ZYD_PCB_STAGE_RD_V1.0.md)、[R06中央验收](https://github.com/yangxb40-spec/ai-pcb-agent/blob/fd608dad70ade77ba620599692ac3ea1be695690/docs/deliveries/R06-STAGE-01/CENTRAL_ACCEPTANCE.md)、[C01中央验收](https://github.com/yangxb40-spec/ai-pcb-agent/blob/03197058b82056c08cd5a16b432fa8c5743c3d7b/docs/deliveries/R06-STAGE-01-C01/CENTRAL_ACCEPTANCE.md) 不变。PR6–11与原任务保持原状态。

| 制品（本次实际复算） | 字节 | SHA256 |
|---|---:|---|
| R07_EXP_01_DELIVERY.zip | 2330389 | 4dcb5f55b4e2d25a41b05a21a226fe9b8f52e469335c59d97822ce06651844b4 |
| R07_EXP_01_ENGINEERING.zip | 2478170 | 8b748524df0def4acdbcb4640adbb22ab0ad1d771dac77e476a7fbde4d5c1625 |
| R07_EXP_01_AUTHORIZED_INPUT.zip | 15087 | c3e66ab213e5ba36f32d785d2784d02110ac2c8da19b7700bb9909f7d3493ae2 |
| R07_EXP_01_CENTRAL_PREVIEW_SUPPLEMENT.zip | 36112 | eff4d31719c64ee2a1f9b425719dbf40da190920d13375d824018d9289c1dd55 |

外层3项、内层645项、内外CRC及644/644摘要重新核验一致。前次中央记录：manifest 643/643、源码102项重建Tree一致、导出绑定15/15、结果摘要65/65、EDA报告3/3。中央实际离线网表及需求反例测试；没有在中央重跑Windows全量或KiCad。原生工程、完整ZIP、原始日志、制造文件、3D及第三方材料仅留用户本地与对话原件；本机最终绝对路径未知。原执行报告见 [TEST_REPORT.md](TEST_REPORT.md)，原门禁及缺陷矩阵不覆盖修改。

## 工程及测试结论

Windows最终 unittest 152/152，退出0，测试主体8.148s，原117项保留，新增35项。KiCad10.0.8真实双LED原生工程50×16mm、两层、5器件4网络10引脚、12段走线；ERC/DRC+parity零错误、警告、忽略及排除，完整严重级别。真实D2阴极接+5V反例DRC退出5，3错误1警告，工作流FAIL/1且无导出。首次GND穿过D1阳极及0.0005mm序列化偏差已定向修正并复验，属于确定性整改。结构化输入及有限域Circuit IR驱动新拓扑有效，但仍固定五器件、固定MPN及网络约束，非通用生成。原Windows导出15/17，BLOCKED/2；中央从原PDF使用既有Poppler派生两PNG，合计17/17可用，不改写原结果。零实际产品模型调用、零新增费用；Mock和Codex开发活动不是产品内部MODEL_OBSERVED证据。

## 中央新增缺陷及门禁

| ID | 裁定及依据 |
|---|---|
| R07-F01 | OPEN/P1，合法中文请求后附第三蓝LED、一个LED、四层、1Ω、−40～85°C，五种均错误PASS；parse_request仅搜索正向关键词及部分通用字段，不完整消费输入。五项挑战不是总体错误率。R07-REQ FAIL。 |
| R07-F02 | OPEN/P1，离线Mock实际返回与输入不一致的request_sha256仍被invoke_provider接受；内部provenance自洽不等于与受信当前请求绑定。 |
| R07-F03 | OPEN/P1，离线Mock actual_cost=1被接受；当前接口允许非负数，缺零成本强制，身份未固定、预算可重建、超时仅返回后检查。真实模型未运行，实际费用0；正费用测试不意味着实际扣费。 |
| E06 | 保持关闭；历史全量编码修复证据不变。 |
| C01-F01 | 计算修正接受，Rmax 334.13325Ω，Rmin 325.88325Ω，单支路Imax约16.11mA、PRmax约84.58mW；不替代物理验证。 |
| C01-F02 | 当前记录范围内导出后依赖复核通过，不声称全部系统依赖已验证。 |
| E10 | 接受新增历史回归；R07-F01暴露更广泛准入问题，不宣布自然语言泛化通过。 |
| C01-B01 | 原Windows自动预览仍BLOCKED。 |
| E07/G-KNOW | UNKNOWN，物理、光学、热、成品孔、装配及线束未验证。 |
| E01 | Gordian未准入，BLOCKED。 |

继承G-T0固定本地工具范围通过，G-ENC通过；G-NATIVE/READ/ERC/DRC/PARITY/NET固定双支路正负向通过；G-TEST接受152项执行证据但不掩盖中央新增反例；G-ENTRY/G-EXPORT完整自动输出仍BLOCKED；G-DELIVERY候选交付及中央完整性核验通过。R07-REQ FAIL；R07-MODEL BLOCKED；R07-IR仅确定性与Mock接口部分通过，真实请求绑定未闭；R07-NEW PARTIAL；R07-REPAIR仅确定性整改通过；HK06 N/A无获批同条件A/B。保留全部原门禁，禁止制造或生产声明。

## 效率及下一轮输入

执行端26项留痕命令累计约81.5s，首末记录跨度约22m47s，不等于全部研发时长；无同条件效率对照。零新增费用，原4h/10GiB探索累计预算不重置。归档前六维12/12：目标明确、复用原证据、直接核验、最小文档增量、独立分支、可验证交付。本次只归档，不重跑软件/EDA，不打虚构工程评分。远端回读记录见本PR。

下一轮建议R07-EXP-01-C01：先关闭F01/02/03；限定自然语言准入必须完整消费受支持字段、未知/矛盾拒绝；将候选与受信原请求、模型身份、持续预算和实际超时/零费用硬门禁绑定；真实模型运行前只做本机已有可信运行程序、权重版本/来源/许可、无网络/遥测、计算资源及成本的只读准入核查。必须另行明确授权具体模型及程序后才能调用，未获授权继续离线接口并保持BLOCKED。固定双LED仅复用正负例，不再新增硬编码模板；实际模型能够生成非预设候选且独立检查及原生工程真实验证才可接受有限域AI闭环。若当前引擎只接收固定拓扑，明确能力边界，不能用模式标签或模型复述固定答案宣称设计自主性。无新增安装、付费、外传、训练、采购、制造或合并授权。续作合同另行完成双门禁，原预算不重置，不重复派发已有工作。
