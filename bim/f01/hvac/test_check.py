"""Model/source comparisons and negative controls; no real field data are created."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check


FAKE = "SYNTHETIC-UNIT-TEST-NOT-APPROVAL"


def section(name="S", orientation="side", width=440, height=245):
    return dict(section_id=name, legs=["FA", "EA"], arrangement=orientation,
                clear_w_mm=width, clear_h_mm=height,
                items={"FA": [195, 195], "EA": [195, 195]}, interduct_gap_mm=20,
                uncertainty_w_mm=10, uncertainty_h_mm=5, evidence_ref=FAKE)


def synthetic_complete():
    data = check.blank()
    data["site"] = {k: "2026-12-18" if k == "visit_date" else FAKE for k in data["site"]}
    for k in ("routing", "exterior", "transfer"):
        d = data[k]
        for field in d:
            if field.endswith("_ref"):
                d[field] = FAKE
    data["routing"].update(option=check.ROUTES[0], sections=[section()],
                           continuous_protected_route=True,
                           retains_current_eight_terminal_connections=True)
    data["exterior"]["stated_independent_outside_openings"] = True
    for leg in ("FA", "EA"):
        data["exterior"][leg] = dict(path_ref=FAKE, as_built_photo_ref=FAKE,
                                     route_continuous_to_outside=True)
    for run in data["transfer"]["closed_runs"]:
        run["terminals_m3h"] = {k: 31 for k in run["terminals_m3h"]}
        run["unintended_terminal_reverse_observed"] = False
        for obs in run["rooms"].values():
            obs.update(path_proof_ref=FAKE, flow_direction="房内到厅", inside_minus_hall_pa=3,
                       occupied_point_laeq_dba=41, background_laeq_dba=40,
                       occupied_point_air_speed_mps=0.2, criterion_review_ref=FAKE)
    for obs in data["drainage"].values():
        obs.update({k: FAKE for k in obs if k.endswith("_ref")})
        obs.update(elevations_mm=[2390, 2385, 2380], uncertainty_mm_per_point=[1, 1, 1],
                   leak_or_backflow_seen=False)
    return data


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = check.sources()

    def test_existing_sources_and_model_numbers(self):
        r = check.model_evidence(*self.inputs)
        self.assertEqual(r["p3_gap_mm"], 85)
        self.assertEqual(r["p3_bare_height_shortfall_mm"], 100)
        self.assertEqual((r["full_paths"], r["paths_without_p3"],
                          r["paths_without_both_exterior_legs"]), (8, 4, 0))
        self.assertEqual({k: len(v) for k, v in r["residual_hits"].items()},
                         {"FA-T-A": 7, "FA-T-B": 7, "FA-T-D": 2, "FA-T-F": 6,
                          "FA-T-L": 6, "EA-T-F": 3, "EA-T-L": 5, "EA-T-C": 1})
        self.assertEqual(r["CD_5_last_drop_mm"], 3.74)

    def test_missing_path_fails(self):
        d, r, w = copy.deepcopy(self.inputs)
        d["edges"] = [e for e in d["edges"] if e["id"] != "EA-0093"]
        with self.assertRaisesRegex(ValueError, "外气路径改变"):
            check.model_evidence(d, r, w)

    def test_changed_clash_object_fails(self):
        d, r, w = copy.deepcopy(self.inputs)
        v14 = next(o for o in r["hvac"]["clashes"] if o["id"] == "V14")
        v14["tags"] = ["EA-0098.1", "anything_else"]
        with self.assertRaisesRegex(ValueError, "V14/V15"):
            check.model_evidence(d, r, w)

    def test_changed_original_witness_fails(self):
        d, r, w = copy.deepcopy(self.inputs)
        w["world_AABB_xyz_minmax_mm"]["FA-0086.1"][2] += 1
        with self.assertRaisesRegex(ValueError, "B01 → D01"):
            check.model_evidence(d, r, w)

    def test_blank_template_every_item_open(self):
        blank = check.parse(check.TEMPLATE.read_bytes())
        self.assertEqual(check.blank(), blank)
        r = check.evaluate(blank)
        self.assertEqual(set(r["record_status"].values()), {"待核"})
        self.assertTrue(r["actual_release"].startswith("HOLD"))

    def test_complete_synthetic_intake_is_never_release(self):
        r = check.evaluate(synthetic_complete())
        self.assertEqual(set(r["record_status"].values()), {"证据可送审"})
        self.assertTrue(r["actual_release"].startswith("HOLD"))

    def test_missing_structural_authority_stays_hold(self):
        obs = synthetic_complete()
        obs["routing"]["structure_review_ref"] = None
        self.assertEqual(check.evaluate(obs)["record_status"]["P3"], "待核")

    def test_shifted_ducts_not_enough_at_both_boundaries(self):
        obs = synthetic_complete()
        obs["routing"]["overall_clashes_review_ref"] = None
        obs["exterior"]["FA"]["route_continuous_to_outside"] = False
        out = check.evaluate(obs)["record_status"]
        self.assertEqual(out["P3"], "待核")
        self.assertEqual(out["EXTERIOR"], "现场/初筛不通过")

    def test_two_ducts_cannot_double_use_width(self):
        obs = synthetic_complete()
        obs["routing"]["sections"] = [section(width=300)]
        r = check.evaluate(obs)
        self.assertEqual(r["routing_evidence"]["cross_section"][0]["width_mm"], -120)
        self.assertEqual(r["record_status"]["P3"], "现场/初筛不通过")

    def test_missing_second_leg(self):
        obs = synthetic_complete()
        s = section()
        s.update(legs=["FA"], arrangement="single", items={"FA": [195, 195]}, interduct_gap_mm=0)
        obs["routing"]["sections"] = [s]
        self.assertEqual(check.evaluate(obs)["record_status"]["P3"], "待核")

    def test_stack_with_zero_margin_stops(self):
        obs = synthetic_complete()
        obs["routing"]["sections"] = [section(orientation="stack", height=415)]
        r = check.evaluate(obs)
        self.assertEqual(r["routing_evidence"]["cross_section"][0]["height_mm"], 0)
        self.assertEqual(r["record_status"]["P3"], "现场/初筛不通过")

    def test_original_p3_gap_stops(self):
        obs = synthetic_complete()
        s = section()
        s.update(clear_h_mm=85, items={"FA": [185, 185], "EA": [185, 185]},
                 uncertainty_h_mm=0)
        obs["routing"]["sections"] = [s]
        r = check.evaluate(obs)
        self.assertEqual(r["routing_evidence"]["cross_section"][0]["height_mm"], -100)
        self.assertEqual(r["record_status"]["P3"], "现场/初筛不通过")

    def test_zoning_always_separate_design(self):
        obs = synthetic_complete()
        obs["routing"]["option"] = check.ROUTES[2]
        self.assertEqual(check.evaluate(obs)["record_status"]["P3"], "另案会审")

    def test_transfer_missing_signed_target_or_reverse_stays_open(self):
        obs = synthetic_complete()
        obs["transfer"]["accepted_basis_ref"] = ""
        self.assertEqual(check.evaluate(obs)["record_status"]["TRANSFER"], "待核")
        obs["transfer"]["closed_runs"][1]["unintended_terminal_reverse_observed"] = True
        self.assertEqual(check.evaluate(obs)["record_status"]["TRANSFER"], "现场/初筛不通过")

    def test_repeat_open_scenario_cannot_replace_closed_one(self):
        obs = synthetic_complete()
        obs["transfer"]["closed_runs"][0]["condition"] = "三卧门关家庭厅门开"
        with self.assertRaisesRegex(ValueError, "固定标签变动"):
            check.evaluate(obs)

    def test_aggregate_drop_hides_condensate_backfall(self):
        obs = synthetic_complete()
        obs["drainage"]["CD-5-OUT"]["elevations_mm"] = [2330, 2287.10, 2287.36]
        obs["drainage"]["CD-5-OUT"]["uncertainty_mm_per_point"] = [0, 0, 0]
        r = check.evaluate(obs)
        self.assertEqual(r["minimum_condensate_vertical_margin_mm"]["CD-5-OUT"], -0.26)
        self.assertEqual(r["record_status"]["CD-5-OUT"], "现场/初筛不通过")

    def test_uncertainty_exhausts_positive_drop(self):
        obs = synthetic_complete()
        obs["drainage"]["CD-5-OUT"]["elevations_mm"] = [2330, 2287.10, 2283.36]
        obs["drainage"]["CD-5-OUT"]["uncertainty_mm_per_point"] = [2, 2, 2]
        r = check.evaluate(obs)
        self.assertEqual(r["minimum_condensate_vertical_margin_mm"]["CD-5-OUT"], -0.26)

    def test_duplicate_fields_infinity_and_boolean_number_rejected(self):
        for raw in ('{"x": 1,"x": 2}', '{"x": NaN}', '{"x": Infinity}'):
            with self.assertRaises(ValueError):
                check.parse(raw)
        obs = synthetic_complete()
        obs["drainage"]["CD-5-OUT"]["elevations_mm"][1] = True
        with self.assertRaisesRegex(ValueError, "数值格式"):
            check.evaluate(obs)

    def test_cli_delivers_machine_readable_hold_and_exit_codes(self):
        runner = [sys.executable, "-B", str(check.HERE / "check.py")]
        blank = subprocess.run(runner + ["--require-record-ready"], capture_output=True,
                               check=False)
        self.assertEqual(blank.returncode, 2)
        self.assertEqual(json.loads(blank.stdout)["record_status"]["P3"], "待核")
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "synthetic.json"
            p.write_text(json.dumps(synthetic_complete()), encoding="utf-8")
            r = subprocess.run(runner + ["--record", str(p), "--require-record-ready"],
                               capture_output=True, check=False)
            self.assertEqual(r.returncode, 0)
            self.assertTrue(json.loads(r.stdout)["actual_release"].startswith("HOLD"))
            p.write_text('{"x":null}', encoding="utf-8")
            r = subprocess.run(runner + ["--record", str(p)], capture_output=True, check=False)
            self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
