import unittest
from section_catalog import normalize_sections

class SectionCatalogTests(unittest.TestCase):
    def test_topic_defaults_are_expanded_and_stable(self):
        sections=normalize_sections(None,topic="Russian perfume brand")
        self.assertGreaterEqual(len(sections),7)
        self.assertEqual(sections[0],"home")
        self.assertEqual(sections[-1],"contacts")
        self.assertIn("collection",sections)

    def test_rejects_duplicate_or_short_plan(self):
        with self.assertRaises(ValueError):
            normalize_sections(["home","about","about","contacts"])
        with self.assertRaises(ValueError):
            normalize_sections(["home","about","services","contacts"])


    def test_commercial_core_and_plan_lock(self):
        from section_catalog import COMMERCIAL_SECTIONS, commercial_sections, locked_sections
        core=list(COMMERCIAL_SECTIONS)
        self.assertEqual(commercial_sections(),core)
        for key in core[1:-1]:
            with self.assertRaisesRegex(ValueError,key):
                commercial_sections([s for s in core if s!=key])
        expanded=core[:-1]+["notes","contacts"]
        self.assertEqual(locked_sections(core,expanded),expanded)
        with self.assertRaisesRegex(ValueError,"Preserve"):
            locked_sections(expanded,core)
        with self.assertRaisesRegex(ValueError,"Preserve"):
            locked_sections(core,[core[0],core[2],core[1],*core[3:]])
