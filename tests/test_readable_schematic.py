"""The default schematic profile follows a circuit across one or two open rows."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree

if __package__:
    from .test_sch_rules import _build_minimal_esch2, _rec, check_sch_rules
else:
    from test_sch_rules import _build_minimal_esch2, _rec, check_sch_rules


def _readable_sheet(**kwargs):
    """An in-memory parser fixture, not an importable electrical design."""
    records = []
    for line in _build_minimal_esch2(**kwargs).splitlines():
        header, data = map(json.loads, line[:-1].split("||", 1))
        uid = header.get("id")
        if uid in ("r1", "t1"):
            continue  # deliberately no dashed rectangle
        if uid in ("a_u1_d", "a_u1_n"):
            data.update(x=180, y=655 if uid == "a_u1_d" else 580, fontSize=9, align="LEFT_BOTTOM")
        records.append(_rec(header, data))
    return "\n".join(records) + "\n" + "".join((
        _text("page", "控制与供电", 40, 760, 17, True),
        _text("sheet", "CTRL  /  01", 1000, 760),
        _text("title1", "01 输入与保护", 40, 710, 12, True),
        _text("title2", "02 信号输出", 460, 710, 12, True),
        _text("title3", "03 监测接口", 40, 500, 12, True),
        _text("note", "3.3 V 电源，见 TP101", 40, 270),
    ))


def _text(uid, value, x, y, size=9, bold=False, **extra):
    body = dict(value=value, x=x, y=y, fontSize=size, fontWeight=bold, align="LEFT_BOTTOM")
    return _rec({"type": "TEXT", "id": uid, "ticket": 2}, {**body, **extra}) + "\n"


class TestReadableSchematic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "1_CTRL.esch2"

    def issues(self, content):
        self.path.write_text(content, encoding="utf-8")
        return check_sch_rules.check_sheet(self.path)[1]

    def codes(self, content):
        return {code for _, code, _ in self.issues(content)}

    def test_open_columns_continuous_wire_no_red_requirement(self):
        self.assertEqual(self.issues(_readable_sheet(cross_box_wire=True, sig_wire_green=True,
                                                     pwr_wire_color=None, pwr_wire_width=1)), [])

    def test_published_example_titles_follow_default_profile(self):
        svg = Path(check_sch_rules.__file__).parents[1] / "examples" / "readable-power.svg"
        layout = ElementTree.parse(svg)
        labels = [node for node in layout.iter("{http://www.w3.org/2000/svg}text")
                  if node.get("class") in ("title", "head", "foot")]
        self.assertEqual(sum(node.get("class") == "head" for node in labels), 6)
        data = "\n".join(row for row in _readable_sheet().splitlines() if '"type": "TEXT"' not in row) + "\n"
        for i, label in enumerate(labels):
            size = {"title": 20, "head": 13, "foot": 12}[label.get("class")]
            data += _text(str(i), "".join(label.itertext()), int(label.get("x")),
                          805 - int(label.get("y")), size, True)
        self.assertEqual(self.issues(data), [])

    def test_key_net_name_is_allowed_and_checked_for_obstruction(self):
        def net(y):
            return _rec({"type": "ATTR", "id": "a_net"}, {
                "parentId": "w_sig", "x": 225, "y": y, "key": "NET", "value": "SENSE",
                "fontSize": 9, "align": "LEFT_BOTTOM", "valueVisible": True})
        self.assertEqual(self.issues(_readable_sheet() + net(630)), [])
        self.assertIn("SCH-RD-06", self.codes(_readable_sheet() + net(615)))

    def test_annotation_is_not_a_heading(self):
        text = _text("side", "12.5 mA 典型值", 640, 380) + _text("pin", "3.3 V", 780, 380)
        text += _text("supply", "12 V 输入电压", 830, 380) + _text("r", "10 kΩ", 935, 380)
        self.assertEqual(self.issues(_readable_sheet() + text), [])

    def test_one_function_is_valid(self):
        self.assertEqual(self.issues(_readable_sheet() + _text("title2", "", 0, 0)
                                     + _text("title3", "", 0, 0)), [])

    def test_missing_title_and_empty_page(self):
        self.assertIn("SCH-RD-01", self.codes(_readable_sheet() + _text("page", "", 40, 760)))
        empty = _readable_sheet().replace('"type": "WIRE"', '"type": "UNUSED"')
        self.assertIn("SCH-RD-09", self.codes(empty))

    def test_order_and_row_density(self):
        for extra in (_text("title1", "03 保护", 40, 710, 12, True),
                      _text("title3", "03 采样", 40, 490, 8),
                      _text("four", "04 调试", 40, 370, 12, True),
                      _text("misaligned", "04 传感", 800, 701, 12, True)):
            with self.subTest(extra=extra):
                self.assertIn("SCH-RD-02", self.codes(_readable_sheet() + extra))

    def test_identical_anchors_and_estimated_cjk_collision(self):
        for x in (180, 186):
            overlay = _text("overlay", "遮盖位号", x, 655)
            self.assertIn("SCH-RD-05", self.codes(_readable_sheet() + overlay))

    def test_small_text_and_wire_through_label(self):
        issues = self.codes(_readable_sheet() + _text("small", "过小", 55, 270, 5)
                            + _text("wire", "压线", 235, 616, align="RIGHT_BOTTOM"))
        self.assertTrue({"SCH-RD-04", "SCH-RD-06"} <= issues)

    def test_vertical_wire_through_label_and_row_title(self):
        extra = _rec({"type": "LINE", "id": "l_other", "ticket": 2},
                     {"lineGroup": "w_sig", "startX": 230, "startY": 620, "endX": 230, "endY": 420})
        codes = self.codes(_readable_sheet() + _text("sensor", "SENSE", 220, 550) + extra + "\n")
        self.assertTrue({"SCH-RD-03", "SCH-RD-06"} <= codes)

    def test_unknown_geometry_and_footer(self):
        self.assertTrue({"SCH-RD-07", "SCH-RD-08"} <= self.codes(
            _readable_sheet() + _text("note", "", 0, 0) + _text("r", "旋转", 65, 390, rotation=90)))

    def test_wire_crosses_symbol_interior_but_edge_contact_is_allowed(self):
        box = _rec({"type": "RECT", "id": "body"}, {
            "dotX1": 15, "dotY1": -14, "dotX2": -15, "dotY2": 14})
        rows = _readable_sheet().splitlines()
        pin = next(i for i, line in enumerate(rows) if '"type": "PIN"' in line)
        rows.insert(pin, box)
        data = "\n".join(rows) + "\n"
        for y, expected in [(620, True), (640, False)]:
            line = _rec({"type": "LINE", "id": "l_body"},
                        {"lineGroup": "w_sig", "startX": 165, "startY": y, "endX": 235, "endY": y})
            self.assertEqual("SCH-RD-10" in self.codes(data + line + "\n"), expected)
        edge = _rec({"type": "LINE", "id": "l_edge"},
                    {"lineGroup": "w_sig", "startX": 215, "startY": 620, "endX": 235, "endY": 620})
        self.assertNotIn("SCH-RD-10", self.codes(data + edge + "\n"))

    def test_overlapping_symbol_rectangles(self):
        rows = _readable_sheet().splitlines()
        pin = next(i for i, line in enumerate(rows) if '"type": "PIN"' in line)
        rows.insert(pin, _rec({"type": "RECT", "id": "b"},
                              {"dotX1": -10, "dotY1": 10, "dotX2": 10, "dotY2": -10}))
        rows.append(_rec({"type": "COMPONENT", "id": "u2"}, {"x": 205, "y": 620}))
        for key, value in [("Symbol", "sym_u1"), ("Name", "DEMO"), ("Designator", "U2")]:
            rows.append(_rec({"type": "ATTR", "id": "u2_" + key},
                             {"parentId": "u2", "key": key, "value": value, "valueVisible": key != "Symbol"}))
        self.assertIn("SCH-RD-10", self.codes("\n".join(rows)))

    def test_visible_attributes_only(self):
        hidden = _rec({"type": "ATTR", "id": "a_u1_fp", "ticket": 2},
                      {"parentId": "c_u1", "key": "Footprint", "value": "SOIC", "valueVisible": False,
                       "x": 180, "y": 655, "fontSize": 4, "align": "LEFT_BOTTOM"})
        self.assertEqual(self.issues(_readable_sheet() + hidden + "\n"), [])
        self.assertIn("SCH-LB-01", self.codes(_readable_sheet().replace('"key": "Name"', '"key": "Other"')))

    def test_common_geometry_and_symbol_rules_still_apply(self):
        data = _readable_sheet(sig_wire_diagonal=True, direct_netflag_on_pin=True,
                               comp_mirror=False, expose_footprint=True, ground_sym_for_pgnd="Ground-GND")
        self.assertTrue({"SCH-WR-03", "SCH-NF-01", "SCH-LB-02", "SCH-NF-04"} <= self.codes(data))

    def test_cli_default_strict_and_classic(self):
        def run(*args):
            return subprocess.run([sys.executable, "-X", "utf8", check_sch_rules.__file__,
                                   str(self.path), *args], capture_output=True, encoding="utf-8")
        self.issues(_readable_sheet())
        self.assertEqual(run().returncode, 0)
        self.assertIn("SCH-BX-01", run("--profile", "classic").stdout)
        self.issues(_readable_sheet() + _text("note", "", 0, 0))
        self.assertIn("REVIEW", run().stdout)
        self.assertEqual(run("--strict").returncode, 1)
        self.path.write_text("broken||record|\n", encoding="utf-8")
        self.assertIn("SCH-SH-00", run().stdout)
        self.assertEqual(run().returncode, 1)
