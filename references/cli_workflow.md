# 原生质检流水线与嘉立创EDA CLI 调用约束（按需加载）

> 适用时机：执行 Phase 3 自动化改线清理、Phase 4 验收、调用 Python 原生解析/评分/熔断/Gerber 校验工具，或调用官方 `lceda-pro` CLI 时读取。

## 1. 原生质检与局部修复闭环（P1–P4）

| 阶段 | 输入 | 动作 | 产出 | 中止条件 |
|---|---|---|---|---|
| **P1 读图** | `.eprj3` / `.epcb2` / `.epro2` / `.epru` | `tools/epru_reader.py` 自动解包并压缩增量日志墓碑，校准内部 `mil` 单位与 `RULE` 单位陷阱，导出含 `components[]`/`lines[]`/`vias[]`/`pads[]`/`pours[]` 的完整板级图模型 | `board.json` | 解析失败率 > 0 |
| **P2 评分** | `board.json` + `rules/lceda-rules.yaml` | `tools/route_score.py` 逐图元跑 11 项 active 判据 + §5.1 走线代价函数（含 `RT-11` / `RT-11B` / `RT-25` / `RT-26` / `RT-31` / `RT-33` / `RT-35` / `RT-36` / `RT-39` / `CU-14` / `L18`） | `audit.json` + 评审报告 | 命中致命项 |
| **P3 修复** | `audit.json` + DRC 报告 | `tools/drc_triage.py` + `tools/cli_bridge.py` 聚类批修可确定几何问题（遵循下方陷阱 #6–#12） | 修改后的 `.eprj3`/`.eprj2` 工程 | **连续 2 次修复后 DRC 未下降或反弹 → 熔断，回滚并出报告** |
| **P4 验收** | 修改后工程 + Gerber | `tools/cli_bridge.py --drc --wait-ms 8000` 无头重铺铜与严格 DRC；重跑 P1+P2 对比分数与 `≤0.0015 mm` 严格几何复核；核查 `LAYER.show` & `PRIMITIVE.display`；`tools/gerber_gate.py` 核验 Gerber 一致性 | `diff.json` + `gerber_gate_report.json` | 分数变差、DRC 非 0 或显示异常 → 回滚 |

## 2. 嘉立创EDA CLI 调用约束与 12 项实测排雷陷阱

- **已验证 CLI**：`lceda-pro` 4.1.128（`tools/cli_bridge.py` 自动按 `LCEDA_PRO_CLI` 环境变量 → `PATH` 中 `lceda-pro` → 常见安装目录寻址，亦可 `--cli` 覆盖）。
- **可用子命令**：`doctor` / `open` / `stop` / `session` / `mode` / `invoke` / `functions` / `doc api` / `format validate` / `--mcp`。
- **标准调用入口**：优先直接调用：
  - `python tools/cli_bridge.py --doctor`
  - `python tools/cli_bridge.py --drc <工程.eprj3|.eprj2> --wait-ms 8000 --output cli_drc.json`
  - `python tools/cli_bridge.py --doc-search <关键词>`
- **12 项关键实测陷阱（必读，踩中即返工、假 DRC 或误删干线）**：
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
  8. **`.eprj2` SQLite 自动提交与单次原子全删铁律**：`.eprj2` 为 SQLite 容器，即便未调 `save()` 也可能自动提交修改；任何写入前必须 `shutil.copy2` 备份并在副本施工，保留原文件不动。批量删线切忌按 200 条分块调用 `pcb_PrimitiveLine.delete()`（批次间隙会触发自动合并致后续 ID 失效并残留重复线），必须将全部 `validDelIds` 合并为 **1 次原子调用 `await eda.pcb_PrimitiveLine.delete(validDelIds)`**，并在建新线前复核残余线段数与几何匹配残余。
  9. **批量删线遗留孤立 `TEARDROP` 假 DRC 与官方净化重导闭环（含 `.epru` 末行丢弃陷阱）**：`pcb_PrimitiveLine.delete()` 不会自动删除附着在被删导线上的 `TEARDROP` 记录，重铺铜（尤其 `1 oz` 宽距规则 `copperThickness1oz`）后会报大量 `Copper Region(Filled)` vs `TearDrop` 假间距违规。标准净化闭环为：
     - `eda.sys_FileManager.getProjectFile(..., "epro2")` 导出 → 离线剔除 `refs` 中无存活 `LINE` 的孤立 `TEARDROP` 与 `<0.00254 mm` 幽灵线（可顺带校验/开启 `PRIMITIVE` 显示开关）→ 按 `700 KB` base64 分片写入 `globalThis.__c` → 调用官方 `eda.sys_FileManager.importProjectByProjectFile(file, "EasyEDA Pro", undefined, { operation: "Offline Client Local Path", folderPath, fileFormat: "eprj2" })` 重导；
     - **【极隐蔽陷阱】`.epru` 末行丢弃**：重写 `.epru` 经 `importProjectByProjectFile` 重导时，EasyEDA 解析器可能丢弃 `.epru` 末尾最后 1 条有效图元（表现为重导后恰好 `lineCnt` 少 1 且 `ratlineTotal === 1`）；重导后**必须立即核验 `lineCnt` + `getRatlines().total === 0` + `pcb_Drc.check(true, false, false) === true`**，若缺失末条线段则直接 `create()` 补回并 `save()`。
  10. **建新线触发共线自动合并突破 `RT-11B` 与 `getAll()` 画布水合竞态**：
      - 离线将超长 45° 斜线拆为两段同宽共线斜段时，EasyEDA `create()` 实时引擎会自动将其重新合并为 `>3.0 mm` 长斜线；拆长斜线必须在中间插入**正交短阶（H/V，优选 `≥0.55 mm` 不增 `<0.5 mm` 碎片）**物理阻断合并，并在写入保存后重新导出 `.epro2` 复检 `longDiag = 0`、`duplicate_tracks = 0` 与 `≤0.0015 mm` 严格拐角。
      - `openDocument(pcbUuid)` 后严禁固定 `sleep` 或仅轮询 `getAllPrimitiveId()` 后立刻调用 `getAll()`（易触发 `Cannot read properties of null (reading 'map')`）；必须用 `try/catch` 轮询 `pcb_PrimitiveLine.getAll()` / `pcb_PrimitiveAttribute.getAll()` 直至返回非空数组。此外，`close_session` 后须等待 `≥2 s` 释放 SQLite 文件锁再对同一 `.eprj2` 跑 `cli_bridge.py --drc --wait-ms 8000`。
  11. **JS 载荷 1 MB 上限（`CODE_TOO_LARGE`）与覆铜优先级漂移**：`lceda-pro invoke` 单次脚本上限 `1,048,576 bytes`，大批量导线须用 `nets[]` 索引表 + 紧凑数组 `[netIdx, layer, sx, sy, ex, ey, w]`；导入 `.epro2` 须按 `700 KB` 分片上传。修改/新建 `POUR` 会使其优先级降到最低，纯改线任务切忌无故重写 `POUR`，只需调用 `rebuildAllCopperRegions()`。
  12. **文档级「对象显示开关（`PRIMITIVE`）」隐藏全部位号 & 用户旧窗口版本核对**：
      - 仅调 `pcb_Layer.setLayerVisible([1,2,3,4,15,16], false)` 与 `valueVisible: true` 不足以保证器件位号可见！若文档内保存的 `["PRIMITIVE","PROPERTY"]`（以及 `COMPONENT` / `COMPONENTSILK` / `TEARDROP`）为 `display: false`，则打开工程时全部器件位号仍完全隐身（仅自由 `STRING` 可见）。交付前必须从导出 `.epro2` 双重核查 **`LAYER.show === true` 且 `PRIMITIVE(PROPERTY/COMPONENT/COMPONENTSILK/TEARDROP).display === true`**。
      - 当交付物为新建版本文件（如 `*_v060.eprj2`）时，回复首段须提醒用户在嘉立创EDA 中**关闭旧标签页并重新打开新交付文件**，避免对着旧文件截图排查已清零问题。

> 进阶避坑：批量增删过孔的原子写序（防建孔打断旧线）、`new-vs-new` 联合预检、泪滴 DRC 差异、Live 会话漂移保存门禁、`PourFills` 10-mil 与 `POLYGON` `'L'` 令牌、`.efoo` 持久化、6 步去碎线流水线与孤立泪滴净化 SOP 详见 [`references/pcb-problem-scenarios.md`](pcb-problem-scenarios.md)（`S16`–`S20`）。
