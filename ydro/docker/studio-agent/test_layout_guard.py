import tempfile
import unittest
from pathlib import Path
from layout_guard import CSS_PATH, CONTRACT, IMPORT, normalize_bundle, normalize_directory


class LayoutGuardTests(unittest.TestCase):
    def fixture(self):
        return {CONTRACT: b"{}", "src/main.js": b"import './style.css';\nmount();\n",
                "src/tn-page-main.js": b"mountPage();\n", "src/App.vue": b"<template>Original</template>",
                "src/style.css": b".hero-stage{transform:scale(1.16)}", "public/model.gltf": b"model"}

    def test_export_preserves_original_content_and_assets(self):
        original = self.fixture()
        result = normalize_bundle(original)
        self.assertNotIn(CSS_PATH, original)
        for key in ("src/App.vue", "src/style.css", "public/model.gltf", CONTRACT):
            self.assertEqual(original[key], result[key])
        self.assertTrue(result["src/main.js"].decode().endswith(IMPORT + "\n"))
        self.assertTrue(result["src/tn-page-main.js"].decode().endswith(IMPORT + "\n"))
        self.assertEqual(normalize_bundle(result), result)

    def test_unrelated_legacy_exports_are_not_modified(self):
        original = self.fixture()
        del original[CONTRACT]
        self.assertEqual(normalize_bundle(original), original)

    def test_legacy_commercial_directory_is_normalized_before_build(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, value in self.fixture().items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(value)
            self.assertTrue(normalize_directory(root))
            first = (root / "src/main.js").read_bytes()
            self.assertTrue(normalize_directory(root))
            self.assertEqual((root / "src/main.js").read_bytes(), first)
            self.assertTrue((root / CSS_PATH).is_file())

    def test_missing_entry_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / CONTRACT).parent.mkdir()
            (root / CONTRACT).write_bytes(b"{}")
            with self.assertRaises(ValueError):
                normalize_directory(root)
            self.assertFalse((root / CSS_PATH).exists())
