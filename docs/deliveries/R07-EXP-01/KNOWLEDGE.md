# R07-EXP-01｜有限低压双支路知识与证据边界

本记录仅覆盖获批的 5 V DC ±5%、0～50°C、两个红色独立状态指示支路、共用正确极性两针直流输入、每支路独立限流、两层板、禁止反接实验。`production_ready=false`；R06 继续 `PARTIAL_HOLD`，G-KNOW 继续 `UNKNOWN`。

## 来源化最小知识

|对象|来源与采用信息|限制|
|---|---|---|
|J1：JST B2B-XH-A|[JST XH](https://www.jst-mfg.com/product/pdf/eng/eXH.pdf)，沿用已验收 pp.2、5 及图纸；两位顶插、2.5 mm 间距|只作数据手册几何和库身份依据。成品孔、公差、镀铜、锁扣、实际线束及极性装配 UNKNOWN。|
|R1、R2：YAGEO RC1206FR-07330RL|[单料号规格](https://yageogroup.com/component-documentation/download/specsheet/RC1206FR-07330RL) p.1 与 [RC 系列资料](https://yageogroup.com/content/datasheet/asset/file/pyu-rc_group_51_rohs_l)；330 Ω、±1%、±100 ppm/°C、0.25 W@70°C|DATASHEET_LIMIT + 一阶计算。0～50°C 不超过 70°C 额定拐点；贴装、自热、焊膏和回流实配 UNKNOWN。|
|D1、D2：Kingbright WP7113ID|[WP7113ID](https://www.kingbrightusa.com/images/catalog/spec/wp7113id.pdf)，沿用 V14A pp.1–3；25°C、10 mA 下 Vf 典型 1.9 V／最大 2.3 V；IF 绝对上限 30 mA、PD 75 mW、Tj 125°C、反向电压 5 V；RthJA 560°C/W|温度系数 −1.9 mV/°C 仅为特性，不是全温极限分布。亮度、环境光、观察距离、全温光学和实物热 UNKNOWN。禁止反接不代表有反接保护。|

## F01 修正及专业检查

- `Rmax(0°C)=Rmax(50°C)=330×1.01×1.0025=334.13325 Ω`。
- `I_est(50°C)=(4.75−2.2525)/334.13325=7.474562917638398 mA`，约 **7.47456 mA**，不是保证下界。
- 每支路保守电流数学界为 16.1101 mA，小于 30 mA；LED 最大功率转移数学界为 21.1445 mW，小于 75 mW；电阻保守最大功耗为 84.5778 mW，小于 250 mW。
- 两个支路分别使用 R1、R2，不能共用一个串联限流电阻。电路校验强制核对五器件、四网络、LED 阴阳极、MPN、封装和引脚。
- 原 C01 错误记录保持不变；本目录的机器可读修订版保留原件路径和父版本引用。

## 不扩张的结论

原生 ERC、DRC＋parity、XML 和持久化回读只证明该数字样机的限定结构与规则检查，不证明实物亮度、热、EMC、DFM、成品孔、装配、采购或生产放行。未调用产品内部设计模型，也未进行模型自主整改。数值详见 `CALCULATIONS.json`，约束详见 `CONSTRAINTS.json`。
