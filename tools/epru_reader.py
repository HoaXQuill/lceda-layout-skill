"""原生工程包（.eprj3 / .epcb2 / .epro2 / .epru）解析器。

格式依据：
- .epro2 为 zip 包，内含逐行 JSON 数据库（*.epru）、project2.json 与 3D 预览 webp。
- .eprj3 为目录式工程 JSON 入口文件（format="folder"），PCB 图元位于同级 pcb/*.epcb2。
- .epru / .epcb2 每行格式为 ``HEADER||BODY|\n``，由 ``HEADER.type`` 标识记录类型；
  增量追加日志中重复的 ``(type, id)`` 按最新一条覆盖，空体 ``{}`` 视为删除墓碑。
- 工程内部坐标、线宽、焊盘与铺铜轮廓单位均为 mil（1 mil = 0.0254 mm）。
- 陷阱：RULE 记录键写着 ``"unit":"mm"``，但数值实际为 mil，解析时统一按 mil->mm 换算。
"""

from __future__ import annotations

import argparse
import json
import math
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MIL_TO_MM = 0.0254


def _resolve_eprj3_pcb_file(eprj_path: Path) -> Tuple[Path, Dict[str, Any]]:
    """解析 .eprj3/.eprj2/.eprj 目录工程入口，定位唯一对应的 pcb/*.epcb2 文件。"""
    try:
        meta = json.loads(eprj_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        meta = {}
    parent = eprj_path.parent
    pcb_dir = parent / "pcb"
    candidates: List[Path] = []
    if pcb_dir.is_dir():
        candidates.extend(sorted(p for p in pcb_dir.glob("*") if p.is_file() and p.suffix.lower() in (".epcb2", ".epcb", ".epru")))
    if not candidates:
        candidates.extend(sorted(p for p in parent.glob("*") if p.is_file() and p.suffix.lower() in (".epcb2", ".epcb", ".epru")))
    if not candidates:
        raise ValueError(f".eprj3 工程目录下未找到 .epcb2/.epru 文件: {eprj_path}")
    if len(candidates) == 1:
        return candidates[0], meta

    # 多个 PCB 候选时，仅当 profile.pcbs 唯一命中 1 个文件时允许自动选择，否则拒绝静默选错板
    pcbs = meta.get("profile", {}).get("pcbs", {}) if isinstance(meta, dict) else {}
    if isinstance(pcbs, dict) and pcbs:
        titles = {
            str(v.get("title", "")).lower()
            for v in pcbs.values()
            if isinstance(v, dict) and v.get("title")
        }
        matched = [cand for cand in candidates if cand.stem.lower() in titles]
        if len(matched) == 1:
            return matched[0], meta
    raise ValueError("工程含多个 PCB，请直接指定需要审查的 .epcb2 文件")


def _iter_epru_lines(input_path: Path) -> Tuple[str, List[str], Dict[str, Any]]:
    """读取 .eprj3 / .epcb2 / .epro2 / .epru / .zip 内的文本记录行与项目元信息。"""
    meta: Dict[str, Any] = {}
    if zipfile.is_zipfile(input_path):
        with zipfile.ZipFile(input_path, "r") as zf:
            names = zf.namelist()
            if "project2.json" in names:
                meta = json.loads(zf.read("project2.json").decode("utf-8", errors="replace"))
            epru_candidates = [n for n in names if n.lower().endswith((".epru", ".epcb2", ".epcb"))]
            if not epru_candidates:
                raise ValueError(f"压缩包中未找到 .epru/.epcb2 文件: {input_path}")
            if len(epru_candidates) != 1:
                raise ValueError("压缩包含多个 PCB 数据文件，请解压后指定唯一审查对象")
            target = epru_candidates[0]
            raw = zf.read(target).decode("utf-8")
            return target, raw.splitlines(), meta

    if input_path.suffix.lower() in (".eprj3", ".eprj2", ".eprj") and input_path.is_file():
        pcb_file, meta = _resolve_eprj3_pcb_file(input_path)
        raw = pcb_file.read_text(encoding="utf-8")
        return pcb_file.name, raw.splitlines(), meta

    raw = input_path.read_text(encoding="utf-8")
    return input_path.name, raw.splitlines(), meta


def _compact_records(
    records: List[Tuple[Dict[str, Any], Optional[Dict[str, Any]]]],
) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """压缩 EasyEDA 增量日志：按 (type, id) 保留最新有效记录，清除空体 {} 删除墓碑。"""
    keyed: Dict[Tuple[str, Any], Tuple[Dict[str, Any], Dict[str, Any]]] = {}
    unkeyed: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    for header, body in records:
        rtype = str(header.get("type", "UNKNOWN"))
        rid = header.get("id")
        if rid is None or rid == "":
            if isinstance(body, dict) and body:
                unkeyed.append((header, body))
            continue
        k = (rtype, rid)
        if not isinstance(body, dict) or not body:
            keyed.pop(k, None)
        else:
            keyed[k] = (header, body)
    return unkeyed + list(keyed.values())


def _extract_points_from_tokens(path_tokens: List[Any]) -> Tuple[List[float], List[float]]:
    """递归提取 EasyEDA path（含 R 矩形、CIRCLE 圆、L 折线与 ARC 圆弧）的坐标点集（单位 mil）。"""
    xs: List[float] = []
    ys: List[float] = []
    if not isinstance(path_tokens, list) or not path_tokens:
        return xs, ys

    # 嵌套子路径列表（例如 POUR.path = [["R", ...]] 或 [[x1, y1, "L", ...]]）
    if isinstance(path_tokens[0], list):
        for sub in path_tokens:
            if isinstance(sub, list):
                sxs, sys_ = _extract_points_from_tokens(sub)
                xs.extend(sxs)
                ys.extend(sys_)
        return xs, ys

    # 矩形图元 ["R", x, y, w, h, rot, radius]：Y 向上坐标系中 (x, y) 为顶左角，向 +X 延展 w、向 -Y 延展 h
    if path_tokens[0] == "R" and len(path_tokens) >= 5:
        try:
            rx = float(path_tokens[1])
            ry = float(path_tokens[2])
            rw = float(path_tokens[3])
            rh = float(path_tokens[4])
            rot = float(path_tokens[5]) if len(path_tokens) >= 6 and isinstance(path_tokens[5], (int, float)) else 0.0
        except (TypeError, ValueError):
            return xs, ys
        corners = [(0.0, 0.0), (rw, 0.0), (rw, -rh), (0.0, -rh)]
        rad = math.radians(rot)
        ca, sa = math.cos(rad), math.sin(rad)
        for dx, dy in corners:
            xs.append(rx + dx * ca - dy * sa)
            ys.append(ry + dx * sa + dy * ca)
        return xs, ys

    # 圆形图元 ["CIRCLE", cx, cy, r]
    if path_tokens[0] == "CIRCLE" and len(path_tokens) >= 4:
        try:
            cx = float(path_tokens[1])
            cy = float(path_tokens[2])
            r = abs(float(path_tokens[3]))
            return [cx - r, cx + r], [cy - r, cy + r]
        except (TypeError, ValueError):
            return xs, ys

    i = 0
    n = len(path_tokens)
    while i < n:
        tok = path_tokens[i]
        if isinstance(tok, (int, float)) and i + 1 < n and isinstance(path_tokens[i + 1], (int, float)):
            xs.append(float(tok))
            ys.append(float(path_tokens[i + 1]))
            i += 2
        elif tok == "ARC" and i + 3 < n:
            # ["ARC", angle, endX, endY]
            if isinstance(path_tokens[i + 2], (int, float)) and isinstance(path_tokens[i + 3], (int, float)):
                xs.append(float(path_tokens[i + 2]))
                ys.append(float(path_tokens[i + 3]))
            i += 4
        else:
            i += 1
    return xs, ys


def _extract_poly_points_mm(path_tokens: List[Any]) -> List[List[float]]:
    """从 POLY/POUR/REGION.path 提取首环顶点列表（单位 mm），兼容 ['R', x, y, w, h, rot, r] 矩形与多边形。"""
    if not isinstance(path_tokens, list) or not path_tokens:
        return []
    tokens = path_tokens[0] if isinstance(path_tokens[0], list) else path_tokens
    if not isinstance(tokens, list) or not tokens:
        return []
    if tokens[0] == "R" and len(tokens) >= 5:
        try:
            rx = float(tokens[1])
            ry = float(tokens[2])
            rw = float(tokens[3])
            rh = float(tokens[4])
            rot = float(tokens[5]) if len(tokens) >= 6 and isinstance(tokens[5], (int, float)) else 0.0
        except (TypeError, ValueError):
            return []
        rad = math.radians(rot)
        ca, sa = math.cos(rad), math.sin(rad)
        pts_r: List[List[float]] = []
        for dx, dy in ((0.0, 0.0), (rw, 0.0), (rw, -rh), (0.0, -rh)):
            gx = (rx + dx * ca - dy * sa) * MIL_TO_MM
            gy = (ry + dx * sa + dy * ca) * MIL_TO_MM
            pts_r.append([round(gx, 4), round(gy, 4)])
        return pts_r

    pts: List[List[float]] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        if isinstance(tok, (int, float)) and i + 1 < n and isinstance(tokens[i + 1], (int, float)):
            pts.append([round(float(tok) * MIL_TO_MM, 4), round(float(tokens[i + 1]) * MIL_TO_MM, 4)])
            i += 2
        elif tok == "ARC" and i + 3 < n:
            if isinstance(tokens[i + 2], (int, float)) and isinstance(tokens[i + 3], (int, float)):
                pts.append([round(float(tokens[i + 2]) * MIL_TO_MM, 4), round(float(tokens[i + 3]) * MIL_TO_MM, 4)])
            i += 4
        else:
            i += 1
    return pts


def _simple_polygon_path(path_tokens: List[Any]) -> bool:
    """仅认可单环直线多边形或无倒角矩形 R，圆弧、孔洞、多环等复杂形状标记为需人工复核。"""
    if not isinstance(path_tokens, list) or not path_tokens:
        return False
    if isinstance(path_tokens[0], list):
        if len(path_tokens) != 1:
            return False
        path_tokens = path_tokens[0]
    if not isinstance(path_tokens, list) or not path_tokens:
        return False
    if path_tokens[0] == "R" and len(path_tokens) >= 5 and all(isinstance(v, (int, float)) for v in path_tokens[1:5]):
        corner_r = float(path_tokens[6]) if len(path_tokens) >= 7 and isinstance(path_tokens[6], (int, float)) else 0.0
        return abs(corner_r) < 1e-6
    coords = [v for v in path_tokens if v != "L"]
    return len(coords) >= 6 and len(coords) % 2 == 0 and all(isinstance(v, (int, float)) for v in coords)


def _polygon_area_mm2(pts: List[List[float]]) -> float:
    """使用鞋带公式（Shoelace Formula）计算简单多边形面积（单位 mm²）。"""
    if len(pts) < 3:
        return 0.0
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return round(abs(area2) * 0.5, 4)


def _extract_poly_bbox_mm(path_tokens: List[Any]) -> Optional[Dict[str, float]]:
    """从 POLY / POUR path 中提取外接矩形（单位 mm）。"""
    xs_mil, ys_mil = _extract_points_from_tokens(path_tokens)
    if not xs_mil or not ys_mil:
        return None
    min_x = min(xs_mil) * MIL_TO_MM
    max_x = max(xs_mil) * MIL_TO_MM
    min_y = min(ys_mil) * MIL_TO_MM
    max_y = max(ys_mil) * MIL_TO_MM
    return {
        "min_x_mm": round(min_x, 4),
        "min_y_mm": round(min_y, 4),
        "max_x_mm": round(max_x, 4),
        "max_y_mm": round(max_y, 4),
        "width_mm": round(max_x - min_x, 4),
        "height_mm": round(max_y - min_y, 4),
    }


def _convert_rule_values_from_mil(obj: Any) -> Any:
    """将 RULE 中实际以 mil 存储的数值递归换算为 mm。"""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, (int, float)):
        return round(float(obj) * MIL_TO_MM, 4)
    if isinstance(obj, list):
        return [_convert_rule_values_from_mil(x) for x in obj]
    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for k, v in obj.items():
            if k in ("layerId", "isOpen", "isForAll", "ruleName", "unit", "netName"):
                out[k] = v
            else:
                out[k] = _convert_rule_values_from_mil(v)
        return out
    return obj


def _transform_local_to_world_mil(
    lx: float,
    ly: float,
    cx: float,
    cy: float,
    comp_angle_deg: float,
    is_bottom: bool,
) -> Tuple[float, float]:
    """将封装局部坐标 (mil) 变换到 PCB 世界坐标 (mil)。

    实测核验（EasyEDA Pro 4.1.128 `eda.pcb_PrimitivePad.getAll()`，242 颗底层器件 / 489 焊盘，
    覆盖 0°/90°/180°/270° 及非对称 3 脚 SOT-23，最大误差 <=0.0018 mm）：
    底层封装（layerId == 2）采用 Y 轴镜像 (mx = +lx, my = -ly) 后再旋转 comp_angle_deg。
    """
    mx = lx
    my = -ly if is_bottom else ly
    rad = math.radians(comp_angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    return cx + mx * ca - my * sa, cy + mx * sa + my * ca


def _build_pad_entry(
    pad_id: str,
    pad_body: Dict[str, Any],
    net: str,
    comp_id: str = "",
    designator: str = "",
    comp_x_mil: float = 0.0,
    comp_y_mil: float = 0.0,
    comp_angle_deg: float = 0.0,
    comp_layer_id: int = 1,
    is_component_pad: bool = False,
) -> Dict[str, Any]:
    """将封装内 PAD 或独立 PCB PAD 标准化为世界坐标 (mm) 焊盘对象。"""
    px = float(pad_body.get("centerX", 0.0))
    py = float(pad_body.get("centerY", 0.0))
    pad_ang = float(pad_body.get("padAngle", 0.0))
    raw_layer = int(pad_body.get("layerId", 1))
    is_bottom = is_component_pad and (comp_layer_id == 2)

    if is_component_pad:
        wx_mil, wy_mil = _transform_local_to_world_mil(px, py, comp_x_mil, comp_y_mil, comp_angle_deg, is_bottom)
        if raw_layer == 12:
            world_layer = 12
        elif is_bottom:
            world_layer = 2 if raw_layer == 1 else (1 if raw_layer == 2 else raw_layer)
        else:
            world_layer = raw_layer
        world_angle = (comp_angle_deg + (-pad_ang if is_bottom else pad_ang)) % 360.0
    else:
        wx_mil, wy_mil = px, py
        world_layer = raw_layer
        world_angle = pad_ang % 360.0

    dp = pad_body.get("defaultPad") if isinstance(pad_body.get("defaultPad"), dict) else {}
    pad_shape_raw = str(dp.get("padType", "unknown"))
    pad_shape = pad_shape_raw.upper()
    hole = pad_body.get("hole") if isinstance(pad_body.get("hole"), dict) else {}
    hole_w_mm = round(float(hole.get("width", 0.0)) * MIL_TO_MM, 4) if hole else 0.0
    hole_h_mm = round(float(hole.get("height", 0.0)) * MIL_TO_MM, 4) if hole else 0.0
    hole_mm = round(max(hole_w_mm, hole_h_mm), 4)
    has_hole = hole_mm > 0.0
    entry: Dict[str, Any] = {
        "id": pad_id,
        "component_id": comp_id,
        "designator": designator,
        "pad_num": str(pad_body.get("num", "")),
        "net": net,
        "layer_id": world_layer,
        "pad_type": "THT" if has_hole else "SMD",
        "pad_shape": pad_shape_raw,
        "x_mm": round(wx_mil * MIL_TO_MM, 4),
        "y_mm": round(wy_mil * MIL_TO_MM, 4),
        "angle_deg": round(world_angle, 2),
        "shape": pad_shape or "UNKNOWN",
        "hole_mm": hole_mm,
        "has_hole": has_hole,
    }

    if pad_shape == "POLYGON" and isinstance(dp.get("path"), list):
        vxs, vys = _extract_points_from_tokens(dp["path"])
        if vxs and vys:
            prad = math.radians(pad_ang)
            pca, psa = math.cos(prad), math.sin(prad)
            wxs: List[float] = []
            wys: List[float] = []
            for vx, vy in zip(vxs, vys):
                # 焊盘多边形顶点在焊盘局部系中，先按 padAngle 旋转并平移到封装局部 (px, py)
                flx = px + vx * pca - vy * psa
                fly = py + vx * psa + vy * pca
                if is_component_pad:
                    twx, twy = _transform_local_to_world_mil(flx, fly, comp_x_mil, comp_y_mil, comp_angle_deg, is_bottom)
                else:
                    twx, twy = flx, fly
                wxs.append(twx * MIL_TO_MM)
                wys.append(twy * MIL_TO_MM)
            min_x, max_x = min(wxs), max(wxs)
            min_y, max_y = min(wys), max(wys)
            entry["bbox_mm"] = [round(min_x, 4), round(min_y, 4), round(max_x, 4), round(max_y, 4)]
            entry["width_mm"] = round(max_x - min_x, 4)
            entry["height_mm"] = round(max_y - min_y, 4)
    elif "width" in dp or "height" in dp:
        w_mm = float(dp.get("width", dp.get("height", 0.0))) * MIL_TO_MM
        h_mm = float(dp.get("height", dp.get("width", 0.0))) * MIL_TO_MM
        entry["width_mm"] = round(w_mm, 4)
        entry["height_mm"] = round(h_mm, 4)
    return entry


def parse_epru(input_path: Path) -> Dict[str, Any]:
    """解析 .eprj3 / .epcb2 / .epro2 / .epru 工程文件为标准化板级图模型（board.json）。"""
    input_path = Path(input_path)
    source_name, raw_lines, project_meta = _iter_epru_lines(input_path)

    docs: List[Dict[str, Any]] = []
    cur_doc: Optional[Dict[str, Any]] = None
    parse_errors = 0
    total_records = 0

    for line in raw_lines:
        if not line.strip():
            continue
        total_records += 1
        parts = line.split("||", 1)
        if len(parts) != 2:
            parse_errors += 1
            continue
        h_str, rest = parts
        b_str = rest[:-1] if rest.endswith("|") else rest
        try:
            header = json.loads(h_str)
            body = json.loads(b_str) if b_str else {}
        except json.JSONDecodeError:
            parse_errors += 1
            continue

        rtype = header.get("type")
        if rtype == "DOCHEAD":
            cur_doc = {"head": body, "records": []}
            docs.append(cur_doc)
        elif cur_doc is not None:
            cur_doc["records"].append((header, body))

    pcb_docs = [d for d in docs if d["head"].get("docType") == "PCB"]
    if not pcb_docs:
        raise ValueError(f"工程中未找到 PCB 文档: {input_path}")
    pcb = pcb_docs[0]

    # 预索引全部 FOOTPRINT 文档中的焊盘模板
    fp_pads_by_uuid: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
    for d in docs:
        if d["head"].get("docType") == "FOOTPRINT":
            fp_uuid = str(d["head"].get("uuid", ""))
            if not fp_uuid:
                continue
            fp_pad_list: List[Tuple[str, Dict[str, Any]]] = []
            for h, b in _compact_records(d["records"]):
                if h.get("type") == "PAD":
                    fp_pad_list.append((str(h.get("id", "")), b))
            fp_pads_by_uuid[fp_uuid] = fp_pad_list

    compacted_pcb = _compact_records(pcb["records"])

    # 先提取 ATTR（关联 Footprint / Designator）与 PAD_NET（焊盘网络绑定）
    attrs_by_parent: Dict[str, Dict[str, Any]] = {}
    pad_nets_by_elem: Dict[Tuple[str, str], str] = {}
    pad_nets_by_num: Dict[Tuple[str, str], str] = {}
    for header, body in compacted_pcb:
        rtype = header.get("type", "UNKNOWN")
        if rtype == "ATTR":
            parent_id = body.get("parentId")
            key = body.get("key")
            if parent_id and key:
                attrs_by_parent.setdefault(str(parent_id), {})[str(key)] = body.get("value")
        elif rtype == "PAD_NET":
            raw_id = header.get("id", "")
            try:
                parsed = json.loads(raw_id) if isinstance(raw_id, str) else raw_id
                if isinstance(parsed, list) and len(parsed) >= 4:
                    cid, pnum, peid = str(parsed[1]), str(parsed[2]), str(parsed[3])
                    pnet = str(body.get("padNet", ""))
                    pad_nets_by_elem[(cid, peid)] = pnet
                    pad_nets_by_num[(cid, pnum)] = pnet
                elif isinstance(parsed, list) and len(parsed) >= 3:
                    cid, pnum = str(parsed[1]), str(parsed[2])
                    pnet = str(body.get("padNet", ""))
                    pad_nets_by_num[(cid, pnum)] = pnet
            except Exception:
                pass

    layers: Dict[int, Dict[str, Any]] = {}
    components: List[Dict[str, Any]] = []
    lines: List[Dict[str, Any]] = []
    vias: List[Dict[str, Any]] = []
    pads: List[Dict[str, Any]] = []
    pours: List[Dict[str, Any]] = []
    regions: List[Dict[str, Any]] = []
    nets: Dict[str, Dict[str, Any]] = {}
    rules: List[Dict[str, Any]] = []
    board_outline: Optional[Dict[str, float]] = None
    record_counts: Counter[str] = Counter()

    for header, body in compacted_pcb:
        rtype = header.get("type", "UNKNOWN")
        record_counts[rtype] += 1

        if rtype == "LAYER":
            lid = body.get("layerId")
            if lid is None:
                raw_lid = header.get("id", "")
                try:
                    parsed_lid = json.loads(raw_lid) if isinstance(raw_lid, str) else raw_lid
                    if isinstance(parsed_lid, list) and len(parsed_lid) >= 2:
                        lid = int(parsed_lid[1])
                except Exception:
                    lid = None
            if lid is not None and body.get("use", False):
                layers[int(lid)] = {
                    "layer_id": int(lid),
                    "layer_type": body.get("layerType", ""),
                    "layer_name": body.get("layerName", ""),
                }
        elif rtype == "COMPONENT":
            cid = str(header.get("id", ""))
            attrs = body.get("attrs", {}) if isinstance(body.get("attrs"), dict) else {}
            linked_attrs = attrs_by_parent.get(cid, {})
            designator = str(attrs.get("Designator") or linked_attrs.get("Designator") or "")
            fp_uuid = str(linked_attrs.get("Footprint") or attrs.get("Footprint") or "")
            comp_layer = int(body.get("layerId", 1))
            cx_mil = float(body.get("x", 0.0))
            cy_mil = float(body.get("y", 0.0))
            comp_angle = float(body.get("angle", 0.0))
            components.append({
                "id": cid,
                "designator": designator,
                "name": str(attrs.get("Name") or linked_attrs.get("Name") or ""),
                "footprint_uuid": fp_uuid,
                "layer_id": comp_layer,
                "x_mm": round(cx_mil * MIL_TO_MM, 4),
                "y_mm": round(cy_mil * MIL_TO_MM, 4),
                "angle_deg": comp_angle,
            })
            # 展开器件封装焊盘至世界坐标
            if fp_uuid and fp_uuid in fp_pads_by_uuid:
                for peid, pbody in fp_pads_by_uuid[fp_uuid]:
                    pnum = str(pbody.get("num", ""))
                    pnet = (
                        pad_nets_by_elem.get((cid, peid))
                        or pad_nets_by_num.get((cid, pnum))
                        or str(pbody.get("netName", ""))
                    )
                    pads.append(
                        _build_pad_entry(
                            pad_id=f"{cid}:{peid}",
                            pad_body=pbody,
                            net=pnet,
                            comp_id=cid,
                            designator=designator,
                            comp_x_mil=cx_mil,
                            comp_y_mil=cy_mil,
                            comp_angle_deg=comp_angle,
                            comp_layer_id=comp_layer,
                            is_component_pad=True,
                        )
                    )
        elif rtype == "PAD":
            pads.append(
                _build_pad_entry(
                    pad_id=str(header.get("id", "")),
                    pad_body=body,
                    net=str(body.get("netName", "")),
                    designator="BOARD",
                    is_component_pad=False,
                )
            )
        elif rtype == "POUR":
            path_tokens = body.get("path", [])
            bbox = _extract_poly_bbox_mm(path_tokens) if isinstance(path_tokens, list) else None
            pts = _extract_poly_points_mm(path_tokens) if isinstance(path_tokens, list) else []
            if bbox is not None:
                raw_pt = body.get("pourType")
                if isinstance(raw_pt, dict):
                    pour_type = str(raw_pt.get("pourType", "SOLID")).upper()
                else:
                    pour_type = str(raw_pt or "SOLID").upper()
                area = _polygon_area_mm2(pts) if len(pts) >= 3 else round(bbox["width_mm"] * bbox["height_mm"], 4)
                pours.append({
                    "id": str(header.get("id", "")),
                    "name": str(body.get("name", "")),
                    "net": str(body.get("netName", "")),
                    "layer_id": int(body.get("layerId", 0)),
                    "pour_type": pour_type,
                    "bbox_mm": [bbox["min_x_mm"], bbox["min_y_mm"], bbox["max_x_mm"], bbox["max_y_mm"]],
                    "points_mm": pts,
                    "area_mm2": area,
                    "geometry_exact": _simple_polygon_path(path_tokens),
                })
        elif rtype == "REGION":
            path_tokens = body.get("path", [])
            bbox = _extract_poly_bbox_mm(path_tokens) if isinstance(path_tokens, list) else None
            pts = _extract_poly_points_mm(path_tokens) if isinstance(path_tokens, list) else []
            regions.append({
                "id": str(header.get("id", "")),
                "name": str(body.get("name", "") or ""),
                "region_type": str(body.get("regionType", "") or ""),
                "prohibit_types": list(body.get("prohibitType") or []),
                "layer_id": int(body.get("layerId", 0)),
                "area_mm2": _polygon_area_mm2(pts),
                "geometry_exact": _simple_polygon_path(path_tokens),
                "bbox_mm": [bbox["min_x_mm"], bbox["min_y_mm"], bbox["max_x_mm"], bbox["max_y_mm"]] if bbox else None,
                "points_mm": pts,
            })
        elif rtype == "LINE":
            sx = float(body.get("startX", 0.0)) * MIL_TO_MM
            sy = float(body.get("startY", 0.0)) * MIL_TO_MM
            ex = float(body.get("endX", 0.0)) * MIL_TO_MM
            ey = float(body.get("endY", 0.0)) * MIL_TO_MM
            dx, dy = ex - sx, ey - sy
            length = math.hypot(dx, dy)
            angle = math.degrees(math.atan2(dy, dx)) % 180.0
            lines.append({
                "id": header.get("id", ""),
                "net": body.get("netName", ""),
                "layer_id": int(body.get("layerId", 0)),
                "start_mm": [round(sx, 4), round(sy, 4)],
                "end_mm": [round(ex, 4), round(ey, 4)],
                "width_mm": round(float(body.get("width", 0.0)) * MIL_TO_MM, 4),
                "length_mm": round(length, 4),
                "angle_deg": round(angle, 2),
            })
        elif rtype == "VIA":
            vias.append({
                "id": header.get("id", ""),
                "net": body.get("netName", ""),
                "x_mm": round(float(body.get("centerX", 0.0)) * MIL_TO_MM, 4),
                "y_mm": round(float(body.get("centerY", 0.0)) * MIL_TO_MM, 4),
                "hole_mm": round(float(body.get("holeDiameter", 0.0)) * MIL_TO_MM, 4),
                "diameter_mm": round(float(body.get("viaDiameter", 0.0)) * MIL_TO_MM, 4),
                "via_type": body.get("viaType", ""),
            })
        elif rtype == "NET":
            # header.id is typically '["NET","GND"]'
            raw_id = header.get("id", "")
            net_name = ""
            try:
                parsed_id = json.loads(raw_id)
                if isinstance(parsed_id, list) and len(parsed_id) >= 2:
                    net_name = str(parsed_id[1])
            except Exception:
                net_name = str(raw_id)
            if net_name:
                nets[net_name] = {
                    "net": net_name,
                    "differential_name": body.get("differentialName"),
                    "is_positive_net": bool(body.get("isPositiveNet", False)),
                    "equal_length_group": body.get("equalLengthGroupName"),
                }
        elif rtype == "POLY" and body.get("layerId") == 11 and board_outline is None:
            path_tokens = body.get("path", [])
            if isinstance(path_tokens, list):
                board_outline = _extract_poly_bbox_mm(path_tokens)
        elif rtype == "RULE":
            ctx = body.get("ruleContext", {})
            declared_unit = ctx.get("unit") if isinstance(ctx, dict) else None
            converted_ctx = _convert_rule_values_from_mil(ctx) if isinstance(ctx, dict) else ctx
            rules.append({
                "id": header.get("id", ""),
                "state": body.get("ruleState", ""),
                "declared_unit": declared_unit,
                "actual_storage_unit": "mil",
                "unit_trap_corrected": declared_unit == "mm",
                "context_mm": converted_ctx,
            })

    active_nets = sorted({ln["net"] for ln in lines if ln["net"]} | {v["net"] for v in vias if v["net"]})

    return {
        "schema_version": "1.2",
        "source_file": str(input_path.name),
        "epru_entry": source_name,
        "project_meta": project_meta,
        "parse_stats": {
            "total_records": total_records,
            "active_pcb_records": len(compacted_pcb),
            "parse_errors": parse_errors,
            "document_count": len(docs),
            "pcb_record_counts": dict(record_counts),
        },
        "board_outline_mm": board_outline,
        "layers": sorted(layers.values(), key=lambda x: x["layer_id"]),
        "summary": {
            "component_count": len(components),
            "pad_count": len(pads),
            "smd_pad_count": sum(1 for pd in pads if pd.get("pad_type") == "SMD"),
            "defined_net_count": len(nets),
            "routed_net_count": len(active_nets),
            "line_count": len(lines),
            "total_track_length_mm": round(sum(ln["length_mm"] for ln in lines), 2),
            "via_count": len(vias),
            "teardrop_count": record_counts.get("TEARDROP", 0),
            "pour_count": len(pours),
            "poured_count": record_counts.get("POURED", 0),
            "region_count": len(regions),
            "fill_count": record_counts.get("FILL", 0),
        },
        "nets": list(nets.values()),
        "components": components,
        "pads": pads,
        "pours": pours,
        "regions": regions,
        "lines": lines,
        "vias": vias,
        "rules": rules,
    }


def export_board_json(board: Dict[str, Any], output_path: Path) -> None:
    """将板级图模型序列化写入 board.json。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(board, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="解析嘉立创EDA .eprj3/.epcb2/.epro2/.epru 工程为 board.json")
    parser.add_argument("--input", required=True, type=Path, help="输入工程路径 (.eprj3 / .epcb2 / .epro2 / .epru)")
    parser.add_argument("--output", required=True, type=Path, help="输出 board.json 路径")
    args = parser.parse_args()

    board = parse_epru(args.input)
    export_board_json(board, args.output)
    s = board["summary"]
    o = board["board_outline_mm"] or {}
    print(
        f"[OK] 解析完成: records={board['parse_stats']['total_records']} "
        f"active={board['parse_stats']['active_pcb_records']} "
        f"errors={board['parse_stats']['parse_errors']} "
        f"outline={o.get('width_mm')}x{o.get('height_mm')}mm "
        f"comps={s['component_count']} pads={s['pad_count']} pours={s['pour_count']} "
        f"lines={s['line_count']} vias={s['via_count']}"
    )


if __name__ == "__main__":
    main()
