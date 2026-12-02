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
    home='<section id="home" data-tn-section="home"><h1>School home</h1><p class="hero-lede">A demonstration school with individual lessons and practical learning for every student.</p><a href="#contacts">Discuss a learning plan</a></section>'
    about='<section id="about" data-tn-section="about"><h2>About our school</h2><p>We help students understand challenging material, develop confidence and learn at a comfortable pace.</p></section>'
    services='<section id="services" data-tn-section="services"><h2>Learning formats</h2>'+''.join('<article data-tn-service><h3>'+title+'</h3><p>'+copy+'</p></article>' for title,copy in (("Individual lessons","A tailored learning plan for each student with regular feedback."),("Exam preparation","Structured practice with clear objectives and progress reviews."),("Small groups","Collaborative lessons in a supportive learning environment.")))+'</section>'
    benefits='<section id="benefits" data-tn-section="benefits"><h2>Our approach</h2><p>Choose flexible lessons and a practical plan designed around your learning goals.</p></section>'
    contacts='<section id="contacts" data-tn-section="contacts"><h2>Contact the school</h2><p>Discuss subjects, learning formats and availability with our education team.</p></section>'
    store.write("src/App.vue",'<script setup>import SiteHeader from "./components/SiteHeader.vue";import SiteFooter from "./components/SiteFooter.vue";</script><template><SiteHeader/><main>'+home+about+services+benefits+contacts+'</main><SiteFooter/></template>')
    links='<a href="#home">Home</a><a href="#about">About</a><a href="#services">Services</a><a href="#contacts">Contacts</a><a href="./teachers.html">Teachers</a><a href="./pricing.html">Pricing</a>'
    store.write("src/components/SiteHeader.vue",'<template><header data-tn-header><nav>'+links+'</nav></header></template>')
    store.write("src/components/SiteFooter.vue",'<template><footer data-tn-footer>'+links+'<p>Educational demonstration website</p></footer></template>')
    store.write("src/style.css","body{margin:0;font:18px system-ui}header,footer,main{padding:18px}header{position:sticky;top:0;background:#fff;z-index:10}nav,footer{display:flex;flex-wrap:wrap;gap:10px}main{min-height:60vh}section{min-height:65vh;scroll-margin-top:110px;padding:12px;box-sizing:border-box}a{color:#245}")
    for p in PAGES:
        slug=p["slug"]
        store.write("src/pages/"+slug+".vue",'<template><section id="page-'+slug+'" data-tn-section="page-'+slug+'"><h1>'+p["title"]+'</h1><p class="page-lede">Detailed information about our '+slug+' and learning services for students.</p><p>Our individual education centre offers a clear plan and convenient learning formats.</p><a href="./index.html#home">Return home</a></section></template>')
    return store


class PageTests(unittest.TestCase):
    def test_invalid_plans(self):
        for value in (None, {}, [{"slug":"../x","title":"Title"}], [{"slug":"index","title":"Title"}], PAGES+PAGES, [{"slug":"ok","title":"<script>"}], [{"slug":"other","title":"Главная"}], PAGES*3):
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
                self.assertTrue(all((entry.external_attr >> 16) == 0o100644 for entry in z.infolist()))
                self.assertIn("pricing.html",z.namelist())
                self.assertIn(b"<title>Teachers</title>",z.read("teachers.html"))
                self.assertIn(b'/src/tn-page-main.js',z.read("teachers.html"))
                entry=z.read("src/tn-page-main.js")
                self.assertIn(b'./index.html',entry)
                self.assertIn(b"installMobileNavigation",entry)
                self.assertIn(b"installLandingProgress",entry)
                self.assertEqual(json.loads(z.read("PAGES.json")),PAGES)
                self.assertIn(b'"pricing.html"',z.read("vite.config.js"))
            del store.files["src/pages/teachers.vue"]
            with self.assertRaisesRegex(ValueError,"Missing page"):
                store.export(Path(d)/"bad.zip","fixture")
            self.assertTrue(store.checkpoint(Path(d)/"checkpoint.zip","fixture",None) is False) # no plan yet
        with self.assertRaises(ValueError):
            store.write("src/tn-page-main.js","override")

    def test_home_metadata_from_unlabelled_intro_after_heading(self):
        store=fixture()
        store.files['src/App.vue']=store.files['src/App.vue'].replace('class="hero-lede"','class="hero-sub"')
        with tempfile.TemporaryDirectory() as d:
            archive=Path(d)/'site.zip'
            store.export(archive,'fixture')
            with zipfile.ZipFile(archive) as z:
                self.assertIn(b'<meta name="description" content="A demonstration school',z.read('index.html'))

    def test_missing_nav_and_duplicate_heading(self):
        store=fixture()
        store.files["src/components/SiteHeader.vue"]="<template><header></header></template>"
        store.files["src/pages/teachers.vue"]=store.files["src/pages/teachers.vue"].replace("</section>","<h1>Again</h1></section>")
        issues=store.page_issues()
        self.assertTrue(any("exactly one" in x for x in issues))
        self.assertTrue(any("header: missing" in x for x in issues))


if __name__=="__main__":
    unittest.main()


