# R06-STAGE-01-C01 中央独立验收与冻结归档

状态：USER_APPROVED_ARCHIVE / CORE_SOFTWARE_SUBGOAL_ACCEPTED / R06_PARTIAL_HOLD。
仅归档经用户同意的中央验收结果，不修改历史任务、工程源码、原始制品或既有分支，不授权阶段晋升、制造、模型调用或合并。

## 固定基线和制品

- main de929ff8c3355e4c5df68cedbd524dcaa0ad50c9；PR #6 0fc19f62906efe3e703de5507aabcc4752a360f5；PR #7 21282389647ae7123fd499156c31518d168bb5f5。
- PR #8 614ea430fb5c83bece4673f12cab81b8ee35b6db；PR #9 fd608dad70ade77ba620599692ac3ea1be695690。
- [PR #10](https://github.com/yangxb40-spec/ai-pcb-agent/pull/10) 固定候选 34255bcf057ead5c87a33dc935c51c662a9bd39e；父为 PR #8；Tree 4834f841810cd22bd0009d83b19abfa330ca9ed4；feat/r06-stage-01-c01，草稿未合并。
- 冻结规范：[ZYD-PCB-STAGE-RD V1.0](https://github.com/yangxb40-spec/ai-pcb-agent/blob/21282389647ae7123fd499156c31518d168bb5f5/docs/governance/ZYD_PCB_STAGE_RD_V1.0.md)。[前次中央验收](https://github.com/yangxb40-spec/ai-pcb-agent/blob/fd608dad70ade77ba620599692ac3ea1be695690/docs/deliveries/R06-STAGE-01/CENTRAL_ACCEPTANCE.md)。

| 制品 | 字节 | SHA-256 |
|---|---:|---|
| R06_STAGE_01_C01_DELIVERY.zip | 947112 | 5b21e95f64e517a963f36eab06d794f2d1b3466b543c6f62ef194831d1d83bf8 |
| R06_STAGE_01_C01_ENGINEERING.zip | 987366 | 987e342c1f1f362ed3c26ba8104772613c4eb540908d1638e7f7ae0740b55835 |
| R06-C01_CODEX_INPUT.zip | 11136 | ad4225a48b3bf4a67310efca0263fd5e1c5fb8052387845fd7d89f7f1b44c4c7 |
| R06-C01_CENTRAL_PREVIEW_SUPPLEMENT.zip | 64766 | 389673629c377044cf7fe86e44f84562ba62839d88d5e9757d84fd9a82b70fcc |

制品保留在用户本地和对话交付，不公开原生设计、原始日志、完整ZIP、第三方库、制造文件或本机敏感路径。用户本机最终绝对存储位置未独立确认。工程入口 project/indicator/indicator.kicad_pro；增量 candidate.bundle 依赖父提交，不是独立完整仓库。

## 独立验收证据

本次归档重新打开原外层及内层，CRC、内层独立SHA、长度、路径/链接、文件唯一性及279/279摘要通过（内层280项）。前次中央验收记录：manifest 278/278、79源码文件（CRLF按Git LF规范化后重建Tree一致）、8项差异、15/15导出绑定、81/81正负向运行结果摘要。中央未运行Windows原生KiCad或Windows全量测试；结论依据执行端原始日志、固定输入和独立归档核查，不冒充重跑。执行端原报告、DEFECT_MATRIX、GATE_PRESERVATION_MATRIX、PROMPT_RETROSPECTIVE、REPRODUCE及原始证据保留在交付包。

- E06：真实中文TEMP下编码错误复现；Python子进程使用进程级UTF-8输出契约，其他工具原始字节保留、另存UTF-8视图及编码元数据；不修改系统全局编码。定向7/7；首次全量114/117，残缺GIT_CONFIG_*导致合成仓库测试失败，测试进程隔离后最终Windows Python 3.14.6 全量117/117、5.935秒、退出0。原99项保留、新增18项；统一入口定向15/15。E06、C01-E11关闭。
- 新增 pcb_agent.led_workflow：严格限定固定LED JSON、隔离原生生成/回读、真实KiCad调度、结构化失败反馈与导出阻断。不是任意自然语言或通用AI设计。五个正式原生输入与PR8字节一致。
- KiCad 10.0.8：ERC及DRC+显式schematic parity退出0，违规/警告/忽略/排除/未连接/不一致为0，完整严重级别；真实网表3器件3网络6互异节点。真实R1 330→470反例DRC退出5，检出footprint_symbol_mismatch，入口退出1且不导出。其他历史反例继承，未谎称重跑。
- 八个真实导出命令退出0，15个输出并经回读：BOM、7 Gerber+job、钻孔、PDF/SVG、STEP、3D PNG。执行端缺可信PDF转换器，原统一入口最终 BLOCKED/2，15/17；不将其改写成PASS。
- 中央使用既有Poppler从原PDF派生 schematic.png、layout.png（1400×987、1460×920），实际打开并记录绑定及SHA；合计17/17文件可用，不等于Windows单次全自动17/17。中央补充独立ZIP保留，不改原件。生产标志始终false。

## 继承门禁及缺陷

| 门禁 | 中央裁定 |
|---|---|
| G-T0 | 固定模板隔离环境通过；Gordian BLOCKED |
| G-KNOW | UNKNOWN，理论补充不替代物理/光学/装配实测 |
| G-ENC | PASS |
| G-ENTRY | 核心调度、真实正负向通过；完整自动导出仍BLOCKED |
| G-NATIVE / G-NET | PASS，固定案例 |
| G-READ | 固定案例数字回读通过，导出后依赖复核待补强 |
| G-ERC / G-DRC / G-PARITY | PASS，固定案例实际检查 |
| G-TEST | PASS，117/117 |
| G-EXPORT | 执行端15/17 BLOCKED；中央另补2项，不改变门禁 |
| G-DELIVERY | 双层包、源码及远端候选回读通过；整阶段仍未通过 |

E02–E05、E08–E09历史整改及证据保留；E06、C01-E11关闭。E01 Gordian缺可信可执行文件/完整运行及提供方准入，保留BLOCKED；E10历史USB-C语义误判保留OPEN，进入自然语言范围时需处理。
E07：5V DC±5%、0～50°C环境、普通状态指示、正确极性禁止反接、两层及零新增费用的批准条件保留；最低亮度、LED全温降额、热/光学、成品孔工艺、线束和装配仍UNKNOWN，不宣称物理或生产通过。
C01-B01：两份预览中央补齐；Windows自动转换仍需可信工具或获批的分离派生流程，不通过删除输出门禁解决。
C01-F01：中央复算发现 CALCULATIONS.json 和 KNOWLEDGE.md 的50°C最大电阻错误。按所声明绝对TCR±100ppm/°C及初始±1%，0°C和50°C Rmax均为330×1.01×1.0025=334.13325Ω，而非332.46675Ω；50°C特性电流估算随之改为约7.47456mA（4.75V、特性估算Vf=2.2525V），不是保证下界。Rmin=325.88325Ω、Imax≈16.11mA、PRmax≈84.58mW不变；公式不覆盖自热。原文件不追溯改写，后续获批整改。
C01-F02：run_workflow在导出之前核对记录的依赖，但导出后缺少同等摘要复核，输出来源不能替代该门禁；后续在最终接受前做复核、变更即阻断并保留负向测试。不得将已记录依赖范围宣传为全系统运行时证明。
HK01/02部分通过，HK03/04/05固定案例有效，HK06 N/A（无获批同条件A/B）；原数据权利、提示词、真实验证及生产门禁不降低。

## 效率与治理复盘

执行端记录15个外层留痕命令累计进程时长50.936秒（不等于研发总时长）；首末留痕02:22:28至02:43:21（2026-12-14 +08），用户额外逐项干预0，零新增费用/安装/提权/外部设计模型。两次辅助诊断脚本错误、一次全量环境失败有据；后续宜先校验路径类型并隔离合成Git环境。无同条件对照，不估算节省比例。原阶段4h/10GiB累计预算不重置；无法精确计量分析时长时如实标未知。
原合同设计审核11/12、95/100及27 PASS/3 UNVERIFIED；非工程结果。本次治理事前六维12/12（明确归档目标、复用证据、直接读取、最小变更、独立分支、可验证交付），仅文档归档，未运行软件/EDA测试，不打新工程PROMPT-QA分。完整差异以独立PR交付。

## 后续准入

建议R07自然语言驱动AI设计引擎与剩余小范围整改集中编制候选合同，必须另获用户阶段衔接/写入授权，不能据本归档自动晋升R06。原阶段仍PARTIAL_HOLD；R07可在用户明确批准后作为独立探索候选并行推进，不视为R06全通过。固定输入PR10及本归档，先检查已有本地任务和最新远端，复用固定样板证据，不重复R06。优先解决需求语义、结构化设计契约、可验证的模型输出和至少一项不同于固定LED模板的真实工程案例；模型未准入则仅执行确定性及离线替身接口，不称AI自主设计通过。保留E07及完整输出未知项。零新增费用，不安装、不擅自调用外部设计模型、不外传、不采购制造、不合并main或既有PR。
