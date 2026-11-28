import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from site_store import SiteStore
from site_pages import validate_pages, page_issues

PAGES=[{"slug":"teachers","title":"Teachers"},{"slug":"pricing","title":"Pricing"}]


def fixture():
    store=SiteStore()
    store.set_pages(PAGES)
    store.write("src/App.vue",'<script setup>import SiteHeader from "./components/SiteHeader.vue";import SiteFooter from "./components/SiteFooter.vue";</script><template><SiteHeader/><main><section id="home"><h1>School home</h1><p class="hero-lede">A demonstration school with individual lessons.</p></section></main><SiteFooter/></template>')
    links='<a href="#home">Home</a><a href="./teachers.html">Teachers</a><a href="./pricing.html">Pricing</a>'
    store.write("src/components/SiteHeader.vue",'<template><header data-tn-header><nav>'+links+'</nav></header></template>')
    store.write("src/components/SiteFooter.vue",'<template><footer data-tn-footer>'+links+'<p>Educational demonstration website</p></footer></template>')
    store.write("src/style.css","body{margin:0;font:18px system-ui}header,footer,main{padding:24px}nav,footer{display:flex;flex-wrap:wrap;gap:12px}main{min-height:60vh}a{color:#245}")
    for p in PAGES:
        slug=p["slug"]
        store.write("src/pages/"+slug+".vue",'<template><section id="page-'+slug+'" data-tn-section="page-'+slug+'"><h1>'+p["title"]+'</h1><p class="page-lede">Detailed information about our '+slug+' and learning services for students.</p><p>Our individual education centre offers a clear plan and convenient learning formats.</p><a href="./index.html#home">Return home</a></section></template>')
    return store


class PageTests(unittest.TestCase):
    def test_invalid_plans(self):
        for value in (None, {}, [{"slug":"../x","title":"Title"}], [{"slug":"index","title":"Title"}], PAGES+PAGES, [{"slug":"ok","title":"<script>"}], PAGES*3):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_pages(value)

    def test_export_and_source_gate(self):
        store=fixture()
        self.assertEqual(store.page_issues(),[])
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"site.zip"
            store.export(output,"fixture")
            with zipfile.ZipFile(output) as z:
                self.assertIn("teachers.html",z.namelist())
                self.assertIn("pricing.html",z.namelist())
                self.assertIn(b"<title>Teachers</title>",z.read("teachers.html"))
                self.assertIn(b'/src/tn-page-main.js',z.read("teachers.html"))
                self.assertIn(b'./index.html',z.read("src/tn-page-main.js"))
                self.assertEqual(json.loads(z.read("PAGES.json")),PAGES)
                self.assertIn(b'"pricing.html"',z.read("vite.config.js"))
            del store.files["src/pages/teachers.vue"]
            with self.assertRaisesRegex(ValueError,"Missing page"):
                store.export(Path(d)/"bad.zip","fixture")
            self.assertTrue(store.checkpoint(Path(d)/"checkpoint.zip","fixture",None) is False) # no plan yet
        with self.assertRaises(ValueError):
            store.write("src/tn-page-main.js","override")

    def test_missing_nav_and_duplicate_heading(self):
        store=fixture()
        store.files["src/components/SiteHeader.vue"]="<template><header></header></template>"
        store.files["src/pages/teachers.vue"]=store.files["src/pages/teachers.vue"].replace("</section>","<h1>Again</h1></section>")
        issues=store.page_issues()
        self.assertTrue(any("exactly one" in x for x in issues))
        self.assertTrue(any("header: missing" in x for x in issues))


if __name__=="__main__":
    unittest.main()


# CI fixture exporter uses the same SiteStore, no provider or network.
