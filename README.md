# 立创 EDA 工程级绘板 Skill（LCEDA Layout Skill · v0.6.1 融合旗舰版）

[![Unit Tests](https://github.com/HoaXQuill/lceda-layout-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/HoaXQuill/lceda-layout-skill/actions/workflows/ci.yml)

## 一句话定位

本仓库是面向嘉立创EDA专业版的 **全品类工程级 AI 硬件绘板与审板 Skill（v0.6.1 融合旗舰版）**，融合了上游 `v0.5.4` 的**渐进式按需加载架构、9 大硬件品类规范、Phase 0–4 强门禁与独立审板模式**，以及实战增强的 **11 项 active 原生几何检出引擎（`RT-35`/`RT-36`/`RT-39`/`CU-14`）、`.eprj3`/`.epcb2` 全图元原生读图器（含增量日志压缩与 `pads[]`/`pours[]` 几何导出）、20 类实战问题情景手册（`S01`–`S20`）与 `lceda-pro` CLI 12 项高危排雷陷阱**，把 AI 画板从“勉强消飞线”提升到“可量产 + 可量化复核”。

## 一键安装

**方式 A：`npx skills` 跨宿主一键安装（推荐）**

```bash
npx skills add HoaXQuill/lceda-layout-skill
```

**方式 B：Windows PowerShell 一键安装（支持 `claude` / `antigravity` / `codex` / `local`）**

```powershell
# 示例：安装到 Google Antigravity（默认为 claude）
$env:LCEDA_SKILL_TARGET = "antigravity"
irm https://raw.githubusercontent.com/HoaXQuill/lceda-layout-skill/main/scripts/install.ps1 | iex
```

**方式 C：macOS / Linux 一键安装**

```bash
LCEDA_SKILL_TARGET=claude curl -fsSL https://raw.githubusercontent.com/HoaXQuill/lceda-layout-skill/main/scripts/install.sh | bash
```

## Skill 核心架构（精简常驻入口 + 10 大按需模块）

日常画板时，AI 默认只加载约 64 行的 [`SKILL.md`](SKILL.md) 核心门禁与全局红线（相比单文件版节省 **65%+ 常驻 Token**）；遇到对应板卡品类或质检环节时，按 `SKILL.md` §0 路由表自动按需加载 `references/` 下的对应专项规范。

| 文件 / 目录 | 角色 | 涵盖内容与触发时机 |
|---|---|---|
| **[`SKILL.md`](SKILL.md)** | **Skill 主入口（常驻加载）** | YAML Frontmatter、§0 分阶段暂停纪律与回执模板、Phase 0–4 强门禁（含网表封装防呆）、7 条融合全局布线红线、独立审板模式（Review Mode）及按需路由表 |
| **[`references/stackup_power.md`](references/stackup_power.md)** | **按需模块：叠层与基础电源** | 4/6 层叠层分配、AGND/PGND/GND 单点接地、DC-DC 必铺铜、1 oz 线宽与阵列过孔、铺铜去重与禁铜内叠粗线（`CU-14`/`RT-36`/`RT-26`） |
| **[`references/power_topologies.md`](references/power_topologies.md)** | **按需模块：电源板多拓扑规范** | 反激（RCD/Y 电容/辅助绕组）、LLC（谐振腔/SR 开尔文检测）、PFC/SiC/GaN 并联对称、AC-DC 安规隔离与 EMI 单向流 |
| **[`references/motor_bms.md`](references/motor_bms.md)** | **按需模块：电机驱动与 BMS** | 三相半桥对称、高频母线吸收、驱动与相线隔离、开尔文相电流采样、BMS 电芯均衡热隔离与背靠背 MOS 均流 |
| **[`references/high_speed_digital.md`](references/high_speed_digital.md)** | **按需模块：高速数字与显控板** | DDR/MIPI/HDMI/千兆网/USB3 阻抗匹配、禁跨参考层分割、3W 蛇形等长绕线、AC 耦合电容挖空与低 Stub |
| **[`references/rf_wireless.md`](references/rf_wireless.md)** | **按需模块：射频与无线通信板** | Wi-Fi/BLE/LoRa/4G/5G/GPS 50 Ω 共面波导与地孔围栏、π 型匹配与天线全层净空、屏蔽罩接地、PA 突发大电流储能 |
| **[`references/analog_sensor_audio.md`](references/analog_sensor_audio.md)** | **按需模块：高精度模拟与音频** | 24-bit ADC/传感器模数分区与单点汇地、保护环、防热电动势对称、独立 VREF、I2S 时钟包地与 D 类功放滤波 |
| **[`references/industrial_auto.md`](references/industrial_auto.md)** | **按需模块：工业总线与车载抗扰** | RS485/CAN-FD/PoE/车载抛负载 GDT→退耦→TVS 三级防护、隔离器全层净空、PE 机壳地单点泄放与 120 Ω 差分 |
| **[`references/ei_dfm_mech.md`](references/ei_dfm_mech.md)** | **按需模块：常规电气/DFM/结构** | 开尔文采样、TVS/ESD 串联顺序、天线与电感净空、Via→Cap→Pin、DFM/DFA、**嘉立创经济工艺防加价速查**、板边/热隔离/DFT 与 4 类高频模块速查 |
| **[`references/cli_workflow.md`](references/cli_workflow.md)** | **按需模块：质检与 CLI 闭环** | P1–P4 原生质检流水线、`lceda-pro` 官方 CLI 调用命令与 **12 项实测排雷指南**（含单次原子删线、孤立泪滴净化重导、`.epru` 末行丢弃、画布水合竞态与 `PRIMITIVE` 对象显示开关） |
| **[`references/pcb-problem-scenarios.md`](references/pcb-problem-scenarios.md)** | **按需模块：20 类实战问题情景手册** | 双 4 层功率/混合信号板全周期复盘（`S01`–`S20`）：电感/隔离器/2-pin SMD 腹铜、三级穿体治理、跨地错域、死孔微缝桥接、过孔乒乓、混合丝印与 `PRIMITIVE` 隐身陷阱、禁“铜到了就不连了”与 6 步去碎线、孤立泪滴净化重导 |
| **[`rules/LCEDA-RULES.md`](rules/LCEDA-RULES.md)** | **完整人工规范原文** | 资深硬件工程师全量布板规范、15 类 AI 反例黑名单（§4.1）与案例细节 |
| **[`rules/lceda-rules.yaml`](rules/lceda-rules.yaml)** | **机器可读判据（23 条 / 11 条 active）** | 供 `route_score.py` 读取的自动化评分阈值与规则清单（激活 `RT-35`/`RT-36`/`RT-39`/`CU-14`） |
| **[`tools/`](tools/)** | **原生工具链与 CLI 桥接** | `epru_reader.py`（支持 `.eprj3`/`.epcb2`/`.epro2`/`.epru` + 增量日志压缩 + `pads[]`/`pours[]` 导出）/ `route_score.py` / `cli_bridge.py` / `drc_triage.py` / `gerber_gate.py` / `extract_layout.py` |

## 官方 CLI 接入与 Python 原生工具链分工

- **官方 `lceda-pro` CLI 闭环（`tools/cli_bridge.py`，实测 `lceda-pro 4.1.128`）**：
  1. `lceda-pro doctor`：自检本机桥接与版本（Windows PowerShell 强制 UTF-8 捕获）。
  2. `lceda-pro open --headless true --path <工程.eprj3>`：无头打开工程并获取 `sessionId`。
  3. `lceda-pro invoke --session <id> --code-file <js>`：等待 `getCurrentProjectInfo()` 就绪 → `openDocument(pcbUuid)` 激活画布 → `try/catch` 重建全部覆铜 → 严格 DRC。
  4. `lceda-pro session close --session <id> --destroy`：任务结束后释放后台会话。
- **Python 原生几何质检（补齐官方 DRC 盲区）**：
  - `epru_reader.py` 支持 `.eprj3` 目录工程（自动解析 `pcb/*.epcb2` 增量日志并压缩空体 `{}` 墓碑）、`.epro2` 与 `.epru`，自动修正 `RULE` `unit:mm` 实存 `mil` 陷阱并导出 `components[]` / `lines[]` / `vias[]` / `pads[]` / `pours[]`。
  - `route_score.py` 逐图元自动检出 **11 项 active 规则**：非 45°/90°/锐角（`RT-11`）、`>3.0 mm` 长斜线（`RT-11B`）、`<2.0 mm` 噪声折点（`RT-25`）、`<0.5 mm` 碎段（`RT-26`）、拐点超限（`RT-31`）、穿器件中心（`RT-33`）、悬空死桩与焊盘内孤立死段（`RT-35`）、实心铺铜内叠冗余粗线（`RT-36`）、侧边搭铜/偏心止步/重叠重线（`RT-39`）、嵌套重复铺铜（`CU-14`）与回流地孔超距（`L18`）。

## 运行命令

```bash
# 0. 官方 CLI 自检与无头覆铜+严格 DRC 闭环（需本机安装 lceda-pro 4.1.128+）
python tools/cli_bridge.py --doctor
python tools/cli_bridge.py --drc <工程文件路径>.eprj3 --output cli_drc.json

# 1. 器件手册前置提取：从官方 PDF 抽取 Layout Guidelines 与毫米级判据
python tools/extract_layout.py --pdf <官方手册.pdf> --output layout_guide.json

# 2. P1 读图：解析原生工程（.eprj3 / .epcb2 / .epro2 / .epru）为含 pads/pours 的 board.json
python tools/epru_reader.py --input <工程文件路径> --output board.json

# 3. P2 评分：逐图元跑 11 项 active 判据与 §5.1 走线代价函数（省略 --rules 时自动读取 Skill 自带规则）
python tools/route_score.py --board board.json --rules rules/lceda-rules.yaml --output audit.json

# 4. P3 熔断与聚类：DRC 去重聚类 + 连续 2 次未下降/反弹熔断回滚
python tools/drc_triage.py --violations <drc.json> --history 4,4,4 --output triage_report.json

# 5. P4 交付物一致性闸门：Gerber 与原生工程一致性校验
python tools/gerber_gate.py --board board.json --gerber <gerber.zip> --output gerber_gate_report.json

# 6. 运行全部自动化单元测试（20 项）
python -m unittest discover -s tests -v
```

## 发给 AI 的实战提示词

```text
请严格加载并执行 lceda-layout-skill（SKILL.md 及 references/ 按需模块），按 Phase 0 → 1 → 2 → 3 → 4 推进，每完成一个 Phase 必须暂停并按 §0 模板输出回执表，等我回复“继续”再进下一阶段。同时强制遵守：
1. 横平竖直，45° 仅作转角过渡，禁 >3 mm 长斜线与宽功率线微台阶锯齿；
2. 禁止穿阻容内部、禁止非盘中孔、禁止密脚间直接搭桥；
3. 禁止 T 型分叉、悬空死桩与焊盘“小耳朵”（RT-35）、“铜到了就不连了”侧边搭铜/偏心止步/重叠重线（RT-39）、嵌套重复铺铜（CU-14）及实心铺铜内叠粗线（RT-36）；
4. 禁止导线割断已有铺铜，地铺铜已连通禁重复拉线，换层过孔须事前核查物理外径+净距；
5. CLI 批量改线严格遵守 references/cli_workflow.md 陷阱 #6–#12（单次原子全删、孤立泪滴净化重导、防 `.epru` 末行丢弃、核查 `LAYER.show` 与 `PRIMITIVE(PROPERTY/COMPONENTSILK).display`）；
6. Phase 3/4 未贴出 route_score.py 与 cli_bridge.py --drc 真实输出前禁止宣称完成。
```

## 验收与文档索引

- 迭代更新日志见 [`CHANGELOG.md`](CHANGELOG.md)（`v0.1.0` ~ `v0.6.1`）
- 完整工程规范原文见 [`rules/LCEDA-RULES.md`](rules/LCEDA-RULES.md)
- 目标验收表见 [`ACCEPTANCE.md`](ACCEPTANCE.md)
- 多模型兼容性实测矩阵见 [`benchmarks/model_matrix.md`](benchmarks/model_matrix.md)

## 致谢与上游来源（Upstream Attribution）

本项目基于 [`staystrongluo-eng/lceda-layout-skill`](https://github.com/staystrongluo-eng/lceda-layout-skill)（`v0.1.0` ~ `v0.5.4`）的渐进式 Skill 架构、9 大硬件品类规范模块与基础工具链深度演进而来，在 `v0.6.0` 中补充实现了：

- `tools/route_score.py` 的 3 项新增 `active` 几何检测引擎（`RT-35` 悬空死桩/焊盘内孤立死段、`RT-36` 实心铺铜内冗余粗线、`CU-14` 嵌套重复铺铜）及宽功率线微台阶约束；
- `tools/epru_reader.py` 对 `.eprj3`/`.epcb2` 目录式工程的原生支持、增量追加日志墓碑压缩以及 `pads[]`/`pours[]` 世界坐标几何导出；
- `references/cli_workflow.md` 中 EasyEDA Pro 实时编辑内核的高危排雷陷阱（#6 锁定导线解锁/共线实时自动合并/Two-Phase Delete、#7 禁止 `!keepIds` 反向清删）；
- 修复 `rules/lceda-rules.yaml` 与 `rules/LCEDA-RULES.md` 全部规则重号（`RT-34`、`RT-37`/`RT-38` → `RT-40`/`RT-41`、`PW-09` → `PW-11`），新增第 11 项 active 规则 `RT-39`（侧边搭铜 / 偏心边缘止步 / 重叠重复线段）、Codex 原生 `agents/openai.yaml` 元数据与 `cli_bridge.py` 自动寻址，并将单元测试扩充至 **20 项全部通过**。
