"""DRC 报错聚类去重与 2 次熔断状态机实现。

职责：
- 将原生 DRC 报错按根因类别与空间网格聚类去重，避免把海量原始报错直接灌入 Agent 上下文。
- 管理 P3 事务化修复循环：连续 2 次修复后 DRC 未下降则触发熔断、回滚快照并输出诊断报告。
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def cluster_drc_violations(
    raw_violations: List[Dict[str, Any]],
    grid_mm: float = 5.0,
) -> Dict[str, Any]:
    """对原生 DRC 违规列表进行去重，并按根因类别与空间拥堵区（同区 >= 3 错）聚类。"""
    seen = set()
    deduped: List[Dict[str, Any]] = []
    by_category: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_zone: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for v in raw_violations:
        cat = str(v.get("category") or v.get("type") or "UNKNOWN")
        x = round(float(v.get("x_mm", 0.0)), 2)
        y = round(float(v.get("y_mm", 0.0)), 2)
        net = str(v.get("net", ""))
        sig = (cat, x, y, net)
        if sig in seen:
            continue
        seen.add(sig)
        item = {"category": cat, "net": net, "x_mm": x, "y_mm": y, "message": str(v.get("message", ""))}
        deduped.append(item)
        by_category[cat].append(item)
        zx = int(x // grid_mm)
        zy = int(y // grid_mm)
        by_zone[f"zone_{zx}_{zy}"].append(item)

    congested_zones = {
        z: items for z, items in by_zone.items() if len(items) >= 3
    }
    return {
        "raw_count": len(raw_violations),
        "deduped_count": len(deduped),
        "by_category": {k: len(v) for k, v in by_category.items()},
        "congested_zones": {
            z: {"count": len(items), "action": "rip_up_and_reroute", "items": items}
            for z, items in congested_zones.items()
        },
        "items": deduped,
    }


def should_trip_circuit_breaker(drc_count_history: List[int]) -> bool:
    """判定是否触发 2 次熔断条件（§11.1）。

    触发条件（满足任一即熔断）：
    1. 修改后总报错数不降反增（最近一次 > 上一次）。
    2. 连续 2 次修复后 DRC 未下降（最近 3 个状态满足 c[-1] >= c[-2] >= c[-3] 且 c[-1] > 0）。
    """
    if len(drc_count_history) < 2:
        return False
    if drc_count_history[-1] > drc_count_history[-2]:
        return True
    if len(drc_count_history) >= 3:
        if drc_count_history[-1] > 0 and drc_count_history[-1] >= drc_count_history[-2] >= drc_count_history[-3]:
            return True
    return False


def apply_transactional_fix(
    project_path: Path,
    drc_sequence: List[int],
    fix_callback: Optional[Callable[[int], None]] = None,
) -> Dict[str, Any]:
    """在文件快照事务保护下执行迭代修复；命中 2 次熔断立即回滚并输出诊断报告。"""
    proj = Path(project_path)
    backup_path = proj.with_suffix(proj.suffix + ".bak")
    has_file = proj.exists()
    if has_file:
        shutil.copy2(proj, backup_path)

    history: List[int] = []
    tripped = False
    rolled_back = False

    for step_idx, count in enumerate(drc_sequence):
        history.append(int(count))
        if should_trip_circuit_breaker(history):
            tripped = True
            if has_file and backup_path.exists():
                shutil.copy2(backup_path, proj)
                rolled_back = True
            break
        if count == 0:
            break
        if fix_callback is not None:
            fix_callback(step_idx)

    if backup_path.exists():
        backup_path.unlink()

    return {
        "project": str(proj.name),
        "drc_history": history,
        "circuit_breaker_tripped": tripped,
        "rolled_back": rolled_back,
        "final_status": "circuit_breaker_rollback" if tripped else ("drc_clean" if history and history[-1] == 0 else "in_progress"),
        "recommended_escalation": "整段删线重走 / 换层 / 旋转微调器件" if tripped else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="DRC 聚类去重与 2 次熔断状态机校验")
    parser.add_argument("--violations", required=True, type=Path, help="DRC 违规 JSON 路径")
    parser.add_argument("--history", required=True, help="逗号分隔的 DRC 迭代历史，例如 12,12,12 或 8,10")
    parser.add_argument("--project", type=Path, default=Path("mock.eprj3"), help="目标工程路径")
    parser.add_argument("--output", required=True, type=Path, help="输出熔断报告路径")
    args = parser.parse_args()

    raw = json.loads(args.violations.read_text(encoding="utf-8"))
    seq = [int(x.strip()) for x in args.history.split(",") if x.strip()]
    triage = cluster_drc_violations(raw if isinstance(raw, list) else raw.get("violations", []))
    tx = apply_transactional_fix(args.project, seq)
    result = {"triage": triage, "transaction": tx}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[OK] DRC 聚类与熔断完成: deduped={triage['deduped_count']} "
        f"congested_zones={len(triage['congested_zones'])} "
        f"tripped={tx['circuit_breaker_tripped']} status={tx['final_status']}"
    )


if __name__ == "__main__":
    main()
