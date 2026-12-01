import json
import tempfile
import unittest
from pathlib import Path
from .page_catalog import read_built_page_plan


class BuiltPagePlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dist = Path(self.temp.name)
        (self.dist / "index.html").write_text("<html>Home</html>", encoding="utf-8")
        self.pages = [{"slug":"portfolio","title":"Портфолио"}]
        self.contract = {"version":1,"pages":[
            {"slug":"home","title":"Главная","file":"index.html"},
            {"slug":"portfolio","title":"Портфолио","file":"portfolio.html"},
        ]}

    def write_contract(self, data=None):
        (self.dist / "tn-pages-contract.json").write_text(
            json.dumps(self.contract if data is None else data), encoding="utf-8")

    def test_legacy_landing(self):
        self.assertEqual(read_built_page_plan(self.dist), [])
        self.assertIsNone(read_built_page_plan(None))

    def test_valid_multipage(self):
        self.write_contract()
        (self.dist / "portfolio.html").write_text("Portfolio", encoding="utf-8")
        self.assertEqual(read_built_page_plan(self.dist), self.pages)

    def test_missing_empty_and_unplanned_pages(self):
        self.write_contract()
        self.assertIsNone(read_built_page_plan(self.dist))
        (self.dist / "portfolio.html").write_text("", encoding="utf-8")
        self.assertIsNone(read_built_page_plan(self.dist))
        (self.dist / "portfolio.html").write_text("Portfolio", encoding="utf-8")
        (self.dist / "unexpected.html").write_text("Other", encoding="utf-8")
        self.assertIsNone(read_built_page_plan(self.dist))

    def test_unmanifested_multi_page_is_not_landing(self):
        (self.dist / "portfolio.html").write_text("Portfolio", encoding="utf-8")
        self.assertIsNone(read_built_page_plan(self.dist))

    def test_reject_invalid_contract(self):
        (self.dist / "portfolio.html").write_text("Portfolio", encoding="utf-8")
        for data in (
            {**self.contract, "version":True},
            {**self.contract, "version":2},
            {**self.contract, "pages":[self.contract["pages"][0],{"slug":"../bad","title":"Bad","file":"../bad.html"}]},
            {**self.contract, "pages":[self.contract["pages"][0],{"slug":"portfolio","title":"Портфолио","file":"other.html"}]},
            {**self.contract, "pages":[self.contract["pages"][0],self.contract["pages"][1],self.contract["pages"][1]]},
            {**self.contract, "pages":[self.contract["pages"][0],None]},
        ):
            with self.subTest(data=data):
                self.write_contract(data)
                self.assertIsNone(read_built_page_plan(self.dist))
        (self.dist / "tn-pages-contract.json").write_text("invalid",encoding="utf-8")
        self.assertIsNone(read_built_page_plan(self.dist))

    def test_reject_symlink(self):
        self.write_contract()
        source = self.dist / "other.txt"
        source.write_text("Portfolio",encoding="utf-8")
        try:
            (self.dist / "portfolio.html").symlink_to(source)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertIsNone(read_built_page_plan(self.dist))
