import unittest
from asset_preflight import choose_review, validate_plan, thumbnail_url, rank_previews, canonical_candidates, expanded_queries, normalize_queries
from art_direction import classify_hero_subject, cinematic_direction
class PreflightTests(unittest.TestCase):
    def test_cinematic_subject_classification_and_direction(self):
        self.assertEqual(classify_hero_subject({"subject":"sports car"}, "premium automobile"), "large_object")
        self.assertEqual(classify_hero_subject({"subject":"car"}, ""), "large_object")
        self.assertEqual(classify_hero_subject({"subject":"luxury residence"}, "architecture and interior"), "architecture")
        self.assertEqual(classify_hero_subject({"subject":"cosmetic tube"}, "small product"), "small_object")
        self.assertEqual(classify_hero_subject({"subject":"forest"}, "landscape environment"), "environment")
        for subject in ("isolated premium wireless over-ear headphones","microcontroller","наушники","микросхема"):
            self.assertEqual(classify_hero_subject({"subject":subject},"Architecture of sound, интерьер, building"),"small_object")
        from art_direction import classify_film_subject
        self.assertEqual(classify_film_subject("Wireless headphones","Sound architecture"),"compact-product")
        self.assertEqual(classify_film_subject("Microcontroller","Architecture of silicon"),"compact-product")
        self.assertEqual(classify_hero_subject({"subject":"modern building"},"a boutique for headphones"),"architecture")

        selected={"quality_tier":"premium","yaw":135}
        large=cinematic_direction({"subject":"sports car","mode":"cinematic"},selected,"sports car")
        self.assertEqual(large["subject_type"],"large_object")
        self.assertIn(large["composition"],("center_focus","offset_left","offset_right"))
        self.assertEqual(large["max_rotation_deg"],360)
        self.assertEqual(large["camera_strategy"],"camera_and_light_reveal")

        small=cinematic_direction({"subject":"cosmetic tube","mode":"product"},selected,"cosmetic tube")
        self.assertEqual(small["subject_type"],"small_object")
        self.assertEqual(small["title_strategy"],"intro_titles")
        self.assertEqual(small["camera_strategy"],"gentle_product_drift")
        self.assertEqual(small["max_rotation_deg"],360)

        building=cinematic_direction({"subject":"modern building","mode":"immersive"},selected,"modern building")
        self.assertEqual(building["subject_type"],"architecture")
        self.assertEqual(building["title_strategy"],"overlay_static")
        self.assertEqual(building["max_rotation_deg"],360)

    def test_critical_overrides_score(self):
        self.assertIsNone(choose_review({"reviews":[{"candidate":"candidate-1","score":100,"critical":True,"reason":"Huge podium","yaw":45}]},["candidate-1"]))
    def test_select_best(self):
        result=choose_review({"reviews":[{"candidate":"candidate-1","score":86,"critical":False,"reason":"Good","yaw":45},{"candidate":"candidate-2","score":92,"critical":False,"reason":"Better","yaw":135}]},["candidate-1","candidate-2"])
        self.assertEqual(result["candidate"],"candidate-2")
    def test_missing_candidate(self):
        with self.assertRaises(ValueError):
            choose_review({"reviews":[]},["candidate-1"])
    def test_invalid_plan(self):
        with self.assertRaises(ValueError):
            validate_plan({"mode":"immersive","subject":"car","queries":[],"required":True,"use_model":True,"direction":"A sufficiently long direction"})
    def test_planner_cannot_force_required_model(self):
        data={"mode":"immersive","subject":"coffee cup","queries":["coffee cup","ceramic cup"],"required":True,"use_model":True,"direction":"A distinctive editorial composition with readable copy."}
        optional=validate_plan(data)
        self.assertTrue(optional["use_model"])
        self.assertFalse(optional["required"])
        explicit=validate_plan(data,force_model=True)
        self.assertTrue(explicit["required"])

    def test_optional_preflight_remains_optional_when_planner_requests_model(self):
        data={"mode":"immersive","subject":"coffee cup","queries":["coffee cup","espresso cup"],"required":True,"use_model":True,"direction":"A distinctive editorial composition with readable copy."}
        plan=validate_plan(data)
        self.assertTrue(plan["use_model"])
        self.assertFalse(plan["required"])

    def test_manual_asset_query_respects_optional_model_flag(self):
        import argparse
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            args=argparse.Namespace(
                brief="A coffee shop landing page", exclude_model_id=[], asset_query=["coffee cup"],
                asset_subject="coffee cup", hero="auto", profile="standard", style="realistic",
                require_model=False,
            )
            with patch.object(preflight,"dump") as dump:
                with patch.object(preflight,"SketchfabLibrary") as sketch_cls:
                    sketch_cls.return_value.enabled=False
                    preflight.prepare(args)
            plan=dump.call_args_list[0].args[1]
            self.assertTrue(plan["use_model"])
            self.assertFalse(plan["required"])

    def test_normalize_harmless_format_variations(self):
        data={"mode":" Immersive ","subject":"car","queries":["realistic sports car (PBR)","car/coupe","extra query"],"required":"true","use_model":True,"direction":"A distinctive editorial composition. "*30,"extra":"ignored"}
        plan=validate_plan(data)
        self.assertEqual(plan["mode"],"immersive")
        self.assertEqual(plan["queries"],["realistic sports car PBR","car coupe","extra query"])
        self.assertEqual(len(plan["direction"]),600)
        self.assertIs(plan["required"],False)
    def test_explicit_mode_and_required_override(self):
        data={"mode":"other","subject":"car","queries":"sports coupe","required":False,"use_model":False,"direction":"A distinct full-screen composition."}
        plan=validate_plan(data,hero="immersive",force_model=True)
        self.assertTrue(plan["required"] and plan["use_model"])
        self.assertEqual(plan["mode"],"immersive")
    def test_required_without_query_fails(self):
        with self.assertRaises(ValueError):
            validate_plan({"mode":"immersive","subject":"car","queries":[],"required":True,"use_model":True,"direction":"A distinct full-screen composition."},force_model=True)

    def test_thumbnail_host_and_model_binding(self):
        uid="a"*32
        def entry(url):
            return {"images":[{"width":720,"height":405,"url":url}]}
        good="https://media.sketchfab.com/models/"+uid+"/thumbnails/abc/def.jpeg"
        self.assertEqual(thumbnail_url(uid,entry(good)),good)
        self.assertIsNone(thumbnail_url(uid,entry(good.replace("media.sketchfab.com","evil.test"))))
        self.assertIsNone(thumbnail_url(uid,entry(good.replace(uid,"b"*32))))
        self.assertIsNone(thumbnail_url(uid,entry(good+"?token=secret")))
    def test_thumbnail_critical_blocks_even_high_score(self):
        result=rank_previews({"reviews":[{"id":"a","score":95,"critical":True},{"id":"b","score":82,"critical":False},{"id":"c","score":70,"critical":False}]},["a","b","c"])
        self.assertEqual(result,["b","c"])
    def test_thumbnail_missing_or_invalid_score(self):
        with self.assertRaises(ValueError):
            rank_previews({"reviews":[]},["a"])
        with self.assertRaises(ValueError):
            rank_previews({"reviews":[{"id":"a","score":101,"critical":False}]},["a"])

    def test_candidate_folders_are_canonical_and_ignore_untrusted_manifest_paths(self):
        items=[{"folder":"../../outside","id":"a"},{"folder":"unexpected","id":"b"}]
        self.assertEqual([x["folder"] for x in canonical_candidates(items)],["candidate-1","candidate-2"])
    def test_candidate_manifest_limit_and_shape(self):
        with self.assertRaises(ValueError):
            canonical_candidates([{}, {}, {}, {}, {}])
        with self.assertRaises(ValueError):
            canonical_candidates(["not-an-object"])

    def test_conditional_threshold_accepts_best_noncritical_candidate(self):
        result=choose_review({"reviews":[{"candidate":"candidate-1","score":72,"critical":False,"reason":"Weak materials","yaw":135},{"candidate":"candidate-2","score":78,"critical":False,"reason":"Good bodywork; materials need cinematic presentation","yaw":225}]},["candidate-1","candidate-2"],min_score=75)
        self.assertEqual(result["candidate"],"candidate-2")
    def test_conditional_threshold_still_rejects_critical_and_low_scores(self):
        result=choose_review({"reviews":[{"candidate":"candidate-1","score":100,"critical":True,"reason":"Wrong geometry","yaw":45},{"candidate":"candidate-2","score":74,"critical":False,"reason":"Too weak","yaw":225}]},["candidate-1","candidate-2"],min_score=75)
        self.assertIsNone(result)
    def test_default_threshold_accepts_75_without_critical_defect(self):
        result=choose_review({"reviews":[{"candidate":"candidate-1","score":84,"critical":False,"reason":"Not premium threshold","yaw":45}]},["candidate-1"])
        self.assertEqual(result["candidate"],"candidate-1")

    def test_optional_visual_rejection_falls_back_to_editorial(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            plan={"subject":"coffee cup","style":"realistic","mode":"cinematic","required":False,"use_model":True}
            preflight.dump("plan.json",plan)
            preflight.dump("candidates.json",[{"folder":"candidate-1","id":"a"}])
            folder=Path(tmp)/"candidate-1"
            folder.mkdir()
            (folder/"render-ok.json").write_text("{}")
            for yaw in preflight.ANGLES:
                (folder/f"view-{yaw}.png").touch()
            review={"reviews":[{"candidate":"candidate-1","score":52,"critical":True,"reason":"Unconvincing coffee cup geometry","yaw":45}]}
            with patch.object(preflight,"image_url",return_value="data:image/jpeg;base64,example"), patch.object(preflight,"flash",return_value=review):
                self.assertEqual(preflight.select(),0)
                selection=preflight.load("selection.json")
                self.assertEqual(selection["status"],"no_model")
                self.assertEqual(selection["reason"],"visual_rejection")
                self.assertEqual(selection["plan"]["mode"],"editorial")
                self.assertIsNone(selection["selected"])
                plan["required"]=True
                preflight.dump("plan.json",plan)
                self.assertEqual(preflight.select(),2)
                blocked=preflight.load("selection.json")
                self.assertEqual(blocked["status"],"blocked")

    def test_optional_render_review_failure_falls_back_without_approving_model(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            plan={"subject":"car","style":"realistic","mode":"product","required":False,"use_model":True}
            preflight.dump("plan.json",plan)
            preflight.dump("candidates.json",[{"folder":"candidate-1","id":"a"}])
            folder=Path(tmp)/"candidate-1"
            folder.mkdir()
            (folder/"render-ok.json").write_text("{}")
            for yaw in preflight.ANGLES:
                (folder/f"view-{yaw}.png").touch()
            with patch.object(preflight,"image_url",return_value="data:image/jpeg;base64,example"), patch.object(preflight,"flash",side_effect=ValueError("invalid response")):
                self.assertEqual(preflight.select(),0)
                selection=preflight.load("selection.json")
                self.assertEqual(selection["status"],"no_model")
                self.assertEqual(selection["reason"],"visual_review_unavailable")
                self.assertIsNone(selection["selected"])
                plan["required"]=True
                preflight.dump("plan.json",plan)
                with self.assertRaises(ValueError):
                    preflight.select()

    def test_expanded_watch_search_is_bounded_and_semantic(self):
        queries=expanded_queries("luxury mechanical wristwatch with visible movement",["luxury mechanical wristwatch","Luxury mechanical wristwatch"])
        self.assertEqual(len(queries),6)
        self.assertIn("wristwatch",queries)
        self.assertIn("mechanical watch",queries)
        self.assertEqual(len({q.lower() for q in queries}),6)
        self.assertEqual(len(normalize_queries(["query "+str(i) for i in range(12)])),6)
        self.assertNotIn("sports car",expanded_queries("watch",["watch"]))

    def test_four_candidates_and_conditional_floor(self):
        names=[x["folder"] for x in canonical_candidates([{}, {}, {}, {}])]
        self.assertEqual(names,["candidate-1","candidate-2","candidate-3","candidate-4"])
        reviews=[{"candidate":n,"score":s,"critical":c,"reason":"Reviewed","yaw":45}
                 for n,s,c in zip(names,[64,65,100,70],[False,False,True,False])]
        self.assertEqual(choose_review({"reviews":reviews},names)["candidate"],"candidate-4")
        reviews[-1]["score"]=64
        self.assertEqual(choose_review({"reviews":reviews},names)["candidate"],"candidate-2")
        reviews[1]["score"]=64
        self.assertIsNone(choose_review({"reviews":reviews},names))

    def test_required_import_failure_uses_disjoint_reserve_within_same_budget(self):
        import argparse
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight

        for required,fail_first in ((True,True),(False,True),(True,False)):
            with self.subTest(required=required,fail_first=fail_first):
                with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
                    args=argparse.Namespace(
                        brief="Car website", exclude_model_id=[],
                        asset_query=["sports car","sports coupe","supercar"],
                        asset_subject="car", hero="auto", profile="cinema",
                        style="realistic", require_model=required,
                    )
                    batches=[
                        [{"id":f"{n:032x}","name":f"model {n}","metadata_score":100-n}
                         for n in range(start,start+4)]
                        for start in (1,5,9)
                    ]
                    imported=[]
                    screened=[]
                    with patch.object(preflight,"SketchfabLibrary") as sketch_cls, \
                         patch.object(preflight,"screen_catalog") as screen, \
                         patch.object(preflight,"candidate_zip"):
                        sketch=sketch_cls.return_value
                        sketch.enabled=True
                        sketch.searches=0
                        def search(query):
                            sketch.searches+=1
                            return batches[sketch.searches-1]
                        sketch.search.side_effect=search
                        def review(plan,library,pool,**kwargs):
                            screened.append(set(pool))
                            return [next(iter(pool.values()))]
                        screen.side_effect=review
                        def save(uid):
                            model_library=sketch_cls.call_args.args[1]
                            model_library.downloads+=1
                            imported.append(uid)
                            if fail_first and len(imported)==1:
                                raise ValueError("Too many model dependencies.")
                            return {"path":"tn-models/fixture/model.gltf"}
                        sketch.save.side_effect=save
                        preflight.prepare(args)
                        manifest=preflight.load("candidates.json")
                        recovery=required and fail_first
                        self.assertEqual(len(screened),2 if recovery else 1)
                        self.assertEqual(sketch.search.call_count,3 if recovery else 2)
                        self.assertEqual(len(imported),2 if recovery else 1)
                        self.assertEqual(len(manifest),0 if fail_first and not required else 1)
                        if recovery:
                            self.assertTrue(screened[0].isdisjoint(screened[1]))
                            self.assertEqual(manifest[0]["id"],imported[1])
                            self.assertEqual(screen.call_args.kwargs["report_name"],"catalog-review-recovery.json")
                        self.assertEqual(sketch.max_download_attempts,preflight.MAX_CANDIDATES)
                        self.assertEqual(sketch_cls.call_args.args[1].downloads,len(imported))
