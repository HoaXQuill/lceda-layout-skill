# 原生质检流水线与嘉立创EDA CLI 调用约束（按需加载）

> 适用时机：执行 Phase 3 自动化改线清理、Phase 4 验收、调用 Python 原生解析/评分/熔断/Gerber 校验工具，或调用官方 `lceda-pro` CLI 时读取。

## 1. 原生质检与局部修复闭环（P1–P4）

| 阶段 | 输入 | 动作 | 产出 | 中止条件 |
|---|---|---|---|---|
| **P1 读图** | `.eprj3` / `.epcb2` / `.epro2` / `.epru` | `tools/epru_reader.py` 自动解包、压缩增量墓碑、拒绝多 PCB 静默误选、按实测 Y 轴镜像还原底层焊盘、导出 `pads[]`/`pours[]`/`regions[]` 并标记复杂铺铜 | `board.json` | 解析失败率 > 0 |
| **P2 评分** | `board.json` + `rules/lceda-rules.yaml` | `tools/route_score.py` 跑 **14 项 active** 判据（含 `DFM-01`/`PW-10`/`RT-23` + `RT-35`/`36`/`39`/`CU-14`/`macroDiag`）+ `tools/visual_report.py` 可选出交互式 2D HTML 报告 | `audit.json` + `report.html` | 命中致命项 |
| **P3 修复** | `audit.json` + DRC 报告 | `tools/drc_triage.py` + `tools/cli_bridge.py` 聚类批修（`tools/auto_cleaner.py` 默认只读候选，实验写副本须经原生重铺铜与严格 DRC；遵循陷阱 #6–#16） | 修改后的 `.eprj3`/`.eprj2` 工程 | **连续 2 次修复后 DRC 未下降或反弹 → 熔断，回滚并出报告** |
| **P4 验收** | 修改后工程 + Gerber | `tools/cli_bridge.py --drc --wait-ms 8000` 自动清理残留无头会话后重铺铜与双 DRC（**Fail-Closed**：任一失败/警告/飞线/覆铜异常均返回非零退出码）；重跑 P1+P2 与 `≤0.0015 mm` 严格拐角复核；复核 `L12`/钻孔可见与 TH 孔径；独立多面板视觉 QA（#15）；`tools/gerber_gate.py` 核验 Gerber 位号一致性（不一致返回非零） | `diff.json` + 视觉 QA 结论 + `gerber_gate_report.json` | 分数变差、DRC/飞线非 0、规则篡改、Gerber 不一致或视觉 QA=FAIL → 回滚 |

## 2. 嘉立创EDA CLI 调用约束与 16 项实测排雷陷阱

- **已验证 CLI**：`lceda-pro` 4.1.128（`tools/cli_bridge.py` 自动按 `LCEDA_PRO_CLI` 环境变量 → `PATH` 中 `lceda-pro` → 常见安装目录寻址，亦可 `--cli` 覆盖）。
- **可用子命令**：`doctor` / `open` / `stop` / `session` / `mode` / `invoke` / `functions` / `doc api` / `format validate` / `--mcp`。
- **标准调用入口**：优先直接调用：
  - `python tools/cli_bridge.py --doctor`
  - `python tools/cli_bridge.py --drc <工程.eprj3|.eprj2> --wait-ms 8000 --output cli_drc.json`
  - `python tools/cli_bridge.py --doc-search <关键词>`
- **16 项关键实测陷阱（必读，踩中即返工、假 DRC 或误删干线）**：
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
  9. **批量删线遗留孤立 `TEARDROP` 假 DRC 与 `.epru` 末行丢弃陷阱**：`pcb_PrimitiveLine.delete()` 不连带删除附着 `TEARDROP`，重铺铜后会报大量 `Copper Region(Filled)` vs `TearDrop` 假间距错；且离线重写 `.epru` 经 `importProjectByProjectFile` 重导时，解析器可能丢弃末尾最后 1 条图元（致 `lineCnt` 少 1、`ratlineTotal === 1`）。完整 700 KB 分片净化重导与末行补齐 SOP 见 `pcb-problem-scenarios.md` **`S20`**（单源维护，不赘述）。
  10. **建新线自动合并突破 `RT-11B`、`getAll()` 水合竞态与文件锁**：
      - 严禁将超长斜线拆成共线斜段（`create()` 会实时重新合并），亦**严禁拆成 `≤0.45 mm` 微阶梯锯齿糊弄单段检测**（会被 `macroDiag` 与视觉 QA 拦截）；源头改用 **4 方向纯正交布线 + `≤0.8 mm` 45° 倒角**，落盘后复检 `longDiag = 0`、`macroDiag = 0`、`duplicate_tracks = 0` 与 `≤0.0015 mm` 严格拐角。
      - `openDocument(pcbUuid)` 后须 `try/catch` 轮询 `pcb_PrimitiveLine.getAll()` 直至非空（防 `null.map` 竞态）；`close_session(..., destroy=True)` 后等待 `≥2.5 s` 释放文件锁再跑冷 DRC。
  11. **JS 载荷 1 MB 上限（`CODE_TOO_LARGE`）与覆铜优先级漂移**：`lceda-pro invoke` 单次脚本上限 `1,048,576 bytes`，大批量导线须用 `nets[]` 索引表 + 紧凑数组 `[netIdx, layer, sx, sy, ex, ey, w]`；导入 `.epro2` 须按 `700 KB` 分片上传。修改/新建 `POUR` 会使其优先级降到最低，纯改线任务切忌无故重写 `POUR`，只需调用 `rebuildAllCopperRegions()`。
  12. **文档级 `LAYER L12` / `PRIMITIVE` 对象显示开关与旧窗口副本核对**：交付前除 `LAYER 1/2/3/4/11/15/16` 外，**必须同步核查 `LAYER 12 (Multi-Layer)` `show === true`，且 `PRIMITIVE` 中 `ALL_L12`（`["PRIMITIVE","ALL",12]`）、`PADMETALLICDRILLING`、`PADNONMETALLICDRILLING` 与 `PROPERTY/COMPONENT/COMPONENTSILK/TEARDROP/VIA/PAD/TRACK` 全部 `display === true`**（否则所有过孔与通孔钻孔在 GUI 中完全隐身，导致拐角/泪滴观感畸变，详参 `S16`/`S23`）；新建版本交付物时核对用户当前 GUI 打开的真实路径（防正在查看另一盘符/目录的导入副本），并在首段提醒关闭旧标签页重新打开新文件。
  13. **底层封装（`layerId == 2`）Y 轴镜像陷阱**：实测 EasyEDA Pro 内核对底层器件采用 **Y 轴镜像（`mx = +lx, my = -ly`）再旋转 `angle`**，相对直觉的 X 轴镜像差精确 `180°`（对 SOT-23 等 3 脚不对称封装尤为致命，错用 X 镜像会直接爆出上千条 DRC）。离线脚本直接向 `.epcb2` 放置/改旋转底层器件时，必须按 Y 轴镜像计算焊盘坐标并用 `eda.pcb_PrimitivePad.getAll()` 核验最大偏差 `≤0.01 mm`（`tools/epru_reader.py` v0.6.2 已同步根治该变换）。
  14. **DRC 规则防篡改与直接写 `.epcb2` 的 3 项隐形门禁**：
      - ① **规则哈希零篡改**：任何批量写 `.epcb2` 前后必须核对全部 `RULE`/`RULE_SELECTOR`/`RULE_TEMPLATE` 压缩记录哈希与 `diff_body === 0`，严禁改小安全间距或切换配置凑 0 DRC；
      - ② **过孔实心内层焊环**：直接写入 `VIA` 记录必须显式带 `"unusedInnerLayers": [], "propagationDelay": 0`，防止内层未连焊盘被自动削盘降低孔壁可靠性；
      - ③ **差分对原生标签与圆弧背缘零凸耳泪滴**：写入差分对须在 `NET` 记录补齐 `differentialName` + `isPositiveNet` 接受原生 `DIFFER_ENTAIL` 校验；生成 `TEARDROP` 须跳过铺铜内焊盘/过孔与 `<0.82 mm` 极短焊盘-过孔桥接颈，背缘采用紧贴过孔内圆（`≤0.88·R_via`、7 点半圆弧）的切向造型消除“蝙蝠翼凸耳”，保证顶点伸出边界（`buried = 0`）并做精确连续间距预检与失败坐标自愈排除。
  15. **“数值全 0 ≠ 视觉/EMI 过关”——多面板独立视觉 QA 闭环**：即使冷 DRC 与 `route_score.py` 全项归零，仍可能漏过“微锯齿宏斜线”“倒角探头毛刺”“同层平行双线闭环”“异网走线靠铺铜退让切穿大电流功率铜皮”“擦边进入电感磁芯”等缺陷（详参 `S22`/`S23`）。Phase 4 最终落盘后必须直接从 `.eprj3` 渲染「4 层全景 2×2 + 关键区高倍特写」并独立像素审图至 `PASS`（长会话委派只读子代理审图并仅回传纯文本结论，防止主上下文膨胀）。
  16. **残留 `headless: true` 无头会话触发「画布无相关订阅」报错**：先前无头调用若超时或异常中断未执行 `session close --destroy`，残留的 `status === "alive" && headless === true` 会话会锁住同一 `.eprj3` 路径，导致后续 `cli_bridge.py --drc` 反复报 `EXECUTION_ERROR: 指定的主题消息在对应的画布内没有相关订阅`（即便 `PCB1.epcb2` 自身 100% 合法）。排查时须先查 `lceda-pro session list`，**仅销毁匹配路径的 `headless: true` 残留会话，严禁误杀用户可见 GUI（`headless: false`）窗口**（`tools/cli_bridge.py` v0.6.3 已内置自动清理）。

> 进阶避坑：批量增删过孔原子写序、`new-vs-new` 联合预检、`PourFills` 10-mil 与 `POLYGON` `'L'` 令牌、`.efoo` 持久化、6 步去碎线、孤立泪滴净化 SOP、双面贴片 `100×100`、视觉 QA、倒角探头/平行闭环与封装物理值核查详见 [`references/pcb-problem-scenarios.md`](pcb-problem-scenarios.md)（`S17`–`S24`）。
