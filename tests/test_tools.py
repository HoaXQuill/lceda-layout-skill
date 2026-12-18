"""自动化单元测试：覆盖 epru_reader、route_score、drc_triage、cli_bridge、extract_layout 与 gerber_gate。"""

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import cli_bridge
import drc_triage
import epru_reader
import extract_layout
import route_score


class TestEpruUnitConversion(unittest.TestCase):
    def test_rule_unit_trap_conversion(self):
        # RULE 字段写着 unit="mm"，但实际数值为 mil（11.811 mil = 0.300 mm）
        sample = {"unit": "mm", "holeClearance": 11.811, "minRadius": 9.8425, "layerId": 1}
        converted = epru_reader._convert_rule_values_from_mil(sample)
        self.assertAlmostEqual(converted["holeClearance"], 0.3, places=3)
        self.assertAlmostEqual(converted["minRadius"], 0.25, places=3)
        self.assertEqual(converted["layerId"], 1)

    def test_case1_expected_board_json_integrity(self):
        board_path = ROOT / "cases/case1_dual_foc_6layer/expected/board.json"
        board = json.loads(board_path.read_text(encoding="utf-8"))
        self.assertEqual(board["parse_stats"]["parse_errors"], 0)
        self.assertEqual(board["summary"]["component_count"], 133)
        self.assertEqual(board["summary"]["line_count"], 1834)
        self.assertEqual(board["summary"]["via_count"], 364)
        self.assertAlmostEqual(board["board_outline_mm"]["width_mm"], 62.0, places=2)
        self.assertAlmostEqual(board["board_outline_mm"]["height_mm"], 42.0, places=2)

    def test_eprj3_compaction_and_pads_pours_end_to_end(self):
        """验证 .eprj3/.epcb2 增量墓碑压缩、封装焊盘世界坐标变换、POUR 顶左矩形解析并直接触发 RT-35/RT-36/CU-14。"""
        epcb_lines = [
            '{"type":"DOCHEAD","ticket":1}||{"docType":"FOOTPRINT","uuid":"fp_res"}|',
            '{"type":"PAD","ticket":2,"id":"p1"}||{"layerId":1,"num":"1","centerX":-40,"centerY":0,"padAngle":0,"hole":null,"defaultPad":{"padType":"RECT","width":30,"height":40}}|',
            '{"type":"PAD","ticket":3,"id":"p2"}||{"layerId":1,"num":"2","centerX":40,"centerY":0,"padAngle":0,"hole":null,"defaultPad":{"padType":"RECT","width":30,"height":40}}|',
            '{"type":"DOCHEAD","ticket":4}||{"docType":"PCB"}|',
            '{"type":"LAYER","ticket":5,"id":"1"}||{"layerId":1,"use":true,"layerType":"SIGNAL","layerName":"TopLayer"}|',
            '{"type":"POLY","ticket":6,"id":"outline"}||{"layerId":11,"path":[0,0,"L",0,1000,1000,1000,1000,0,0,0]}|',
            # 组件 R1 位于 (500, 500) mil，旋转 90° -> p1=(500, 460) mil=(12.7, 11.684)mm，p2=(500, 540) mil=(12.7, 13.716)mm
            '{"type":"COMPONENT","ticket":7,"id":"c1"}||{"layerId":1,"x":500,"y":500,"angle":90,"attrs":{}}|',
            '{"type":"ATTR","ticket":8,"id":"a_fp"}||{"parentId":"c1","key":"Footprint","value":"fp_res"}|',
            '{"type":"ATTR","ticket":9,"id":"a_des"}||{"parentId":"c1","key":"Designator","value":"R1"}|',
            '{"type":"PAD_NET","ticket":10,"id":"[\\"PAD_NET\\",\\"c1\\",\\"1\\",\\"p1\\"]"}||{"padNet":"SIG1"}|',
            '{"type":"PAD_NET","ticket":11,"id":"[\\"PAD_NET\\",\\"c1\\",\\"2\\",\\"p2\\"]"}||{"padNet":"SW1"}|',
            # 一条先写后删（空体墓碑）的历史旧线，压缩后应被清除
            '{"type":"LINE","ticket":12,"id":"dead_ln"}||{"netName":"SIG1","layerId":1,"startX":0,"startY":0,"endX":100,"endY":37,"width":10}|',
            '{"type":"LINE","ticket":13,"id":"dead_ln"}||{}|',
            # 违规 RT-35：从 p1 (500, 460) 伸出的悬空死端残桩（终点 (450, 460) 无连接）
            '{"type":"LINE","ticket":14,"id":"stub_ln"}||{"netName":"SIG1","layerId":1,"startX":500,"startY":460,"endX":450,"endY":460,"width":8}|',
            # 两个嵌套重复铺铜（R 矩形：顶左 (100, 900) 宽 300 高 200 -> x=[100..400], y=[700..900] mil）
            '{"type":"POUR","ticket":15,"id":"pr_big"}||{"netName":"SW1","layerId":1,"name":"SW_BIG","path":[["R",100,900,300,200,0,0]],"pourType":{"pourType":"SOLID"}}|',
            '{"type":"POUR","ticket":16,"id":"pr_dup"}||{"netName":"SW1","layerId":1,"name":"SW_DUP","path":[["R",120,880,200,150,0,0]],"pourType":{"pourType":"SOLID"}}|',
            # 违规 RT-36：完全埋在 pr_big 内的 40 mil (1.016 mm) 粗导线
            '{"type":"LINE","ticket":17,"id":"buried_w"}||{"netName":"SW1","layerId":1,"startX":150,"startY":800,"endX":350,"endY":800,"width":40}|',
        ]
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "pcb").mkdir()
            (td_path / "pcb" / "Board1.epcb2").write_text("\n".join(epcb_lines) + "\n", encoding="utf-8")
            eprj = td_path / "demo.eprj3"
            eprj.write_text(json.dumps({"format": "folder", "profile": {"pcbs": {"u1": {"title": "Board1"}}}}), encoding="utf-8")

            board = epru_reader.parse_epru(eprj)
            self.assertEqual(board["parse_stats"]["parse_errors"], 0)
            self.assertEqual(board["summary"]["line_count"], 2)  # dead_ln 墓碑已清除
            self.assertEqual(board["summary"]["pad_count"], 2)
            self.assertEqual(board["summary"]["pour_count"], 2)
            self.assertEqual(board["components"][0]["designator"], "R1")

            rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
            self.assertEqual(len(rules["rules"]), 23)
            self.assertEqual(rules["rules"]["RT-34"]["status"], "todo")
            self.assertEqual(rules["rules"]["RT-35"]["status"], "active")
            self.assertEqual(rules["rules"]["RT-39"]["status"], "active")
            audit = route_score.evaluate_board(board, rules)
            m = audit["metrics"]
            self.assertTrue(m["stub_check_enabled"])
            self.assertTrue(m["pour_check_enabled"])
            self.assertEqual(m["dangling_stub_count"], 1)
            self.assertEqual(m["duplicate_pour_count"], 1)
            self.assertEqual(m["buried_pour_wide_track_count"], 1)

    def test_bottom_layer_y_mirror_transform_and_asymmetric_sot23(self):
        """验证底层封装（layerId==2）按 EasyEDA Pro 实测 Y 轴镜像 (+lx, -ly) 再旋转 angle。"""
        epcb_lines = [
            '{"type":"DOCHEAD","ticket":1}||{"docType":"FOOTPRINT","uuid":"fp_sot23"}|',
            '{"type":"PAD","ticket":2,"id":"p1"}||{"layerId":1,"num":"1","centerX":-40,"centerY":-50,"padAngle":0,"hole":null,"defaultPad":{"padType":"RECT","width":24,"height":32}}|',
            '{"type":"PAD","ticket":3,"id":"p2"}||{"layerId":1,"num":"2","centerX":40,"centerY":-50,"padAngle":0,"hole":null,"defaultPad":{"padType":"RECT","width":24,"height":32}}|',
            '{"type":"PAD","ticket":4,"id":"p3"}||{"layerId":1,"num":"3","centerX":0,"centerY":50,"padAngle":0,"hole":null,"defaultPad":{"padType":"RECT","width":24,"height":32}}|',
            '{"type":"DOCHEAD","ticket":5}||{"docType":"PCB"}|',
            '{"type":"LAYER","ticket":6,"id":"2"}||{"layerId":2,"use":true,"layerType":"SIGNAL","layerName":"BottomLayer"}|',
            '{"type":"POLY","ticket":7,"id":"outline"}||{"layerId":11,"path":[0,0,"L",0,1000,1000,1000,1000,0,0,0]}|',
            '{"type":"COMPONENT","ticket":8,"id":"d0"}||{"layerId":2,"x":500,"y":500,"angle":0,"attrs":{}}|',
            '{"type":"ATTR","ticket":9,"id":"a0"}||{"parentId":"d0","key":"Footprint","value":"fp_sot23"}|',
            '{"type":"ATTR","ticket":10,"id":"a0d"}||{"parentId":"d0","key":"Designator","value":"D0"}|',
            '{"type":"COMPONENT","ticket":11,"id":"d90"}||{"layerId":2,"x":200,"y":200,"angle":90,"attrs":{}}|',
            '{"type":"ATTR","ticket":12,"id":"a90"}||{"parentId":"d90","key":"Footprint","value":"fp_sot23"}|',
            '{"type":"ATTR","ticket":13,"id":"a90d"}||{"parentId":"d90","key":"Designator","value":"D90"}|',
        ]
        with tempfile.TemporaryDirectory() as td:
            epcb = Path(td) / "bot.epcb2"
            epcb.write_text("\n".join(epcb_lines) + "\n", encoding="utf-8")
            board = epru_reader.parse_epru(epcb)
            by_dp = {(p["designator"], p["pad_num"]): p for p in board["pads"]}
            self.assertEqual(by_dp[("D0", "1")]["layer_id"], 2)
            self.assertAlmostEqual(by_dp[("D0", "1")]["x_mm"], (500 - 40) * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D0", "1")]["y_mm"], (500 + 50) * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D0", "3")]["x_mm"], 500 * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D0", "3")]["y_mm"], (500 - 50) * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D90", "1")]["x_mm"], (200 - 50) * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D90", "1")]["y_mm"], (200 - 40) * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D90", "3")]["x_mm"], (200 + 50) * 0.0254, places=3)
            self.assertAlmostEqual(by_dp[("D90", "3")]["y_mm"], 200 * 0.0254, places=3)


class TestRouteScore(unittest.TestCase):
    def test_load_rules_and_evaluate_case1(self):
        board = json.loads((ROOT / "cases/case1_dual_foc_6layer/expected/board.json").read_text(encoding="utf-8"))
        rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
        audit = route_score.evaluate_board(board, rules)
        m = audit["metrics"]
        self.assertEqual(m["total_lines"], 1834)
        self.assertEqual(m["non_45_segment_count"], 0)
        self.assertEqual(m["fragment_lt_0_5mm_count"], 725)
        self.assertEqual(m["long_diagonal_gt_3mm_count"], 1)
        self.assertEqual(m["component_passthrough_count"], 8)
        self.assertGreater(audit["cost_score"]["total"], 0)

    def test_long_diagonal_and_component_passthrough_detection(self):
        rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
        synthetic_board = {
            "source_file": "synthetic.epro2",
            "layers": [{"layer_id": 1, "layer_name": "TopLayer"}],
            "components": [
                {"id": "c1", "name": "100nF", "layer_id": 1, "x_mm": 10.0, "y_mm": 10.0, "angle_deg": 0.0},
            ],
            "lines": [
                # 横穿 100nF 电容中心 (10,10) 的水平线
                {"id": "l1", "net": "SIG_A", "layer_id": 1, "start_mm": [8.0, 10.0], "end_mm": [12.0, 10.0], "length_mm": 4.0, "angle_deg": 0.0},
                # 5.66mm 长 45° 斜拉线（违反 RT-11B >3.0mm）
                {"id": "l2", "net": "SIG_B", "layer_id": 1, "start_mm": [20.0, 20.0], "end_mm": [24.0, 24.0], "length_mm": 5.657, "angle_deg": 45.0},
                # 1.0mm 短 45° 转角过渡（合法）
                {"id": "l3", "net": "SIG_C", "layer_id": 1, "start_mm": [30.0, 30.0], "end_mm": [30.707, 30.707], "length_mm": 1.0, "angle_deg": 45.0},
            ],
            "vias": [],
        }
        audit = route_score.evaluate_board(synthetic_board, rules)
        m = audit["metrics"]
        self.assertEqual(m["long_diagonal_gt_3mm_count"], 1)
        self.assertEqual(m["component_passthrough_count"], 1)
        self.assertEqual(audit["violations_sample"]["long_diagonal_segments"][0]["net"], "SIG_B")
        self.assertEqual(audit["violations_sample"]["component_passthroughs"][0]["component"], "100nF")

    def test_rt11b_rippled_macro_diagonal_detection(self):
        """验证短阶微锯齿伪装的长斜线（单段均 <=3.0mm 但串成 >5.0mm 斜拉链）可被 macroDiag 精准捕获。"""
        import math
        rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
        pts = [(0.0, 0.0), (1.414, 1.414), (1.564, 1.414), (2.978, 2.828), (2.978, 2.978), (4.392, 4.392), (4.542, 4.392), (5.956, 5.806)]
        lines = []
        for idx in range(len(pts) - 1):
            x1, y1 = pts[idx]
            x2, y2 = pts[idx + 1]
            dx, dy = x2 - x1, y2 - y1
            ang = math.degrees(math.atan2(dy, dx)) % 180.0
            lines.append({
                "id": f"m{idx}", "net": "SIG_RIPPLE", "layer_id": 2,
                "start_mm": [x1, y1], "end_mm": [x2, y2],
                "length_mm": round(math.hypot(dx, dy), 4), "angle_deg": round(ang, 2), "width_mm": 0.2,
            })
        lines.append({"id": "ok_d", "net": "SIG_OK", "layer_id": 2, "start_mm": [20.0, 20.0], "end_mm": [20.707, 20.707], "length_mm": 1.0, "angle_deg": 45.0, "width_mm": 0.2})
        synthetic_board = {
            "source_file": "synthetic_ripple.eprj3",
            "layers": [{"layer_id": 2, "layer_name": "BottomLayer"}],
            "components": [], "lines": lines, "vias": [],
        }
        audit = route_score.evaluate_board(synthetic_board, rules)
        m = audit["metrics"]
        self.assertEqual(m["long_diagonal_gt_3mm_count"], 0)
        self.assertEqual(m["rippled_macro_diagonal_count"], 1)
        self.assertEqual(audit["violations_sample"]["rippled_macro_diagonals"][0]["net"], "SIG_RIPPLE")

    def test_rt35_dangling_stub_and_buried_pad_stub_detection(self):
        rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
        self.assertIn("RT-35", rules["rules"])
        synthetic_board = {
            "source_file": "synthetic_stubs.eprj2",
            "layers": [{"layer_id": 1, "layer_name": "TopLayer"}],
            "components": [],
            "pads": [
                {"id": "pad14", "net": "+3V3", "layer_id": 1, "x_mm": 21.25, "y_mm": 56.30, "width_mm": 0.40, "height_mm": 1.70, "angle_deg": 0.0},
                {"id": "pad_pwr", "net": "SW_L", "layer_id": 1, "x_mm": 50.0, "y_mm": 50.0, "width_mm": 2.0, "height_mm": 2.0, "angle_deg": 0.0},
            ],
            "pours": [
                {"net": "GND", "layer_id": 1, "bbox_mm": [0.0, 0.0, 10.0, 10.0]},
            ],
            "vias": [
                {"id": "v1", "net": "+3V3", "x_mm": 23.0, "y_mm": 56.30, "diameter_mm": 0.533},
            ],
            "lines": [
                # 合法走线：从 pad14 连接到过孔 v1
                {"id": "ok1", "net": "+3V3", "layer_id": 1, "start_mm": [21.25, 56.30], "end_mm": [23.0, 56.30], "width_mm": 0.15, "length_mm": 1.75, "angle_deg": 0.0},
                # 违规 RT-35：从 pad14 左侧伸出的悬空死桩（小耳朵突出）
                {"id": "stub1", "net": "+3V3", "layer_id": 1, "start_mm": [20.51, 56.60], "end_mm": [21.07, 56.60], "width_mm": 0.229, "length_mm": 0.56, "angle_deg": 0.0},
                # 违规 RT-35：焊盘 pad14 内部孤立死段 deg=(0,0)
                {"id": "buried1", "net": "+3V3", "layer_id": 1, "start_mm": [21.15, 56.80], "end_mm": [21.25, 56.70], "width_mm": 0.229, "length_mm": 0.141, "angle_deg": 135.0},
                # 豁免：宽度 >=1.0mm 的功率汇流铜条
                {"id": "pwr1", "net": "SW_L", "layer_id": 1, "start_mm": [50.0, 50.0], "end_mm": [52.0, 50.0], "width_mm": 2.0, "length_mm": 2.0, "angle_deg": 0.0},
                # 豁免：落在同网铺铜区内的走线端点
                {"id": "gnd_pour", "net": "GND", "layer_id": 1, "start_mm": [2.0, 2.0], "end_mm": [5.0, 2.0], "width_mm": 0.2, "length_mm": 3.0, "angle_deg": 0.0},
            ],
        }
        audit = route_score.evaluate_board(synthetic_board, rules)
        m = audit["metrics"]
        self.assertTrue(m["stub_check_enabled"])
        self.assertEqual(m["dangling_stub_count"], 1)
        self.assertEqual(m["buried_pad_stub_count"], 1)
        self.assertEqual(audit["cost_score"]["breakdown"]["dangling_stubs_x400"], 800)
        sample_ids = {s["id"] for s in audit["violations_sample"]["dangling_stubs"]}
        self.assertEqual(sample_ids, {"stub1", "buried1"})

    def test_rt36_buried_pour_tracks_and_cu14_duplicate_pours(self):
        rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
        self.assertIn("RT-36", rules["rules"])
        self.assertIn("CU-14", rules["rules"])
        synthetic_board = {
            "source_file": "synthetic_pours.eprj2",
            "layers": [{"layer_id": 1, "layer_name": "TopLayer"}],
            "components": [],
            "pads": [],
            "vias": [],
            "pours": [
                {"id": "p_big", "name": "T_SW_L_Q1", "net": "SW_L", "layer_id": 1, "bbox_mm": [61.0, 74.0, 68.4, 82.6]},
                {"id": "p_dup", "name": "T_SW_L_Q", "net": "SW_L", "layer_id": 1, "bbox_mm": [61.6, 74.2, 68.4, 82.6]},
            ],
            "lines": [
                # 违规 RT-36：完全埋在 T_SW_L_Q1 内的 2.40mm 冗余粗线
                {"id": "buried_w", "net": "SW_L", "layer_id": 1, "start_mm": [64.17, 76.29], "end_mm": [64.17, 80.50], "width_mm": 2.40, "length_mm": 4.21, "angle_deg": 90.0},
                # 豁免：伸出铺铜边界的外部引线
                {"id": "ext_w", "net": "SW_L", "layer_id": 1, "start_mm": [68.0, 76.5], "end_mm": [71.5, 76.5], "width_mm": 1.60, "length_mm": 3.5, "angle_deg": 0.0},
                # 豁免：细信号抽头 (<0.45mm)
                {"id": "thin_tap", "net": "SW_L", "layer_id": 1, "start_mm": [64.8, 76.5], "end_mm": [68.2, 76.5], "width_mm": 0.13, "length_mm": 3.4, "angle_deg": 0.0},
            ],
        }
        audit = route_score.evaluate_board(synthetic_board, rules)
        m = audit["metrics"]
        self.assertTrue(m["pour_check_enabled"])
        self.assertEqual(m["duplicate_pour_count"], 1)
        self.assertEqual(m["buried_pour_wide_track_count"], 1)
        self.assertEqual(audit["cost_score"]["breakdown"]["duplicate_pours_x300"], 300)
        self.assertEqual(audit["cost_score"]["breakdown"]["buried_pour_tracks_x200"], 200)
        self.assertEqual(audit["violations_sample"]["duplicate_pours"][0]["id"], "p_dup")
        self.assertEqual(audit["violations_sample"]["buried_pour_wide_tracks"][0]["id"], "buried_w")

    def test_rt39_copper_kiss_off_center_rim_and_duplicate_tracks(self):
        rules = route_score.load_rules_yaml(ROOT / "rules/lceda-rules.yaml")
        self.assertIn("RT-39", rules["rules"])
        synthetic_board = {
            "source_file": "synthetic_rt39.eprj2",
            "layers": [{"layer_id": 1, "layer_name": "TopLayer"}],
            "components": [],
            "pads": [
                {"id": "p_ok", "net": "SIG1", "layer_id": 1, "x_mm": 10.0, "y_mm": 10.0, "width_mm": 1.6, "height_mm": 1.6, "angle_deg": 0.0},
                {"id": "p_rim", "net": "SIG2", "layer_id": 1, "x_mm": 20.0, "y_mm": 10.0, "width_mm": 1.6, "height_mm": 1.6, "angle_deg": 0.0},
            ],
            "pours": [],
            "vias": [
                {"id": "v_ok", "net": "SIG1", "x_mm": 14.0, "y_mm": 10.0, "diameter_mm": 0.5},
                {"id": "v_rim", "net": "SIG2", "x_mm": 24.0, "y_mm": 10.0, "diameter_mm": 0.5},
            ],
            "lines": [
                # 合法中心直连 + 主干精确中心线 T 接入
                {"id": "ok_trunk", "net": "SIG1", "layer_id": 1, "start_mm": [10.0, 10.0], "end_mm": [14.0, 10.0], "width_mm": 0.2, "length_mm": 4.0, "angle_deg": 0.0},
                {"id": "ok_t", "net": "SIG1", "layer_id": 1, "start_mm": [12.0, 10.0], "end_mm": [12.0, 12.0], "width_mm": 0.2, "length_mm": 2.0, "angle_deg": 90.0},
                # 违规 RT-39(1): 侧边搭铜（起点停在 ok_trunk 侧面 0.03mm 处，终点接在 ok_t 端点）
                {"id": "kiss1", "net": "SIG1", "layer_id": 1, "start_mm": [13.0, 10.03], "end_mm": [12.0, 12.0], "width_mm": 0.2, "length_mm": 2.21, "angle_deg": 116.9},
                # 违规 RT-39(2): 焊盘边缘偏心止步 (0.5mm 偏心) + 过孔边缘偏心止步 (0.16mm 偏心)
                {"id": "rim1", "net": "SIG2", "layer_id": 1, "start_mm": [20.5, 10.0], "end_mm": [23.84, 10.0], "width_mm": 0.2, "length_mm": 3.34, "angle_deg": 0.0},
                # 违规 RT-39(3): 完全重叠重复线段
                {"id": "dup1", "net": "SIG1", "layer_id": 1, "start_mm": [14.0, 10.0], "end_mm": [10.0, 10.0], "width_mm": 0.2, "length_mm": 4.0, "angle_deg": 0.0},
            ],
        }
        audit = route_score.evaluate_board(synthetic_board, rules)
        m = audit["metrics"]
        self.assertEqual(m["side_kiss_count"], 1)
        self.assertEqual(m["off_center_rim_count"], 2)
        self.assertEqual(m["duplicate_track_count"], 1)
        self.assertEqual(audit["cost_score"]["breakdown"]["improper_connections_x400"], 1600)
        kinds = {x["kind"] for x in audit["violations_sample"]["improper_connections"]}
        self.assertEqual(kinds, {"side_kiss", "off_center_pad_rim", "off_center_via_rim", "duplicate_track"})

    def test_compare_audits_detects_regression(self):
        before = {"cost_score": {"total": 1000.0}}
        better = {"cost_score": {"total": 800.0}}
        worse = {"cost_score": {"total": 1200.0}}
        self.assertTrue(route_score.compare_audits(before, better)["improved"])
        self.assertTrue(route_score.compare_audits(before, worse)["rollback_required"])


class TestDrcTriageAndCircuitBreaker(unittest.TestCase):
    def test_circuit_breaker_triggers(self):
        self.assertFalse(drc_triage.should_trip_circuit_breaker([10]))
        self.assertFalse(drc_triage.should_trip_circuit_breaker([10, 6]))
        self.assertTrue(drc_triage.should_trip_circuit_breaker([10, 12]))      # 反弹立即熔断
        self.assertTrue(drc_triage.should_trip_circuit_breaker([4, 4, 4]))     # 连续2次未降熔断
        self.assertFalse(drc_triage.should_trip_circuit_breaker([4, 2, 0]))    # 正常清零

    def test_case3_clustering_and_rollback(self):
        sample_path = ROOT / "cases/case3_conflict_recovery/input/sample_drc_violations.json"
        raw = json.loads(sample_path.read_text(encoding="utf-8"))["violations"]
        triage = drc_triage.cluster_drc_violations(raw)
        self.assertEqual(triage["raw_count"], 5)
        self.assertEqual(triage["deduped_count"], 4)
        self.assertEqual(len(triage["congested_zones"]), 1)

        with tempfile.TemporaryDirectory() as td:
            dummy = Path(td) / "demo.eprj3"
            dummy.write_text("original", encoding="utf-8")
            tx = drc_triage.apply_transactional_fix(
                dummy,
                [4, 4, 4],
                fix_callback=lambda _: dummy.write_text("mutated", encoding="utf-8"),
            )
            self.assertTrue(tx["circuit_breaker_tripped"])
            self.assertTrue(tx["rolled_back"])
            self.assertEqual(dummy.read_text(encoding="utf-8"), "original")


class TestCliBridgeAndDatasheet(unittest.TestCase):
    def test_open_project_rejects_epro2(self):
        with self.assertRaises(ValueError):
            cli_bridge.open_project(Path("lceda-pro.exe"), Path("FOC_LL.epro2"))

    def test_open_project_rejects_missing_eprj3(self):
        with self.assertRaises(FileNotFoundError):
            cli_bridge.open_project(Path("lceda-pro.exe"), Path("nonexistent_demo.eprj3"))

    def test_resolve_default_cli_prefers_env_override(self):
        with mock.patch.dict(os.environ, {"LCEDA_PRO_CLI": "/custom/lceda-pro"}, clear=False):
            self.assertEqual(cli_bridge.resolve_default_cli(), "/custom/lceda-pro")

    def test_cleanup_stale_headless_sessions_never_touches_gui(self):
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo.eprj3"
            proj.write_text("{}", encoding="utf-8")
            fake_sessions = {
                "ok": True,
                "json": {
                    "value": [
                        {"sessionId": "gui-alive", "status": "alive", "headless": False, "path": str(proj)},
                        {"sessionId": "hl-match", "status": "alive", "headless": True, "path": proj.as_posix()},
                        {"sessionId": "hl-closed", "status": "closed", "headless": True, "path": str(proj)},
                        {"sessionId": "hl-other", "status": "alive", "headless": True, "path": str(Path(td) / "other.eprj3")},
                    ]
                },
            }
            with mock.patch.object(cli_bridge, "list_sessions", return_value=fake_sessions), mock.patch.object(
                cli_bridge, "close_session", return_value={"ok": True}
            ) as mock_close:
                closed = cli_bridge.cleanup_stale_headless_sessions(Path("lceda-pro.exe"), proj)
                self.assertEqual(closed, ["hl-match"])
                mock_close.assert_called_once_with(Path("lceda-pro.exe"), "hl-match", destroy=True)

    def test_extract_first_pcb_uuid_and_js_builder(self):
        with tempfile.TemporaryDirectory() as td:
            eprj = Path(td) / "demo.eprj3"
            eprj.write_text(
                json.dumps({"profile": {"pcbs": {"5e54e03f8ccaa776": {"uuid": "5e54e03f8ccaa776", "title": "PCB1"}}}}),
                encoding="utf-8",
            )
            pcb_uuid = cli_bridge.extract_first_pcb_uuid(eprj)
            self.assertEqual(pcb_uuid, "5e54e03f8ccaa776")
            js = cli_bridge.build_repour_and_drc_js(fallback_pcb_uuid=pcb_uuid, wait_ms=3000)
            self.assertIn("eda.dmt_Project.getCurrentProjectInfo()", js)
            self.assertIn("eda.dmt_EditorControl.openDocument(pcbUuid)", js)
            self.assertIn('"5e54e03f8ccaa776"', js)
            self.assertIn("3000", js)
            self.assertIn("eda.pcb_Drc.check(true, true, false)", js)
            self.assertIn("eda.pcb_Drc.getCurrentRuleConfigurationName()", js)
            self.assertIn("eda.pcb_Document.getRatlines()", js)

    def test_datasheet_missing_layout_marks_blocked(self):
        res = extract_layout.map_to_measurable_criteria([], doc_name="empty.pdf")
        self.assertEqual(res["status"], "blocked")

    def test_datasheet_chinese_layout_guidelines_extraction(self):
        pages = [
            "7.4.1 布局指南\n"
            "• 输入电容器和输出电容器应放置在尽可能靠近器件的位置。\n"
            "• SW 布线应尽可能短且宽，从而最大限度地减小辐射发射。\n"
            "• 不允许开关电流在器件下流过。\n"
        ]
        entries = extract_layout.extract_layout_from_pages(pages)
        types = {e["type"] for e in entries}
        self.assertEqual(len(entries), 3)
        self.assertEqual(types, {"位置", "形状", "层"})

    def test_datasheet_english_layout_guide_multiline_callout(self):
        pages = [
            "LAYOUT GUIDE\n"
            "Keep the path short\n"
            "and wide for low\n"
            "resistance\n"
            "Cin as close as\n"
            "possible to VIN\n"
        ]
        entries = extract_layout.extract_layout_from_pages(pages)
        self.assertGreaterEqual(len(entries), 2)
        self.assertTrue(any(e["type"] == "位置" for e in entries))
        self.assertTrue(any(e["type"] == "形状" for e in entries))


class TestGerberGateReport(unittest.TestCase):
    def test_case1_gerber_gate_passed(self):
        report_path = ROOT / "cases/case1_dual_foc_6layer/expected/gerber_gate_report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertTrue(report["passed"])
        self.assertEqual(report["checks"]["via_drills"]["gerber_via_drl_hits"], 364)

    def test_rule_ids_unique_and_consistent(self):
        """确保 LCEDA-RULES.md 与 lceda-rules.yaml 中无重复规则编号，且关键扩展规则严格对齐。"""
        md_text = (ROOT / "rules/LCEDA-RULES.md").read_text(encoding="utf-8")
        md_ids = re.findall(
            r"^\|\s*((?:PL|RT|CU|PW|EX)-\d+[A-Z]?|[DZL]\d+)\s*\|",
            md_text,
            flags=re.MULTILINE,
        )
        seen = set()
        dup_md = []
        for rid in md_ids:
            if rid in seen:
                dup_md.append(rid)
            seen.add(rid)
        self.assertEqual(dup_md, [], f"LCEDA-RULES.md 存在重复规则编号: {dup_md}")
        for expected in ("RT-37", "RT-38", "RT-39", "RT-40", "RT-41", "PW-09", "PW-10", "PW-11"):
            self.assertIn(expected, seen)

        yaml_text = (ROOT / "rules/lceda-rules.yaml").read_text(encoding="utf-8")
        yaml_ids = re.findall(r'^\s*-\s*id:\s*"([^"]+)"', yaml_text, flags=re.MULTILINE)
        self.assertEqual(len(yaml_ids), len(set(yaml_ids)), f"lceda-rules.yaml 存在重复规则编号: {yaml_ids}")


if __name__ == "__main__":
    unittest.main()
