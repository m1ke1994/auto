import unittest

from autonomous_repair import build_repair_plan, classify_failure


class AutonomousRepairTests(unittest.TestCase):
    def test_visual_failures_are_classified_with_evidence(self):
        report = {"stage": "audit", "audit": {"checks": [
            {"name": "desktop", "checks": {"visualQuality": False, "noBrokenImages": False},
             "diagnostics": [{"code": "BROWSER_VISUALQUALITY", "actual": False}]},
            {"name": "mobile", "checks": {"visualQuality": False}, "diagnostics": []},
        ]}}
        categories = [row.category for row in classify_failure(report)]
        self.assertIn("BROKEN_IMAGE", categories)
        self.assertIn("EMPTY_SECTION", categories)
        self.assertTrue(all(row.evidence for row in classify_failure(report)))

    def test_overflow_does_not_dispatch_generic_css_mask(self):
        report = {"stage": "audit", "audit": {"checks": [
            {"name": "tablet", "checks": {"noHorizontalOverflow": False}, "diagnostics": []},
        ]}}
        plan = build_repair_plan(report)
        self.assertEqual(plan["decisions"][0]["category"], "HORIZONTAL_OVERFLOW")
        self.assertIn("never-mask-overflow", plan["policy"])

    def test_source_and_infrastructure_failures_are_not_paid_repaired_as_css(self):
        source = build_repair_plan({"stage": "source"})
        self.assertEqual(source["decisions"][0]["category"], "BUILD_FAILURE")
        unknown = build_repair_plan({"stage": "audit", "audit": {"checks": []}})
        self.assertEqual(unknown["decisions"][0]["category"], "BUILD_FAILURE")


if __name__ == "__main__":
    unittest.main()
