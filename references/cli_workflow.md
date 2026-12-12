# 原生质检流水线与嘉立创EDA CLI 调用约束（按需加载）

> 适用时机：执行 Phase 3 自动化改线清理、Phase 4 验收、调用 Python 原生解析/评分/熔断/Gerber 校验工具，或调用官方 `lceda-pro` CLI 时读取。

## 1. 原生质检与局部修复闭环（P1–P4）

| 阶段 | 输入 | 动作 | 产出 | 中止条件 |
|---|---|---|---|---|
| **P1 读图** | `.eprj3` / `.epcb2` / `.epro2` / `.epru` | `tools/epru_reader.py` 自动解包并压缩增量日志墓碑，校准内部 `mil` 单位与 `RULE` 单位陷阱，导出含 `components[]`/`lines[]`/`vias[]`/`pads[]`/`pours[]` 的完整板级图模型 | `board.json` | 解析失败率 > 0 |
| **P2 评分** | `board.json` + `rules/lceda-rules.yaml` | `tools/route_score.py` 逐图元跑 10 项 active 判据 + §5.1 走线代价函数（含 `RT-11` / `RT-11B` / `RT-25` / `RT-26` / `RT-31` / `RT-33` / `RT-35` / `RT-36` / `CU-14` / `L18`） | `audit.json` + 评审报告 | 命中致命项 |
| **P3 修复** | `audit.json` + DRC 报告 | `tools/drc_triage.py` + `tools/cli_bridge.py` 聚类批修可确定几何问题（遵循下方陷阱 #6/#7） | 修改后的 `.eprj3` 工程 | **连续 2 次修复后 DRC 未下降或反弹 → 熔断，回滚并出报告** |
| **P4 验收** | 修改后工程 + Gerber | `tools/cli_bridge.py --drc` 无头重铺铜与严格 DRC；重跑 P1+P2 对比分数；`tools/gerber_gate.py` 核验 Gerber 一致性 | `diff.json` + `gerber_gate_report.json` | 分数变差或不一致 → 回滚 |

## 2. 嘉立创EDA CLI 调用约束与 7 项实测排雷陷阱

- **已验证 CLI**：`lceda-pro` 4.1.128（参考路径 `D:\app\lceda-pro\lceda-pro.exe`）。
- **可用子命令**：`doctor` / `open` / `stop` / `session` / `mode` / `invoke` / `functions` / `doc api` / `format validate` / `--mcp`。
- **标准调用入口**：优先直接调用：
  - `python tools/cli_bridge.py --doctor`
  - `python tools/cli_bridge.py --drc <工程.eprj3> --output cli_drc.json`
  - `python tools/cli_bridge.py --doc-search <关键词>`
- **7 项关键实测陷阱（必读，踩中即返工或误删干线）**：
  1. **无头模式激活 PCB 画布**：`lceda-pro open --headless true` 不会自动打开 PCB 标签页，直接调用覆铜或 DRC 会报错「指定的主题消息在对应的画布内没有相关订阅」；必须先轮询 `eda.dmt_Project.getCurrentProjectInfo()` 就绪，再调用 `eda.dmt_EditorControl.openDocument(pcbUuid)` 并等待画布加载完成（`cli_bridge.py` 已内置自动解析与等待）。
  2. **Windows PowerShell UTF-8 与 stdout 陷阱**：PowerShell 直接调用捕获不到 stdout，且 `open` 与 `invoke` 存在 GBK/UTF-8 编码差异，必须先设置 `[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)` 并通过 `| Out-String` 捕获、按 `bytes` 安全解码（已封装于 `tools/cli_bridge.py`）。
  3. **BETA 覆铜接口容错**：`eda.pcb_PrimitivePour.rebuildAllCopperRegions()` 目前为官方 BETA 接口，脚本内应包裹 `try/catch` 避免个别覆铜状态异常阻断后续严格 DRC。
  4. **格式与单位陷阱**：`open --path` 仅支持 `.eprj` / `.eprj2` / `.eprj3` / `.elib`，**不含 `.epro2`**；工程内部坐标与线宽单位均为 **mil**（`1 mil = 0.0254 mm`），`RULE` 记录键写 `"unit":"mm"` 实存 `mil`，`POURED` 填充坐标单位为 `10 mil`，解析时须强制换算；此外 `.epcb2` 为增量追加日志（含空体 `{}` 墓碑），离线读取必须按 `(type, id)` 压缩到最新状态。
  5. **会话清理**：无头 `invoke` 完成后务必执行 `session close --session <id> --destroy` 释放后台进程（不关闭用户手动打开的可见窗口）。
  6. **锁定导线与共线自动合并陷阱（Two-Phase Delete & 迭代几何清删）**：对 `primitiveLock: true` 的导线批量 `delete()` 会静默跳过，必须先 `modify(id, { primitiveLock: false })` 解锁再删；**即使相邻两段共线导线均处于锁定状态，只要先删除了交汇在其节点的第三条垂线，EasyEDA Pro 实时合并引擎仍会立即把这两段共线导线合并为新 ID**，且长导线穿过中间焊盘/过孔中心时会被 EasyEDA 自动打断。因此：
     - ① 清理残桩与暴露拐角须**两阶段删除**（Phase 1 先删净纯残桩，Phase 2 再重读图元并删改暴露出的 90°/锐角拐角）；
     - ② 清理铺铜内部重叠粗线须采用**多轮迭代按几何包络谓词清删直至残留为 `0`**，随后必须立即执行 `rebuildAllCopperRegions()` + `getRatlines()` 检查密脚受 `0.254 mm` 铺铜间距夹逼处是否需要保留单根桥接线；
     - ③ 批量改线禁止使用 BETA 命令组。
  7. **禁止 `!keepIds` 白名单反向清删**：EasyEDA 删除过程中对相邻保留干线做合法共线合并会生成新 ID，按 `!keepIds` 反向清删会误删已合并的正常干线并引入飞线；校验删除残留必须仅核对目标 `delSet` 或按几何端点容差精确匹配。

> 进阶避坑：批量增删过孔的原子写序（防建孔打断旧线）、`new-vs-new` 联合预检、泪滴 DRC 差异、Live 会话漂移保存门禁、`PourFills` 10-mil 与 `POLYGON` `'L'` 令牌及 `.efoo` 封装库持久化详见 [`references/pcb-problem-scenarios.md`](pcb-problem-scenarios.md)（`S17`–`S18`）。
