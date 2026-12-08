"""Synthetic tests: pricing an EZ CAM process plan with explicit rates."""
import copy
import hashlib
import json
import unittest

from ezstimate.cam_route import _canonical, estimate_cam_plan


def seal(doc):
    doc = {k: v for k, v in doc.items() if k not in ("content_sha256", "plan_id")}
    digest = hashlib.sha256(_canonical(doc).encode()).hexdigest()
    return {**doc, "content_sha256": digest, "plan_id": f"ezcam-plan-{digest[:16]}"}


def time(process_min, setup_min=None, method="programmed_feed_only", excluded=("tool change",)):
    known = [v for v in (process_min, setup_min) if v is not None]
    return {"process_min": process_min, "rapid_min": None, "tool_change_min": None, "handling_min": None,
            "setup_min": setup_min, "known_cycle_min": sum(known) if known else None, "method": method,
            "excluded": list(excluded)}


def plan(laser_metrics=None):
    return seal({
        "schema": "ezcam.process_plan.v1", "source_system": "EZ-CAM", "status": "review_required",
        "production_release": False, "part": {"part_number": "DEMO-200", "revision": "A"}, "warnings": [],
        "operations": [
            {"operation_id": "OP10", "sequence": 10, "process": "face", "time": time(5.0)},
            {"operation_id": "OP20", "sequence": 20, "process": "press_brake", "metrics": {"bends": 2},
             "time": time(1.5, 15.0, "manual", ())},
            {"operation_id": "OP30", "sequence": 30, "process": "laser_cut", "metrics": laser_metrics or {},
             "time": time(None, method="manual", excluded=("cycle time unknown",))},
        ]})


RATES = {"machining": {"rate_per_unit": 2, "setup_cost": 50}, "brake": {"rate_per_unit": 3, "setup_cost": 20},
         "laser": {"rate_per_unit": "0.02", "setup_cost": 10}}


class CamRoutePricing(unittest.TestCase):
    def test_cam_plan_prices_with_explicit_rates_and_provenance(self):
        doc = plan({"cut_length_mm": 100})
        result = estimate_cam_plan(doc, quantity=10, material_each=20, rates=RATES)
        self.assertEqual(result["cam_plan_content_sha256"], doc["content_sha256"])
        lines = result["estimate"]["operations"]
        self.assertEqual([l["cam_operation_id"] for l in lines], ["OP10", "OP20", "OP30"])
        # 5 min x 2 + 50/10 ; 2 bends x 3 + 20/10 ; 100 mm x 0.02 + 10/10
        self.assertEqual(result["estimate"]["routing_cost_each"], "26.00")
        self.assertEqual(result["estimate"]["cost_total"], "460.00")
        self.assertTrue(any("excludes tool change" in w for w in result["warnings"]))
        self.assertEqual(result["status"], "draft_review")

    def test_unknown_quantities_require_a_person(self):
        with self.assertRaisesRegex(ValueError, "OP30: length_mm unknown"):
            estimate_cam_plan(plan(), quantity=10, material_each=20, rates=RATES)
        result = estimate_cam_plan(plan(), quantity=10, material_each=20, rates=RATES,
                                   overrides={"OP30": {"length_mm": 100}})
        self.assertEqual(result["estimate"]["operations"][2]["basis"], "person override")

    def test_missing_rate_is_never_invented(self):
        rates = {k: v for k, v in RATES.items() if k != "brake"}
        with self.assertRaisesRegex(ValueError, "explicit brake rate"):
            estimate_cam_plan(plan({"cut_length_mm": 1}), quantity=1, material_each=1, rates=rates)

    def test_edited_or_released_plans_are_refused(self):
        doc = plan({"cut_length_mm": 1})
        tampered = copy.deepcopy(doc)
        tampered["operations"][0]["time"]["process_min"] = 0.1
        with self.assertRaisesRegex(ValueError, "checksum"):
            estimate_cam_plan(tampered, quantity=1, material_each=1, rates=RATES)
        released = seal({**copy.deepcopy(doc), "production_release": True})
        with self.assertRaisesRegex(ValueError, "review-required"):
            estimate_cam_plan(released, quantity=1, material_each=1, rates=RATES)


if __name__ == "__main__":
    unittest.main()
