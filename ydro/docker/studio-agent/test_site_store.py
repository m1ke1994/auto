import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from site_store import SiteStore

class StoreTests(unittest.TestCase):
    def test_paths(self):
        store=SiteStore()
        for path in ("../secret","/proc/self/environ","src/../x.js","src/.env","package.json","src/main.js","src/landing-progress.js","src/tn-navigation.js","src\\x.vue","src/a.sh"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                store.write(path,"x")
        store.write("src/components/Hero.vue","<template><h1>Hero</h1></template>")
        self.assertIn("Hero",store.read("src/components/Hero.vue"))
        with self.assertRaises(ValueError):
            store.read("/proc/self/environ")
    def test_export(self):
        store=SiteStore()
        with self.assertRaises(ValueError):
            store.validate()
        store.write("src/App.vue",'<template><main><section><h1>Beauty Atelier</h1><p class="hero-lede">A quiet premium beauty studio.</p></section></main></template>')
        store.write("src/style.css","main { color: red; }")
        store.write("src/components/Hero.vue","<template><h1>Hero</h1></template>")
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"site.zip"
            store.export(output,"deepseek-v4-pro")
            with zipfile.ZipFile(output) as z:
                self.assertIn("src/App.vue",z.namelist())
                html=z.read("index.html").decode()
                self.assertIn("<title>Beauty Atelier</title>",html)
                self.assertIn('name="description"',html)
                self.assertIn("src/landing-progress.js",z.namelist())
                self.assertIn("src/tn-navigation.js",z.namelist())
                main=z.read("src/main.js").decode()
                self.assertIn("import {installMobileNavigation}",main)
                self.assertIn("installMobileNavigation();",main)
                self.assertEqual(json.loads(z.read("public/tn-navigation-contract.json"))["version"],1)
                self.assertIn("src/components/CinemaModel.vue",z.namelist())
                self.assertIn("src/cinematic-motion.js",z.namelist())
                self.assertIn("src/components/SceneCarousel.vue",z.namelist())
                self.assertIn("src/components/SceneStory.vue",z.namelist())
                self.assertIn("installLandingProgress();",z.read("src/main.js").decode())
                progress=z.read("src/landing-progress.js").decode()
                self.assertIn("transform-origin:left center",progress)
                self.assertIn("root.scrollHeight - root.clientHeight",progress)
                self.assertIn("root.scrollTop / max",progress)
                self.assertFalse(json.loads(z.read("tracknode-agent.json"))["build_verified"])
                self.assertEqual(json.loads(z.read("package.json"))["scripts"]["build"],"vite build")
            with self.assertRaises(FileExistsError):
                store.export(output,"deepseek-v4-pro")
    def test_trusted_cinema_component(self):
        with self.assertRaises(ValueError):
            SiteStore().write("src/components/CinemaModel.vue","override")

    def test_cinematic_direction(self):
        from art_direction import cinematic_direction
        plan={"mode":"immersive","subject":"sports car"}
        item={"quality_tier":"conditional","yaw":225}
        normal=cinematic_direction(plan,item,"car detailing")
        self.assertEqual(normal["opening_yaw"],225)
        self.assertEqual(normal["model_role"],"primary")
        self.assertNotIn(normal["motion"],("idle_float","detail_focus"))
        accent=cinematic_direction(plan,item,"маленькая модель по краям")
        self.assertEqual(accent["layout"],"floating_edges")
        self.assertEqual(accent["model_role"],"accent")
        self.assertNotEqual(accent["motion"],"idle_float")
        self.assertEqual(cinematic_direction(plan,None,"site")["layout"],"editorial_photo")
        self.assertEqual(normal,cinematic_direction(plan,item,"car detailing"))
        with self.assertRaises(ValueError):
            SiteStore().write("src/cinematic-motion.js","override")

    def test_storyboard_contract(self):
        from storyboard import validate_storyboard
        layouts=("full_bleed","sticky_story","horizontal_gallery","quote_scene","finale")
        sections=("home","about","services","benefits","contacts")
        raw={"concept":"A deliberate film about design","rhythm":"Quiet light and changing typography","chapters":[
            dict(section=s,layout=l,visual="a specific product",caption="an honest title",start="opening frame",end="closing frame",transition="slow dissolve",mobile="readable stacked fallback") for s,l in zip(sections,layouts)]}
        store=SiteStore()
        store.scene_required=True
        self.assertTrue(store.scene_issues())
        store.set_storyboard(json.dumps(raw))
        self.assertEqual(store.storyboard,validate_storyboard(raw))
        self.assertEqual(len(store.scene_issues()),2)
        for name in ("SceneStory","SceneCarousel"):
            with self.assertRaises(ValueError):
                store.write("src/components/"+name+".vue","override")
        with tempfile.TemporaryDirectory() as d:
            store.set_plan("Original art direction and storyboard for a product film. "*2)
            store.write("src/style.css","main{color:red}")
            p=Path(d)/"checkpoint.zip"
            store.checkpoint(p,"test","cinema")
            with zipfile.ZipFile(p) as z:
                self.assertEqual(json.loads(z.read("STORYBOARD.json")),store.storyboard)
                contract=json.loads(z.read("public/tn-scene-contract.json"))
                self.assertEqual(contract["version"],1)
                self.assertIn("portfolio",contract["allowedSections"])
        raw["chapters"][1]["layout"]="full_bleed"
        with self.assertRaises(ValueError):
            validate_storyboard(raw)

    def test_limits(self):
        with self.assertRaises(ValueError):
            SiteStore().write("src/App.vue","x"*64001)

    def test_premium_art_direction_and_review(self):
        store=SiteStore()
        store.write("src/App.vue", """<script setup>
import SiteFooter from './components/SiteFooter.vue'
import SiteHeader from './components/SiteHeader.vue'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
const options = { scrub: true }
</script><template><SiteHeader /><main>
<section id="home" data-tn-section="home" data-tn-scene="opening"><h1>Hero</h1><div data-tn-motion>One</div></section>
<section id="about" data-tn-section="about" data-tn-scene="middle"><div data-tn-motion>Two</div></section>
<section id="services" data-tn-section="services" data-tn-scene="finale"><article data-tn-service>Three</article></section>
<section id="benefits" data-tn-section="benefits">Benefits</section>
<section id="contacts" data-tn-section="contacts">Contacts</section>
</main><SiteFooter /></template>""")
        store.write("src/components/SiteHeader.vue","<template><header data-tn-header><nav><a href='#home'>Home</a><a href='#about'>About</a><a href='#services'>Services</a><a href='#contacts'>Contacts</a></nav></header></template>")
        store.write("src/components/SiteFooter.vue","<template><footer data-tn-footer><a href='#home'>Top</a></footer></template>")
        store.write("src/style.css","main { color: red; }")
        store.write("src/components/Hero.vue","<template><h1>Hero</h1></template>")
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"site.zip"
            with self.assertRaises(ValueError):
                store.export(output,"deepseek-v4-pro","cinema")
            store.set_plan("Art direction, audience, scenes, motion and accessibility. " * 3)
            store.set_review("Source review only; build and browser checks still pending.")
            store.write("src/style.css","main { color: blue; }")
            with self.assertRaises(ValueError):
                store.export(output,"deepseek-v4-pro","cinema")
            store.set_review("Source review only; build and browser checks still pending.")
            store.export(output,"deepseek-v4-pro","cinema")
            with zipfile.ZipFile(output) as z:
                self.assertIn("ART_DIRECTION.md",z.namelist())
                self.assertIn("SELF_REVIEW.md",z.namelist())
                self.assertFalse(json.loads(z.read("tracknode-agent.json"))["visual_verified"])
                deps=json.loads(z.read("package.json"))["dependencies"]
                self.assertEqual(set(deps),{"vue","three","gsap","lenis"})

    def test_model_pages_reject_competing_lenis_import(self):
        from quality import quality_issues
        for js in ("import Smooth from 'lenis'", 'const lib=import("lenis")', 'import "lenis"'):
            files={"src/App.vue":"<template><CinemaModel /></template>","src/motion.js":js}
            self.assertTrue(any("Remove Lenis" in issue for issue in quality_issues(files,"cinema")))
            files["src/App.vue"]="<template><main /></template>"
            self.assertFalse(any("Remove Lenis" in issue for issue in quality_issues(files,"cinema")))

    def test_primary_hero_uses_compiled_storyboard_captions(self):
        from models3d import ModelLibrary
        from quality import quality_issues
        from test_site_pages import fixture
        store=fixture()
        store.set_pages([])
        for name in list(store.files):
            if name.startswith("src/pages/"):
                del store.files[name]
        store.models=ModelLibrary()
        model_path="tn-models/headphones/model.gltf"
        store.models.credits["headphones"]={"path":model_path}
        store.profile="cinema"
        store.scene_required=True
        layouts=("full_bleed","sticky_story","horizontal_gallery","quote_scene","finale")
        sections=("home","about","services","benefits","contacts")
        captions=["Precision sound","Quiet engineering","Material details","Pure listening","Made for you"]
        store.set_storyboard(dict(concept="Headphones and sound architecture",rhythm="Editorial product lighting",chapters=[
            dict(section=k,layout=l,visual="Product photography",caption=c,start="Opening frame",end="Closing frame",transition="Slow dissolve",mobile="Readable stacked visual")
            for k,l,c in zip(sections,layouts,captions)]))
        app=store.files["src/App.vue"].replace('<h1>School home</h1>', '<div class="hero-stage"><CinemaModel model-path="'+model_path+'" label="Wireless headphones" /></div><div class="hero-content"><h1>School home</h1></div>')
        store.write("src/App.vue",app)
        self.assertTrue(any("scroll captions" in issue for issue in quality_issues(store.files,"cinema")))
        issues=store.source_issues()
        self.assertFalse(any("captions" in issue or "Hero compiler:" in issue for issue in issues),issues)
        self.assertNotIn("tn-film-captions",store.files["src/App.vue"])
        self.assertTrue(any("ScrollTrigger" in issue for issue in issues))
        store.write("src/App.vue",app.replace('class="hero-stage"','class="other-stage"'))
        self.assertTrue(any("Hero compiler:" in issue for issue in store.source_issues()))

    def test_quality_gate(self):
        from quality import quality_issues
        store=SiteStore()
        store.profile="cinema"
        store.write("src/App.vue","<template><main>Site</main></template>")
        store.write("src/style.css","main { color: red; }")
        issues=quality_issues(store.files,"cinema")
        self.assertTrue(any("SiteFooter" in issue for issue in issues))
        self.assertTrue(any("scrubbed" in issue for issue in issues))
        self.assertTrue(any("SiteHeader" in issue for issue in issues))
        self.assertTrue(any("id=contacts" in issue for issue in issues))
        self.assertTrue(any("data-tn-service" in issue for issue in issues))
        with self.assertRaisesRegex(ValueError,"Fix before review"):
            store.set_review("Source review should reject incomplete cinematic pages.")

    def test_required_section_attributes(self):
        from quality import literal_attribute
        self.assertTrue(literal_attribute('<section id="home">',"id","home"))
        self.assertFalse(literal_attribute('<section :id="home">',"id","home"))
        self.assertFalse(literal_attribute('<section data-id="home">',"id","home"))

    def test_profiles(self):
        from art_direction import PROFILES, build_prompt
        for profile in PROFILES:
            self.assertIn("USER BRIEF EXAMPLE",build_prompt("USER BRIEF EXAMPLE",profile))
            self.assertIn("filling strictly left to right",build_prompt("Test",profile))
        with self.assertRaises(ValueError):
            SiteStore().write("src/landing-progress.js","override")
        self.assertIn("scroll-driven scenes",build_prompt("Test","cinema"))


    def test_prompt_only_contacts_do_not_inject_legacy_widget(self):
        from art_direction import PROFILES, build_prompt
        brief="Телефон: +7 (900) 123-45-67\nEmail: info@school.example"
        for profile in PROFILES:
            prompt=build_prompt(brief,profile)
            self.assertIn(brief,prompt)
            self.assertIn("sole source of public contact information",prompt)
            self.assertIn("Never infer or invent missing phone numbers",prompt)
        store=SiteStore()
        store.write("src/App.vue",'<template><main><section id="contacts"><a href="mailto:info@school.example">info@school.example</a></section></main></template>')
        store.write("src/style.css","main{color:red}")
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"prompt-contacts.zip"
            store.export(output,"fixture")
            with zipfile.ZipFile(output) as z:
                self.assertNotIn("CONTACTS.json",z.namelist())
                self.assertNotIn("public/tn-contact-contract.json",z.namelist())
                self.assertNotIn("src/tn-contacts.js",z.namelist())
                self.assertIn(b"mailto:info@school.example",z.read("src/App.vue"))

    def test_public_contacts_are_trusted_and_exported_without_ai(self):
        store=SiteStore()
        contacts={"phone":"+7 (900) 123-45-67","email":"sales@example.com","address":"Москва <Example>","telegram":"https://t.me/example"}
        store.set_contacts(contacts)
        store.write("src/App.vue","<template><main>Test</main></template>")
        store.write("src/style.css","main{color:red}")
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"contacts.zip"
            store.export(output,"test")
            with zipfile.ZipFile(output) as z:
                self.assertEqual(json.loads(z.read("CONTACTS.json")),contacts)
                entries=json.loads(z.read("public/tn-contact-contract.json"))
                self.assertEqual(entries[0]["href"],"tel:+79001234567")
                self.assertEqual(entries[1]["href"],"mailto:sales@example.com")
                self.assertIn("node.textContent",z.read("src/tn-contacts.js").decode())
                self.assertIn("installContacts();",z.read("src/main.js").decode())
        for data in ({"website":"javascript:alert(1)"},{"website":"https://user:pass@example.com/"},{"phone":"abc"},{"email":"x@example.com?subject=bad"}):
            with self.assertRaises(ValueError):
                store.set_contacts(data)
        with self.assertRaises(ValueError):
            store.write("src/tn-contacts.js","override")

    def test_yandex_map_is_optional_and_trusted(self):
        store=SiteStore()
        url="https://api-maps.yandex.ru/frame/v1/-/CVh7YBYg"
        for contacts in ({"yandex_map":url}, {"address":"Office","yandex_map":"https://evil.example/frame/v1/-/x"}, {"address":"Office","yandex_map":"https://api-maps.yandex.ru.evil.example/frame/v1/-/x"}, {"address":"Office","yandex_map":"https://api-maps.yandex.ru/other"}):
            with self.assertRaises(ValueError):
                store.set_contacts(contacts)
        store.set_contacts({"address":"Office","yandex_map":url})
        store.write("src/App.vue","<template><main>Test</main></template>")
        store.write("src/style.css","main{color:red}")
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"map.zip"
            store.export(output,"test")
            with zipfile.ZipFile(output) as z:
                self.assertEqual(json.loads(z.read("CONTACTS.json"))["yandex_map"],url)
                runtime=z.read("src/tn-contacts.js").decode()
                self.assertIn(url,runtime)
                self.assertIn("button.addEventListener('click'",runtime)
                self.assertIn("frame.src=mapUrl",runtime)
                self.assertEqual([e["key"] for e in json.loads(z.read("public/tn-contact-contract.json"))],["address"])

    def test_new_model_contract_rejects_repeated_model_in_story(self):
        from models3d import ModelLibrary
        store=SiteStore(models=ModelLibrary())
        model_path="tn-models/perfume/model.gltf"
        store.models.credits["perfume"]={"path":model_path}
        store.hero_only_model=True
        model='<CinemaModel model-path="'+model_path+'" />'
        hero='<section id="home" data-tn-section="home"><div data-tn-scene="reveal">'+model+'</div></section>'
        story='<section id="process" data-tn-section="process"><SceneStory :chapters="chapters"><template #visual>'+model+'</template></SceneStory></section>'
        store.write("src/App.vue","<template><main>"+hero+story+"</main></template>")
        self.assertTrue(any("Hero-only model contract" in x for x in store.model_issues()))
        store.write("src/App.vue","<template><main>"+hero+story.replace(model,'<img :src="item.image" alt="" />')+"</main></template>")
        self.assertEqual(store.model_issues(),[])
        store.write("src/App.vue","<template><main>"+story+"</main></template>")
        self.assertTrue(any("Hero-only model contract" in x for x in store.model_issues()))
        store.hero_only_model=False
        self.assertEqual(store.model_issues(),[])

    def test_model_placement_follows_nested_import_alias(self):
        from quality import scene_component_locations
        files={
            "src/App.vue":'<script setup>import Process from "./components/Process.vue"</script><template><main><section data-tn-section="home"><CinemaModel /></section><section data-tn-section="process"><Process /></section></main></template>',
            "src/components/Process.vue":'<script setup>import Bottle from "./CinemaModel.vue"</script><template><div><Bottle /></div></template>',
        }
        rows=scene_component_locations(files,{"CinemaModel"},{"home"},semantic_only=True)
        self.assertEqual([x["section"] for x in rows],["home","process"])
        self.assertEqual([x["valid"] for x in rows],[True,False])

if __name__=="__main__":
    unittest.main()


class DuplicateAttributeRegressionTests(unittest.TestCase):
    def test_detects_duplicate_attributes_with_locations(self):
        from quality import duplicate_attribute_issues
        for markup, key in [
            ('<div class="a" class="b"></div>', 'class'),
            ('<img src="a" src="b" />', 'src'),
            ('<Card :items="a" :items="b" />', ':items'),
            ('<button @click="a" @click="b">Go</button>', '@click'),
            ('<div data-tn-film-experience="1" data-tn-film-experience="1"></div>', 'data-tn-film-experience'),
            ('<input disabled disabled />', 'disabled'),
        ]:
            with self.subTest(key=key):
                issues=duplicate_attribute_issues({"src/App.vue":"<template>\n"+markup+"\n</template>"})
                self.assertEqual(len(issues),1)
                self.assertIn("src/App.vue:2:",issues[0])
                self.assertIn("Duplicate attribute "+key,issues[0])

    def test_distinct_bindings_comments_and_script_are_not_duplicates(self):
        from quality import duplicate_attribute_issues
        source="""<script setup>const sample='<div class="a" class="b">'</script>
<template><!-- <div id="a" id="b"> --><div class="a" :class="state" data-note="class='x' class='y'"><img src="a" /><img src="b" /></div></template>"""
        self.assertEqual(duplicate_attribute_issues({"src/App.vue":source}),[])

    def test_quality_gate_blocks_duplicate_in_any_profile(self):
        for profile in ("standard","premium","cinema"):
            store=SiteStore()
            store.write("src/App.vue",'<template><main class="a" class="b"></main></template>')
            self.assertTrue(any("Duplicate attribute class" in issue for issue in store.source_issues(profile)))


    def test_motion_duplicate_safe_repair_and_conflict_preservation(self):
        from quality import repair_template, duplicate_attribute_issues
        for attrs in ('data-tn-motion data-tn-motion="rule"', 'data-tn-motion="rule" data-tn-motion', 'data-tn-motion="rule" data-tn-motion=\'rule\''):
            source='<template><p '+attrs+'>Test</p></template>'
            result=repair_template(source)
            self.assertEqual(result.count("data-tn-motion"),1)
            self.assertIn('rule',result)
            self.assertEqual(repair_template(result),result)
        conflict='<template><p data-tn-motion="a" data-tn-motion="b">Test</p></template>'
        self.assertEqual(repair_template(conflict),conflict)
        self.assertTrue(duplicate_attribute_issues({"src/App.vue":conflict}))

    def test_promotes_existing_reviews_label_without_inventing_content(self):
        from quality import repair_template, missing_section_heading_issues
        source='<template><section id="reviews" data-tn-section="reviews"><p class="kicker" data-tn-motion data-tn-motion="rule">Отзывы</p><p>Оставьте ваше мнение.</p></section></template>'
        fixed=repair_template(source)
        self.assertIn('<h2 class="kicker" data-tn-motion="rule">Отзывы</h2>',fixed)
        self.assertIn('<p>Оставьте ваше мнение.</p>',fixed)
        self.assertEqual(repair_template(fixed),fixed)
        self.assertTrue(missing_section_heading_issues({"src/App.vue":source},["reviews"]))
        self.assertEqual(missing_section_heading_issues({"src/App.vue":fixed},["reviews"]),[])
        with_heading=source.replace('<p>Оставьте','<h2>Feedback</h2><p>Оставьте')
        self.assertIn('<p class="kicker"',repair_template(with_heading))
        self.assertEqual(repair_template(source,headings=False).count('<h2'),0)

    def test_commercial_heading_gate_does_not_break_legacy_scene_check(self):
        store=SiteStore()
        store.scene_required=True
        self.assertIsInstance(store.scene_issues(),list)
        store.commercial_contract=True
        store.write("src/App.vue",'<template><section id="reviews" data-tn-section="reviews"><p>Feedback is welcome.</p></section></template>')
        self.assertTrue(any("section reviews needs a visible semantic heading" in item for item in store.commercial_issues()))
        store.write("src/App.vue",'<template><section id="reviews" data-tn-section="reviews"><p class="kicker">Отзывы</p></section></template>')
        self.assertFalse(any("section reviews needs a visible semantic heading" in item for item in store.commercial_issues()))
