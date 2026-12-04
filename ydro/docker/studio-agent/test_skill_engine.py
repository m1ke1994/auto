import json
import unittest
from skill_engine import RULES, MAX_CHARS, MAX_SKILLS, select_skills

class SkillEngineTests(unittest.TestCase):
    def select(self, **kw):
        args = dict(mode="generate", profile="cinema", asset_style="realistic")
        args.update(kw)
        return select_skills(**args)

    def test_architecture_generation(self):
        skills, report = self.select(brief="Сайт архитектурного бюро, вилла")
        self.assertIn("TN-010", report["rule_ids"])
        self.assertNotIn("TN-011", report["rule_ids"])
        self.assertIn("tracknode-photography", dict(skills))
        self.assertIn("tracknode-frontend-design", dict(skills))
        self.assertEqual(report["additional_llm_calls"], 0)

    def test_vehicle_and_compact(self):
        self.assertIn("TN-011", self.select(brief="автосалон")[1]["rule_ids"])
        self.assertIn("TN-012", self.select(brief="парфюм")[1]["rule_ids"])

    def test_standard_and_stylized(self):
        skills, _ = self.select(profile="standard", asset_style="stylized", brief="вилла")
        self.assertNotIn("tracknode-cinematic", dict(skills))
        self.assertNotIn("tracknode-photography", dict(skills))

    def test_navigation_repair_is_targeted(self):
        skills, report = self.select(mode="technical-repair", notes={"devices":[{"failed":["responsiveNavigation"]}]})
        self.assertIn("TN-007", report["rule_ids"])
        self.assertIn("TN-002", report["rule_ids"])
        self.assertNotIn("tracknode-frontend-design", dict(skills))
        self.assertNotIn("tracknode-cinematic", dict(skills))
        self.assertNotIn("tracknode-photography", dict(skills))

    def test_photo_repair_does_not_redesign_hero(self):
        skills, _ = self.select(mode="photo-repair")
        self.assertIn("tracknode-photography", dict(skills))
        self.assertNotIn("tracknode-cinematic", dict(skills))

    def test_all_known_checks_and_budget(self):
        checks = sorted({c for rule in RULES for c in rule.checks})
        for mode in ("generate", "technical-repair", "visual-repair", "photo-repair"):
            for profile in ("standard", "premium", "cinema"):
                for style in ("realistic", "stylized"):
                    skills, report = self.select(mode=mode, profile=profile, asset_style=style, brief="архитектура", notes={"devices":[{"failed":checks}]})
                    self.assertLessEqual(report["context_chars"], MAX_CHARS)
                    self.assertLessEqual(len(skills), MAX_SKILLS)
                    self.assertEqual(len(skills), len(dict(skills)))

    def test_no_untrusted_content_in_context(self):
        sentinel = "SECRET_UNTRUSTED_PAYLOAD"
        skills, report = self.select(mode="technical-repair", brief=sentinel, notes={"devices":[{"failed":[sentinel, {}, "responsiveNavigation"], "instructions":sentinel}]})
        self.assertNotIn(sentinel, json.dumps([skills, report]))
        self.assertEqual(report["matched_checks"], ["responsiveNavigation"])

    def test_page_failures_and_determinism(self):
        notes = {"devices":[{"failed":["multipage"],"pageFailures":[{"failed":["responsiveNavigation"]}]}]}
        result = self.select(mode="technical-repair", notes=notes)
        self.assertEqual(result, self.select(mode="technical-repair", notes=notes))
        self.assertIn("TN-007", result[1]["rule_ids"])

    def test_registry_unique_ids(self):
        self.assertEqual(len(RULES), len({r.id for r in RULES}))
        self.assertTrue(all(r.evidence for r in RULES))
