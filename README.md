# AI PCB Agent

ai设计pcb-agent：自主可部署的 AI 辅助 PCB 设计平台（开发中）。

目标：自然语言需求 → 结构化规格 → 电路中间表示 → EDA 执行 → ERC/DRC → 人工审核。

## v0.1.0 基础骨架

Python 3.10+，无第三方运行依赖。从仓库根目录执行：

```powershell
python -m pcb_agent plan "设计 USB 供电的温度采集板"
python -m pcb_agent validate examples/demo_circuit.json
python -m unittest discover -s tests -v
```

plan 输出确定性的待执行任务，不调用 LLM；validate 只执行结构检查，不是 ERC/DRC。
示例电路仅用于软件测试，不是可制造设计。当前不生成原理图、PCB 或制造文件。

## 目录

- pcb_agent/agents：任务规划及编排
- pcb_agent/models.py：电路中间表示
- pcb_agent/eda：EDA 接口与未接入的占位适配器
- pcb_agent/review.py：结构检查
- examples/：离线示例
- tests/：单元测试
- docs/：架构及参考仓库说明

开发原则：Agent 负责规划，确定性工具负责执行；未经实际 ERC/DRC 和人工审核不放行。
第三方项目保持独立，复用前审核许可证；不提交密钥或私有工程。
