# 演示视频分镜提纲

> 发布话题/简介必须保留：`#嘉立创EDA AI生态热身赛`
> 视频链接：<!-- TODO: 待作者提供录制完成后的视频链接 -->

## 分镜 1：目标用户与使用场景
- 目标用户：希望用 AI（如 Google Antigravity / Gemini 等 Agent 宿主）在嘉立创EDA专业版中产出可量产多层 PCB 的硬件工程师与开发者。
- 使用场景：加载本规范 Skill 后，让 AI 按资深工程师 SOP 完成手册核对、布局布线、铺铜与原生工程量化验收。

## 分镜 2：核心痛点
- 展示当前 AI 画板“连上 ≠ 能用”的痛点：只求消飞线与 0 DRC，却残留大量 `<0.5 mm` 碎线段（如 `FOC_LL` 实测 725 段占 39.53%）、90° 拐角与锐角回折。
- 说明直接解析原生工程（`.eprj3` / `.epru`）与解析 Gerber 产生 21× 线段膨胀的差异，以及 `RULE` 记录 `unit:"mm"` 实存 `mil` 的单位陷阱。

## 分镜 3：真实输入与全流程演示（事前规范 + 事后 P1→P4 闭环）
- 展示 `rules/LCEDA-RULES.md` 与 `SKILL.md` 如何驱动 AI（Gemini 4 Neon 超高 + Google Antigravity）完成 6 层双路 FOC 驱动板 `FOC_LL` 设计。
- 演示 `extract_layout.py` 手册提取 → `epru_reader.py` 零错误解析 → `route_score.py` 逐图元代价评分 → `gerber_gate.py` 交付物一致性 100% 通过。
- <!-- TODO: 待作者补充实际录屏命令与画面时间轴 -->

## 分镜 4：异常与条件变化处理（DRC 2 次熔断）
- 演示 Case 3 中 `drc_triage.py` 如何将 5 条违规去重为 4 条、识别拥堵区，并在迭代 `4→4→4` 时触发**连续 2 次未下降 → 熔断回滚并输出升级建议**，防止“打地鼠”死循环。
- <!-- TODO: 待作者补充 .eprj3 实板熔断演示画面 -->

## 分镜 5：完成情况、现有限制与复现方法
- 对照 `ACCEPTANCE.md` 展示已通过项与待补齐项。
- 展示 `README.md` 中的安装与运行命令及 `benchmarks/model_matrix.md` 多模型验证入口。
- <!-- TODO: 待作者补充最终完成项与已知限制 -->
