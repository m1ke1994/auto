import unittest
from component_registry import COMPONENTS, SUPPORTED_CATEGORIES, select_components, validate_registry, manifest

class ComponentRegistryTests(unittest.TestCase):
    def test_catalog_is_complete_and_license_safe(self):
        self.assertGreaterEqual(len(COMPONENTS), 50)
        self.assertEqual(validate_registry(), ())
        self.assertEqual({c.category for c in COMPONENTS}, set(SUPPORTED_CATEGORIES))

    def test_selection_is_compact_and_relevant(self):
        chosen = select_components(brief="premium perfume FAQ and prices", subject_type="product", profile="cinema")
        report = manifest(chosen)
        self.assertLessEqual(report["count"], 12)
        self.assertIn("FAQ", report["categories"])
        self.assertIn("Pricing", report["categories"])
        self.assertNotEqual(report["count"], len(COMPONENTS))

    def test_metadata_contract(self):
        for component in COMPONENTS:
            self.assertTrue(component.id.startswith("TN-C"))
            self.assertTrue(component.name and component.purpose)
            self.assertTrue(component.params and component.test_status)
            self.assertEqual(component.source, "TrackNode native")
            self.assertEqual(component.license, "MIT")

if __name__ == "__main__":
    unittest.main()
