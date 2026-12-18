"""Release positive/negative controls for the immutable F01 electrical handoff."""
from collections import Counter
from copy import deepcopy
import csv
import io
from pathlib import Path
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

import review as f

HERE = Path(__file__).resolve().parent


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = f.read(HERE.parents[2])
        cls.mep = cls.data[f.MEP]
        cls.nodes = cls.mep["nodes"]
        cls.segments = {r["id"]:r for r in cls.mep["segments"] if cls.mep["systems"][r["sys"]]["shape"]=="CONDUIT"}
        cls.step = f.StepEvidence(cls.data[f.IFC])
        cls.first,cls.board,_ = f.db_outputs(cls.data,cls.step,cls.segments)

    def test_default_rebuild_and_xml(self):
        actual = f.outputs(self.data)
        self.assertEqual(6,len(actual))
        for name,body in actual.items():
            self.assertEqual(body,(HERE/name).read_bytes(),name)
        root = ET.fromstring(actual["db-section.svg"])
        # Entire canvas, two reference envelopes, 35 model profiles, and 36 positions.
        boxes = root.findall(".//{http://www.w3.org/2000/svg}rect")
        self.assertEqual(74,len(boxes))
        self.assertIn("350 × 80",actual["db-section.svg"].decode())

    def test_db_analytic_control(self):
        """Independent integer 2D coverage, not interval intersections from review.py."""
        z = 2020
        profiles = [s for s in self.first.values() if s["a"][2]<z<s["b"][2]]
        cells = Counter(x for row in profiles for x in range(row["a"][0]-10,row["a"][0]+10))
        self.assertEqual(156,len(cells))
        self.assertEqual(5,max(cells.values()))
        expected_intersections = sum(35-i for i in (1,2,3,4))
        self.assertEqual(130,expected_intersections)
        self.assertEqual(sum((35-i)*(20-4*i) for i in (1,2,3,4)),
                         sum(n*(n-1)//2 for n in cells.values()))
        self.assertEqual((156*20,400*110),(len(cells)*20, int(self.board[0][1]-self.board[0][0])*
                                                               int(self.board[1][1]-self.board[1][0])))

    def test_bad_ifc_pin(self):
        with mock.patch.object(f,"PINS",{f.IFC:"0"*64}):
            with self.assertRaisesRegex(ValueError,"source changed"):
                f.read(HERE.parents[2])

    def test_wrong_box_top_rejected_after_pin(self):
        old = "#5939=IFCEXTRUDEDAREASOLID(#5938,#5885,#5882,610.);"
        self.assertIn(old,self.data[f.IFC])
        mutated = f.StepEvidence(self.data[f.IFC].replace(old,old.replace("610.","609."),1))
        with self.assertRaisesRegex(ValueError,"DB1 reference changed"):
            f.db_outputs(self.data,mutated,self.segments)

    def test_missing_outlet_segment_rejected_after_pin(self):
        altered = dict(self.data)
        altered[f.PATHS] = deepcopy(self.data[f.PATHS])
        row = next(r for r in altered[f.PATHS] if r["功能末端"]=="P05-PT-01")
        row["根至末端直达物理段序列"] = " ".join(row["根至末端直达物理段序列"].split()[:-1])
        with self.assertRaisesRegex(ValueError,"P05-PT-01"):
            f.collect_paths(altered,self.first,self.segments,self.step)

    def test_screen_independent_bruteforce(self):
        """Keep Y/Z; enumerate integer X with independent X-pair tests."""
        for label,lo,hi,answer in [("东",-1078,-912,(155,369)),("西",-1408,-1242,(150,372))]:
            orig = [self.nodes[k]["xyz"][0] for k in f.SCREEN_POINTS]
            best = None
            for center in range(lo,hi+1):  # NET-PT-04 is adjacent to both other boxes.
                allowed=[x for x in range(lo,hi+1) if abs(x-center)>=83]
                if not allowed:
                    continue
                offsets = [min(abs(x-orig[0]) for x in allowed), abs(center-orig[1]),
                           min(abs(x-orig[2]) for x in allowed)]
                val = max(offsets),sum(offsets)
                best = val if best is None else min(best,val)
            self.assertEqual(answer,best,label)

    def test_panel_counterexample(self):
        rows = csv.DictReader(io.StringIO((HERE/"interface-trials.csv").read_text(encoding="utf-8-sig")))
        found = Counter((r["模型变化_限局部"].split("（")[0],r["剩余同轴长度_mm_如有"]) for r in rows
                        if r["见证ID"].startswith("F01-ES-"))
        self.assertEqual({("只增高另一面板及其立段下端","1188"):8,("只增高另一面板及其立段下端","0"):2,
                          ("只横移另一面板与立段","0"):10},found)

    def test_lighting_isolation_rows(self):
        with (HERE/"lighting-field.csv").open(encoding="utf-8-sig",newline="") as file:
            rows = list(csv.DictReader(file))
        points = []
        for row in rows:
            group = row["独立点亮应响应的参考点"].split()
            points.extend(group)
            self.assertEqual(67-len(group),int(row["其余应保持关闭的参考点数"]))
            self.assertEqual("HOLD",row["状态"])
        self.assertEqual(67,len(points))
        self.assertEqual(67,len(set(points)))
        self.assertEqual(32,len(rows))
        self.assertEqual(32,len({r["控制组"] for r in rows}))

    def test_field_forms_are_unfilled(self):
        fields = {
            "site-gates.csv": (9,4), "run-in.csv": (5,7),
            "circuit-field.csv": (35,6), "lighting-field.csv": (32,5),
        }
        for name,(count,finish_cols) in fields.items():
            with (HERE/name).open(encoding="utf-8-sig",newline="") as file:
                header,*rows = csv.reader(file)
            self.assertEqual(count,len(rows),name)
            self.assertEqual(count,len({tuple(row) for row in rows}),name)
            for row in rows:
                self.assertEqual(len(header),len(row),name)
                self.assertEqual("HOLD",row[header.index("状态")],name)
                self.assertTrue(all(i=="" for i in row[-finish_cols:]),name)


if __name__=="__main__":
    unittest.main(verbosity=2)
