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
