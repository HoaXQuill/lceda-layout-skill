"""v0.7.0 融合版本专项回归测试：覆盖 DFM-01/PW-10/RT-23、安全边界、visual_report、auto_cleaner 与 CLI Fail-Closed。"""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import auto_cleaner
import cli_bridge
import epru_reader
import gerber_gate
import route_score
import visual_report

RULES = ROOT / "rules/lceda-rules.yaml"


def _make_sample_epro2_zip(dst: Path) -> None:
    """构造最小合法 .epro2 压缩包（含 2 SMD 焊盘、主干碎段、悬空短线头、并行重叠冗余线与盘中孔）。"""
    epru_lines = [
        '{"type":"DOCHEAD","ticket":1}||{"docType":"FOOTPRINT","uuid":"fp_u1"}|',
        '{"type":"PAD","ticket":2,"id":"p1"}||{"layerId":1,"num":"1","centerX":0,"centerY":0,"padAngle":0,"hole":{"holeType":"ROUND","width":0,"height":0},"defaultPad":{"padType":"RECT","width":40,"height":40}}|',
        '{"type":"PAD","ticket":3,"id":"p2"}||{"layerId":1,"num":"2","centerX":393.7008,"centerY":0,"padAngle":0,"hole":null,"defaultPad":{"padType":"RECT","width":40,"height":40}}|',
        '{"type":"DOCHEAD","ticket":4}||{"docType":"PCB"}|',
        '{"type":"LAYER","ticket":5,"id":"[\\"LAYER\\",1]"}||{"use":true,"layerType":"SIGNAL","layerName":"TopLayer"}|',
        '{"type":"POLY","ticket":6,"id":"outline"}||{"layerId":11,"path":["R",0,1000,2000,1000,0,0]}|',
        '{"type":"COMPONENT","ticket":7,"id":"c1"}||{"layerId":1,"x":0,"y":0,"angle":0,"attrs":{"Designator":"U1"}}|',
        '{"type":"ATTR","ticket":8,"id":"a1"}||{"parentId":"c1","key":"Footprint","value":"fp_u1"}|',
        '{"type":"PAD_NET","ticket":9,"id":"[\\"PAD_NET\\",\\"c1\\",\\"1\\",\\"p1\\"]"}||{"padNet":"SIG"}|',
        '{"type":"PAD_NET","ticket":10,"id":"[\\"PAD_NET\\",\\"c1\\",\\"2\\",\\"p2\\"]"}||{"padNet":"SIG"}|',
        '{"type":"VIA","ticket":11,"id":"v_vip"}||{"netName":"SIG","centerX":0,"centerY":0,"holeDiameter":11.811,"viaDiameter":23.622,"viaType":"NORMAL"}|',
        '{"type":"LINE","ticket":12,"id":"l_main1"}||{"netName":"SIG","layerId":1,"width":10.0,"startX":0.0,"startY":0.0,"endX":196.85,"endY":0.0}|',
        '{"type":"LINE","ticket":13,"id":"l_main2"}||{"netName":"SIG","layerId":1,"width":10.0,"startX":196.85,"startY":0.0,"endX":393.7008,"endY":0.0}|',
        '{"type":"LINE","ticket":14,"id":"l_stub"}||{"netName":"SIG","layerId":1,"width":10.0,"startX":196.85,"startY":0.0,"endX":196.85,"endY":7.87}|',
        '{"type":"LINE","ticket":15,"id":"l_dup"}||{"netName":"SIG","layerId":1,"width":10.0,"startX":50.0,"startY":1.0,"endX":150.0,"endY":1.0}|',
        '{"type":"REGION","ticket":16,"id":"reg1"}||{"name":"KO1","regionType":"KEEPOUT","prohibitType":["TRACK"],"layerId":1,"path":[[0,0,"L",100,0,100,100,0,100]]}|',
    ]
    with zipfile.ZipFile(dst, "w") as zf:
        zf.writestr("project2.json", json.dumps({"title": "demo_v070"}))
        zf.writestr("PCB1.epru", "\n".join(epru_lines) + "\n")


class TestV070Fusion(unittest.TestCase):
    def test_14_active_rules_loaded_and_dfm_pw_rt23_triggered(self):
        rules = route_score.load_rules_yaml(RULES)
        active_ids = {rid for rid, r in rules["rules"].items() if r.get("status") == "active"}
        self.assertEqual(len(active_ids), 14)
        for expected in ("DFM-01", "PW-10", "RT-23", "RT-35", "RT-36", "RT-39", "CU-14"):
            self.assertIn(expected, active_ids)

        synthetic_board = {
            "source_file": "synthetic_v070.epcb2",
            "board_outline_mm": {"min_x_mm": 0.0, "min_y_mm": 0.0, "max_x_mm": 50.0, "max_y_mm": 40.0, "width_mm": 50.0, "height_mm": 40.0},
            "layers": [{"layer_id": 1, "layer_name": "TopLayer"}],
            "components": [],
            "pads": [
                {"component_id": "u1", "designator": "U1", "pad_num": "1", "net": "NET_A", "layer_id": 1, "pad_type": "SMD", "x_mm": 10.0, "y_mm": 10.0, "width_mm": 1.0, "height_mm": 1.0, "hole_mm": 0.0, "angle_deg": 0.0},
                {"component_id": "u1", "designator": "U1", "pad_num": "2", "net": "NET_A", "layer_id": 1, "pad_type": "SMD", "x_mm": 20.0, "y_mm": 10.0, "width_mm": 1.0, "height_mm": 1.0, "hole_mm": 0.0, "angle_deg": 0.0},
            ],
            "vias": [
                {"id": "v1", "net": "NET_A", "x_mm": 10.0, "y_mm": 10.0, "hole_mm": 0.3, "diameter_mm": 0.6},
            ],
            "lines": [
                {"id": "l_stub", "net": "NET_A", "layer_id": 1, "start_mm": [20.0, 10.0], "end_mm": [25.0, 10.0], "width_mm": 0.25, "length_mm": 5.0, "angle_deg": 0.0},
                {"id": "l_par1", "net": "NET_B", "layer_id": 1, "start_mm": [5.0, 30.0], "end_mm": [15.0, 30.0], "width_mm": 0.25, "length_mm": 10.0, "angle_deg": 0.0},
                {"id": "l_par2", "net": "NET_B", "layer_id": 1, "start_mm": [7.0, 30.3], "end_mm": [13.0, 30.3], "width_mm": 0.25, "length_mm": 6.0, "angle_deg": 0.0},
            ],
            "pours": [
                {"id": "pr_sw", "name": "BUCK_SW_POUR", "net": "BUCK_SW", "layer_id": 1, "area_mm2": 120.0, "geometry_exact": True, "points_mm": [[0, 0], [12, 0], [12, 10], [0, 10]]},
            ],
        }
        audit = route_score.evaluate_board(synthetic_board, rules)
        m = audit["metrics"]
        self.assertEqual(audit["score_model"], "fused-v0.7.0")
        self.assertEqual(m["via_in_pad_count"], 1)
        self.assertGreaterEqual(m["dangling_stub_count"], 1)
        self.assertEqual(m["sw_pour_oversize_count"], 1)
        self.assertEqual(m["parallel_redundant_count"], 1)

    def test_via_process_exception_requires_explicit_matching_net(self):
        p = {"pad_type": "SMD", "net": "GND", "x_mm": 0, "y_mm": 0, "width_mm": 1, "height_mm": 1}
        v = {"id": "v1", "net": "GND", "x_mm": 0, "y_mm": 0, "hole_mm": 0.3}
        board = {"pads": [p], "vias": [v]}
        rules = route_score.load_rules_yaml(RULES)
        self.assertEqual(route_score.evaluate_board(board, rules)["metrics"]["via_in_pad_count"], 1)
        board["fabrication"] = {"resin_plugged_via_ids": ["v1"]}
        m = route_score.evaluate_board(board, rules)["metrics"]
        self.assertEqual(m["via_in_pad_count"], 0)
        self.assertEqual(m["via_in_pad_declared_count"], 1)
        p["net"] = "OTHER"
        self.assertEqual(route_score.evaluate_board(board, rules)["metrics"]["via_in_pad_count"], 1)

    def test_complex_pour_not_silently_passed(self):
        self.assertTrue(epru_reader._simple_polygon_path([[0, 0, "L", 100, 0, 100, 100, 0, 100]]))
        self.assertTrue(epru_reader._simple_polygon_path([["R", 0, 100, 100, 100, 0, 0]]))
        self.assertFalse(epru_reader._simple_polygon_path([[0, 0, 1, 0, 1, 1], [0.2, 0.2, 0.8, 0.2, 0.8, 0.8]]))
        self.assertFalse(epru_reader._simple_polygon_path([0, 0, "ARC", 90, 1, 1]))
        a = route_score.evaluate_board(
            {"pours": [{"net": "SW", "area_mm2": 90, "geometry_exact": False}]},
            route_score.load_rules_yaml(RULES),
        )
        self.assertEqual(a["metrics"]["sw_pour_unverified_count"], 1)
        self.assertEqual(a["metrics"]["sw_pour_oversize_count"], 0)

    def test_epru_reader_safety_zero_hole_smd_and_multi_pcb_reject(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "two.zip"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("a.epcb2", "")
                z.writestr("b.epru", "")
            with self.assertRaisesRegex(ValueError, "多个 PCB"):
                epru_reader.parse_epru(p)

            sample = Path(d) / "sample.epro2"
            _make_sample_epro2_zip(sample)
            b = epru_reader.parse_epru(sample)
            self.assertEqual(b["parse_stats"]["parse_errors"], 0)
            self.assertEqual(b["summary"]["smd_pad_count"], 2)  # hole={width:0,height:0} 正确判为 SMD
            self.assertEqual(b["summary"]["region_count"], 1)
            self.assertEqual(b["layers"][0]["layer_id"], 1)

    def test_score_models_cannot_be_mixed(self):
        with self.assertRaisesRegex(ValueError, "版本不一致"):
            route_score.compare_audits({"cost_score": {"total": 0}}, {"score_model": "fused-v0.7.0", "cost_score": {"total": 1}})

    def test_visual_report_safety_and_end_to_end(self):
        empty_html = visual_report.render_html_report({}, {})
        self.assertIn("不代表全部规则通过", empty_html)
        self.assertIn("仅显示审计样本", empty_html)
        self.assertIn("RT-35", empty_html)
        self.assertIn("RT-39", empty_html)

        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "sample.epro2"
            _make_sample_epro2_zip(src)
            with self.assertRaises(ValueError):
                visual_report.generate_report_from_project(src, RULES, src)
            out_html = Path(td) / "report.html"
            res = visual_report.generate_report_from_project(src, RULES, out_html)
            self.assertTrue(out_html.is_file())
            txt = out_html.read_text(encoding="utf-8")
            self.assertIn('<svg id="pcbSvg"', txt)
            self.assertIn("DFM-01", txt)
            self.assertEqual(res["audit"]["metrics"]["via_in_pad_count"], 1)

    def test_auto_cleaner_review_default_and_experimental_copy(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "sample.epro2"
            _make_sample_epro2_zip(src)
            original_hash = hashlib.sha256(src.read_bytes()).hexdigest()
            out = Path(td) / "candidate.epro2"

            r_rev = auto_cleaner.clean_epro2_clone(src, out, RULES)
            self.assertEqual(r_rev["mode"], "review_only")
            self.assertFalse(out.exists())
            self.assertEqual(r_rev["clean_stats"]["stubs_removed"], 1)
            self.assertEqual(r_rev["clean_stats"]["collinear_merged"], 1)
            self.assertEqual(r_rev["clean_stats"]["parallel_removed"], 1)

            r_exp = auto_cleaner.clean_epro2_clone(src, out, RULES, experimental_apply=True)
            self.assertEqual(r_exp["mode"], "experimental_copy")
            self.assertTrue(r_exp["requires_official_drc"])
            self.assertTrue(out.is_file())
            self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), original_hash)

            with self.assertRaises(FileExistsError):
                auto_cleaner.clean_epro2_clone(src, out, RULES, experimental_apply=True)

        recs = [{"id": "locked", "body": {"netName": "SIG", "layerId": 1, "width": 10, "startX": 0, "startY": 0, "endX": 1, "endY": 0, "locked": True}}]
        deleted, changed, _ = auto_cleaner._clean_pcb_line_records(recs, {})
        self.assertNotIn("locked", deleted)
        self.assertNotIn("locked", changed)

    def test_gerber_gate_ignores_standalone_pads_and_detects_duplicates(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            board_json = td_p / "board.json"
            board_json.write_text(
                json.dumps({
                    "source_file": "demo.epro2",
                    "board_outline_mm": {"width_mm": 50.0, "height_mm": 40.0},
                    "summary": {"via_count": 1, "component_count": 2},
                    "components": [{"designator": "U1"}, {"designator": "R1"}],
                }),
                encoding="utf-8",
            )
            gerber_zip = td_p / "gerber.zip"
            with zipfile.ZipFile(gerber_zip, "w") as zf:
                zf.writestr("Gerber_BoardOutlineLayer.GKO", "%FSLAX45Y45*%\n%MOMM*%\nX0Y0D02*\nX5000000Y4000000D01*\n")
                zf.writestr("Drill_PTH_Through_Via.DRL", "M48\nMETRIC\nT1C0.3048\n%\nT1\nX10Y10\n")
                zf.writestr("Gerber_TopLayer.GTL", "G04 top*\n")
                zf.writestr("FlyingProbeTesting.json", json.dumps({
                    "components": {"fields": ["COMPONENT_NO", "COMPONENT_NAME"], "rows": [[1, "U1"], [2, "R1"], [3, "PAD1"], [4, "PAD2"]]}
                }))
            res = gerber_gate.verify_gerber_consistency(board_json, gerber_zip)
            self.assertTrue(res["passed"])
            self.assertEqual(res["checks"]["components"]["ignored_standalone_pads"], ["PAD1", "PAD2"])

    def test_cli_bridge_fail_closed_and_alias(self):
        with patch("cli_bridge.shutil.which", return_value="/test/lceda-pro"), patch.dict("os.environ", {"LCEDA_PRO_CLI": ""}):
            self.assertEqual(cli_bridge.detect_default_cli(), "/test/lceda-pro")

        for payload in (
            {"ok": False, "result": {"json": {"ok": False, "error": {"code": "REQUEST_TIMEOUT"}}}},
            {"ok": True, "result": {"json": {"ok": True, "value": {"passed": False, "warnPassed": True, "ratTotal": 0, "repourOk": 10, "repourErr": None}}}},
            {"ok": True, "result": {"json": {"ok": True, "value": {"passed": True, "warnPassed": False, "ratTotal": 0, "repourOk": 10, "repourErr": None}}}},
            {"ok": True, "result": {"json": {"ok": True, "value": {"passed": True, "warnPassed": True, "ratTotal": 1, "repourOk": 10, "repourErr": None}}}},
            {"ok": True, "result": {"json": {"ok": True, "value": {"passed": True, "warnPassed": True, "ratTotal": 0, "repourOk": None, "repourErr": "failed"}}}},
        ):
            with contextlib.redirect_stdout(io.StringIO()), patch("cli_bridge.run_drc_and_repour", return_value=payload), patch("sys.argv", ["cli_bridge.py", "--drc", "board.eprj3"]):
                with self.assertRaises(SystemExit) as e:
                    cli_bridge.main()
                self.assertNotEqual(e.exception.code, 0)

        success = {"ok": True, "result": {"json": {"ok": True, "value": {"passed": True, "warnPassed": True, "ratTotal": 0, "repourOk": 33, "repourErr": None}}}}
        with contextlib.redirect_stdout(io.StringIO()), patch("cli_bridge.run_drc_and_repour", return_value=success), patch("sys.argv", ["cli_bridge.py", "--drc", "board.eprj3"]):
            cli_bridge.main()
        self.assertTrue(success["verified"])


if __name__ == "__main__":
    unittest.main()
