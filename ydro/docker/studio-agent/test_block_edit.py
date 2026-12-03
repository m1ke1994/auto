import unittest
from block_edit import patch, find_block

class BlockEditTests(unittest.TestCase):
    def test_typed_operation_routes_photo_edits_before_ai_patch(self):
        from block_edit import classify_edit_operation, BlockEditError
        self.assertEqual(classify_edit_operation('replace the gallery photo'), 'image_replace')
        self.assertEqual(classify_edit_operation('change the heading text'), 'text')
        self.assertEqual(classify_edit_operation('make the section color darker'), 'style')
        with self.assertRaisesRegex(BlockEditError, 'Mixed photo'):
            classify_edit_operation('replace the photo and change the heading text')

    def test_protected_contract_diagnostics_expose_counts_only(self):
        from block_edit import protected_contract_diff
        old='<section id="about"><a href="mailto:a@example.com">x</a></section>'
        new='<section id="about"><a href="mailto:b@example.com">x</a></section>'
        diff=protected_contract_diff(old,new)
        self.assertEqual(diff['links']['before'], 1)
        self.assertEqual(diff['links']['after'], 1)
        self.assertNotIn('mailto:a@example.com', repr(diff))

    def setUp(self):
        self.home='<section id="home" data-tn-section="home"><h1>Old</h1><section><p>Nested</p></section></section>'
        self.about='<section id="about" data-tn-section="about"><h2>About</h2></section>'
        self.files={"src/App.vue":("<template>"+self.home+self.about+"</template>").encode(),"src/style.css":b"body{color:red}","tracknode-agent.json":b'{"engine":"openhands-sdk"}',"public/photo.webp":b"asset"}

    def test_only_selected_root_and_scoped_css(self):
        result=patch(self.files,"home",{"markup":self.home.replace("Old","New"),"rules":[{"selector":"h1","declarations":"font-size:clamp(2rem,4vw,4rem)","mobile":False}]})
        self.assertIn(self.about.encode(),result["src/App.vue"])
        self.assertIn(b"#home h1{",result["src/style.css"])
        self.assertEqual(result["public/photo.webp"],self.files["public/photo.webp"])
        self.assertIn(b"Old",self.files["src/App.vue"])

    def test_reject_other_section_and_global_style(self):
        for markup,rules in [(self.home+self.about,[]),(self.home,[{"selector":"h1","declarations":"color:red}body{display:none","mobile":False}])]:
            with self.assertRaises(ValueError):
                patch(self.files,"home",{"markup":markup,"rules":rules})

    def test_existing_model_path_is_locked(self):
        old=self.home.replace("<h1>Old</h1>",'<CinemaModel model-path="tn-models/car/model.gltf" />')
        self.files["src/App.vue"]=("<template>"+old+self.about+"</template>").encode()
        with self.assertRaises(ValueError):
            patch(self.files,"home",{"markup":old.replace("tn-models/car/","tn-models/other/"),"rules":[]})

    def test_multiline_unicode_source_offsets(self):
        source='<template>\n  <header data-tn-header>Привет</header>\n  '+self.home.replace('Old','Инженерия эмоций')+'\n'+self.about+'\n</template>'
        name,start,end=find_block({'src/App.vue':source},'home')
        self.assertEqual(source[start:end],self.home.replace('Old','Инженерия эмоций'))
        name,start,end=find_block({'src/App.vue':source},'header')
        self.assertEqual(source[start:end],'<header data-tn-header>Привет</header>')

    def test_equivalent_root_format_and_scoped_selectors(self):
        changed=self.home.replace('<section id="home" data-tn-section="home">',"<section data-tn-section='home' id='home'>").replace("Old","New")
        result=patch(self.files,"home",{"markup":"  "+changed+"\n","rules":[{"selector":":scope, :scope h1, .hero-copy p","declarations":"color:red","mobile":False}]})
        self.assertIn(b'<section id="home" data-tn-section="home">',result["src/App.vue"])
        self.assertIn(b"#home,#home h1,#home .hero-copy p{color:red}",result["src/style.css"])
        self.assertIn(self.about.encode(),result["src/App.vue"])

    def test_reject_changed_root_and_escaping_selector(self):
        for markup,selector in [(self.home.replace('id="home"','id="home" class="changed"'),"h1"),(self.home,"h1, :scope + body")]:
            with self.assertRaises(ValueError):
                patch(self.files,"home",{"markup":markup,"rules":[{"selector":selector,"declarations":"color:red","mobile":False}]})

    def test_safe_failure_reason(self):
        from block_edit import BlockEditError, failure_detail, normalize_patch_response
        self.assertEqual(failure_detail(BlockEditError("Outer tag attributes changed")),"Outer tag attributes changed")
        self.assertEqual(failure_detail(ValueError("secret response content")),"ValueError")

    def test_patch_response_normalizes_only_unambiguous_format(self):
        from block_edit import BlockEditError, normalize_patch_response
        normalized=normalize_patch_response({"markup":self.home,"rules":[
            {"selector":"h1","declarations":"color:red"},
            {"selector":"p","declarations":"color:blue","media":"mobile"},
        ]})
        self.assertEqual(normalized["rules"][0]["mobile"],False)
        self.assertEqual(normalized["rules"][1]["mobile"],True)
        with self.assertRaisesRegex(BlockEditError,"rule 0"):
            normalize_patch_response({"markup":self.home,"rules":[{"selector":"h1","declarations":"x","media":"tablet"}]})

    def test_root_class_selector_targets_root_not_descendant(self):
        home=self.home.replace('data-tn-section="home">','data-tn-section="home" class="hero opening">')
        self.files["src/App.vue"]=("<template>"+home+self.about+"</template>").encode()
        rules=[
            {"selector":".hero","declarations":"display:grid","mobile":False},
            {"selector":".hero .hero-stage","declarations":"min-width:0","mobile":False},
            {"selector":".hero","declarations":"display:flex","mobile":True},
            {"selector":":scope .hero","declarations":"color:red","mobile":False},
        ]
        result=patch(self.files,"home",{"markup":home,"rules":rules})
        css=result["src/style.css"]
        self.assertIn(b"#home.hero{display:grid}",css)
        self.assertIn(b"#home.hero .hero-stage{min-width:0}",css)
        self.assertIn(b"@media(max-width:760px){#home.hero{display:flex}}",css)
        self.assertIn(b"#home .hero{color:red}",css)
        self.assertIn(self.about.encode(),result["src/App.vue"])

    def test_local_film_preserves_other_blocks_and_assets(self):
        from block_edit import apply_hero_film
        home='<section id="home" data-tn-section="home" class="hero"><div class="hero-stage"><CinemaModel model-path="tn-models/car/model.gltf" label="Sports car" /></div><div class="hero-content"><h1>Engineering</h1></div></section>'
        self.files["src/App.vue"]=("<template>"+home+self.about+"</template>").encode()
        out=apply_hero_film(self.files)
        self.assertIn(b'data-tn-hero-film',out["src/App.vue"])
        self.assertIn(b'data-tn-film-version="2"',out["src/App.vue"])
        self.assertIn(b'data-tn-film-turn="90"',out["src/App.vue"])
        self.assertIn(b'data-tn-film-pace="compact"',out["src/App.vue"])
        # Attribute order is not part of the HTML contract; check the actual home root.
        from block_edit import FilmMarkup
        source=out["src/App.vue"].decode()
        _,start,end=find_block({"src/App.vue":source},"home")
        root=FilmMarkup(source[start:end]).nodes[0]
        self.assertIn("data-tn-film-background",root["attrs"])
        self.assertEqual(root["attrs"].get("data-tn-film-turn"),"90")
        self.assertEqual(root["attrs"].get("data-tn-film-pace"),"compact")
        self.assertEqual(root["attrs"].get("data-tn-film-engine"),"smooth")
        self.assertEqual(root["attrs"].get("data-tn-film-camera"),"stable")
        self.assertEqual(root["attrs"].get("data-tn-film-pointer"),"1")
        import json
        meta=json.loads(out["tracknode-agent.json"])
        self.assertEqual(meta["hero_film_turn"],90)
        self.assertEqual(meta["hero_film_pace"],"compact")
        self.assertEqual(meta["hero_film_engine"],"smooth")
        self.assertEqual(meta["hero_film_camera"],"stable")
        self.assertIn(b'position:sticky !important; top:0',out["src/style.css"])
        self.assertIn(b'.tn-film-captions',out["src/style.css"])
        self.assertEqual(out["src/App.vue"].count(b'data-tn-film-atmosphere'),1)
        self.assertIn(b'data-tn-film-experience="1"',out["src/App.vue"])
        self.assertIn(b'.tn-exp-glow',out["src/style.css"])
        self.assertEqual(out['src/App.vue'].count(b'class="tn-exp-beam"'),1)
        self.assertEqual(out['src/App.vue'].count(b'class="tn-exp-horizon"'),1)
        self.assertIn(b'transform:translate3d(0,var(--tn-film-offset),0)',out["src/style.css"])
        self.assertIn(b'height:calc(var(--tn-film-vh)*2.2)',out["src/style.css"])
        self.assertIn(b'height:calc(var(--tn-film-vh)*1.8)',out["src/style.css"])
        self.assertIn(b'data-tn-film-background-layer><CinemaModel',out["src/App.vue"])
        self.assertIn(b'class="tn-film-screen"',out["src/App.vue"])
        self.assertIn(self.about.encode(),out["src/App.vue"])
        self.assertEqual(out["public/photo.webp"],self.files["public/photo.webp"])
        self.assertEqual(apply_hero_film(out)["src/App.vue"],out["src/App.vue"])
        from quality import duplicate_attribute_issues
        self.assertEqual(duplicate_attribute_issues({"src/App.vue":out["src/App.vue"].decode()}),[])
        for value in (b"'1'",b'1'):
            legacy=dict(out)
            legacy["src/App.vue"]=out["src/App.vue"].replace(b'data-tn-film-experience="1"',b'data-tn-film-experience='+value)
            upgraded=apply_hero_film(legacy)
            self.assertEqual(upgraded["src/App.vue"],out["src/App.vue"])
        self.assertEqual(apply_hero_film(out)["src/style.css"],out["src/style.css"])
    def test_hero_categories_are_subject_specific_and_ambiguous_is_static(self):
        from art_direction import HERO_DIRECTIONS, classify_film_subject
        pairs={"Apartment building":"large-static","Sports car":"large-dynamic","Pendant lamp":"compact-product",
               "Coral":"organic","Abstract sculpture":"abstract","Office chair":"human-scale",
               "Building with car":"universal","Unknown asset":"universal"}
        for label,direction in pairs.items():
            with self.subTest(label=label):
                self.assertEqual(classify_film_subject(label),direction)
        self.assertEqual(HERO_DIRECTIONS["large-static"][0],0)

    def test_watch_singular_plural_and_product_subjects(self):
        from art_direction import classify_film_subject, HERO_DIRECTIONS
        for label in ("Wristwatch", "Wristwatches", "Watch", "Watches",
                      "Luxury wristwatch chronograph", "Наручные часы", "Glass perfume bottle"):
            with self.subTest(label=label):
                direction=classify_film_subject(label)
                self.assertEqual(direction,"compact-product")
                self.assertEqual(HERO_DIRECTIONS[direction][0],150)
        for label in ("Wristwatchmaker", "Watchtower", "watching", "Car with wristwatch"):
            with self.subTest(label=label):
                self.assertEqual(classify_film_subject(label),"universal")

    def test_local_film_refuses_unknown_layout(self):
        from block_edit import apply_hero_film
        with self.assertRaises(ValueError):
            apply_hero_film(self.files)

    def test_hero_options_reject_unsafe_or_ambiguous_captions(self):
        from storyboard import validate_hero_options
        self.assertEqual(validate_hero_options({"motion":"still","speed":"calm","captions":[" One "]}),
                         {"motion":"still","speed":"calm","captions":["One"]})
        for options in ({"lighting":"invalid"},{"captions":["{{ unsafe }}"]},{"captions":["same"," same "]}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                validate_hero_options(options)

    def test_windows_archive_with_directory_records(self):
        import tempfile, zipfile
        from pathlib import Path
        from block_edit import read_archive
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"windows.zip"
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("src/","")
                z.writestr("src\\components\\","")
                z.writestr("src\\components\\Hero.vue","<template/>")
                z.writestr("tracknode-agent.json",'{"engine":"openhands-sdk"}')
            self.assertEqual(read_archive(path)["src/components/Hero.vue"],b"<template/>")
            self.assertNotIn("src/",read_archive(path))

    def test_archive_rejects_traversal_and_aliases_after_normalizing(self):
        import tempfile, zipfile
        from pathlib import Path
        from block_edit import read_archive
        for names in (["..\\escape.py"],["C:\\evil"],["\\absolute"],["src//file"],["src/App.vue","src\\App.vue"],["src/App.vue","SRC/other.vue"],["src","src/App.vue"],["src/child","src"],[".env"],["src/.git/config"]):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as d:
                path=Path(d)/"bad.zip"
                with zipfile.ZipFile(path,"w") as z:
                    z.writestr("tracknode-agent.json",'{"engine":"openhands-sdk"}')
                    for name in names:
                        z.writestr(name,b"content")
                with self.assertRaises(ValueError):
                    read_archive(path)

    def test_archive_rejects_symlink_even_with_directory_suffix(self):
        import tempfile, zipfile, stat
        from pathlib import Path
        from block_edit import read_archive
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"bad.zip"
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("tracknode-agent.json",'{"engine":"openhands-sdk"}')
                entry=zipfile.ZipInfo("src/link/")
                entry.create_system=3
                entry.external_attr=(stat.S_IFLNK|0o777)<<16
                z.writestr(entry,b"")
            with self.assertRaises(ValueError):
                read_archive(path)

    def test_background_removes_old_split_wrapper_and_preserves_model_slot(self):
        from block_edit import apply_hero_film
        model='<CinemaModel model-path="tn-models/car/model.gltf"><template #fallback><img src="/car.webp"/></template></CinemaModel>'
        home='<section id="home" data-tn-section="home" class="hero"><div class="hero-stage"><div class="right-column" style="width:30%">'+model+'</div></div><div class="hero-content"><h1>Engineering</h1><p class="hero-sub">Description</p></div></section>'
        self.files["src/App.vue"]=("<template>"+home+self.about+"</template>").encode()
        out=apply_hero_film(self.files)
        self.assertIn(model.encode(),out["src/App.vue"])
        self.assertNotIn(b"right-column",out["src/App.vue"])
        self.assertIn(b'<div class="hero-content"><h1>Engineering</h1>',out["src/App.vue"])
        old=dict(out)
        old["src/App.vue"]=old["src/App.vue"].replace(b'data-tn-film-turn="360" data-tn-film-pace="compact" data-tn-film-engine="smooth" data-tn-film-camera="stable"',b'data-tn-film-turn="360"')
        old["src/style.css"]=old["src/style.css"].replace(b'height:calc(var(--tn-film-vh)*2.2)',b'height:calc(var(--tn-film-vh)*6)').replace(b'height:calc(var(--tn-film-vh)*1.8)',b'height:calc(var(--tn-film-vh)*6)')
        self.assertEqual(apply_hero_film(old)["src/App.vue"],out["src/App.vue"])
        self.assertEqual(apply_hero_film(old)["src/style.css"],out["src/style.css"])
        self.assertEqual(apply_hero_film(out)["src/style.css"],out["src/style.css"])

    def test_nested_split_layout_is_hoisted_to_fullscreen_background(self):
        from block_edit import apply_hero_film, FilmMarkup
        model='<CinemaModel model-path="tn-models/car/model.gltf" />'
        copy='<div class="hero-content"><h1>Engineering</h1><p class="hero-sub">Description</p><div class="hero-actions"><a href="#contacts">Contact</a></div></div>'
        cue='<div class="hero-scrollcue">Scroll</div>'
        home='<section id="home" data-tn-section="home"><div class="split-layout"><div class="left-column">'+copy+'</div><div class="right-column"><div class="hero-stage">'+model+'</div></div></div>'+cue+'</section>'
        self.files["src/App.vue"]=("<template>"+home+self.about+"</template>").encode()
        out=apply_hero_film(self.files)
        source=out["src/App.vue"].decode()
        parsed=FilmMarkup(source)
        screen=parsed.by_class("tn-film-screen")[0]
        stage=parsed.by_class("hero-stage")[0]
        self.assertIs(stage["parent"],screen)
        self.assertIs(parsed.by_class("hero-content")[0]["parent"],screen)
        self.assertNotIn("split-layout",source)
        self.assertNotIn("right-column",source)
        self.assertIn(model,source)
        self.assertIn(copy,source)
        self.assertIn(cue,source)
        self.assertIn(self.about,source)
        self.assertEqual(apply_hero_film(out)["src/App.vue"],out["src/App.vue"])

    def test_conditional_layout_scope_is_not_silently_removed(self):
        from block_edit import apply_hero_film, primary_hero_film, BlockEditError
        home='<section id="home" data-tn-section="home"><div v-for="car in cars"><div class="hero-stage"><CinemaModel :model-path="car.path" /></div><div class="hero-content"><h1>{{ car.name }}</h1></div></div></section>'
        source="<template>"+home+"</template>"
        self.files["src/App.vue"]=source.encode()
        self.assertTrue(primary_hero_film({"src/App.vue":source}))
        with self.assertRaises(BlockEditError):
            apply_hero_film(self.files)


    def test_dynamic_section_and_protected_contract(self):
        from section_scope import discover
        section='<section id="teachers-and-mentors" data-tn-section="teachers-and-mentors"><h2>Teachers</h2><a href="#contacts" @click="track()">Book</a><p>{{ name }}</p></section>'
        files=dict(self.files)
        files["src/App.vue"]=("<template>"+self.home+section+self.about+"</template>").encode()
        found=discover({"src/App.vue":files["src/App.vue"].decode()})
        self.assertIn("teachers-and-mentors",found)
        changed=patch(files,"teachers-and-mentors",{"markup":section.replace("Teachers","Our team"),"rules":[{"selector":"h2","declarations":"color:#123456","mobile":False}]})
        self.assertIn(b"Our team",changed["src/App.vue"])
        self.assertIn(self.home.encode(),changed["src/App.vue"])
        self.assertIn(b"#teachers-and-mentors h2",changed["src/style.css"])
        for bad in (section.replace("track()","other()"),section.replace("#contacts","https://example.com"),
                    section.replace("{{ name }}","{{ unsafe() }}"),section.replace("</section>",'<section id="other" data-tn-section="other">Other</section></section>')):
            with self.assertRaises(ValueError):
                patch(files,"teachers-and-mentors",{"markup":bad,"rules":[]})
        duplicate=files["src/App.vue"].decode().replace("</template>",section+"</template>")
        self.assertNotIn("teachers-and-mentors",discover({"src/App.vue":duplicate}))

    def test_existing_film_contract_unchanged_on_plain_copy_edit(self):
        from block_edit import apply_hero_film
        home='<section id="home" data-tn-section="home" class="hero"><div class="hero-stage"><CinemaModel model-path="tn-models/car/model.gltf" label="Sports car" /></div><div class="hero-content"><h1>Engineering</h1></div></section>'
        files=dict(self.files)
        files["src/App.vue"]=("<template>"+home+self.about+"</template>").encode()
        film=apply_hero_film(files,{"captions":["One","Two","Three","Four","Five"],"speed":"calm"})
        source=film["src/App.vue"].decode()
        _,start,end=find_block({"src/App.vue":source},"home")
        old=source[start:end]
        result=patch(film,"home",{"markup":old.replace("<h1>Engineering</h1>","<h1>New heading</h1>"),"rules":[]},False)
        self.assertIn(b"New heading",result["src/App.vue"])
        self.assertEqual(film["src/cinematic-motion.js"],result["src/cinematic-motion.js"])
        self.assertEqual(film["src/components/CinemaModel.vue"],result["src/components/CinemaModel.vue"])
        self.assertEqual(__import__("json").loads(film["tracknode-agent.json"])["hero_options"],__import__("json").loads(result["tracknode-agent.json"])["hero_options"])

    def test_film_action_preserves_existing_semantic_cta_and_fills_missing_contact(self):
        from block_edit import ensure_film_action
        home='<section id="home" data-tn-section="home"><div class="hero-content"><h1>VORTEX</h1></div></section>'
        sources={"src/App.vue":home+'<section id="contacts" data-tn-section="contacts">Контакты</section><section id="collection" data-tn-section="collection">Коллекция</section>',"src/components/SiteHeader.vue":'<header><nav><a href="#contacts">Контакты</a></nav></header>'}
        repaired=ensure_film_action(home,sources)
        self.assertIn('<div class="hero-actions"><a class="btn" data-tn-film-action href="#contacts">Контакты</a></div>',repaired)
        self.assertEqual(ensure_film_action(repaired,sources),repaired)
        existing=home.replace('</h1>','</h1><div class="hero-actions"><a href="#collection">Смотреть коллекцию</a></div>')
        self.assertEqual(ensure_film_action(existing,sources),existing)
        self.assertEqual(ensure_film_action(home,{"src/App.vue":home}),home)
        wrapper=home.replace('</h1>','</h1><div class="hero-actions"><span>Existing</span></div>')
        fixed=ensure_film_action(wrapper,sources)
        self.assertEqual(fixed.count('class="hero-actions"'),1)
        self.assertIn('<span>Existing</span><a class="btn" data-tn-film-action',fixed)

    def test_editorial_product_recompile_preserves_copy_and_existing_actions(self):
        from block_edit import apply_hero_film
        home='<section id="home" data-tn-section="home"><div class="hero-stage"><CinemaModel model-path="tn-models/watch/model.gltf" label="Wristwatch" /></div><div class="hero-content"><h1>AUREL</h1><p class="hero-sub">Existing description</p><div class="hero-actions"><a href="#about">Read more</a></div></div></section>'
        self.files["src/App.vue"]=("<template>"+home+self.about+"</template>").encode()
        out=apply_hero_film(self.files,{"captions":["Opening","Reveal","Detail","Character","Finale"]})
        app=out["src/App.vue"]
        self.assertEqual(app.count(b'data-tn-film-editorial="1"'),1)
        self.assertEqual(app.count(b'data-tn-film-director="3"'),1)
        self.assertEqual(__import__("json").loads(out["tracknode-agent.json"])["hero_director_runtime"],3)
        self.assertIn(b'data-tn-film-index="05" data-tn-film-total="05"',app)
        self.assertIn(b'grid-template-rows:minmax(0,1fr) auto auto max(16px,3%)',out["src/style.css"])
        self.assertIn(b'grid-row:2 !important',out["src/style.css"])
        self.assertIn(b'grid-row:3 !important',out["src/style.css"])
        self.assertIn(b'row-gap:12px !important',out["src/style.css"])
        self.assertEqual(app.count(b'data-tn-film-premium="1"'),1)
        self.assertIn(b'[data-tn-premium-layout="1"]',out['src/style.css'])
        self.assertIn(b'Premium product campaign',out['src/style.css'])
        self.assertIn(b'height:auto !important;min-height:0 !important;max-height:none !important;box-sizing:border-box !important;display:flex !important;flex-direction:column !important;justify-content:flex-start',out['src/style.css'])
        self.assertIn(b'--tn-premium-progress',out['src/style.css'])
        self.assertIn(b'<h1>AUREL</h1>',app)
        self.assertIn(b'<a href="#about">Read more</a>',app)
        self.assertIn(self.about.encode(),app)
        self.assertEqual(apply_hero_film(out)["src/App.vue"],app)
        self.assertEqual(apply_hero_film(out)["src/style.css"],out["src/style.css"])
