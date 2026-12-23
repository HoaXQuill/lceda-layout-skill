"""Static checks for the readable A4 schematic style. Coordinates are Y-up, in 10 mil."""
import re
import unicodedata

# Only numbered headings in the circuit area count. "3.3 V" is not a heading.
HEADING = re.compile(r"^(\d{2})[.、]?\s+(?=\S)")
QUANTITY = re.compile(r"^\d+\s+(?:[pnuµμmkM]?(?:A|V|W|F|H|Ω|Hz)|%)(?:\s|$)")
LEFT, RIGHT = 35, 1140
NOTES_BOTTOM, BODY_BOTTOM, BODY_TOP, PAGE_TOP = 230, 310, 735, 785
MIN_SIZE = 7
ROW_TOLERANCE = 5


def _visible_labels(texts, attributes):
    for uid, obj in texts:
        value = str(obj.get("value") or "").strip()
        if value:
            yield f"TEXT {uid}", obj, value
    for uid, attrs in attributes.items():
        values = {a.get("key"): str(a.get("value") or "") for a in attrs}
        for attr in attrs:
            key = attr.get("key", "")
            value = values[key] if attr.get("valueVisible") and key in values else ""
            ref = re.fullmatch(r"=\{([^}]+)\}", value)
            if ref:
                value = values.get(ref[1]) or value
            if attr.get("keyVisible"):
                value = f"{key} {value}".strip()
            if value:
                yield f"{uid}.{key}", attr, value


def _bounds(obj, value):
    """Conservative ink estimate for horizontal text with explicit size and alignment."""
    size = obj.get("fontSize")
    align = obj.get("align") or ""
    if not size or not align or obj.get("rotation") or "\n" in value:
        return None
    horizontal = {"LEFT": 0, "CENTER": .5, "RIGHT": 1}
    vertical = {"BOTTOM": 0, "MIDDLE": .5, "TOP": 1}
    h, _, v = align.partition("_")
    if h not in horizontal or v not in vertical:
        return None
    # Do not assign one full CJK cell to every Latin letter.
    width = size * sum(.94 if unicodedata.east_asian_width(c) in "WF" else .5 for c in value)
    height = size * .9
    x, y = obj["x"] - horizontal[h] * width, obj["y"] - vertical[v] * height
    return x, y, x + width, y + height


def _overlap(left, right):
    a, b, c, d = left
    x, y, u, v = right
    return min(c, u) - max(a, x) > 1 and min(d, v) - max(b, y) > 1


def _crossing(bounds, segments):
    x0, y0, x1, y1 = bounds
    for wid, ax, ay, bx, by in segments:
        if ay == by and y0 < ay < y1 and min(max(ax, bx), x1) > max(min(ax, bx), x0):
            return wid
        if ax == bx and x0 < ax < x1 and min(max(ay, by), y1) > max(min(ay, by), y0):
            return wid
    return None


def _check_labels(labels, segments, issues):
    boxes, anchors = [], {}
    uncertain = 0
    for uid, obj, value in labels:
        name = f"{uid} '{value[:28]}'"
        x, y, size = obj.get("x"), obj.get("y"), obj.get("fontSize")
        if size is not None and size < MIN_SIZE:
            issues.append(("ERROR", "SCH-RD-04", f"{name} size {size:g} < {MIN_SIZE}"))
        if x is None or y is None:
            uncertain += 1
            continue
        if not (LEFT <= x <= RIGHT and NOTES_BOTTOM <= y <= PAGE_TOP):
            issues.append(("ERROR", "SCH-RD-03", f"{name} anchor ({x},{y}) outside safe area"))
        anchor = (x, y, obj.get("align"), obj.get("rotation") or 0)
        if anchor in anchors:
            issues.append(("ERROR", "SCH-RD-05", f"{name} shares ({x},{y}) with {anchors[anchor]}"))
            continue
        anchors[anchor] = name
        b = _bounds(obj, value)
        if not b:
            uncertain += 1
            continue
        x0, y0, x1, y1 = b
        if x0 < LEFT - 1 or x1 > RIGHT + 1 or y0 < NOTES_BOTTOM - 1 or y1 > PAGE_TOP + 1:
            issues.append(("WARN", "SCH-RD-03", f"{name} may extend outside safe area"))
        for other, other_bounds in boxes:
            if _overlap(b, other_bounds):
                issues.append(("WARN", "SCH-RD-05", f"Possible text overlap: {name} / {other}"))
        boxes.append((name, b))
        wid = _crossing(b, segments)
        if wid is not None:
            issues.append(("WARN", "SCH-RD-06", f"{name} may overlap wire {wid} at ({x},{y})"))
    if uncertain:
        issues.append(("WARN", "SCH-RD-07", f"Inspect {uncertain} label(s) in native view: "
                       "implicit position/font/alignment, rotation or multiple lines"))


def _heading_rows(texts, issues):
    titles, headings, notes = [], [], []
    for uid, obj in texts:
        value = str(obj.get("value") or "").strip()
        x, y = obj.get("x"), obj.get("y")
        if not value or x is None or y is None:
            continue
        size = obj.get("fontSize") or 0
        if BODY_TOP < y <= PAGE_TOP and obj.get("fontWeight") and size >= 15:
            titles.append(uid)
        elif NOTES_BOTTOM <= y < BODY_BOTTOM:
            notes.append(uid)
        elif BODY_BOTTOM <= y <= BODY_TOP:
            match = HEADING.match(value)
            if match and not QUANTITY.match(value):
                headings.append((x, y, int(match[1]), uid))
                if size < 11 or not obj.get("fontWeight") or obj.get("rotation"):
                    issues.append(("ERROR", "SCH-RD-02", f"Heading '{value}' must be horizontal, bold and >= 11"))
    if len(titles) != 1:
        issues.append(("ERROR", "SCH-RD-01", f"Expected one bold page title >= 15 above Y={BODY_TOP}, got {len(titles)}"))
    if not notes:
        issues.append(("WARN", "SCH-RD-08", "No note in the footer. Verify key values, ports or test points."))
    rows = []
    for item in sorted(headings, key=lambda h: -h[1]):
        if not rows or rows[-1][0][1] - item[1] > ROW_TOLERANCE:
            rows.append([])
        rows[-1].append(item)
    if not 1 <= len(rows) <= 2 or any(len(row) > 3 for row in rows):
        issues.append(("ERROR", "SCH-RD-02", "Use one or two rows of 1-3 numbered headings (01, 02, ...)"))
    numbers = [h[2] for row in rows for h in sorted(row)]
    if numbers != list(range(1, len(numbers) + 1)):
        issues.append(("ERROR", "SCH-RD-02", f"Heading order must run left to right, then down from 01. Found {numbers}"))
    return [(min(h[1] for h in row) - 5, max(h[1] for h in row) + 15) for row in rows]


def check_readability(texts, rects, components, bodies, attributes, wire_lines, issues):
    """Check layout only. Never infer connectivity or change the document."""
    bands = _heading_rows(texts, issues)
    segments = [(wid, s["startX"], s["startY"], s["endX"], s["endY"])
                for wid, lines in wire_lines.items() for s in lines]
    if not segments:
        issues.append(("ERROR", "SCH-RD-09", "No electrical wire segments found"))
    if any(r.get("strokeStyle") == "SHORT_DASH" and
           (r.get("strokeColor") or "").upper() == "#4A7EBB" for _, r in rects):
        issues.append(("WARN", "SCH-RD-02", "Legacy module frames detected. Use open columns or --profile classic."))

    # Keep annotations out of the electrical geometry. Adjacent columns within one
    # row deliberately have no boundary: the main path should remain continuous.
    def check_span(name, x1, y1, x2, y2):
        low, high = sorted((y1, y2))
        if min(x1, x2) < LEFT or max(x1, x2) > RIGHT or low < BODY_BOTTOM or high > BODY_TOP:
            issues.append(("ERROR", "SCH-RD-03", f"{name} outside circuit area at ({x1},{y1})-({x2},{y2})"))
        elif any(low <= b and high >= a for a, b in bands):
            issues.append(("ERROR", "SCH-RD-03", f"{name} crosses a heading band at ({x1},{y1})-({x2},{y2})"))

    for uid, x, y in components:
        check_span(uid, x, y, x, y)
    # Only compare actual rectangular symbol primitives. A loose box around
    # every pin of a non-rectangular part would produce spurious collisions.
    for index, (cid, name, bounds) in enumerate(bodies):
        check_span(name, *bounds)
        wid = _crossing(bounds, segments)
        if wid is not None:
            issues.append(("WARN", "SCH-RD-10", f"Wire {wid} crosses {name} symbol rectangle {bounds}"))
        for other_id, other, box in bodies[:index]:
            if cid != other_id and _overlap(bounds, box):
                issues.append(("WARN", "SCH-RD-10", f"Check overlapping symbol rectangles: {name} / {other}"))
    for wid, x1, y1, x2, y2 in segments:
        check_span(f"Wire {wid}", x1, y1, x2, y2)
    _check_labels(_visible_labels(texts, attributes), segments, issues)
