import unittest
from asset_preflight import asset_min_score, choose_review, validate_plan, thumbnail_url, rank_previews, canonical_candidates, expanded_queries, normalize_queries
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
            canonical_candidates([{} for _ in range(9)])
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

    def test_eight_candidates_and_conditional_floor(self):
        names=[x["folder"] for x in canonical_candidates([{} for _ in range(8)])]
        self.assertEqual(names,[f"candidate-{i}" for i in range(1,9)])
        reviews=[{"candidate":n,"score":s,"critical":c,"reason":"Reviewed","yaw":45}
                 for n,s,c in zip(names,[59,60,100,59,59,59,59,70],[False,False,True,False,False,False,False,False])]
        self.assertEqual(choose_review({"reviews":reviews},names)["candidate"],"candidate-8")
        reviews[-1]["score"]=59
        self.assertEqual(choose_review({"reviews":reviews},names)["candidate"],"candidate-2")
        reviews[1]["score"]=59
        self.assertIsNone(choose_review({"reviews":reviews},names))

    def test_realistic_quality_floor_and_semantic_perfume_search(self):
        plan={"style":"realistic"}
        self.assertEqual(asset_min_score(plan),60)
        self.assertEqual(asset_min_score({"style":"stylized"}),60)
        reviews={"reviews":[{"candidate":"candidate-1","score":59,"critical":False,"reason":"Flat materials","yaw":45}]}
        self.assertIsNone(choose_review(reviews,["candidate-1"],asset_min_score(plan)))
        reviews["reviews"][0]["score"]=60
        self.assertIsNotNone(choose_review(reviews,["candidate-1"],asset_min_score(plan)))
        queries=expanded_queries("glass perfume bottle",["perfume"])
        self.assertEqual(len(queries),6)
        self.assertTrue(all(any(x in q.lower() for x in ("perfume","fragrance","cologne")) for q in queries))

    def test_realistic_selection_rejects_noncritical_59_and_accepts_60(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            plan={"subject":"glass perfume bottle","style":"realistic","mode":"product","required":True,"use_model":True}
            preflight.dump("plan.json",plan)
            preflight.dump("candidates.json",[{"folder":"candidate-1","id":"a","path":"tn-models/perfume/model.gltf"}])
            folder=Path(tmp)/"candidate-1"
            folder.mkdir()
            (folder/"render-ok.json").write_text("{}")
            for yaw in preflight.ANGLES:
                (folder/f"view-{yaw}.png").touch()
            review={"reviews":[{"candidate":"candidate-1","score":59,"critical":False,"reason":"Weak materials","yaw":45}]}
            with patch.object(preflight,"image_url",return_value="data:image/jpeg;base64,example"), patch.object(preflight,"flash",return_value=review):
                self.assertEqual(preflight.select(),2)
                self.assertEqual(preflight.load("selection.json")["min_visual_score"],60)
                self.assertIsNone(preflight.load("selection.json")["selected"])
                review["reviews"][0]["score"]=60
                self.assertEqual(preflight.select(),0)
                self.assertEqual(preflight.load("selection.json")["selected"]["visual_score"],60)
                review["reviews"][0]["critical"]=True
                self.assertEqual(preflight.select(),2)

    def test_bounded_import_backfills_rejected_downloads(self):
        import argparse
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            args=argparse.Namespace(brief="A luxury perfume landing",exclude_model_id=[],asset_query=["perfume bottle","fragrance bottle"],asset_subject="glass perfume bottle",hero="auto",profile="cinema",style="realistic",require_model=True)
            shortlist=[{"id":str(i),"name":"Bottle","metadata_score":85} for i in range(11)]
            with patch.object(preflight,"SketchfabLibrary") as sketch_cls, patch.object(preflight,"screen_catalog",return_value=shortlist), patch.object(preflight,"candidate_zip"):
                sketch=sketch_cls.return_value
                sketch.enabled=True
                sketch.search.return_value=[]
                sketch.save.side_effect=[ValueError("Too many model dependencies"),ValueError("Model too large")]+[{"path":"tn-models/bottle/model.gltf"} for _ in range(8)]
                preflight.prepare(args)
                self.assertEqual(sketch.save.call_count,10)
                self.assertEqual(len(preflight.load("candidates.json")),8)

    def test_reserve_order_keeps_preferred_then_noncritical_then_critical(self):
        from asset_preflight import catalog_import_order
        ids=["a","b","c","d","e","f","g"]
        reviews={"reviews":[{"id":i,"score":s,"critical":c} for i,s,c in zip(ids,[90,64,92,55,80,40,30],[False,False,True,False,True,True,True])]}
        self.assertEqual(catalog_import_order(reviews,ids,required=False),[("a",False),("b",False),("d",True)])
        self.assertEqual(catalog_import_order(reviews,ids,required=True),[("a",False),("b",False),("d",True),("c",True),("e",True),("f",True),("g",True)])

    def test_mandatory_preflight_recovers_from_single_approved_import_failure(self):
        import argparse
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            ids=[str(i) for i in range(4)]
            reviews={"reviews":[{"id":i,"score":90 if i=="0" else 60,"critical":i!="0"} for i in ids]}
            order=preflight.catalog_import_order(reviews,ids,required=True)
            shortlist=[{"id":uid,"name":"Bottle","metadata_score":85,"thumbnail_reserve":reserve} for uid,reserve in order]
            args=argparse.Namespace(brief="A luxury perfume landing",exclude_model_id=[],asset_query=["perfume bottle","fragrance bottle"],asset_subject="glass perfume bottle",hero="auto",profile="cinema",style="realistic",require_model=True)
            with patch.object(preflight,"SketchfabLibrary") as sketch_cls, patch.object(preflight,"screen_catalog",return_value=shortlist), patch.object(preflight,"candidate_zip"):
                sketch=sketch_cls.return_value
                sketch.enabled=True
                sketch.search.return_value=[]
                sketch.save.side_effect=[ValueError("Unsupported glTF extension: KHR_draco_mesh_compression")]+[{"path":"tn-models/bottle/model.gltf"} for _ in range(5)]
                preflight.prepare(args)
                self.assertEqual(sketch.save.call_count,4)
                candidates=preflight.load("candidates.json")
                self.assertEqual(len(candidates),3)
                self.assertTrue(all(c["thumbnail_reserve"] for c in candidates))
            for c in candidates:
                folder=Path(tmp)/c["folder"]
                (folder/"render-ok.json").write_text("{}")
                for yaw in preflight.ANGLES:
                    (folder/f"view-{yaw}.png").touch()
            reviewed={"reviews":[{"candidate":c["folder"],"score":95 if i==0 else 59,"critical":i==0,"reason":"Render review","yaw":45} for i,c in enumerate(candidates)]}
            with patch.object(preflight,"image_url",return_value="data:image/jpeg;base64,example"), patch.object(preflight,"flash",return_value=reviewed):
                self.assertEqual(preflight.select(),2)
                self.assertIsNone(preflight.load("selection.json")["selected"])
                reviewed["reviews"][1]["score"]=60
                self.assertEqual(preflight.select(),0)
                self.assertEqual(preflight.load("selection.json")["selected"]["folder"],"candidate-2")

    def test_eight_render_candidates_are_reviewed_in_two_batches_and_best_selected(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import asset_preflight as preflight
        with tempfile.TemporaryDirectory() as tmp, patch.object(preflight,"ROOT",Path(tmp)):
            plan={"subject":"mechanical watch","style":"realistic","mode":"product","required":True,"use_model":True}
            preflight.dump("plan.json",plan)
            candidates=[{"folder":f"candidate-{i}","id":str(i),"path":f"tn-models/watch-{i}/model.gltf"} for i in range(1,9)]
            preflight.dump("candidates.json",candidates)
            for candidate in candidates:
                folder=Path(tmp)/candidate["folder"]
                folder.mkdir()
                (folder/"render-ok.json").write_text("{}")
                for yaw in preflight.ANGLES:
                    (folder/f"view-{yaw}.png").touch()
            scores=[10,20,30,59,61,72,95,84]
            reviews=[{"candidate":c["folder"],"score":score,"critical":i==6,"reason":"Reviewed actual model","yaw":45} for i,(c,score) in enumerate(zip(candidates,scores))]
            batches=[{"reviews":reviews[:4]},{"reviews":reviews[4:]}]
            with patch.object(preflight,"image_url",return_value="data:image/jpeg;base64,example"), patch.object(preflight,"flash",side_effect=batches) as flash:
                self.assertEqual(preflight.select(),0)
                self.assertEqual(flash.call_count,2)
                self.assertTrue(all(len(call.args[0])==25 for call in flash.call_args_list))
                selected=preflight.load("selection.json")
                self.assertEqual(len(selected["reviews"]),8)
                self.assertEqual(selected["selected"]["folder"],"candidate-8")
                self.assertEqual(selected["selected"]["visual_score"],84)
            for entry in reviews:
                entry["score"]=59
            for required in (True,False):
                plan["required"]=required
                preflight.dump("plan.json",plan)
                with patch.object(preflight,"image_url",return_value="data:image/jpeg;base64,example"), patch.object(preflight,"flash",side_effect=batches):
                    self.assertEqual(preflight.select(),2 if required else 0)
                    selection=preflight.load("selection.json")
                    self.assertIsNone(selection["selected"])
                    self.assertEqual(selection["status"],"blocked" if required else "no_model")

    def test_review_batches_reject_missing_or_cross_batch_candidate(self):
        from unittest.mock import patch
        import asset_preflight as preflight
        names=["a","b"]
        content=[{}, {}, {}, {}, {}]
        review={"reviews":[{"id":"b","score":90,"critical":False}]}
        with patch.object(preflight,"flash",return_value=review):
            with self.assertRaises(ValueError):
                preflight.review_batches(content,names,items_per_candidate=2,batch_size=1,system="test",max_tokens=10,validator=preflight.rank_previews)
