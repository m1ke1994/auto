import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from tailwind_runtime import VERSION, CSS_PATH, COMPONENTS, RESERVED_FILES, validate_generated_css
from site_store import SiteStore, RESERVED
from test_site_pages import fixture
from skill_engine import select_skills, RULES, MAX_CHARS, MAX_SKILLS
from repair_input import restore
from media import MediaLibrary
from models3d import ModelLibrary


class TailwindRuntimeTests(unittest.TestCase):
    def test_opt_in_multipage_export_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            store=fixture()
            store.tailwind_enabled=True
            store.set_plan("Individual editorial art direction, fully responsive cards and accessible controls.")
            path=Path(d)/"site.zip"
            store.export(path,"fixture")
            with ZipFile(path) as z:
                self.assertEqual(json.loads(z.read("tracknode-agent.json"))["tailwind_contract"],1)
                deps=json.loads(z.read("package.json"))["devDependencies"]
                self.assertEqual(deps["tailwindcss"],VERSION)
                self.assertEqual(deps["@tailwindcss/vite"],VERSION)
                cfg=z.read("vite.config.js")
                self.assertIn(b"vue(),tailwindcss()",cfg)
                self.assertIn(b'"pricing.html"',cfg)
                for entry in ("src/main.js","src/tn-page-main.js"):
                    self.assertEqual(z.read(entry).count(b"import './tn-tailwind.css';"),1)
                css=z.read(CSS_PATH)
                self.assertNotIn(b"preflight.css",css)
                self.assertIn(b"source(none)",css)
                for name in COMPONENTS:
                    self.assertIn("src/components/"+name,z.namelist())
            restored=SiteStore(MediaLibrary(""),ModelLibrary())
            restore(restored,path)
            self.assertTrue(restored.tailwind_enabled)
            self.assertFalse(RESERVED_FILES.intersection(restored.files))
            restored.export(Path(d)/"restored.zip","fixture")
            with ZipFile(Path(d)/"restored.zip") as z:
                self.assertIn(CSS_PATH,z.namelist())

    def test_legacy_is_not_silently_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            store=fixture()
            store.set_plan("Legacy visual design preserved with no Tailwind utility injection; retain the existing custom CSS and cinematic presentation unchanged.")
            path=Path(d)/"old.zip"
            store.export(path,"fixture")
            with ZipFile(path) as z:
                self.assertNotIn(CSS_PATH,z.namelist())
                self.assertNotIn(b"tailwindcss",z.read("vite.config.js"))
            restored=SiteStore(MediaLibrary(""),ModelLibrary())
            restore(restored,path)
            self.assertFalse(restored.tailwind_enabled)

    def test_generated_sources_cannot_replace_compiler_or_load_plugins(self):
        store=SiteStore()
        store.tailwind_enabled=True
        for path in RESERVED_FILES:
            self.assertIn(path,RESERVED)
            with self.assertRaises(ValueError):
                store.write(path,"bad")
        for text in ('@plugin "bad";','@config "bad";','@source "/";','@import "tailwindcss";','@apply flex;'):
            with self.assertRaises(ValueError):
                validate_generated_css("src/style.css",text)
            with self.assertRaises(ValueError):
                validate_generated_css("src/App.vue","<template><p>Hello</p></template><style>"+text+"</style>")
        store.write("src/style.css",":root{--accent:#f60} @media(max-width:640px){.hero{padding:1rem}}")
        store.write("src/App.vue",'<template><div class="grid grid-cols-1 md:grid-cols-2">Hello</div></template>')

    def test_skills_enabled_only_with_compiler(self):
        for mode in ("generate","technical-repair","visual-repair","photo-repair"):
            for profile in ("standard","premium","cinema"):
                args=dict(mode=mode,profile=profile,asset_style="realistic",brief="architecture")
                self.assertNotIn("TN-013",select_skills(**args)[1]["rule_ids"])
                self.assertIn("TN-013",select_skills(**args,tailwind=True)[1]["rule_ids"])


    def test_tailwind_skill_budget_on_all_diagnostics(self):
        checks=sorted({c for rule in RULES for c in rule.checks})
        for mode in ("generate","technical-repair","visual-repair","photo-repair"):
            for profile in ("standard","premium","cinema"):
                for style in ("realistic","stylized"):
                    for brief in ("architecture","automotive","perfume","general"):
                        skills,report=select_skills(mode=mode,profile=profile,asset_style=style,brief=brief,tailwind=True,has_photos=True,notes={"devices":[{"failed":checks}]})
                        self.assertLessEqual(report["context_chars"],MAX_CHARS)
                        self.assertLessEqual(len(skills),MAX_SKILLS)
