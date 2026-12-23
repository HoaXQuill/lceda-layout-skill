# 立创 EDA 工程级绘板 Skill（LCEDA Layout Skill · v0.8.0）

[![Unit Tests](https://github.com/HoaXQuill/lceda-layout-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/HoaXQuill/lceda-layout-skill/actions/workflows/ci.yml)

## 一句话定位

本仓库是面向嘉立创EDA专业版的 **全品类工程级 AI 硬件绘板与审板 Skill（v0.8.0）**，融合了原上游仓库 [`staystrongluo-eng/lceda-layout-skill`](https://github.com/staystrongluo-eng/lceda-layout-skill) 最新特性与多轮 4 层功率/混合信号板深度实战成果：渐进式按需加载架构、**独立原理图规范 Skill（`lceda-sch-rules`）与 `.esch2` 自动体检**、10 大按需 PCB 规范模块、Phase 0–4 强门禁（含严禁篡改 DRC 规则前置条件、封装真实物理值/通孔公差核查与独立视觉 QA）、**14 项 active 原生几何检出引擎（`DFM-01`/`PW-10`/`RT-23` + `RT-35`/`36`/`39`/`CU-14`/`macroDiag`）**、交互式 2D HTML 审板报告（`visual_report.py`）、默认只读安全清线工具（`auto_cleaner.py`）、`.eprj3`/`.epcb2` 安全读图器（含底层 Y 轴镜像真值还原）、24 类实战情景手册（`S01`–`S24`）及 **Fail-Closed 官方 CLI 16 项排雷闭环与 Gerber 位号一致性闸门**。

## 让 AI 画出能沿线读懂的原理图

绘制、整理、汇总原理图时，默认加载[原理图规范](skills/lceda-sch-rules/SKILL.md)。上排沿着真实导线看输入、保护、处理和输出，下排看控制与测量，页底查公式、接口和测试点。小电路可以只用一行。图中为示例内容区，元件参数仅用于演示。

![电源与监测原理图示例](skills/lceda-sch-rules/examples/readable-power.svg)

**可直接给 AI 的指令**

> 用 lceda-layout-skill 整理这张原理图。保留器件、网名和引脚连接，按功能顺序编号，让我能从输入沿线追到输出。标清接口、测试点和计算依据，附整页预览、局部复核、网表差异和实际检查日志。

```bash
python skills/lceda-sch-rules/scripts/check_sch_rules.py 1_PWR.esch2
```

`--strict` 使警告也返回非零退出码。历史虚线框图纸可选 `--profile classic`。脚本只读检查导出的 `.esch2` 版面，绘图和重排由 AI 配合 EDA 工具执行，连接正确性需回读网表并运行原生检查。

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

日常画板时，AI 默认只加载[`SKILL.md`](SKILL.md) 核心门禁与全局红线（相比单文件版节省 **65%+ 常驻 Token**）；遇到对应板卡品类或质检环节时，按 `SKILL.md` §0 路由表自动按需加载 `references/` 或 `skills/lceda-sch-rules/` 下的对应专项规范。

| 文件 / 目录 | 角色 | 涵盖内容与触发时机 |
|---|---|---|
| **[`SKILL.md`](SKILL.md)** | **Skill 主入口（常驻加载）** | YAML Frontmatter、§0 严禁篡改 DRC 规则前置条件/分阶段暂停回执、Phase 0–4 强门禁（含网表/孔径/物理降额防呆）、7 条全局布线红线、独立审板模式及按需路由表 |
| **[`skills/lceda-sch-rules/`](skills/lceda-sch-rules/SKILL.md)** | **原理图绘制、整理和审查** | 功能分行、连续主通路、测点与计算说明、文字压线检查、原生电气和视觉复核，兼容历史样式 |
| **[`references/stackup_power.md`](references/stackup_power.md)** | **按需模块：叠层与基础电源** | 4/6 层叠层分配、AGND/PGND/GND 单点接地、DC-DC 必铺铜、1 oz 线宽与阵列过孔、铺铜去重与禁铜内叠粗线（`CU-14`/`RT-36`/`RT-26`） |
| **[`references/power_topologies.md`](references/power_topologies.md)** | **按需模块：电源板多拓扑规范** | 反激（RCD/Y 电容/辅助绕组）、LLC（谐振腔/SR 开尔文检测）、PFC/SiC/GaN 并联对称、AC-DC 安规隔离与 EMI 单向流 |
| **[`references/motor_bms.md`](references/motor_bms.md)** | **按需模块：电机驱动与 BMS** | 三相半桥对称、高频母线吸收、驱动与相线隔离、开尔文相电流采样、BMS 电芯均衡热隔离与背靠背 MOS 均流 |
| **[`references/high_speed_digital.md`](references/high_speed_digital.md)** | **按需模块：高速数字与显控板** | DDR/MIPI/HDMI/千兆网/USB3 阻抗匹配、禁跨参考层分割、3W 蛇形等长绕线、AC 耦合电容挖空与低 Stub |
| **[`references/rf_wireless.md`](references/rf_wireless.md)** | **按需模块：射频与无线通信板** | Wi-Fi/BLE/LoRa/4G/5G/GPS 50 Ω 共面波导与地孔围栏、π 型匹配与天线全层净空、屏蔽罩接地、PA 突发大电流储能 |
| **[`references/analog_sensor_audio.md`](references/analog_sensor_audio.md)** | **按需模块：高精度模拟与音频** | 24-bit ADC/传感器模数分区与单点汇地、保护环、防热电动势对称、独立 VREF、I2S 时钟包地与 D 类功放滤波 |
| **[`references/industrial_auto.md`](references/industrial_auto.md)** | **按需模块：工业总线与车载抗扰** | RS485/CAN-FD/PoE/车载抛负载 GDT→退耦→TVS 三级防护、隔离器全层净空、PE 机壳地单点泄放与 120 Ω 差分 |
| **[`references/ei_dfm_mech.md`](references/ei_dfm_mech.md)** | **按需模块：常规电气/DFM/结构** | 开尔文采样、TVS/ESD 串联顺序、天线与电感净空、Via→Cap→Pin、DFM/DFA、**嘉立创经济工艺防加价速查**、板边/热隔离/DFT 与 4 类高频模块速查 |
| **[`references/cli_workflow.md`](references/cli_workflow.md)** | **按需模块：质检与 CLI 闭环** | P1–P4 原生质检流水线、`lceda-pro` 官方 CLI 调用命令与 **16 项实测排雷指南**（含单次原子删线、孤立泪滴净化、底层 Y 镜像、规则防篡改、圆弧背缘泪滴、`L12` 过孔可见锁、残留无头会话自清理与独立视觉 QA） |
| **[`references/pcb-problem-scenarios.md`](references/pcb-problem-scenarios.md)** | **按需模块：24 类实战问题情景手册** | 四轮 4 层功率/混合信号板全周期复盘（`S01`–`S24`）：腹下禁铜、三级穿体、死孔微缝、混合丝印与 `PRIMITIVE/L12` 隐身、6 步去碎线、孤立泪滴净化、双面贴片 `100×100` 防细颈与同心差分、宏斜线与视觉 QA、**倒角探头/平行双线闭环/蝙蝠翼泪滴（`S23`）**、**通孔孔径公差与封装真实物理值核查（`S24`）** |
| **[`rules/LCEDA-RULES.md`](rules/LCEDA-RULES.md)** | **完整人工规范原文** | 资深硬件工程师全量布板规范、15 类 AI 反例黑名单（§4.1）与案例细节 |
| **[`rules/lceda-rules.yaml`](rules/lceda-rules.yaml)** | **机器可读判据（23 条 / 14 条 active）** | 供 `route_score.py` 读取的自动化评分阈值与规则清单（全量激活 `DFM-01`/`PW-10`/`RT-23` + `RT-35`/`36`/`39`/`CU-14`） |
| **[`tools/`](tools/)** | **原生工具链与 CLI 桥接** | `epru_reader.py`（`.eprj3`/`.epcb2`/`.epro2`/`.epru` + 墓碑压缩 + 底层 Y 镜像 + `pads[]`/`pours[]`/`regions[]`）/ `route_score.py`（14 项 active）/ `visual_report.py`（2D 交互式 HTML 报告）/ `auto_cleaner.py`（默认只读安全清线）/ `cli_bridge.py`（Fail-Closed + 残留会话自清理）/ `drc_triage.py` / `gerber_gate.py`（位号级 Fail-Closed）/ `extract_layout.py` |

## 官方 CLI 接入与 Python 原生工具链分工

- **官方 `lceda-pro` CLI 闭环（`tools/cli_bridge.py`，实测 `lceda-pro 4.1.128`）**：
  1. `lceda-pro doctor`：自检本机桥接与版本（Windows PowerShell 强制 UTF-8 捕获）。
  2. `lceda-pro open --headless true --path <工程.eprj3>`：无头打开工程并获取 `sessionId`。
  3. `lceda-pro invoke --session <id> --code-file <js>`：等待 `getCurrentProjectInfo()` 就绪 → `openDocument(pcbUuid)` 激活画布 → `try/catch` 重建全部覆铜 → 严格 DRC。
  4. `lceda-pro session close --session <id> --destroy`：任务结束后释放后台会话。
- **Python 原生几何质检（补齐官方 DRC 盲区）**：
  - `epru_reader.py` 支持 `.eprj3` / `.epcb2` / `.epro2` / `.epru`（拒绝多 PCB 静默误选、压缩空体 `{}` 墓碑、严格 UTF-8 解码、按实测 Y 轴镜像还原底层焊盘），自动修正 `RULE` `unit:mm` 实存 `mil` 陷阱并导出 `components[]` / `lines[]` / `vias[]` / `pads[]` / `pours[]` / `regions[]`。
  - `route_score.py` 逐图元自动检出 **14 项 active 规则**：非 45°/90°/锐角（`RT-11`）、`>3.0 mm` 长斜线与微锯齿宏斜线（`RT-11B` / `macroDiag`）、并行冗余双线（`RT-23`）、`<2.0 mm` 噪声折点（`RT-25`）、`<0.5 mm` 碎段（`RT-26`）、拐点超限（`RT-31`）、穿器件中心（`RT-33`）、悬空死桩与焊盘内孤立死段（`RT-35`）、实心铺铜内叠冗余粗线（`RT-36`）、侧边搭铜/偏心止步/重叠重线（`RT-39`）、嵌套重复铺铜（`CU-14`）、`SW` 铺铜超限（`PW-10`）、盘中孔候选与树脂塞孔声明（`DFM-01`）及回流地孔超距（`L18`）。
  - `visual_report.py` 零外部依赖输出交互式 2D SVG/HTML 审板报告；`auto_cleaner.py` 默认只读输出清理候选（显式 `--experimental-apply` 才原子写入全新克隆副本）。

## 运行命令

```bash
# 0. 官方 CLI 自检与无头覆铜+严格 DRC 闭环（需本机安装 lceda-pro 4.1.128+；Fail-Closed 非零退出）
python tools/cli_bridge.py --doctor
python tools/cli_bridge.py --drc <工程文件路径>.eprj3 --output cli_drc.json

# 1. 器件手册前置提取：从官方 PDF 抽取 Layout Guidelines 与毫米级判据
python tools/extract_layout.py --pdf <官方手册.pdf> --output layout_guide.json

# 2. P1 读图：解析原生工程（.eprj3 / .epcb2 / .epro2 / .epru）为含 pads/pours/regions 的 board.json
python tools/epru_reader.py --input <工程文件路径> --output board.json

# 3. P2 评分与 2D 可视化审板报告（14 项 active；省略 --rules 自动读取 Skill 自带规则）
python tools/route_score.py --board board.json --output audit.json
python tools/visual_report.py --input <工程文件路径> --output work/audit_report.html

# 4. P3 熔断聚类与默认只读清线候选审查
python tools/drc_triage.py --violations <drc.json> --history 4,4,4 --output triage_report.json
python tools/auto_cleaner.py --input <工程.epro2> --output work/candidate.epro2 --report work/candidates.json

# 5. P4 交付物一致性闸门与原理图自动体检（不一致返回非零退出码）
python tools/gerber_gate.py --board board.json --gerber <gerber.zip> --output gerber_gate_report.json
python skills/lceda-sch-rules/scripts/check_sch_rules.py <原理图目录或.esch2>

# 6. 运行全部自动化单元测试
python -m unittest discover -s tests -v
```

## 发给 AI 的 PCB 绘板提示词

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

- 迭代更新日志见 [`CHANGELOG.md`](CHANGELOG.md)（`v0.1.0` 至 `v0.8.0`）
- 完整工程规范原文见 [`rules/LCEDA-RULES.md`](rules/LCEDA-RULES.md)
- 目标验收表见 [`ACCEPTANCE.md`](ACCEPTANCE.md)
- 多模型兼容性实测矩阵见 [`benchmarks/model_matrix.md`](benchmarks/model_matrix.md)

## 致谢与上游来源（Upstream Attribution）

本项目基于 [`staystrongluo-eng/lceda-layout-skill`](https://github.com/staystrongluo-eng/lceda-layout-skill)（`v0.1.0` ~ `v0.6.0` / `PR #34–#37` 含社区贡献者 `Wyy3119` 与独立原理图 Skill `lceda-sch-rules`）深度融合演进而来，在 `v0.7.0` 中实现了双边优势整合：

- **吸收上游精华**：独立原理图规范 Skill（`skills/lceda-sch-rules/`）与 `.esch2` 自动体检、`DFM-01`（盘中孔 + 树脂塞孔声明）/`PW-10`（SW 铺铜面积 + 复杂铺铜待复核）/`RT-23`（并行冗余走线候选）、交互式 2D HTML 审板报告（`visual_report.py`）、默认只读安全清线工具（`auto_cleaner.py`）、多 PCB 拒绝静默乱选与 `cli_bridge.py` / `gerber_gate.py` 的 Fail-Closed 非零退出码加固；
- **保留本地硬核增强**：`epru_reader.py` 底层封装实测 Y 轴镜像真值修复与 `.epcb2` 增量墓碑压缩、`route_score.py` 独有 `RT-35`/`RT-36`/`RT-39`/`CU-14`/`macroDiag`（共 **14 项 active** 且零规则重号）、`cli_bridge.py` `warnPassed`/`ratTotal`/`ruleName` 与残留无头会话自清理、24 类实战问题情景手册（`S01`–`S24`）、16 项 CLI 排雷陷阱、严禁篡改 DRC 规则前置条件、独立多面板视觉 QA 门禁以及封装真实物理值/通孔公差交付核查。
