# Case 3: 冲突注入与 2 次熔断恢复测试

## 1. 输入说明

- 合成 DRC 聚类与熔断测试样例：`input/sample_drc_violations.json`（含重复条目、同 5×5 mm 拥堵区 3 条 Clearance 违规与 1 条丝印重叠）。
- 真实 `.eprj3` 冲突注入工程：<!-- TODO: 待作者补充实板冲突工程文件 -->

## 2. 运行命令

```bash
python tools/drc_triage.py \
  --violations cases/case3_conflict_recovery/input/sample_drc_violations.json \
  --history 4,4,4 \
  --output cases/case3_conflict_recovery/expected/triage_breaker_report.json
```

## 3. 验收指标

- 原始 5 条违规去重为 4 条，准确识别 `zone_2_3` 拥堵区（≥3 错，标记 `rip_up_and_reroute`）。
- 迭代历史 `4 -> 4 -> 4`（连续 2 次未下降）准确触发 `circuit_breaker_tripped: true` 并返回升级建议。

## 4. 预期输出文件名

- `expected/triage_breaker_report.json`（已实测生成）
- <!-- TODO: 待作者补充真实 .eprj3 冲突工程修复后的 diff.json -->
