# 更新日志（CHANGELOG）

本日志记录「立创 EDA 工程级绘板 Skill（`lceda-layout-skill`）」的持续工程迭代、实测归档与缺陷修复。

## [v0.8.0] - 2026-12-23

- 绘制、整理或汇总原理图时默认采用 [readable](skills/lceda-sch-rules/SKILL.md)。新增[电源与监测图例](skills/lceda-sch-rules/examples/readable-power.svg)、功能编号、连续主通路、页底测量与计算说明。
- `check_sch_rules.py` 和 `check_sheet()` 默认检查分行版式、标题顺序、字号、文字重叠和压线风险。保留 `--profile classic` 复查虚线框旧图。`--strict` 可将警告视作失败。
- 将原理图静态检查、原生连接比对、整页和局部视觉复核分开验收。PCB 规则及评分模型版本不变。

## [v0.7.0] - 2026-12-18（双源终极融合版：上游 PR #34–#37 & 原理图 Skill + 本地 14 项 active 引擎与实物真值闭环）

### 批判融合双方全部核心优势（上游 `staystrongluo-eng/lceda-layout-skill@8ae2114` × 本地 `v0.6.3`）
- **新增独立原理图画图规范 Skill 与 `.esch2` 自动体检脚本**：
  - 引入 [`skills/lceda-sch-rules/SKILL.md`](skills/lceda-sch-rules/SKILL.md) 与 [`skills/lceda-sch-rules/scripts/check_sch_rules.py`](skills/lceda-sch-rules/scripts/check_sch_rules.py)（完整 `SCH-*` 命名空间：A4 标题栏禁布、虚线分区框、5/10 栅格、红粗电源线、0 贴脚端口与分域地、7 条反例拦截），并挂载至根 `SKILL.md` §0 路由表。
- **自动化几何质检引擎升级至 `14` 项 `active`（`rules/lceda-rules.yaml` v0.7.0 + `tools/route_score.py`）**：
  - 完整保留本地独有且规则号零冲突的 **`RT-35`（悬空死桩/焊盘内孤立死段）、`RT-36`（埋铜粗线）、`RT-39`（侧边搭铜/偏心止步/重叠重线）、`CU-14`（嵌套重复铺铜）与 `macroDiag`（微锯齿伪装宏斜线）**；
  - 融合激活上游 3 项关键 DFM/EMI 判据：**`DFM-01`**（盘中孔 Via-in-Pad 检出 + `fabrication.resin_plugged_via_ids` 显式同网例外声明）、**`PW-10`**（`SW` 节点铺铜面积上限 `100 mm²` + 复杂铺铜待人工复核标记）、**`RT-23`**（同网同层并行冗余双线候选，精准呼应 `S23` 平行闭环）；
  - 新增 `score_model: "fused-v0.7.0"` 与 `coverage` 字段，`compare_audits()` 严格禁止混比不同评分模型版本。
- **原生解析器 `tools/epru_reader.py`（schema `1.2`）边界安全加固与精准修复**：
  - 融合上游安全机制：拒绝含多个未消歧 PCB 文件的压缩包/工程目录、PCB 数据强制严格 UTF-8 解码、导出 `regions[]`（禁布区）、`pours[].points_mm`/`geometry_exact`、`pads[].pad_type`/`pad_shape`/`hole_mm` 与 `LAYER` header-id 回退；
  - 完整保留本地实测正确的 **底层封装 Y 轴镜像（`+lx, -ly`）**、`.epcb2` 空体 `{}` 墓碑压缩、`POLYGON` 异形焊盘世界坐标变换与 `["R", ...]` 矩形铺铜支持，并修复 `hole = {"width":0,"height":0}` 导致 SMD 焊盘被误判为 `has_hole=True` 的边界 Bug。
- **新增交互式 2D 审板报告与默认只读安全清线工具**：
  - 引入并增强 [`tools/visual_report.py`](tools/visual_report.py)（零依赖生成可缩放交互式 SVG/HTML 审板报告，全面展示 14 项 active KPI 与 P0/P1/P2 定位，区分样本与全量统计且禁止覆盖源工程）；
  - 引入并适配 [`tools/auto_cleaner.py`](tools/auto_cleaner.py)（默认只读候选模式；仅 `--experimental-apply` 原子写入全新克隆副本，保留锁定走线并强制要求后续原生重铺铜与严格 DRC）。
- **CLI 与 Gerber 闸门 Fail-Closed 非零退出码加固**：
  - `tools/cli_bridge.py` 融合上游 Fail-Closed 校验与本地 `warnPassed`/`ratTotal`/`ruleName`/`cleanup_stale_headless_sessions()`：任意传输失败、DRC 未通过、存在 Warning、存在飞线或覆铜重建失败均置 `ok=False` 并以非零退出码退出；同时提供 `detect_default_cli` 兼容别名；
  - `tools/gerber_gate.py` 升级为位号级一致性校验（忽略 `PAD\d+` 独立安装孔、拦截重复/缺失位号）并在校验失败时保留报告且返回非零退出码。
- **完整保留 `origin/main`（`d587dc3`）严格“严禁更改 DRC 规则”前置条件与全部本地 `v0.6.3` 实战沉淀（`S23`–`S24`、CLI #16）**，合并扩展自动化单元测试至 **40+ 项全通过**。

## [v0.6.3] - 2026-12-18（微观美学精修、残留会话自愈与封装物理真值升级版）

### 新增工具防呆与自动化自愈（总计 23 项单元测试全通过）
- **升级 `tools/cli_bridge.py` 自动清理同工程残留无头会话（`cleanup_stale_headless_sessions`）**：
  - 根治先前无头 CLI 超时/中断残留 `headless: true` 僵尸会话锁住同一 `.eprj3` 路径，导致后续 `--drc` 反复报 `EXECUTION_ERROR: 指定的主题消息在对应的画布内没有相关订阅` 的顽疾；`run_drc_and_repour(..., headless=True)` 执行前自动仅销毁同路径的 `status == "alive" && headless is True` 会话，**严格不触碰用户可见 GUI（`headless is False`）窗口**（附新增单元测试 `test_cleanup_stale_headless_sessions_never_touches_gui`）。

### 沉淀 SIMO Rev 2.4-Hybrid 实板特写与实物物理审计经验（`S23`–`S24` / CLI #16）
- **新增 `references/cli_workflow.md` 陷阱 #16 并强化 #12 / #14**：
  - **#12 补全 `L12` 多层与钻孔可见锁**：除 `PROPERTY/COMPONENTSILK` 外，强制核查 `LAYER 12 (Multi-Layer)` `show === true` 及 `["PRIMITIVE","ALL",12]`、`PADMETALLICDRILLING`、`PADNONMETALLICDRILLING` 全为 `display === true`，防止过孔与通孔钻孔在 GUI 隐身；同时核对用户 GUI 是否打开了另一路径的导入副本；
  - **#14 升级圆弧背缘零凸耳泪滴**：明确过孔泪滴背缘收敛至 `≤0.88·R_via` 7 点半圆弧并跳过 `<0.82 mm` 极短焊盘-过孔桥接颈，根治“蝙蝠翼凸耳”；
  - **#16 残留无头会话排雷**：归档 `session list` 排查与安全销毁规范。
- **扩充 `references/pcb-problem-scenarios.md` 至 24 类实战情景（`S23`–`S24`）**：
  - **`S23`**：沉淀冷 DRC `0/0/0/0` 仍被高倍特写揪出的 5 类微观缺陷——倒角探头毛刺、同层平行双线闭环/平行四边形、蝙蝠翼泪滴凸耳、`L12` 过孔隐身与删尘线段引发的 `0.003 mm` 微漂移假直角（含单网回归守卫与顶点吸附解法）；
  - **`S24`**：沉淀「0 DRC 仍装不上/烧板/性能掉档」的实物交付核查体系——插件孔径公差（`孔径 ≥ 针径 + 0.30~0.35 mm`）、径向电容最大实体间隙、MLCC 封装偏压与 `X5R` 介质暴跌（禁 `0603 16 V X5R` 跑 `12 V+`）、贴片电阻稳态/脉冲功率与 `0 Ω` 真实阻值、`SOT-23 / TDSON-8 / TSOT-23` 实板热阻与 `PTC` 高温降额、双面去耦过孔 ESL、叠装加高排母与「过孔盖油」/ 交互式 BOM 交付门禁。
- **同步更新 `SKILL.md`（保持 65 行常驻零膨胀）、`references/ei_dfm_mech.md`（§2.4）与 `references/power_topologies.md`**：将插件孔径公差、封装真实物理降额、双面去耦 ESL、长单端采样地弹与内层 `0.5 oz` 折减正式纳入 Phase 0 / Phase 4 / 独立审板模式（Review Mode）门禁。

## [v0.6.2] - 2026-12-16（双面贴片 100×100 实战与批判去重升级版）

### 根治 3 项工具真实缺陷与盲区（附新增单元测试，总计 22 项全通过）
- **根治 `tools/epru_reader.py` 底层封装（`layerId == 2`）镜像轴写反 Bug**：
  - 经 EasyEDA Pro `eda.pcb_PrimitivePad.getAll()` 对 242 颗底层器件 / 489 焊盘（含 `0°/90°/180°/270°` 与非对称 3 脚 SOT-23）逐一实测核验，确认内核对底层器件采用 **Y 轴镜像（`mx = +lx, my = -ly`）再旋 `comp_angle_deg`**（原 X 轴镜像导致全部 489 焊盘产生最高 `3.4012 mm` 误差并在 `route_score.py` 爆出 381 条假性底层 `dangling_stubs`）；修复后最大误差降至 `0.0018 mm`、角度偏差 `0/489`，直接裸跑 `epru_reader.py + route_score.py` 零误报。
- **补强 `tools/route_score.py` 检出「微锯齿伪装长斜线」（`rippled_macro_diagonal_count` / `macroDiag`）**：
  - 堵住“用 `≤0.45 mm` 短正交微台阶切碎 `>3.0 mm` 长斜线以规避单段 `RT-11B` 检查”的盲区，自动聚合连续 `45°/135°` 斜段 + `≤0.45 mm` 短正交台阶链并在累积斜长与跨度均 `>5.0 mm` 时拦截（豁免差分对蛇形等长）。
- **升级 `tools/cli_bridge.py` 冷 DRC 输出字段**：
  - 向后兼容地增补 `warnPassed`（`check(true, true, false)`）、`ruleName`（`getCurrentRuleConfigurationName()`）与 `ratTotal`（`getRatlines().total`），单次 `--drc` 即可同时验证 0 错误、0 警告、0 飞线与未篡改规则配置。

### 批判去重、消除规范自相矛盾与新增工程闭环（`S21`–`S22` / CLI #13–#15）
- **消除现有文档内部矛盾与冗余**：
  - 修正 `rules/LCEDA-RULES.md` §5.1 过时文案（原写“目前没有现成脚本”）、统一 `RT-14` 与 `RT-11B`（`≤3.0 mm`）斜线口径、补全 `RT-04`/`PW-04` 与 `references/stackup_power.md` 对 **4 层高密双面贴片混合叠层（`L15` 完整分地 + `L16` 差分/信号/局部功率铜）** 的支持；
  - 压缩 `references/cli_workflow.md` #9/#10/#12 中与 `pcb-problem-scenarios.md` `S16`/`S20` 重复的操作细则改为交叉链接，同时保持 `SKILL.md` 常驻篇幅零膨胀（`65` 行不变）。
- **沉淀双面贴片与独立视觉 QA 实战经验（`cli_workflow #13–#15`、`pcb-problem-scenarios.md S21–S22`、`SKILL.md`）**：
  - 写入 **严禁篡改/放宽 DRC 规则 + `RULE*` 哈希 `diff_body == 0` 校验**；
  - 沉淀直写 `.epcb2` 实心内层过孔焊环（`"unusedInnerLayers": [], "propagationDelay": 0`）、原生 `NET.differentialName` 差分标签与可见零埋没雪滴泪滴；
  - 沉淀 `keepIsland = False` 功率铺铜防细颈断连（离线 `NoPourClusters == 1` + `0.35–0.40 mm` 避 `RT-36` 桥接）与合成禁布包络保护关键功率铜皮/电感磁芯；
  - 确立 **4 方向纯正交优先 A* + `≤0.8 mm` 45° 倒角**（根治 8 方向长斜穿）与 **Phase 4 独立多面板视觉 QA 必过门禁**（防“数值全 0 假象”）。

## [v0.6.1] - 2026-12-12（SITO Buck 实战深度沉淀版）

### 新增 active 检出规则与工程实战沉淀
- **新增第 11 项 `active` 几何检测规则 `RT-39`（`rules/lceda-rules.yaml`、`tools/route_score.py`、`SKILL.md`）**：
  - 自动检出原生 DRC 易漏放的三类“铜到了就不连了”与叠铜缺陷：① 非功率走线末端未落中心线的**侧边搭铜**（`side_kiss_count`）；② 铺铜外止步于焊盘/过孔外缘而不入中心的**偏心止步**（`off_center_rim_count`）；③ 同网同层完全重叠的**重复线段**（`duplicate_track_count`，规避 `180°` 假折返），并纳入 `improper_connections_x400` 走线代价扣分项与单元测试（扩充至 **18 项全通过**）。
- **新增 `references/cli_workflow.md` 陷阱 #8–#12（共 12 项实测排雷陷阱）**：
  - 沉淀 `.eprj2` SQLite 自动提交备份与**单次原子全删**（禁 200 条分块删除诱发间隙自动合并）；
  - 沉淀批量删线遗留孤立 `TEARDROP` 导致 `copperThickness1oz` 假 DRC 报错的 **`importProjectByProjectFile` 官方净化重导闭环**，以及极隐蔽的 **`.epru` 末行丢弃陷阱**（重导后必验 `lineCnt` 与 `ratlineTotal === 0`）；
  - 沉淀建新线触发共线自动合并突破 `RT-11B`（`>3 mm` 长斜线须插 `≥0.55 mm` 正交短阶阻断合并）、`getAll()` 画布水合轮询防 `null.map` 竞态、`close_session` 等 `≥2 s` 释放 SQLite 锁、1 MB 载荷上限（`CODE_TOO_LARGE`）分片上传与覆铜优先级漂移；
  - 沉淀 **文档级「对象显示开关（`PRIMITIVE`）」陷阱**：指出 `["PRIMITIVE","PROPERTY"] = display: false` 会在 `Top Silkscreen Layer` 已打开且 `valueVisible: true` 时仍将全部器件位号隐身，明确交付前须同时核查 `LAYER.show === true` 与 `PRIMITIVE(PROPERTY/COMPONENT/COMPONENTSILK/TEARDROP).display === true`。
- **扩充 `references/pcb-problem-scenarios.md` 至 20 类实战情景（`S01`–`S20`）**：
  - 扩展 `S16`（新增混合丝印范式与 `PRIMITIVE` 对象显示开关门禁），新增 `S19`（6 步居中去碎线流水线：消搭铜偏心 → 统一 `0.16 mm` 无故缩颈线宽并共线合并 → 清焊盘内微折网与共线重叠去重 → 16 节点长窗口抽稀与干线/T-Y 支路滑移 → 舒展 `<0.5 mm` 小倒角 → `≤0.0015 mm` 严格复核）与 `S20`（孤立泪滴净化重导 SOP 与 4 项交卷门禁）。
- **增强 OpenAI Codex 与多宿主开箱兼容性**：
  - 新增标准 Codex UI/策略元数据 `agents/openai.yaml`（通过 Codex 官方 `quick_validate.py` 校验）；
  - 升级 `tools/cli_bridge.py` 按 `LCEDA_PRO_CLI` 环境变量 → `PATH` 中 `lceda-pro` → 常见安装目录自动寻址，并补齐 Windows UTF-8 输出保护；
  - 升级 `tools/route_score.py` 默认解析 Skill 目录内置 `rules/lceda-rules.yaml`，在任意 PCB 工程目录下省略 `--rules` 亦可直接运行。
- **统一规则编号并消除 3 处历史重号（新增防重号单测）**：
  - `rules/LCEDA-RULES.md` §5.1 补齐 `RT-39` 条款，将重号的「零长/共线分裂/梯形绕远/微折角清零」与「电感磁芯区全层禁穿线打孔」正式顺延归位为 **`RT-40`** 与 **`RT-41`**（同步更新 `references/pcb-problem-scenarios.md` `S08`/`S09` 与 §4.1）；
  - `rules/LCEDA-RULES.md` §7 补齐 `PW-09`（`0.5 A/孔` 载流上限）与 `PW-10`（`SW ≤100 mm²`）与 `rules/lceda-rules.yaml` 严格一一对应，将原「L3 内电层电源分割范式」顺延归位为 **`PW-11`**（同步更新 `EX-08`）；
  - `tests/test_tools.py` 新增 `test_rule_ids_unique_and_consistent` 防重号守卫测试（单元测试扩充至 **20 项全通过**）。

## [v0.6.0] - 2026-12-12（本地融合旗舰版）

### 双边优势融合与核心引擎升级
- **采用渐进式按需加载架构（合入上游 v0.5.0–v0.5.4 全部亮点）**：
  - 将 `SKILL.md` 重构为高密度常驻核心，合入 §0 强制暂停与阶段回执模板、Phase 0 网表与封装防呆核查、独立只读审板模式（Review Mode，P0/P1/P2 三级整改清单）以及全部 **10 个 `references/*.md` 按需场景模块**（含多拓扑电源、电机/BMS、高速数字、射频无线、高精度模拟音频、工业车载抗扰、嘉立创经济工艺防加价速查表，以及自研 `pcb-problem-scenarios.md` 18 类实战复盘情景手册）。
  - 同步合入「禁止导线割断已有铺铜（`RT-37`）」「换层过孔物理外径与事前净距预检（`RT-38`）」「地铺铜已连通禁重复拉线（`CU-13`）」至 `SKILL.md` 与 `rules/LCEDA-RULES.md`。
- **保留并挂接全部本地实战硬核资产**：
  - 完整保留本地强化版 `tools/route_score.py`（10 项 `status: active` 几何自动检出：含 `RT-35` 悬空死桩/焊盘内孤立死段、`RT-36` 实心铺铜内叠冗余粗线、`CU-14` 嵌套重复铺铜）及宽功率线 `L < W` 微台阶锯齿约束（`RT-26`）。
  - 将本地独创的 **CLI 陷阱 #6 & #7**（`primitiveLock` 解锁、删除支线触发共线导线实时合并生成新 ID、Two-Phase Delete 两阶段清删、多轮包络迭代删铜内粗线、严禁 `!keepIds` 反向误删干线）沉淀入 `references/cli_workflow.md`。
- **修复规则编号冲突（`rules/lceda-rules.yaml` 升级至 `0.6.0`，22 条 / 10 条 active）**：
  - 修复上游 `v0.4.3` 将 `RT-34` 撞号复用于悬空死桩的问题：`RT-34` 归位为 `LCEDA-RULES.md` §5.1「相邻同网络密脚禁盘间直接搭桥」，悬空死桩统一为 `RT-35`（`active`），同时收编上游 `PW-09`/`PW-10`/`DFM-01`/`DFM-02`/`EI-01`/`EI-02`。
- **打通 `tools/epru_reader.py` 离线全图元解析断层**：
  - 新增对 EasyEDA Pro 目录式工程 `.eprj3`（自动解析 `pcb/*.epcb2`）与独立 `.epcb2` 的原生支持，并自动按 `(type, id)` 压缩增量追加日志与空体 `{}` 删除墓碑。
  - 新增导出 `pads[]`（独立焊盘 + `COMPONENT → ATTR(Footprint) → FOOTPRINT.PAD + PAD_NET` 世界坐标变换，补齐 `ATTR(Designator)` 回退）与 `pours[]`（支持 EasyEDA 顶左矩形 `["R", x, y, w, h, rot, r]` 及多边形轮廓与面积计算），让本地的 `RT-35` / `RT-36` / `CU-14` 在离线原生读图流程中默认自动生效。
## [v0.5.4] - 2026-12-11

### 新增与工程完善
- **新增嘉立创（JLCPCB）经济工艺与打样防加价速查表（`references/ei_dfm_mech.md` §5，PR #31）**：明确 2 层板（`≥5 mil`、过孔 `≥0.3/0.6 mm`）与 4/6 层板（`≥3.5~4 mil`、6 层+免费树脂塞孔盘中孔）经济安全区、最小丝印（`0.15 mm` 线宽 / `1.0 mm` 字高）、密脚阻焊桥与板边内缩规范，帮 AI 从源头避开打样加价与返工陷阱。
- **强化 Phase 0 网表与封装防呆核查（`SKILL.md` §1，PR #31）**：在布局前增加单脚悬空网络（Single-Pin Net）、SOT-23/MOS/极性器件引脚序与 1 脚封装核对、I2C 上拉及 MCU 复位/BOOT 引脚防呆检查。
- **新增独立审板模式（Review Mode，只读不改图）（`SKILL.md` §3，PR #31）**：支持“审板 / 查错 / 体检 PCB”只读审计流程，串联 `epru_reader.py` + `route_score.py` + `cli_bridge.py --drc` 与对应专项模块，按 **P0 必改致命项 / P1 工艺与 EMI 风险 / P2 走线美观优化** 分级输出带坐标与位号的整改清单。
- **同步 `CHANGELOG.md` 全量版本记录**：补齐 `v0.5.2` ~ `v0.5.4` 迭代记录并与 `README.md` 版本范围对齐。

## [v0.5.3] - 2026-12-11

### 全品类硬件规范扩展
- **新增 5 大硬件品类按需规范模块（PR #30）**：在 `references/` 下补齐多领域量产级布局布线规范（总计 9 个按需模块），并全部接入 `SKILL.md` §0 路由表与 `README.md` 首页文件地图：
  - `references/motor_bms.md`：电机驱动（FOC/电调/逆变）三相半桥对称、高频母线吸收、驱动与相线隔离、开尔文相电流采样，以及多串 BMS 电芯均衡热隔离与背靠背 MOS 均流。
  - `references/high_speed_digital.md`：DDR/MIPI/HDMI/千兆网/USB3 阻抗匹配、禁跨参考层分割、3W 蛇形等长绕线、AC 耦合电容挖空与低 Stub。
  - `references/rf_wireless.md`：Wi-Fi/BLE/LoRa/4G/5G/GPS 50 Ω 共面波导与地孔围栏、π 型匹配与天线全层净空、屏蔽罩接地、蜂窝 PA 突发大电流储能。
  - `references/analog_sensor_audio.md`：高精度 24-bit ADC/传感器模数分区与正下方单点汇地、保护环、防热电动势对称、独立 VREF、I2S 时钟包地与 D 类功放滤波。
  - `references/industrial_auto.md`：工业总线与车载强抗扰（RS485/CAN-FD/PoE/抛负载）GDT→退耦→TVS 三级防护、隔离器全层净空、PE 机壳地单点泄放与 120 Ω 差分。

## [v0.5.2] - 2026-12-11

### 新增与首页展示优化
- **新增电源板多拓扑专项规范模块（`references/power_topologies.md`，PR #27）**：覆盖通用开关电源热回路与 `SW` 收敛、`FB` 反馈与电感净空、大电流防颈缩与热寿命、AC-DC/>60V 安规隔离与爬电、反激 RCD/Y 电容/辅助绕组、LLC 谐振与 SR 独立开尔文检测、PFC/SiC/GaN 并联对称及 EMI 单向流，并接入 `SKILL.md` §0 路由表。
- **优化首页 Skill 架构说明与模块直达入口（`README.md`，PR #28 & #29）**：补充「渐进式按需加载」机制说明，并将 `references/` 下各专项模块独立成行清晰展示。

## [v0.5.1] - 2026-12-11

### 新增与体验优化
- **首页首屏置顶「Skill 核心位置与一键添加」入口（`README.md`，PR #26）**：
  - 在 `README.md` 顶部直观列出 `SKILL.md`、`references/`、`rules/` 与 `tools/` 直达链接，打开仓库第一屏即可定位 Skill 入口。
  - 新增 3 种一键添加方式：`npx skills add staystrongluo-eng/lceda-layout-skill`（跨宿主通用）、Windows PowerShell 一键安装脚本 [`scripts/install.ps1`](scripts/install.ps1) 与 macOS/Linux 一键安装脚本 [`scripts/install.sh`](scripts/install.sh)（支持 `claude` / `codex` / `local` 目标切换及自动 `git pull` 更新）。
  - 同步更新 `README.md` 实战提示词，对齐 `v0.5.0` 的 Phase 0–4 门禁、地铺铜禁重复拉线、禁割断铺铜与换层过孔净距预检。

## [v0.5.0] - 2026-12-11

### 架构重构（省 Token 渐进式加载，规则 100% 保留）
- **归档单文件快照分支**：重构前已将 `v0.4.8` 完整单文件版本永久归档至 `archive/v0.4.8-monolith` 分支，便于随时对比与回滚。
- **渐进式披露重构（PR #25）**：消除 `SKILL.md` 内部跨章节重复表述，将主文件精简为高密度核心路由（约 55 行，常驻 Token 降低约 65%+），并将专项细则按场景拆分至 3 个按需加载模块（零规则删减）：
  - `references/stackup_power.md`：4/6 层叠层、三地单点接地、大电流开窗、DC-DC 必铺铜、1 oz 线宽与阵列过孔量化基线。
  - `references/ei_dfm_mech.md`：开尔文四线采样、ESD/TVS 串联顺序、射频天线/功率电感禁布、退耦 `Via → Cap → Pin`、DFM/DFA、机械板边/热隔离/DFT 与 4 类高频模块速查表。
  - `references/cli_workflow.md`：P1–P4 原生质检流水线与 `lceda-pro` CLI 5 项实测陷阱。

## [v0.4.8] - 2026-12-11

### 新增与细化
- **新增换层过孔尺寸包络与事前间距预检铁律（`SKILL.md` §0 / §3.3 / §3.7，PR #24）**：明确最优路径规划换层时不得将过孔视为无尺寸几何点，必须按实际物理外径（如 `0.3/0.6 mm`、`0.4/0.8 mm`）+ 板厂安全净距（铜皮 `≥0.15~0.20 mm`、异网孔壁 `≥0.254 mm`）预先校验与相邻过孔、导线、焊盘及铜皮的碰撞；空间不足时在规划阶段直接错位、交错排列或另选换层点，避免盲目落孔导入画板软件后触发 DRC 反复返工。

## [v0.4.7] - 2026-12-11

### 新增与细化
- **禁止导线割断已有铺铜，优先另寻他路（`SKILL.md` §0 / §3.3 / §3.7，PR #23）**：明确布线若会将原有地/电源铜皮拦腰隔断、切出死铜孤岛或挤成极窄细颈，必须优先改道绕行、微调器件或短距换层（伴随回流地孔）另寻他路，同步纳入 §0 置顶红线与 Phase 3 Gate 核对项。

## [v0.4.6] - 2026-12-11

### 新增与强化
- **新增最高优先级「§0 AI 强制执行纪律与阶段回执模板」（`SKILL.md` §0，PR #22）**：
  - 锁死 `Phase 0 → 1 → 2 → 3 → 4` 分阶段暂停确认机制，禁止 AI 跨阶段自动画线或跳过手册核对。
  - 明确禁止口头宣称“已完成/0 DRC”，要求贴出 `route_score.py` 与 `cli_bridge.py --drc` 真实工具输出字段。
  - 在文件最顶部置顶 5 条「触发-动作」核心红线速查与标准阶段回执模板，对抗长上下文注意力衰减。

## [v0.4.5] - 2026-12-11

### 新增与细化
- **禁止对地铺铜已连通的相邻节点重复拉线（`SKILL.md` §3.3 与 §3.4，PR #21）**：明确凡同层地铺铜或经就近地孔通过内层地平面已能直接连通的相邻地焊盘/节点，严禁再额外拉地线做重复串连，避免冗余走线挤占信号通道或割裂铜皮，并将其同步列入 §3.4 反例黑名单第 5 条。

## [v0.4.4] - 2026-12-11

### 新增与结构化升级
- **新增机械结构、板边禁布、热隔离与可测试性细则（`SKILL.md` §3.6，PR #20）**：补齐定位孔与金属支架净空（区分隔离孔与接地孔）、板边禁布与 V-Cut 拼板 MLCC 应力避让、热敏感器件远离发热源及散热过孔阵列，以及 SWD/UART 调试口丝印标注与关键电源测试点（DFT）规范。
- **新增 Phase 0 前置防呆、四阶段强制退出门禁（Exit Gate）与 4 类高频模块速查表（`SKILL.md` §3.7，PR #20）**：
  - 统一 `GND`/`PGND`/`AGND`/`DGND`、`VIN`/`SW`/`VOUT`/`FB` 与差分对 `*_P`/`*_N` 命名约定，先锁定结构件坐标再进入布局。
  - 为 Phase 1–4 增设硬性退出门禁核对表，防止 AI 跳步或忽略关键约束。
  - 汇总 Buck/Boost DC-DC、LDO、MCU+晶振+退耦、USB/CAN+ESD 四类高频模块的摆放顺序、铺铜铁律与高频禁止项速查表。

## [v0.4.3] - 2026-12-11

### 新增与补齐
- **新增电气完整性与可制造性（DFM/DFA）细则（`SKILL.md` §3.5，PR #18）**：补齐 6 项量产级工程细则：
  - 开尔文四线采样（`ISEN+` / `ISEN-` 焊盘内侧对称独立引出、紧耦合避开功率路径）。
  - 接口 ESD / TVS 防护串联顺序（接口 → TVS → 后续电路，禁止残桩分支，地脚就近打孔）。
  - 射频天线全层净空（所有层禁铺铜/走线/放件）与功率电感下方敏感线禁布区。
  - 退耦电容流向与分级摆放（Via → Cap → Pin，小容值最贴近芯片引脚、大容值居外）。
  - 1 oz 铜厚载流线宽基线（0.5 A～5 A 外层/内层及大电流铺铜）与阵列过孔量化换算（`⌈I / 0.5 A⌉`）。
  - DFM/DFA 贴片良率约束（禁止非盘中孔、常规地焊盘十字花 vs 功率大焊盘全连接、丝印禁压焊盘且统一 0°/90° 朝向）。
- **同步扩展机器可读判据（`rules/lceda-rules.yaml` 升级至 `0.4.3`，PR #19）**：新增 `RT-34`（悬空死端线头）、`PW-09`（0.5 A/孔单孔载流上限）、`PW-10`（DC-DC `SW` 铺铜 `≤100 mm²`）、`DFM-01`（禁止非盘中孔）、`DFM-02`（丝印禁压焊盘）、`EI-01`（天线全层净空）与 `EI-02`（退耦电容 Via → Cap → Pin）共 7 条结构化判据（总计 19 条），本地 14 项单元测试全部通过。

## [v0.4.2] - 2026-12-11

### 新增与细化
- **强化 DC-DC 必铺铜铁律（`SKILL.md` §3.3，PR #17）**：明确 DC-DC 功率回路中需要铺铜的区域（`VIN`、`SW` 短粗铜皮且 `≤100 mm²`、`VOUT`、`PGND/GND` 功率地回流与散热区）必须铺铜并配合阵列过孔，严禁用细走线替代；`FB` 反馈线远离电感与 `SW` 铜区从输出电容后端取样。
- **规范文档标题清理**：清理 `rules/LCEDA-RULES.md` 第 13 节标题中的括号备注。

## [v0.4.1] - 2026-12-11

### 新增与强化
- **新增实拍反例黑名单（`SKILL.md` §3.4，PR #16）**：基于真实 AI 布线截图中发现的 4 类典型缺陷，明确禁止「悬空死端线头（Dangling Stub）」、「同焊盘到同过孔冗余双线」、「相邻同网焊盘用 V/Y/X 型斜线硬拼」以及「未清理死端前盲目加泪滴」。
- **新增高优先级布局、同网邻接与地孔铁律（`SKILL.md` §3.3，PR #16）**：
  - DC-DC / LDO 电源芯片强制先学官方手册与布局案例再摆放，严禁随意摆放。
  - 晶振与高速差分对（USB / CAN / MIPI 等）列为最高优先级布局与布线对象。
  - 相邻同网焊盘优先采用规整铺铜直连；非地同网器件在不影响性能前提下靠近面对面摆放以减少绕线交叉。
  - PGND / AGND / GND / DGND 地网络不绕远线，直接在焊盘旁就近打地孔，大焊盘先铺铜再打阵列过孔保证导流能力。

## [v0.4.0] - 2026-12-11

### 新增与升级
- **4 层 / 6 层板叠层与分地铺铜规范（`SKILL.md` §3.1，PR #15）**：
  - 明确 4 层板「顶/底层走信号 + 双内层走地（GND/PGND/AGND）与电源 + 大电流顶底层铺铜阻焊开窗 + 表层铺地」范式。
  - 明确 6 层板两种叠层策略：含 AGND/PGND/GND 三地时采用「顶/底 + 1 内层走信号、AGND 单独占一层、PGND 与 GND 共层单点接地、另一内层走电源」；常规场景采用「顶/底 + 2 内层走信号 + 1 地层 + 1 电源层」；大电流电源支持表层铺铜并在阻焊区开窗。
- **5 条布线几何与美观铁律写入 `SKILL.md` §3.2（PR #15）**：将「横平竖直/45° 仅作转角过渡、禁止穿电容/阻容器件内部、禁止 T 型走线与碎线段、布局联动与视觉美观、量化自检归零门槛」固化为 Skill 强制协议。
- **新增更新日志文档（`CHANGELOG.md`）**，并在 `README.md` 挂载直达入口。

## [v0.3.2] - 2026-12-10

### 新增与优化
- **Skill 元数据与多宿主 1 分钟安装指南（PR #14）**：为 `SKILL.md` 增加标准 YAML Frontmatter，补充 Claude Code / Codex / OpenClaw / Google Antigravity / Trae 加载路径，并将本机实测踩出的无头画布激活与 PowerShell UTF-8 陷阱沉淀进 §5。
- **双案例 PCB 3D / 2D 工程效果图展示（PR #10 ~ #13）**：在 `README.md` 顶部以等宽三列展示 Case 1（6 层 `FOC_LL v1.0`）与 Case 2（4 层 `AI HEAD v1.1`）的 3D 顶层、3D 底层与 2D 铺铜视图，并新增 `.gitignore`。

## [v0.3.1] - 2026-12-10

### 新增与修复
- **Case 2 官方 `lceda-pro 4.1.128` CLI 闭环实测通过（PR #9）**：归档 `benchmarks/logs/cli_case2_drc.json`（4 层平衡小车控制板完成全部 6 块覆铜重建 `repourOk: 6` + 严格 DRC `passed: true`，耗时 `14979 ms`）。
- **修复并升级 `tools/cli_bridge.py`（PR #9）**：
  - 修复 Windows PowerShell 5.1 下中文路径（GBK）与 Node 内核输出（UTF-8）编码冲突，强制 `[Console]::OutputEncoding` 为 UTF-8 并改用 `bytes` 安全解码。
  - 修复无头模式打开工程后未激活 PCB 画布导致的「指定的主题消息在对应的画布内没有相关订阅」，自动轮询 `getCurrentProjectInfo()` 并调用 `openDocument(pcbUuid)`。
  - 增加 `.eprj3` 文件存在性校验与 `argparse` 命令行入口（`--doctor` / `--drc` / `--doc-search` / `--output`）。
  - 自动化单元测试扩充至 **14 项全部通过**，并在 `README.md` 挂载 GitHub Actions 绿色 CI 徽章。
- **明确官方 CLI 接入说明与分工（PR #8）**：在 `README.md` 清晰区分官方 CLI 电气/覆铜闭环与 Python 原生几何美学质检的互补职责。

## [v0.3.0] - 2026-12-10

### 新增与升级
- **几何与美观规则升级（PR #6 ~ #7）**：
  - `rules/lceda-rules.yaml` 升级至 `v0.3.0`，激活 `RT-11B`（`>3.0 mm` 长距离 45° 斜拉线）与 `RT-33`（同层穿贴片器件中心 `≤0.35 mm`）两项自动检出判据。
  - 升级 `tools/route_score.py` 并重跑 Case 1（`656,534.5`）与 Case 2（`366,842.19`）全量评分。
  - 在 `README.md` 增加可直接复制的「发给 AI 的实战绘板提示词」（标准完整版 + 简短纠偏版）。
  - 接入 `.github/workflows/ci.yml` 自动化单元测试流水线。

## [v0.2.0] - 2026-12-10

### 新增与验证
- **三款真实 IC 官方 PDF 手册提取实测（PR #5）**：升级 `tools/extract_layout.py` 支持中英文 `LAYOUT GUIDE` / `布局指南` 及多行标注提取，归档 `MSY8089AAAC`（6 条，P.8）、`TI TPS54302`（10 条，P.21-22）与 `TI DRV8313`（无独立布局章正确触发 `blocked` 防编造），`ACCEPTANCE.md` 推进至 **7/8（87.5%，已达 ≥80% 验收门槛）**。

## [v0.1.0] - 2026-12-10

### 初始基础能力（PR #1 ~ #4）
- 建立原生工程解析器 `tools/epru_reader.py`（校准 `RULE` 键名 `mm` 实存 `mil` 单位陷阱）、走线代价评分器 `tools/route_score.py`、DRC 去重聚类与连续 2 次未降熔断回滚 `tools/drc_triage.py`、Gerber 交付一致性闸门 `tools/gerber_gate.py` 与官方 CLI 桥接 `tools/cli_bridge.py`。
- 归档 Case 1（6 层 `FOC_LL` 27,029 条记录 0 错误 + Gerber 100% 一致 + 本机 `lceda-pro 4.1.128` 严格 DRC `passed: true` 6194 ms）、Case 2（4 层平衡小车 16,512 条记录 0 错误）与 Case 3（DRC 熔断回滚实测）。
