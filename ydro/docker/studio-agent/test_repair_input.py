import tempfile
import json
import unittest
import zipfile
from pathlib import Path
from site_store import SiteStore
from media import MediaLibrary
from models3d import ModelLibrary
from repair_input import restore, technical_notes, critic_notes, photo_repair_allowed, TECHNICAL_CHECKS

class RepairTests(unittest.TestCase):
    def test_restore_source_and_remove_model(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"site.zip"
            old=SiteStore(MediaLibrary(""),ModelLibrary())
            old.write("src/App.vue","<template><main>Site</main></template>")
            old.write("src/style.css","main { color: red; }")
            old.set_plan("Preserve the original art direction and improve the page. "*2)
            old.export(path,"test")
            new=SiteStore(MediaLibrary(""),ModelLibrary())
            restore(new,path)
            self.assertEqual(old.files,new.files)
            self.assertFalse(new.self_review)
            new.models.credits["chair"]={"path":"tn-models/chair/model.gltf"}
            new.models.assets["public/tn-models/chair/model.gltf"]=b"model"
            new.remove_model("chair")
            self.assertFalse(new.models.assets)
            self.assertIn("chair",new.models.rejected)
            with self.assertRaises(ValueError):
                new.models.save("chair")
    def test_model_import_preserves_multipage_plan(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"model.zip"
            old=SiteStore(MediaLibrary(""),ModelLibrary())
            old.write("src/App.vue","<template><main>Site</main></template>")
            old.write("src/style.css","main { color: red; }")
            old.set_plan("Model candidate placeholder art direction. "*3)
            old.export(path,"test")
            with zipfile.ZipFile(path) as archive:
                self.assertNotIn("PAGES.json",archive.namelist())
            new=SiteStore(MediaLibrary(""),ModelLibrary())
            new.set_pages([{"slug":"menu","title":"Меню"}])
            restore(new,path,model_only=True)
            self.assertEqual(new.pages,[{"slug":"menu","title":"Меню"}])
            self.assertEqual(new.files,{})
    def test_restore_keeps_uploaded_editor_images(self):
        import hashlib
        import io
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"site.zip"
            old=SiteStore(MediaLibrary(""),ModelLibrary())
            old.write("src/App.vue","<template><main>Site</main></template>")
            old.write("src/style.css","main { color: red; }")
            old.set_plan("Preserve the original art direction and user photographs. "*2)
            stream=io.BytesIO()
            Image.new("RGB",(32,32),"red").save(stream,format="WEBP")
            data=stream.getvalue()
            name="public/tn-editor-media/"+hashlib.sha256(data).hexdigest()+".webp"
            old.media.assets[name]=data
            old.export(path,"test")
            new=SiteStore(MediaLibrary(""),ModelLibrary())
            restore(new,path)
            self.assertEqual(new.media.assets[name],data)
            self.assertEqual(new.media.downloads,0)
            output=Path(d)/"restored.zip"
            new.export(output,"test")
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read(name),data)

    def test_reject_unsafe_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"site.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("../secret","x")
            with self.assertRaises(ValueError):
                restore(SiteStore(MediaLibrary(""),ModelLibrary()),p)

    def test_checkpoint_atomic_and_not_publishable(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source-checkpoint.zip"
            old=SiteStore(MediaLibrary(""),ModelLibrary())
            old.set_plan("Keep this original layout and recover only the missing files. "*2)
            self.assertFalse(old.checkpoint(p,"test","cinema"))
            old.write("src/style.css","main { color: red; }")
            self.assertTrue(old.checkpoint(p,"test","cinema"))
            old.write("src/style.css","main { color: blue; }")
            old.checkpoint(p,"test","cinema")
            self.assertFalse(p.with_name(p.name+".tmp").exists())
            with self.assertRaises(ValueError):
                restore(SiteStore(MediaLibrary(""),ModelLibrary()),p)
            new=SiteStore(MediaLibrary(""),ModelLibrary())
            info=restore(new,p,allow_checkpoint=True)
            self.assertTrue(info["checkpoint"])
            self.assertEqual(old.files,new.files)
            with self.assertRaises(ValueError):
                new.export(Path(d)/"final.zip","test","cinema")

    def test_critic_notes_accept_desktop_gate_mobile_skip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"visual-review.json"
            scores={"asset_quality":17,"composition":13,"originality":9,"typography":7,
                    "sections":6,"lighting_palette":7,"usability":6}
            report={"model":"deepseek-flash","status":"needs_revision","passed":False,
                    "devices":{"desktop":{"score":65,"scores":scores,"summary":"Desktop failed.","issues":[]},
                               "mobile":{"status":"skipped_desktop_failed","passed":False,
                                         "summary":"Skipped to avoid unnecessary token use.","issues":[]}}}
            p.write_text(json.dumps(report),encoding="utf-8")
            notes=json.loads(critic_notes(p))
            self.assertEqual(notes["desktop"]["score"],65)
            self.assertEqual(notes["mobile"]["status"],"skipped")
            self.assertTrue(photo_repair_allowed({},json.dumps(notes)))

    def test_photo_asset_repair_policy_is_model_aware(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"visual-review.json"
            report={
                "model":"deepseek-flash","status":"needs_revision","passed":False,
                "devices":{
                    "desktop":{"score":52,"summary":"Photo assets are weak.","scores":{
                        "asset_quality":12,"composition":12,"originality":8,"typography":6,
                        "sections":5,"lighting_palette":5,"usability":4},"issues":[]},
                    "mobile":{"score":54,"summary":"Some images lack impact.","scores":{
                        "asset_quality":15,"composition":12,"originality":8,"typography":6,
                        "sections":5,"lighting_palette":5,"usability":3},"issues":[]}
                }
            }
            p.write_text(json.dumps(report),encoding="utf-8")
            notes=critic_notes(p)
            self.assertTrue(photo_repair_allowed({},notes))
            self.assertFalse(photo_repair_allowed({"approved-car-model":{}},notes))
            report["devices"]["desktop"]["scores"]["asset_quality"]=18
            report["devices"]["mobile"]["scores"]["asset_quality"]=20
            p.write_text(json.dumps(report),encoding="utf-8")
            notes=critic_notes(p)
            self.assertFalse(photo_repair_allowed({},notes))

    def test_technical_hero_failures_share_allowlist_and_keep_film_diagnostics(self):
        self.assertIn("heroFilm", TECHNICAL_CHECKS)
        self.assertIn("heroBackgroundCenter", TECHNICAL_CHECKS)
        self.assertIn("heroFullTurn", TECHNICAL_CHECKS)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            data={"kind":"tracknode-technical-failure","stage":"audit",
                  "audit":{"passed":False,"checks":[
                    {"name":"desktop","checks":{"heroFilm":True},"film":{"enabled":True,"pinned":True}},
                    {"name":"mobile","checks":{"heroFilm":False},"film":{"enabled":True,"pinned":True},
                     "filmSamples":[{"fraction":1,"progress":.9999,"coverage":.5242,"clipped":False}],
                     "filmRelease":{"top":-295.8,"bottom":548.1,"viewport":844}}]}}
            p.write_text(json.dumps(data),encoding="utf-8")
            notes=json.loads(technical_notes(p))
            mobile=next(device for device in notes["devices"] if device["name"]=="mobile")
            self.assertEqual(mobile["failed"],["heroFilm"])
            self.assertAlmostEqual(mobile["filmSamples"][0]["coverage"],.5242)
            self.assertEqual(mobile["filmRelease"]["viewport"],844)

    def test_multipage_failure_retains_route_and_rejects_incomplete_audit(self):
        from site_pages import contract
        plan=contract([{"slug":"teachers","title":"Teachers"}])["pages"]
        def rows(ok):
            return [
                {"file":"index.html","checks":{"http":True},"passed":True},
                {"file":"teachers.html","checks":{"http":True,"navigationClick":ok},"passed":ok,
                 "issues":["No visible return link"] if not ok else [],
                 "brokenLinks":[{"raw":"./wrong.html","file":"wrong.html"}] if not ok else []},
            ]
        audit={"passed":False,"multipageVersion":1,"pagePlan":plan,"checks":[
            {"name":"desktop","checks":{"multipage":False},"pages":rows(False)},
            {"name":"mobile","checks":{"multipage":True},"pages":rows(True)}]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            def save():
                p.write_text(json.dumps({"kind":"tracknode-technical-failure","stage":"audit","audit":audit}),encoding="utf-8")
            save()
            note=json.loads(technical_notes(p))["devices"][0]["pageFailures"][0]
            self.assertEqual(note["file"],"teachers.html")
            self.assertEqual(note["failed"],["navigationClick"])
            self.assertEqual(note["issues"],["No visible return link"])
            audit["checks"][0]["pages"][1]["file"]="../outside.html"
            save()
            with self.assertRaises(ValueError):
                technical_notes(p)
            audit["checks"][0]["pages"]=rows(False)
            audit["checks"][0]["pages"][1]["passed"]=True
            save()
            with self.assertRaises(ValueError):
                technical_notes(p)

    def test_technical_navigation_diagnostics_are_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            data={"kind":"tracknode-technical-failure","stage":"audit","audit":{"passed":False,"checks":[
                {"name":"desktop","checks":{"headerNavigation":True}},
                {"name":"mobile","checks":{"headerNavigation":False},"navigation":{"header":True,"allLinks":False,
                    "toggleVisible":True,"expanded":"false","menuOperable":False,"navCount":1,"toggleCount":1,
                    "navDisplay":"none","links":[{"id":"home","visible":True},{"id":"about","visible":False}],
                    "menuInteraction":{"tested":True,"initialExpanded":"false","toggleCount":1,
                        "closed":{"expanded":"false"},"opened":{"allLinks":False,"expanded":"false"},"error":"menu did not open"}}}]}}
            p.write_text(json.dumps(data),encoding="utf-8")
            notes=json.loads(technical_notes(p))
            mobile=next(device for device in notes["devices"] if device["name"]=="mobile")
            self.assertFalse(mobile["navigation"]["allLinks"])
            self.assertEqual(mobile["navigation"]["navDisplay"],"none")
            self.assertEqual(mobile["navigation"]["menuInteraction"]["error"],"menu did not open")
            self.assertEqual(mobile["navigation"]["links"][1],{"id":"about","visible":False})

    def test_mobile_overflow_keeps_element_geometry_after_compaction(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            data={"kind":"tracknode-technical-failure","stage":"audit","audit":{"passed":False,"checks":[
                {"name":"desktop","checks":{"noHorizontalOverflow":True}},
                {"name":"mobile","checks":{"noHorizontalOverflow":False},
                 "metrics":{"overflow":115},"sections":["x"*20000],
                 "steps":[{"actual":0.25,"horizontalOverflow":115,"overflowCandidates":[
                     {"tag":"div","className":"hero-stage","left":-20,"right":505,"width":525,"position":"absolute","transform":"matrix(1.16,0,0,1.16,0,0)","excess":115}]}]}]}}
            p.write_text(json.dumps(data),encoding="utf-8")
            notes=json.loads(technical_notes(p))
            mobile=next(device for device in notes["devices"] if device["name"]=="mobile")
            self.assertEqual(mobile["overflow"],115)
            step=mobile["overflowCandidates"][0]
            self.assertEqual(step["overflow"],115)
            self.assertEqual(step["elements"][0]["className"],"hero-stage")
            self.assertEqual(step["elements"][0]["right"],505)

    def test_preflight_failure_repairs_mobile_overflow(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            data={"kind":"tracknode-technical-failure","stage":"preflight","preflight":{"version":1,"passed":False,"checks":[
                {"device":"desktop","checks":{"noHorizontalOverflow":True},"actual":{"overflow":0}},
                {"device":"mobile","checks":{"noHorizontalOverflow":False},"actual":{"overflow":29},
                 "diagnostics":[{"code":"PREFLIGHT_NOHORIZONTALOVERFLOW","device":"mobile"}]}]}}
            p.write_text(json.dumps(data),encoding="utf-8")
            notes=json.loads(technical_notes(p))
            self.assertEqual(notes["stage"],"preflight")
            mobile=next(device for device in notes["devices"] if device["name"]=="mobile")
            self.assertEqual(mobile["failed"],["noHorizontalOverflow"])
            self.assertEqual(mobile["overflow"],29)

    def test_technical_diagnostics_reject_infrastructure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            data={"kind":"tracknode-technical-failure","stage":"audit",
                  "audit":{"passed":False,"checks":[
                    {"name":"desktop","checks":{"noHorizontalOverflow":False}},
                    {"name":"mobile","checks":{"noHorizontalOverflow":True}}]}}
            def save():
                p.write_text(json.dumps(data),encoding="utf-8")
            save()
            self.assertIn("noHorizontalOverflow",technical_notes(p))
            data["audit"]["error"]="browser crashed"
            save()
            with self.assertRaises(ValueError):
                technical_notes(p)
            del data["audit"]["error"]
            data["audit"]["checks"][0]["checks"]={"importedModelsReady":False}
            save()
            with self.assertRaises(ValueError):
                technical_notes(p)
            data={"kind":"tracknode-technical-failure","stage":"build","diagnostic":"Vue parse error"}
            save()
            self.assertIn("Vue parse error",technical_notes(p))


    def test_tablet_failure_preserves_culprit_and_section(self):
        report={"kind":"tracknode-technical-failure","stage":"audit","audit":{"passed":False,"checks":[
            {"name":"desktop","checks":{"tabletFilm":False,"completeSections":False},"tabletFilm":{"overflow":22,"viewportWidth":834,"viewportHeight":1112,"overflowCandidates":[{"tag":"div","className":"contact-panel","section":"contacts","right":856,"excess":22}]},"sections":[{"id":"reviews","exists":True,"visible":True,"heading":False,"reachable":True,"textLength":261}]},
            {"name":"mobile","checks":{"completeSections":False},"sections":[{"id":"reviews","exists":True,"visible":True,"heading":False,"reachable":True,"textLength":261}]}]}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            p.write_text(json.dumps(report),encoding="utf-8")
            notes=json.loads(technical_notes(p))["devices"][0]
            self.assertEqual(notes["tabletFilm"]["viewportWidth"],834)
            self.assertEqual(notes["tabletFilm"]["overflowCandidates"][0]["section"],"contacts")
            self.assertEqual(notes["sections"][0]["id"],"reviews")


    def test_scene_failure_diagnostics_survive_compaction(self):
        report={"kind":"tracknode-technical-failure","stage":"audit","audit":{"passed":False,"checks":[
            {"name":"desktop","checks":{"carouselControls":False,"carouselRuntime":False,"storyProgress":False},
             "diagnostics":[{"reason":"x"*24000}],
             "sceneDiagnostics":{"carousels":[{"index":0,"ok":False,"stage":"button-result","reason":"Timeout","after":{"active":0,"scrollLeft":0,"section":"gallery","slideCenters":[0,651]}}],
                                 "stories":[{"index":0,"ok":False,"stage":"last","after":{"active":0,"section":"projects","centers":[-400,0]}}]}},
            {"name":"mobile","checks":{"carouselControls":True,"carouselRuntime":True,"storyProgress":True}}]}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            p.write_text(json.dumps(report),encoding="utf-8")
            notes=json.loads(technical_notes(p))["devices"][0]
            self.assertEqual(notes["sceneFailures"]["carousels"][0]["after"]["section"],"gallery")
            self.assertEqual(notes["sceneFailures"]["stories"][0]["stage"],"last")
            self.assertEqual(notes["sceneFailures"]["carousels"][0]["after"]["slideCenters"],[0,651])

    def test_exact_hero_targets_survive_large_report(self):
        report={"kind":"tracknode-technical-failure","stage":"audit","audit":{"passed":False,"checks":[
            {"name":"desktop","checks":{"heroCTA":False,"heroLayout":False,"heroCaptions":False},
             "diagnostics":[{"reason":"x"*40000}],
             "heroActions":{"cta":False,"layout":False,"copy":{"top":12,"bottom":912,"height":900},"screen":{"bottom":900},
                 "copyStyle":{"height":"900px","minHeight":"100vh"},
                 "links":[{"href":"#services","valid":True,"visible":True,"inside":False,"hit":False,"box":{"top":862,"bottom":912}}]},
             "filmSamples":[{"fraction":0,"viewportWidth":1440,"viewportHeight":900,"captions":[{"text":"Opening","opacity":1,"top":954,"bottom":1095,"fontSize":47.52}]}]},
            {"name":"mobile","checks":{"heroFraming":False},
             "heroFraming":[{"role":"primary","state":"ready","coverage":.60,"editorialScale":1,"clipped":False,"width":390,"height":548.59,"viewportWidth":390,"viewportHeight":844}]}]}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            p.write_text(json.dumps(report),encoding="utf-8")
            serialized=technical_notes(p)
            self.assertLessEqual(len(serialized),18000)
            desktop,mobile=json.loads(serialized)["devices"]
            targets=desktop["repairTargets"]
            self.assertEqual(targets["heroActions"]["copyStyle"]["minHeight"],"100vh")
            self.assertEqual(targets["heroActions"]["links"][0]["box"]["bottom"],912)
            self.assertEqual(targets["heroCaptions"]["samples"][0]["active"][0]["bottom"],1095)
            self.assertEqual(mobile["repairTargets"]["heroFraming"]["models"][0]["coverage"],.60)

    def test_story_visual_geometry_survives_compaction(self):
        report={"kind":"tracknode-technical-failure","stage":"audit","audit":{"passed":False,"checks":[
            {"name":"desktop","checks":{"storyVisuals":True}},
            {"name":"mobile","checks":{"storyVisuals":False},"diagnostics":[{"reason":"x"*40000}],
             "storyVisualLayouts":[{"index":0,"section":"projects","mode":"mobile","ok":False,"chapters":3,"visualsOk":False,"captionsOk":True,
                "chapterDetails":[{"chapter":1,"visual":{"width":330,"height":120,"display":"block"},"child":{"width":330,"height":120,"scrollHeight":160,"clientHeight":120},"heading":{"height":30},"paragraph":{"height":50}}]}]}]}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"failure.json"
            p.write_text(json.dumps(report),encoding="utf-8")
            notes=json.loads(technical_notes(p))
            target=notes["devices"][1]["repairTargets"]["storyVisuals"]["stories"][0]
            self.assertEqual(target["section"],"projects")
            self.assertEqual(target["chapterDetails"][0]["chapter"],1)
            self.assertEqual(target["chapterDetails"][0]["child"]["scrollHeight"],160)
