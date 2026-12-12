"""§5.1 走线代价函数与逐图元规范评分实现。

输入：board.json + rules/lceda-rules.yaml
输出：audit.json（违规图元定位 + 分项走线代价得分）与 diff.json（修复前后对比）。
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _pt_key(pt: List[float], decimals: int = 3) -> Tuple[float, float]:
    return (round(float(pt[0]), decimals), round(float(pt[1]), decimals))


def _is_standard_angle(angle_deg: float, tol_deg: float = 1.0) -> bool:
    """检查线段角度是否落在 0° / 45° / 90° / 135° / 180° 容差内。"""
    for target in (0.0, 45.0, 90.0, 135.0, 180.0):
        if abs(angle_deg - target) <= tol_deg:
            return True
    return False


def _is_diagonal_45(angle_deg: float, tol_deg: float = 1.0) -> bool:
    """检查线段是否为 45° 或 135° 斜线段。"""
    return abs(angle_deg - 45.0) <= tol_deg or abs(angle_deg - 135.0) <= tol_deg


def _point_to_segment_dist(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> Tuple[float, float]:
    """返回点 (px, py) 到线段 (x1,y1)-(x2,y2) 的最近距离及投影比例 t∈[0,1]。"""
    dx, dy = x2 - x1, y2 - y1
    len2 = dx * dx + dy * dy
    if len2 < 1e-12:
        return math.hypot(px - x1, py - y1), 0.0
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len2))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y), t


def _turn_angle_deg(v1: Tuple[float, float], v2: Tuple[float, float]) -> float:
    """计算连续两段同向向量之间的转角（0°=共线直行，45°=标准拐角，90°=直角，>90°=锐角折返）。"""
    m1 = math.hypot(*v1)
    m2 = math.hypot(*v2)
    if m1 < 1e-6 or m2 < 1e-6:
        return 0.0
    cos_v = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (m1 * m2)))
    return math.degrees(math.acos(cos_v))


def load_rules_yaml(rules_path: Path) -> Dict[str, Any]:
    """读取 rules/lceda-rules.yaml 判据文件（无第三方 YAML 依赖的轻量解析）。"""
    text = Path(rules_path).read_text(encoding="utf-8")
    rules: Dict[str, Dict[str, Any]] = {}
    cur: Dict[str, Any] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- id:"):
            if cur.get("id"):
                rules[cur["id"]] = cur
            cur = {"id": line.split(":", 1)[1].strip().strip('"')}
        elif ":" in line and cur:
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"')
            try:
                v_num: Any = float(v)
                if v_num.is_integer():
                    v_num = int(v_num)
                cur[k] = v_num
            except ValueError:
                cur[k] = v
    if cur.get("id"):
        rules[cur["id"]] = cur
    return {"rules": rules}


def _point_touches_pad(pt: Tuple[float, float], pad: Dict[str, Any], tol: float = 0.05) -> bool:
    """判断点 pt (mm) 是否落在焊盘铜皮外接区域或圆域内。"""
    px, py = pt
    bbox = pad.get("bbox_mm")
    if isinstance(bbox, list) and len(bbox) == 4:
        return (bbox[0] - tol <= px <= bbox[2] + tol) and (bbox[1] - tol <= py <= bbox[3] + tol)
    cx = float(pad.get("x_mm", 0.0))
    cy = float(pad.get("y_mm", 0.0))
    if "width_mm" in pad or "height_mm" in pad:
        hw = 0.5 * float(pad.get("width_mm", 0.0))
        hh = 0.5 * float(pad.get("height_mm", 0.0))
        ang = math.radians(-float(pad.get("angle_deg", pad.get("rotation", 0.0))))
        dx, dy = px - cx, py - cy
        lx = dx * math.cos(ang) - dy * math.sin(ang)
        ly = dx * math.sin(ang) + dy * math.cos(ang)
        return abs(lx) <= hw + tol and abs(ly) <= hh + tol
    r = float(pad.get("radius_mm", 0.5 * float(pad.get("diameter_mm", 0.6))))
    return math.hypot(px - cx, py - cy) <= r + tol


def _pour_bbox(pour: Dict[str, Any]) -> Tuple[float, float, float, float] | None:
    bbox = pour.get("bbox_mm")
    if isinstance(bbox, list) and len(bbox) == 4:
        return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    if all(k in pour for k in ("min_x_mm", "min_y_mm", "max_x_mm", "max_y_mm")):
        return (
            float(pour["min_x_mm"]),
            float(pour["min_y_mm"]),
            float(pour["max_x_mm"]),
            float(pour["max_y_mm"]),
        )
    return None


def _point_in_pour(pt: Tuple[float, float], pour: Dict[str, Any], tol: float = 0.0) -> bool:
    """判断点 pt (mm) 是否位于同网铺铜矩形区域内。"""
    bb = _pour_bbox(pour)
    if bb is None:
        return False
    return (bb[0] - tol <= pt[0] <= bb[2] + tol) and (bb[1] - tol <= pt[1] <= bb[3] + tol)


def evaluate_board(board: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    """对板级图模型逐图元运行判据与 §5.1 走线代价函数。"""
    rule_map = rules.get("rules", {})
    angle_tol = float(rule_map.get("RT-11", {}).get("阈值", 1.0))
    long_diag_thresh = float(rule_map.get("RT-11B", {}).get("阈值", 3.0))
    frag_thresh = float(rule_map.get("RT-26", {}).get("阈值", 0.5))
    noise_dist = float(rule_map.get("RT-25", {}).get("阈值", 2.0))
    passthrough_dist = float(rule_map.get("RT-33", {}).get("阈值", 0.35))
    return_via_max = float(rule_map.get("L18", {}).get("阈值", 1.0))

    lines = board.get("lines", [])
    vias = board.get("vias", [])
    components = board.get("components", [])
    layer_names = {l["layer_id"]: l["layer_name"] for l in board.get("layers", [])}

    # 1. 线段级统计（方向、长斜拉线、碎片段、分层）
    non_45_segments: List[Dict[str, Any]] = []
    long_diagonal_segments: List[Dict[str, Any]] = []
    fragment_segments: List[Dict[str, Any]] = []
    layer_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"count": 0, "length_mm": 0.0})
    total_length_mm = 0.0
    fragment_length_mm = 0.0

    # 按 (net, layer_id) 建图用于顶点转角与三通识别
    adj: Dict[Tuple[str, int], Dict[Tuple[float, float], List[Tuple[Tuple[float, float], Dict[str, Any]]]]] = defaultdict(lambda: defaultdict(list))

    for ln in lines:
        length = float(ln["length_mm"])
        angle_deg = float(ln["angle_deg"])
        total_length_mm += length
        lname = layer_names.get(ln["layer_id"], f"Layer_{ln['layer_id']}")
        layer_stats[lname]["count"] += 1
        layer_stats[lname]["length_mm"] = round(layer_stats[lname]["length_mm"] + length, 2)

        if not _is_standard_angle(angle_deg, tol_deg=angle_tol):
            non_45_segments.append({"id": ln["id"], "net": ln["net"], "angle_deg": angle_deg, "length_mm": length})
        elif _is_diagonal_45(angle_deg, tol_deg=angle_tol) and length > long_diag_thresh:
            long_diagonal_segments.append({
                "id": ln["id"],
                "net": ln["net"],
                "layer": lname,
                "angle_deg": angle_deg,
                "length_mm": round(length, 3),
            })

        if length < frag_thresh:
            fragment_length_mm += length
            fragment_segments.append({"id": ln["id"], "net": ln["net"], "layer": lname, "length_mm": length})

        p1 = _pt_key(ln["start_mm"])
        p2 = _pt_key(ln["end_mm"])
        if p1 != p2:
            key = (ln["net"], int(ln["layer_id"]))
            adj[key][p1].append((p2, ln))
            adj[key][p2].append((p1, ln))

    # 2. 顶点转角分析：严格区分度=2（连续折点）与度>=3（T形/星形节点）
    bends_45 = 0
    bends_90 = 0
    bends_acute_foldback: List[Dict[str, Any]] = []
    t_junction_nodes = 0
    noise_vertices = 0

    for (net, lid), graph in adj.items():
        lname = layer_names.get(lid, f"Layer_{lid}")
        for pt, neighbors in graph.items():
            deg = len(neighbors)
            if deg >= 3:
                t_junction_nodes += 1
                continue
            if deg == 2:
                (n1, ln1), (n2, ln2) = neighbors
                v1 = (pt[0] - n1[0], pt[1] - n1[1])
                v2 = (n2[0] - pt[0], n2[1] - pt[1])
                turn = _turn_angle_deg(v1, v2)
                if turn <= 1.5:
                    continue
                if abs(turn - 45.0) <= 2.0:
                    bends_45 += 1
                elif abs(turn - 90.0) <= 2.0:
                    bends_90 += 1
                elif turn > 92.0:
                    bends_acute_foldback.append({
                        "net": net,
                        "layer": lname,
                        "xy_mm": list(pt),
                        "turn_deg": round(turn, 2),
                        "seg_lengths_mm": [ln1["length_mm"], ln2["length_mm"]],
                    })
                if min(ln1["length_mm"], ln2["length_mm"]) < noise_dist:
                    noise_vertices += 1

    # 3. 同层穿器件中心内部走线检测（RT-33）
    # 排除极短线段（<0.8 mm）及端点紧邻器件中心的情况（0.15 < t < 0.85），聚焦真正横穿器件本体的走线
    component_passthroughs: List[Dict[str, Any]] = []
    seen_passthrough: set[Tuple[str, str]] = set()
    for comp in components:
        cx = float(comp["x_mm"])
        cy = float(comp["y_mm"])
        clayer = int(comp["layer_id"])
        cname = comp.get("name") or comp.get("designator") or comp.get("id", "")[:8]
        for ln in lines:
            if int(ln["layer_id"]) != clayer or float(ln["length_mm"]) < 0.8:
                continue
            dist, t = _point_to_segment_dist(
                cx,
                cy,
                float(ln["start_mm"][0]),
                float(ln["start_mm"][1]),
                float(ln["end_mm"][0]),
                float(ln["end_mm"][1]),
            )
            if dist <= passthrough_dist and 0.15 < t < 0.85:
                pair_key = (str(comp.get("id", cname)), str(ln["id"]))
                if pair_key in seen_passthrough:
                    continue
                seen_passthrough.add(pair_key)
                component_passthroughs.append({
                    "component": cname,
                    "component_id": comp.get("id"),
                    "layer": layer_names.get(clayer, f"Layer_{clayer}"),
                    "line_id": ln["id"],
                    "net": ln["net"],
                    "center_dist_mm": round(dist, 3),
                    "line_length_mm": round(float(ln["length_mm"]), 2),
                })

    # 4. 回流地孔距离检查（L18）：所有非地过孔到最近 GND/AGND/PGND 过孔的距离
    gnd_nets = {"GND", "AGND", "PGND", "DGND"}
    gnd_vias = [v for v in vias if v.get("net", "").upper() in gnd_nets]
    non_gnd_vias = [v for v in vias if v.get("net", "").upper() not in gnd_nets]
    vias_within_1mm = 0
    vias_over_1mm: List[Dict[str, Any]] = []
    for v in non_gnd_vias:
        if not gnd_vias:
            break
        min_d = min(math.hypot(v["x_mm"] - g["x_mm"], v["y_mm"] - g["y_mm"]) for g in gnd_vias)
        if min_d <= return_via_max:
            vias_within_1mm += 1
        else:
            vias_over_1mm.append({
                "id": v["id"],
                "net": v["net"],
                "xy_mm": [v["x_mm"], v["y_mm"]],
                "nearest_gnd_via_mm": round(min_d, 3),
            })

    # 5. RT-35 悬空死端残桩与焊盘内孤立死段检测（当 board.json 提供 pads[] 时自动启用）
    pads = board.get("pads") or []
    pours = board.get("pours") or []
    stub_check_enabled = len(pads) > 0
    dangling_stubs: List[Dict[str, Any]] = []
    buried_pad_stubs: List[Dict[str, Any]] = []
    if stub_check_enabled:
        lines_by_net_layer: Dict[Tuple[str, int], List[Dict[str, Any]]] = defaultdict(list)
        for ln in lines:
            lines_by_net_layer[(ln["net"], int(ln["layer_id"]))].append(ln)
        pads_by_net: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for pd in pads:
            pads_by_net[str(pd.get("net", ""))].append(pd)
        vias_by_net: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for v in vias:
            vias_by_net[str(v.get("net", ""))].append(v)
        pours_by_net_layer: Dict[Tuple[str, int], List[Dict[str, Any]]] = defaultdict(list)
        for pr in pours:
            pours_by_net_layer[(str(pr.get("net", "")), int(pr.get("layer_id", 0)))].append(pr)

        def _has_other_track_at(ln: Dict[str, Any], pt: Tuple[float, float], tol: float = 0.05) -> bool:
            lid = int(ln["layer_id"])
            for o in lines_by_net_layer.get((ln["net"], lid), ()):
                if o["id"] == ln["id"]:
                    continue
                d, _ = _point_to_segment_dist(
                    pt[0], pt[1],
                    float(o["start_mm"][0]), float(o["start_mm"][1]),
                    float(o["end_mm"][0]), float(o["end_mm"][1]),
                )
                if d <= tol:
                    return True
            return False

        def _touching_pad_ids(net: str, lid: int, pt: Tuple[float, float]) -> List[str]:
            hits = []
            for pd in pads_by_net.get(net, ()):
                plid = int(pd.get("layer_id", 12))
                if plid != 12 and plid != lid:
                    continue
                if _point_touches_pad(pt, pd, tol=0.05):
                    hits.append(str(pd.get("id", "")))
            return hits

        def _touches_via(net: str, pt: Tuple[float, float]) -> bool:
            for v in vias_by_net.get(net, ()):
                vr = 0.5 * float(v.get("diameter_mm", 0.5))
                if math.hypot(pt[0] - float(v["x_mm"]), pt[1] - float(v["y_mm"])) <= vr + 0.05:
                    return True
            return False

        def _in_pour(net: str, lid: int, pt: Tuple[float, float]) -> bool:
            for pr in pours_by_net_layer.get((net, lid), ()):
                if _point_in_pour(pt, pr):
                    return True
            return False

        for ln in lines:
            width_mm = float(ln.get("width_mm", 0.2))
            if width_mm >= 1.0:
                continue  # 跳过大电流宽功率汇流铜条
            net = ln["net"]
            lid = int(ln["layer_id"])
            lname = layer_names.get(lid, f"Layer_{lid}")
            p1 = (float(ln["start_mm"][0]), float(ln["start_mm"][1]))
            p2 = (float(ln["end_mm"][0]), float(ln["end_mm"][1]))
            ot1 = _has_other_track_at(ln, p1)
            ot2 = _has_other_track_at(ln, p2)
            p1_pads = _touching_pad_ids(net, lid, p1)
            p2_pads = _touching_pad_ids(net, lid, p2)

            # 1) 焊盘内两端均无外连的孤立死段
            if not ot1 and not ot2 and (set(p1_pads) & set(p2_pads)):
                buried_pad_stubs.append({
                    "id": ln["id"],
                    "net": net,
                    "layer": lname,
                    "kind": "buried_pad_stub",
                    "xy_mm": [round(p1[0], 3), round(p1[1], 3)],
                    "length_mm": round(float(ln["length_mm"]), 3),
                })
                continue

            # 2) 悬空自由端（不接同网其他导线、焊盘、过孔或同网铺铜）
            for pt, has_ot, p_hits in ((p1, ot1, p1_pads), (p2, ot2, p2_pads)):
                if not has_ot and not p_hits and not _touches_via(net, pt) and not _in_pour(net, lid, pt):
                    dangling_stubs.append({
                        "id": ln["id"],
                        "net": net,
                        "layer": lname,
                        "kind": "dangling_stub",
                        "xy_mm": [round(pt[0], 3), round(pt[1], 3)],
                        "length_mm": round(float(ln["length_mm"]), 3),
                    })

    # 5B. CU-14 嵌套重复铺铜 & RT-36 铺铜内部冗余粗导线检测（当 board.json 提供 pours[] 时自动启用）
    pour_check_enabled = len(pours) > 0
    duplicate_pours: List[Dict[str, Any]] = []
    buried_pour_wide_tracks: List[Dict[str, Any]] = []
    if pour_check_enabled:
        parsed_pours: List[Tuple[Dict[str, Any], Tuple[float, float, float, float], float]] = []
        for idx, pr in enumerate(pours):
            bb = _pour_bbox(pr)
            if bb is None:
                continue
            area = max(0.0, bb[2] - bb[0]) * max(0.0, bb[3] - bb[1])
            parsed_pours.append((pr, bb, area))
        for i, (pa, bba, area_a) in enumerate(parsed_pours):
            net_a, lid_a = str(pa.get("net", "")), int(pa.get("layer_id", 0))
            for j, (pb, bbb, area_b) in enumerate(parsed_pours):
                if i == j:
                    continue
                if net_a == str(pb.get("net", "")) and lid_a == int(pb.get("layer_id", 0)):
                    if (
                        bba[0] >= bbb[0] - 0.05
                        and bba[2] <= bbb[2] + 0.05
                        and bba[1] >= bbb[1] - 0.05
                        and bba[3] <= bbb[3] + 0.05
                    ):
                        id_a, id_b = str(pa.get("id", i)), str(pb.get("id", j))
                        if area_a < area_b - 0.05 or (abs(area_a - area_b) <= 0.05 and id_a < id_b):
                            duplicate_pours.append({
                                "id": pa.get("id", f"pour_{i}"),
                                "name": pa.get("name", ""),
                                "net": net_a,
                                "layer": layer_names.get(lid_a, f"Layer_{lid_a}"),
                                "area_mm2": round(area_a, 2),
                                "contained_in": pb.get("name") or pb.get("id", f"pour_{j}"),
                            })
                            break

        pours_nl_map: Dict[Tuple[str, int], List[Dict[str, Any]]] = defaultdict(list)
        for pr, _, _ in parsed_pours:
            if str(pr.get("pour_type", "SOLID")).upper() == "NONE":
                continue
            pours_nl_map[(str(pr.get("net", "")), int(pr.get("layer_id", 0)))].append(pr)
        for ln in lines:
            w_mm = float(ln.get("width_mm", 0.0))
            if w_mm < 0.45:
                continue
            net = str(ln["net"])
            lid = int(ln["layer_id"])
            prs = pours_nl_map.get((net, lid))
            if not prs:
                continue
            x1, y1 = float(ln["start_mm"][0]), float(ln["start_mm"][1])
            x2, y2 = float(ln["end_mm"][0]), float(ln["end_mm"][1])
            if all(
                any(_point_in_pour((x1 + (k / 8.0) * (x2 - x1), y1 + (k / 8.0) * (y2 - y1)), pr, tol=0.05) for pr in prs)
                for k in range(9)
            ):
                buried_pour_wide_tracks.append({
                    "id": ln["id"],
                    "net": net,
                    "layer": layer_names.get(lid, f"Layer_{lid}"),
                    "width_mm": round(w_mm, 3),
                    "length_mm": round(float(ln["length_mm"]), 3),
                })

    # 5C. RT-39 侧边搭铜 / 焊盘与过孔偏心边缘止步 / 完全重叠重复线段检测
    duplicate_tracks: List[Dict[str, Any]] = []
    seen_track_keys: Dict[Tuple[str, int, Tuple[float, float], Tuple[float, float]], str] = {}
    for ln in lines:
        p1k = _pt_key(ln["start_mm"], decimals=3)
        p2k = _pt_key(ln["end_mm"], decimals=3)
        if p1k == p2k:
            continue
        tkey = (str(ln["net"]), int(ln["layer_id"]), min(p1k, p2k), max(p1k, p2k))
        if tkey in seen_track_keys:
            duplicate_tracks.append({
                "id": ln["id"],
                "duplicate_of": seen_track_keys[tkey],
                "net": ln["net"],
                "layer": layer_names.get(int(ln["layer_id"]), f"Layer_{ln['layer_id']}"),
                "kind": "duplicate_track",
                "xy_mm": [round(float(ln["start_mm"][0]), 3), round(float(ln["start_mm"][1]), 3)],
                "length_mm": round(float(ln["length_mm"]), 3),
            })
        else:
            seen_track_keys[tkey] = str(ln["id"])

    copper_kiss_endpoints: List[Dict[str, Any]] = []
    off_center_rim_endpoints: List[Dict[str, Any]] = []
    if stub_check_enabled:
        stub_line_ids = {s["id"] for s in dangling_stubs} | {s["id"] for s in buried_pad_stubs}
        for ln in lines:
            width_mm = float(ln.get("width_mm", 0.2))
            if width_mm >= 1.0 or ln["id"] in stub_line_ids:
                continue
            net = str(ln["net"])
            lid = int(ln["layer_id"])
            lname = layer_names.get(lid, f"Layer_{lid}")
            others = [o for o in lines_by_net_layer.get((net, lid), ()) if o["id"] != ln["id"]]
            for pt in (
                (float(ln["start_mm"][0]), float(ln["start_mm"][1])),
                (float(ln["end_mm"][0]), float(ln["end_mm"][1])),
            ):
                min_ep = 999.0
                min_seg = 999.0
                nearest_o = None
                for o in others:
                    ox1, oy1 = float(o["start_mm"][0]), float(o["start_mm"][1])
                    ox2, oy2 = float(o["end_mm"][0]), float(o["end_mm"][1])
                    de = min(math.hypot(pt[0] - ox1, pt[1] - oy1), math.hypot(pt[0] - ox2, pt[1] - oy2))
                    if de < min_ep:
                        min_ep = de
                    ds, _ = _point_to_segment_dist(pt[0], pt[1], ox1, oy1, ox2, oy2)
                    if ds < min_seg:
                        min_seg = ds
                        nearest_o = o
                if min_ep <= 0.005 or min_seg <= 0.015:
                    continue
                in_pr = _in_pour(net, lid, pt)
                if in_pr:
                    continue
                hit_pads = [
                    pd for pd in pads_by_net.get(net, ())
                    if int(pd.get("layer_id", 12)) in (12, lid) and _point_touches_pad(pt, pd, tol=0.05)
                ]
                hit_vias = [
                    v for v in vias_by_net.get(net, ())
                    if math.hypot(pt[0] - float(v["x_mm"]), pt[1] - float(v["y_mm"])) <= 0.5 * float(v.get("diameter_mm", 0.5)) + 0.05
                ]
                if not hit_pads and not hit_vias:
                    if nearest_o is not None:
                        ow = float(nearest_o.get("width_mm", 0.2))
                        if min_seg <= 0.5 * width_mm + 0.5 * ow + 0.08:
                            copper_kiss_endpoints.append({
                                "id": ln["id"],
                                "net": net,
                                "layer": lname,
                                "kind": "side_kiss",
                                "xy_mm": [round(pt[0], 3), round(pt[1], 3)],
                                "centerline_gap_mm": round(min_seg, 4),
                            })
                elif hit_vias:
                    bv = min(hit_vias, key=lambda v: math.hypot(pt[0] - float(v["x_mm"]), pt[1] - float(v["y_mm"])))
                    dc = math.hypot(pt[0] - float(bv["x_mm"]), pt[1] - float(bv["y_mm"]))
                    if dc > 0.08:
                        off_center_rim_endpoints.append({
                            "id": ln["id"],
                            "net": net,
                            "layer": lname,
                            "kind": "off_center_via_rim",
                            "xy_mm": [round(pt[0], 3), round(pt[1], 3)],
                            "center_offset_mm": round(dc, 3),
                        })
                elif hit_pads:
                    bp = min(hit_pads, key=lambda pd: math.hypot(pt[0] - float(pd["x_mm"]), pt[1] - float(pd["y_mm"])))
                    dc = math.hypot(pt[0] - float(bp["x_mm"]), pt[1] - float(bp["y_mm"]))
                    if dc > 0.12:
                        off_center_rim_endpoints.append({
                            "id": ln["id"],
                            "net": net,
                            "layer": lname,
                            "kind": "off_center_pad_rim",
                            "xy_mm": [round(pt[0], 3), round(pt[1], 3)],
                            "center_offset_mm": round(dc, 3),
                        })

    # 6. AGND / PGND 分离统计
    net_seg_counts: Dict[str, int] = defaultdict(int)
    for ln in lines:
        net_seg_counts[ln["net"]] += 1

    # 7. §5.1 加权走线代价分（含 RT-11B / RT-33 / RT-35 / RT-36 / RT-39 / CU-14）
    total_bends = bends_45 + bends_90 + len(bends_acute_foldback)
    fatal_angle_count = len(non_45_segments) + bends_90 + len(bends_acute_foldback)
    stub_total_count = len(dangling_stubs) + len(buried_pad_stubs)
    improper_conn_count = len(copper_kiss_endpoints) + len(off_center_rim_endpoints) + len(duplicate_tracks)
    cost_breakdown = {
        "length_mm_x1": round(total_length_mm * 1.0, 2),
        "fatal_angles_x500": fatal_angle_count * 500,
        "bends_x50": total_bends * 50,
        "fragments_x200": len(fragment_segments) * 200,
        "noise_vertices_x300": noise_vertices * 300,
        "long_diagonals_x150": len(long_diagonal_segments) * 150,
        "component_passthroughs_x300": len(component_passthroughs) * 300,
        "dangling_stubs_x400": stub_total_count * 400,
        "buried_pour_tracks_x200": len(buried_pour_wide_tracks) * 200,
        "duplicate_pours_x300": len(duplicate_pours) * 300,
        "improper_connections_x400": improper_conn_count * 400,
    }
    total_cost = round(sum(cost_breakdown.values()), 2)

    return {
        "source_file": board.get("source_file"),
        "metrics": {
            "total_lines": len(lines),
            "total_length_mm": round(total_length_mm, 2),
            "avg_segment_mm": round(total_length_mm / len(lines), 2) if lines else 0.0,
            "layer_distribution": dict(layer_stats),
            "non_45_segment_count": len(non_45_segments),
            "non_45_ratio_pct": round(100.0 * len(non_45_segments) / len(lines), 2) if lines else 0.0,
            "long_diagonal_gt_3mm_count": len(long_diagonal_segments),
            "component_passthrough_count": len(component_passthroughs),
            "dangling_stub_count": len(dangling_stubs),
            "buried_pad_stub_count": len(buried_pad_stubs),
            "stub_check_enabled": stub_check_enabled,
            "buried_pour_wide_track_count": len(buried_pour_wide_tracks),
            "duplicate_pour_count": len(duplicate_pours),
            "pour_check_enabled": pour_check_enabled,
            "side_kiss_count": len(copper_kiss_endpoints),
            "off_center_rim_count": len(off_center_rim_endpoints),
            "duplicate_track_count": len(duplicate_tracks),
            "fragment_lt_0_5mm_count": len(fragment_segments),
            "fragment_ratio_pct": round(100.0 * len(fragment_segments) / len(lines), 2) if lines else 0.0,
            "fragment_length_mm": round(fragment_length_mm, 2),
            "fragment_length_ratio_pct": round(100.0 * fragment_length_mm / total_length_mm, 2) if total_length_mm else 0.0,
            "bends_45_count": bends_45,
            "bends_90_count": bends_90,
            "bends_acute_foldback_count": len(bends_acute_foldback),
            "t_junction_node_count": t_junction_nodes,
            "noise_vertex_count": noise_vertices,
            "non_gnd_via_count": len(non_gnd_vias),
            "return_via_le_1mm_count": vias_within_1mm,
            "return_via_le_1mm_pct": round(100.0 * vias_within_1mm / len(non_gnd_vias), 2) if non_gnd_vias else 100.0,
            "agnd_segment_count": net_seg_counts.get("AGND", 0),
            "pgnd_segment_count": net_seg_counts.get("PGND", 0),
        },
        "cost_score": {
            "total": total_cost,
            "breakdown": cost_breakdown,
        },
        "violations_sample": {
            "non_45_segments": non_45_segments[:20],
            "long_diagonal_segments": long_diagonal_segments[:20],
            "component_passthroughs": component_passthroughs[:20],
            "dangling_stubs": (dangling_stubs + buried_pad_stubs)[:20],
            "buried_pour_wide_tracks": buried_pour_wide_tracks[:20],
            "duplicate_pours": duplicate_pours[:20],
            "improper_connections": (copper_kiss_endpoints + off_center_rim_endpoints + duplicate_tracks)[:20],
            "acute_foldbacks": bends_acute_foldback[:20],
            "return_vias_over_1mm": vias_over_1mm[:20],
        },
    }


def compare_audits(before_audit: Dict[str, Any], after_audit: Dict[str, Any]) -> Dict[str, Any]:
    """对比修复前后的评分结果，产出 diff.json 并判定分数是否劣化。"""
    b_score = float(before_audit["cost_score"]["total"])
    a_score = float(after_audit["cost_score"]["total"])
    delta = round(a_score - b_score, 2)
    return {
        "before_total_cost": b_score,
        "after_total_cost": a_score,
        "delta_cost": delta,
        "improved": delta < 0,
        "rollback_required": delta > 0,
    }


def main() -> None:
    default_rules = Path(__file__).resolve().parent.parent / "rules" / "lceda-rules.yaml"
    parser = argparse.ArgumentParser(description="对 board.json 运行规范判据与 §5.1 走线代价评分")
    parser.add_argument("--board", required=True, type=Path, help="输入 board.json 路径")
    parser.add_argument("--rules", default=default_rules, type=Path, help="输入 lceda-rules.yaml 路径（默认读取 Skill 自带规则）")
    parser.add_argument("--output", required=True, type=Path, help="输出 audit.json 路径")
    args = parser.parse_args()

    board = json.loads(args.board.read_text(encoding="utf-8"))
    rules = load_rules_yaml(args.rules)
    audit = evaluate_board(board, rules)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    m = audit["metrics"]
    print(
        f"[OK] 评分完成: lines={m['total_lines']} frags<0.5mm={m['fragment_lt_0_5mm_count']}({m['fragment_ratio_pct']}%) "
        f"non45={m['non_45_segment_count']} longDiag={m['long_diagonal_gt_3mm_count']} "
        f"passThrough={m['component_passthrough_count']} stubs={m['dangling_stub_count']}+{m['buried_pad_stub_count']} "
        f"kiss={m['side_kiss_count']}+{m['off_center_rim_count']} dupTrk={m['duplicate_track_count']} "
        f"buriedPourW={m['buried_pour_wide_track_count']} dupPours={m['duplicate_pour_count']} "
        f"bends90={m['bends_90_count']} foldbacks={m['bends_acute_foldback_count']} "
        f"t_junc={m['t_junction_node_count']} cost={audit['cost_score']['total']}"
    )


if __name__ == "__main__":
    main()
