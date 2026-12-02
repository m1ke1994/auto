from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase
from .generator import generate_demo
import json
import tempfile
from pathlib import Path

@override_settings(STUDIO_DEMO_ENABLED=True, STUDIO_AI_PROVIDER='demo', STUDIO_WORKER_REQUIRED=False)
class StudioTests(APITestCase):
    def setUp(self):
        # Never read or write a live Windows worker's queue during API tests.
        # Tests of the worker gate explicitly enable it and provide their own heartbeat.
        sandbox = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(override_settings(STUDIO_JOB_ROOT=str(sandbox / 'jobs'),
                                            STUDIO_OUTPUT_ROOT=str(sandbox / 'output')))
        User = get_user_model()
        self.a = User.objects.create_user(username="studio-a", password="test-password")
        self.b = User.objects.create_user(username="studio-b", password="test-password")
        self.client.force_authenticate(self.a)
    def test_lifecycle_and_isolation(self):
        url = "/api/studio/projects/"
        result = self.client.post(url, {"name": "Demo", "prompt": "Test site", "engine": "quick"}, format="json")
        self.assertEqual(result.status_code, 201)
        data = result.data
        root = url + data["id"] + "/"
        first = data["revisions"][0]["id"]
        result = self.client.post(root+"edit/", {"instruction":"темный"}, format="json")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.data["revisions"]), 2)
        self.assertEqual(self.client.post(root+f"publish/{first}/").data["published_revision"], first)
        self.assertEqual(self.client.get(root+f"export/{first}/").status_code, 200)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(root).status_code, 404)
        self.assertEqual(self.client.post(root+"edit/", {"instruction":"test"}).status_code, 404)
        self.assertEqual(self.client.post(root+f"publish/{first}/").status_code, 404)
        self.assertEqual(self.client.get(root+f"export/{first}/").status_code, 404)
    def test_escape(self):
        self.assertNotIn("<script>", generate_demo("<script>", "<script>", "<script>"))
    @override_settings(STUDIO_DEMO_ENABLED=False)
    def test_disabled(self):
        self.assertEqual(self.client.get("/api/studio/projects/").status_code, 404)

    def test_vue_export_and_edit_base(self):
        import io
        import json
        import zipfile
        url="/api/studio/projects/"
        p=self.client.post(url,{"name":"Поэт","prompt":"Стихи","style":"premium","engine":"quick"},format="json").data
        root=url+p["id"]+"/"
        original=p["revisions"][0]["id"]
        edit=self.client.post(root+"edit/",{"instruction":"тёмный фон","revision":original},format="json")
        self.assertEqual(edit.status_code,200)
        dark=edit.data["revisions"][0]["id"]
        response=self.client.get(root+f"export/{dark}/")
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            self.assertIn("src/App.vue",z.namelist())
            spec=json.loads(z.read("src/design.json"))
            self.assertEqual(spec["theme"],"dark")
        second=self.client.post(root+"edit/",{"instruction":"оставь как есть","revision":original},format="json")
        self.assertEqual(second.status_code,200)
        from .models import Revision
        self.assertEqual(Revision.objects.get(pk=second.data["revisions"][0]["id"]).design["theme"],"editorial")

    def test_cinematic_job_queue_status_and_preview(self):
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(
            STUDIO_CINEMATIC_ENABLED=True,STUDIO_JOB_ROOT=jobs,STUDIO_OUTPUT_ROOT=outputs
        ):
            payload={"name":"Architecture Film","prompt":"Cinematic architecture bureau","style":"cinema","engine":"cinematic","hero_mode":"environment"}
            with self.captureOnCommitCallbacks(execute=True):
                response=self.client.post("/api/studio/projects/",payload,format="json")
            self.assertEqual(response.status_code,202)
            project_id=response.data["id"]
            queued=Path(jobs)/"pending"/f"{project_id}.json"
            self.assertTrue(queued.is_file())
            envelope=json.loads(queued.read_text(encoding="utf-8"))
            self.assertEqual(envelope["profile"],"cinema")
            self.assertEqual(envelope["hero_mode"],"environment")

            duplicate=self.client.post("/api/studio/projects/",payload,format="json")
            self.assertEqual(duplicate.status_code,409)

            run="verified-architecture"
            dist=Path(outputs)/run/"dist"
            dist.mkdir(parents=True)
            (dist/"index.html").write_text("<h1>Verified architecture</h1>",encoding="utf-8")
            state=Path(jobs)/"status"/f"{project_id}.json"
            state.parent.mkdir(parents=True)
            state.write_text(json.dumps({"status":"complete","stage":"verified","error":"","run_directory":run}),encoding="utf-8")
            detail=self.client.get(f"/api/studio/projects/{project_id}/")
            self.assertEqual(detail.data["generation_status"],"complete")
            self.assertTrue(detail.data["preview_path"])
            preview=self.client.get(detail.data["preview_path"])
            self.assertEqual(preview.status_code,200)
            self.assertIn(b"Verified architecture",b"".join(preview.streaming_content))

    @override_settings(STUDIO_CINEMATIC_ENABLED=False)
    def test_cinematic_queue_requires_local_worker(self):
        response=self.client.post("/api/studio/projects/",{"name":"No worker","prompt":"test","engine":"cinematic"},format="json")
        self.assertEqual(response.status_code,503)

    def test_cinematic_draft_preview_keeps_visual_score(self):
        from .models import Project
        with tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_OUTPUT_ROOT=outputs):
            run=Path(outputs)/"draft"
            dist=run/"dist"
            dist.mkdir(parents=True)
            (dist/"index.html").write_text("<h1>Local draft</h1>",encoding="utf-8")
            marker=run/"studio-result.json"
            project=Project.objects.create(owner=self.a,name="Draft",prompt="test",engine="cinematic",
                generation_status="complete",generation_stage="technical-preview",run_directory="draft")
            url=f"/api/studio/projects/{project.id}/"
            for status,score in (("needs_revision",62),("unavailable",None),("skipped",None),("passed",91)):
                marker.write_text(json.dumps({"technical_passed":True,"status":status,"score":score}),encoding="utf-8")
                data=self.client.get(url).data
                self.assertEqual(data["generation_status"],"complete")
                self.assertEqual(data["visual_review"],{"status":status,"score":score,"threshold":85})
                self.assertTrue(data["preview_path"])
                self.assertFalse(data["source_archive_available"])
                self.assertEqual(self.client.get(data["preview_path"]).status_code,200)
            marker.write_text(json.dumps({"technical_passed":True,"status":"passed","score":62}),encoding="utf-8")
            self.assertEqual(self.client.get(url).data["visual_review"]["status"],"unverified")
            project.generation_stage="verified-import"
            project.save(update_fields=["generation_stage"])
            marker.write_text(json.dumps({"technical_passed":True,"status":"passed","score":91}),encoding="utf-8")
            self.assertEqual(self.client.get(url).data["visual_review"]["status"],"unverified")
            project.generation_status="failed"
            project.save(update_fields=["generation_status"])
            self.assertEqual(self.client.get(url).data["preview_path"],"")

    def test_default_generation_uses_cinematic_not_demo(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(
            STUDIO_CINEMATIC_ENABLED=True, STUDIO_JOB_ROOT=jobs, STUDIO_OUTPUT_ROOT=outputs
        ), patch("ai_builder.views.generate") as quick:
            with self.captureOnCommitCallbacks(execute=True):
                response=self.client.post("/api/studio/projects/", {"name":"Cars","prompt":"Автосайт"},format="json")
            self.assertEqual(response.status_code,202)
            self.assertEqual(response.data["engine"],"cinematic")
            self.assertEqual(response.data["revisions"],[])
            envelope=json.loads((Path(jobs)/"pending"/f'{response.data["id"]}.json').read_text(encoding="utf-8"))
            self.assertEqual(envelope["profile"],"cinema")
            self.assertEqual(envelope["asset_style"],"realistic")
            quick.assert_not_called()

    @override_settings(STUDIO_CINEMATIC_ENABLED=False)
    def test_default_generation_never_silently_falls_back_to_quick(self):
        from unittest.mock import patch
        from .models import Project
        with patch("ai_builder.views.generate") as quick:
            response=self.client.post("/api/studio/projects/",{"name":"Cars","prompt":"Автосайт"},format="json")
        self.assertEqual(response.status_code,503)
        quick.assert_not_called()
        self.assertFalse(Project.objects.filter(owner=self.a).exists())

    def test_progress_event_tracks_worker_not_polling(self):
        from .models import Project
        from django.utils import timezone
        with tempfile.TemporaryDirectory() as jobs, override_settings(STUDIO_JOB_ROOT=jobs):
            project=Project.objects.create(owner=self.a,name="Progress",prompt="test",engine="cinematic",
                generation_status="queued",generation_stage="queued")
            path=Path(jobs)/"status"/f"{project.id}.json"
            path.parent.mkdir()
            stamp=timezone.now().isoformat()
            url=f"/api/studio/projects/{project.id}/"
            for stage in ("preparing","assets","generating","building","auditing","visual-review","finalizing"):
                path.write_text(json.dumps({"status":"running","stage":stage,"updated_at":stamp,"run_directory":""}),encoding="utf-8")
                first=self.client.get(url).data
                second=self.client.get(url).data
                self.assertEqual(first["generation_stage"],stage)
                self.assertEqual(first["generation_event_at"],stamp)
                self.assertEqual(first["generation_event_at"],second["generation_event_at"])
                self.assertEqual(first["updated_at"],second["updated_at"])
            path.write_text("[]",encoding="utf-8")
            self.assertIsNone(self.client.get(url).data["generation_event_at"])

    def test_cinematic_contacts_are_saved_and_queued(self):
        contacts={"phone":"+7 (900) 123-45-67","email":"sales@example.com","telegram":"https://t.me/example","address":"Москва"}
        with tempfile.TemporaryDirectory() as jobs, override_settings(STUDIO_CINEMATIC_ENABLED=True,STUDIO_JOB_ROOT=jobs):
            with self.captureOnCommitCallbacks(execute=True):
                response=self.client.post("/api/studio/projects/",{"name":"Contact site","prompt":"Test","contacts":contacts},format="json")
            self.assertEqual(response.status_code,202)
            self.assertEqual(response.data["contacts"],contacts)
            payload=json.loads((Path(jobs)/"pending"/f'{response.data["id"]}.json').read_text(encoding="utf-8"))
            self.assertEqual(payload["contacts"],contacts)
            self.assertEqual(payload["prompt"],"Test")
            self.client.force_authenticate(self.b)
            self.assertEqual(self.client.get("/api/studio/projects/"+response.data["id"]+"/").status_code,404)

    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_prompt_only_contact_information(self):
        from django.conf import settings
        from .models import Project
        brief="Сайт школы.\nТелефон: +7 (900) 123-45-67\nEmail: info@school.example\nАдрес: Москва, учебный корпус\nГрафик: Пн–Пт 09:00–18:00"
        for user, description, pages in (
            (self.a, brief, []),
            (self.b, "Сайт студии без опубликованных контактов", []),
        ):
            self.client.force_authenticate(user)
            with self.captureOnCommitCallbacks(execute=True):
                response=self.client.post("/api/studio/projects/",{"name":"Prompt-only site","prompt":description,"pages":pages},format="json")
            self.assertEqual(response.status_code,202)
            project=Project.objects.get(pk=response.data["id"])
            self.assertEqual(project.prompt,description)
            self.assertEqual(project.contacts,{})
            job=json.loads((Path(settings.STUDIO_JOB_ROOT)/"pending"/f"{project.id}.json").read_text(encoding="utf-8"))
            self.assertEqual(job["prompt"],description)
            self.assertEqual(job["contacts"],{})
            self.assertEqual(job["pages"],pages)

    def test_reject_unsafe_contact_links(self):
        for url in ("javascript:alert(1)","ftp://example.com/path","https://user:password@example.com/"):
            response=self.client.post("/api/studio/projects/",{"name":"Test","prompt":"test","contacts":{"website":url}},format="json")
            self.assertEqual(response.status_code,400)

    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_block_edit_candidate_accept_and_rollback(self):
        import zipfile
        from .models import Project
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_JOB_ROOT=jobs,STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)
            for run in ("original","block-edit-test"):
                dist=root/run/"dist"
                dist.mkdir(parents=True)
                (dist/"index.html").write_text(run)
                with zipfile.ZipFile(root/run/"tracknode-agent-site.zip","w") as archive:
                    archive.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
                    archive.writestr("src/App.vue",'<template><section id="home" data-tn-section="home"><h1>Title</h1></section><section id="about" data-tn-section="about"><h2>About</h2></section></template>')
                (root/run/"studio-result.json").write_text(json.dumps({"technical_passed":True,"status":"skipped"}))
            p=Project.objects.create(owner=self.a,name="Cars",prompt="Cars",engine="cinematic",run_directory="original",generation_stage="technical-preview")
            url=f"/api/studio/projects/{p.id}/"
            version=self.client.get(url+"blocks/").data["expected_version"]
            with self.captureOnCommitCallbacks(execute=True):
                result=self.client.post(url+"blocks/home/regenerate/",{"instruction":"Fix title","upgrade_motion":True,"expected_version":version},format="json")
            self.assertEqual(result.status_code,202)
            edit=result.data["block_edit"]
            self.assertEqual(result.data["preview_version"],"original")
            envelope=json.loads((Path(jobs)/"pending"/f'{edit["id"]}.json').read_text())
            self.assertEqual(envelope["base_run"],"original")
            self.assertEqual(envelope["kind"],"block_edit")
            self.assertEqual(self.client.post(url+"blocks/about/regenerate/",{"instruction":"test"},format="json").status_code,409)
            status=Path(jobs)/"status"/f'{edit["id"]}.json'
            status.parent.mkdir()
            status.write_text(json.dumps({"project_id":edit["id"],"status":"complete","stage":"technical-preview","run_directory":"block-edit-test"}))
            self.assertEqual(self.client.get(url).data["block_edit"]["status"],"complete")
            decision=url+"block-edits/"+edit["id"]+"/"
            self.client.force_authenticate(self.b)
            self.assertEqual(self.client.post(decision+"accept/").status_code,404)
            self.client.force_authenticate(self.a)
            self.assertEqual(self.client.post(decision+"accept/").data["preview_version"],"block-edit-test")
            self.assertEqual(self.client.post(decision+"rollback/").data["preview_version"],"original")

    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_local_hero_film_queues_without_replacing_current_version(self):
        import zipfile
        from .models import Project
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_JOB_ROOT=jobs,STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)/"original"
            (root/"dist").mkdir(parents=True)
            (root/"dist"/"index.html").write_text("original")
            with zipfile.ZipFile(root/"tracknode-agent-site.zip","w") as archive:
                archive.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
                archive.writestr("src/App.vue",'<template><section id="home" data-tn-section="home"><h1>Title</h1></section><section id="about" data-tn-section="about"><h2>About</h2></section></template>')
            p=Project.objects.create(owner=self.a,name="Cars",prompt="Cars",engine="cinematic",run_directory="original")
            url=f"/api/studio/projects/{p.id}/blocks/"
            payload={"instruction":"film","local_hero_film":True,"expected_version":self.client.get(url).data["expected_version"]}
            self.assertEqual(self.client.post(url+"about/regenerate/",payload,format="json").status_code,400)
            with self.captureOnCommitCallbacks(execute=True):
                result=self.client.post(url+"home/regenerate/",payload,format="json")
            self.assertEqual(result.status_code,202)
            edit=result.data["block_edit"]
            envelope=json.loads((Path(jobs)/"pending"/f'{edit["id"]}.json').read_text())
            self.assertIs(envelope["local_hero_film"],True)
            self.assertEqual(result.data["preview_version"],"original")
            self.assertEqual(envelope["base_run"],"original")


    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_project_versions_restore_history_and_export(self):
        from .models import Project, BlockEdit
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_JOB_ROOT=jobs, STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)
            for run in ("original", "block-edit-one", "block-edit-two"):
                dist=root/run/"dist"
                dist.mkdir(parents=True)
                (dist/"index.html").write_text(run)
                (root/run/"tracknode-agent-site.zip").write_bytes(run.encode())
                (root/run/"studio-result.json").write_text(json.dumps({"technical_passed":True,"status":"skipped"}))
            p=Project.objects.create(owner=self.a,name="Versions",prompt="Test",engine="cinematic",run_directory="original",generation_stage="technical-preview")
            url=f"/api/studio/projects/{p.id}/"
            initial=self.client.get(url).data["versions"][0]
            self.assertEqual(initial["number"],1)
            self.assertTrue(initial["current"])
            self.assertEqual(len(self.client.get(url+"versions/").data),1)
            status_dir=Path(jobs)/"status"
            status_dir.mkdir()
            for base,run in (("original","block-edit-one"),("block-edit-one","block-edit-two")):
                e=BlockEdit.objects.create(project=p,block="home",instruction=run,base_run=base,base_stage="technical-preview")
                (status_dir/f"{e.id}.json").write_text(json.dumps({"project_id":str(e.id),"status":"complete","stage":"technical-preview","run_directory":run}))
                accepted=self.client.post(url+f"block-edits/{e.id}/accept/")
                self.assertEqual(accepted.status_code,200)
            versions=accepted.data["versions"]
            self.assertEqual([x["number"] for x in versions],[3,2,1])
            self.assertTrue(versions[0]["current"])
            latest=versions[0]
            self.assertEqual(self.client.get(initial["preview_path"]).status_code,200)
            self.assertEqual(self.client.get(url+f'versions/{initial["id"]}/export/').status_code,200)
            restore_url=url+f'versions/{initial["id"]}/restore/'
            self.client.force_authenticate(self.b)
            self.assertEqual(self.client.get(url+"versions/").status_code,404)
            self.assertEqual(self.client.post(restore_url,{"expected_version":latest["id"]},format="json").status_code,404)
            self.assertEqual(self.client.get(url+f'versions/{initial["id"]}/export/').status_code,404)
            self.client.force_authenticate(self.a)
            pending=BlockEdit.objects.create(project=p,block="home",instruction="Pending",base_run="block-edit-two",base_stage="technical-preview")
            self.assertEqual(self.client.post(restore_url,{"expected_version":latest["id"]},format="json").status_code,409)
            pending.decision="discarded"
            pending.save(update_fields=["decision"])
            restored=self.client.post(restore_url,{"expected_version":latest["id"]},format="json")
            self.assertEqual(restored.status_code,200)
            self.assertEqual(restored.data["preview_version"],"original")
            self.assertEqual(restored.data["versions"][0]["kind"],"restored")
            self.assertEqual(restored.data["versions"][0]["restored_from"],initial["id"])
            self.assertEqual(len(restored.data["versions"]),4)
            self.assertEqual(self.client.post(restore_url,{"expected_version":latest["id"]},format="json").status_code,409)
            self.assertTrue((root/"block-edit-two"/"dist"/"index.html").exists())
            (root/"block-edit-one"/"tracknode-agent-site.zip").unlink()
            missing=url+f'versions/{versions[1]["id"]}/restore/'
            self.assertEqual(self.client.post(missing,{"expected_version":restored.data["versions"][0]["id"]},format="json").status_code,409)

    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_restore_version_with_different_page_topology(self):
        import zipfile
        from django.conf import settings
        from .models import Project, BlockEdit
        from .versions import record
        from .block_jobs import state
        from django.db import transaction
        pages=[{"slug":"portfolio","title":"Portfolio"}]
        root=Path(settings.STUDIO_OUTPUT_ROOT)
        for run,plan in (("landing",[]),("multipage",pages),("block-edit-wrong",[])):
            dist=root/run/"dist"
            dist.mkdir(parents=True)
            (dist/"index.html").write_text(run,encoding="utf-8")
            if plan:
                (dist/"portfolio.html").write_text("Portfolio",encoding="utf-8")
                (dist/"tn-pages-contract.json").write_text(json.dumps({
                    "version":1,"pages":[{"slug":"home","title":"Главная","file":"index.html"},
                    {"slug":"portfolio","title":"Portfolio","file":"portfolio.html"}]}),encoding="utf-8")
            with zipfile.ZipFile(root/run/"tracknode-agent-site.zip","w") as archive:
                archive.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
                archive.writestr("PAGES.json",json.dumps(plan))
            (root/run/"studio-result.json").write_text(json.dumps({"technical_passed":True}))
        p=Project.objects.create(owner=self.a,name="Pages",prompt="Test",engine="cinematic",
                                 run_directory="multipage",pages=pages,site_type="multipage",
                                 generation_stage="technical-preview")
        with transaction.atomic():
            locked=Project.objects.select_for_update().get(pk=p.pk)
            earlier=record(locked,kind="initial",run="landing")
            active=record(locked,kind="accepted",run="multipage")
        url=f"/api/studio/projects/{p.id}/"
        detail=self.client.get(url).data
        self.assertEqual(detail["versions"][0]["pages"],pages)
        self.assertEqual(detail["versions"][1]["pages"],[])
        edit=BlockEdit.objects.create(project=p,block="home",instruction="Ordinary edit",base_run="multipage",base_stage="technical-preview")
        status=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{edit.id}.json"
        status.parent.mkdir(parents=True,exist_ok=True)
        status.write_text(json.dumps({"project_id":str(edit.id),"status":"complete","run_directory":"block-edit-wrong"}))
        self.assertEqual(state(edit)["status"],"failed")
        restore=url+f"versions/{earlier.id}/restore/"
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.post(restore,{"expected_version":str(active.id)},format="json").status_code,404)
        self.client.force_authenticate(self.a)
        response=self.client.post(restore,{"expected_version":str(active.id)},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["site_type"],"landing")
        self.assertEqual(response.data["pages"],[])
        self.assertEqual(self.client.get(f"/studio-preview/{p.preview_token}/portfolio.html").status_code,404)
        self.assertEqual(self.client.get(f"/studio-preview/{active.id}/portfolio.html").status_code,200)
        response=self.client.post(url+f"versions/{active.id}/restore/",
                                  {"expected_version":response.data["versions"][0]["id"]},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["site_type"],"multipage")
        self.assertEqual(response.data["pages"],pages)
        self.assertEqual(self.client.get(f"/studio-preview/{p.preview_token}/portfolio.html").status_code,200)


    def test_project_versions_adopt_existing_accepted_history(self):
        from .models import Project, BlockEdit
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_JOB_ROOT=jobs, STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)
            for run in ("original","block-edit-old"):
                (root/run/"dist").mkdir(parents=True)
                (root/run/"dist"/"index.html").write_text(run)
                (root/run/"studio-result.json").write_text(json.dumps({"technical_passed":True,"status":"skipped"}))
            p=Project.objects.create(owner=self.a,name="Legacy",prompt="Test",engine="cinematic",run_directory="block-edit-old",generation_stage="technical-preview")
            e=BlockEdit.objects.create(project=p,block="home",instruction="Old",base_run="original",base_stage="technical-preview",decision="accepted")
            status=Path(jobs)/"status"/f"{e.id}.json"
            status.parent.mkdir()
            status.write_text(json.dumps({"project_id":str(e.id),"status":"complete","stage":"technical-preview","run_directory":"block-edit-old"}))
            url=f"/api/studio/projects/{p.id}/versions/"
            first=self.client.get(url).data
            self.assertEqual(len(first),2)
            self.assertTrue(first[0]["current"])
            self.assertTrue(all(v["legacy"] for v in first))
            self.assertEqual([v["id"] for v in self.client.get(url).data],[v["id"] for v in first])


    def test_version_manifest_rejects_modified_artifact_and_backup(self):
        from django.core.management import call_command
        from .models import Project
        from .version_artifacts import build_manifest
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, tempfile.TemporaryDirectory() as backups, override_settings(STUDIO_JOB_ROOT=jobs, STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)/"original"
            (root/"dist").mkdir(parents=True)
            (root/"dist"/"index.html").write_text("original")
            (root/"tracknode-agent-site.zip").write_bytes(b"fixture")
            p=Project.objects.create(owner=self.a,name="Backup",prompt="Test",engine="cinematic",run_directory="original")
            url=f"/api/studio/projects/{p.id}/"
            version=self.client.get(url+"versions/").data[0]
            self.assertEqual(version["integrity"],"unrecorded")
            call_command("studio_version_backup",project=str(p.id),destination=backups)
            saved=Path(backups)/str(p.id)/version["id"]
            self.assertEqual(build_manifest(saved),build_manifest(root))
            call_command("studio_version_backup",project=str(p.id),destination=backups)
            (root/"dist"/"index.html").write_text("modified")
            self.assertEqual(self.client.get(url+f'versions/{version["id"]}/export/').status_code,409)
            self.assertEqual((saved/"dist"/"index.html").read_text(),"original")


    @override_settings(STUDIO_CINEMATIC_ENABLED=True, STUDIO_WORKER_REQUIRED=True)
    def test_worker_health_prevents_new_jobs_when_offline(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Project
        with tempfile.TemporaryDirectory() as jobs, override_settings(STUDIO_JOB_ROOT=jobs):
            url="/api/studio/projects/"
            payload={"name":"Test","prompt":"Test"}
            before=Project.objects.count()
            self.assertEqual(self.client.post(url,payload,format="json").status_code,503)
            self.assertEqual(Project.objects.count(),before)
            heartbeat=Path(jobs)/"worker-health.json"
            heartbeat.write_text(json.dumps({"protocol":1,"state":"ready","updated_at":(timezone.now()-timedelta(minutes=1)).isoformat()}))
            self.assertEqual(self.client.post(url,payload,format="json").status_code,503)
            heartbeat.write_text(json.dumps({"protocol":1,"state":"ready","updated_at":timezone.now().isoformat()}))
            with self.captureOnCommitCallbacks(execute=True):
                result=self.client.post(url,payload,format="json")
            self.assertEqual(result.status_code,202)
            self.assertTrue((Path(jobs)/"pending"/f'{result.data["id"]}.json').exists())

    def test_project_queue_write_error_does_not_leave_queued_project(self):
        from unittest.mock import patch
        from .models import Project
        from .jobs import queue_project
        p=Project.objects.create(owner=self.a,name="Test",prompt="Test",engine="cinematic",generation_status="queued")
        with patch("ai_builder.jobs._atomic_json",side_effect=OSError("test")):
            queue_project(p,profile="standard",asset_style="realistic",hero_mode="auto",require_model=False)
        p.refresh_from_db()
        self.assertEqual(p.generation_status,"failed")


    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_visual_editor_local_text_candidate(self):
        import zipfile
        from .models import Project
        from .manual_edit import read_source, apply_changes, fingerprint, public_fields
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_JOB_ROOT=jobs, STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)/"original"
            (root/"dist").mkdir(parents=True)
            (root/"dist"/"index.html").write_text("<html><body>Original</body></html>")
            archive=root/"tracknode-agent-site.zip"
            source=b'<template><section data-tn-section="home"><h1>Original &amp; text</h1><p>{{ dynamic }}</p><p v-for="x in list">Repeated</p></section></template><script setup>const dynamic="x"</script>'
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
                z.writestr("src/App.vue",source)
                z.writestr("src/style.css","body{color:red}")
            p=Project.objects.create(owner=self.a,name="Visual",prompt="Test",engine="cinematic",run_directory="original")
            url=f"/api/studio/projects/{p.id}/"
            response=self.client.get(url+"visual-fields/")
            self.assertEqual(response.status_code,200)
            data=response.data
            self.assertEqual(len(data["fields"]),1)
            field=data["fields"][0]
            self.assertEqual(field["text"],"Original & text")
            payload={"expected_version":data["expected_version"],"source_fingerprint":data["source_fingerprint"],"changes":[{"id":field["id"],"text":"New <script> & text"}]}
            files=read_source(archive)
            result=apply_changes(files,fingerprint(files),payload["changes"])
            self.assertIn(b"New &lt;script&gt; &amp; text",result["src/App.vue"])
            self.assertEqual(result["src/style.css"],files["src/style.css"])
            self.assertIn(b"{{ dynamic }}",result["src/App.vue"])
            self.assertEqual(read_source(archive)["src/App.vue"],source)
            self.client.force_authenticate(self.b)
            self.assertEqual(self.client.get(url+"visual-fields/").status_code,404)
            self.assertEqual(self.client.post(url+"visual-save/",payload,format="json").status_code,404)
            self.client.force_authenticate(self.a)
            invalid={**payload,"changes":[{"id":field["id"],"text":"{{ unsafe }}"}]}
            self.assertEqual(self.client.post(url+"visual-save/",invalid,format="json").status_code,400)
            invalid={**payload,"source_fingerprint":"0"*64}
            self.assertEqual(self.client.post(url+"visual-save/",invalid,format="json").status_code,400)
            with self.captureOnCommitCallbacks(execute=True):
                queued=self.client.post(url+"visual-save/",payload,format="json")
            self.assertEqual(queued.status_code,202)
            edit=p.block_edits.get()
            envelope=json.loads((Path(jobs)/"pending"/f"{edit.id}.json").read_text())
            self.assertTrue(envelope["manual_edit"])
            self.assertEqual(envelope["changes"],payload["changes"])
            self.assertEqual(p.run_directory,"original")
            self.assertEqual(self.client.post(url+"visual-save/",payload,format="json").status_code,409)
            preview=self.client.get(f"/studio-preview/{p.preview_token}/?tn_edit=1")
            self.assertContains(preview,"tn-visual-select")
            normal=self.client.get(f"/studio-preview/{p.preview_token}/")
            self.assertNotIn(b"tn-visual-select",b"".join(normal.streaming_content))


    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_visual_editor_upload_is_a_versioned_owner_only_candidate(self):
        import base64
        import io
        import uuid
        import zipfile
        from django.conf import settings
        from PIL import Image
        from .models import Project
        root=Path(settings.STUDIO_OUTPUT_ROOT)/"original"
        (root/"dist").mkdir(parents=True)
        (root/"dist"/"index.html").write_text("Original")
        archive=root/"tracknode-agent-site.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
            z.writestr("src/App.vue",'<template><section id="home" data-tn-section="home"><h1>Original</h1><img :src="heroImage" alt="Old photo"/></section></template>')
        p=Project.objects.create(owner=self.a,name="Media",prompt="Test",engine="cinematic",run_directory="original")
        url=f"/api/studio/projects/{p.id}/"
        catalog=self.client.get(url+"visual-fields/").data
        field=catalog["images"][0]
        self.assertEqual(field["alt"],"Old photo")
        buf=io.BytesIO()
        Image.new("RGB",(32,32),"red").save(buf,format="PNG")
        change={"id":field["id"],"text":"New photo","image_b64":base64.b64encode(buf.getvalue()).decode()}
        payload={"expected_version":catalog["expected_version"],"source_fingerprint":catalog["source_fingerprint"],"changes":[change]}
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.post(url+"visual-save/",payload,format="json").status_code,404)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.post(url+"visual-save/",{**payload,"expected_version":str(uuid.uuid4())},format="json").status_code,409)
        self.assertEqual(self.client.post(url+"visual-save/",{**payload,"changes":[{**change,"image_b64":"invalid!"}]},format="json").status_code,400)
        self.assertFalse(p.block_edits.exists())
        before=archive.read_bytes()
        with self.captureOnCommitCallbacks(execute=True):
            result=self.client.post(url+"visual-save/",payload,format="json")
        self.assertEqual(result.status_code,202)
        edit=p.block_edits.get()
        job=json.loads((Path(settings.STUDIO_JOB_ROOT)/"pending"/f"{edit.id}.json").read_text())
        self.assertTrue(job["manual_edit"])
        self.assertEqual(job["changes"],[change])
        p.refresh_from_db()
        self.assertEqual(p.run_directory,"original")
        self.assertEqual(archive.read_bytes(),before)
        self.assertEqual(self.client.post(url+"visual-save/",payload,format="json").status_code,409)


    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_editor_structure_candidate_keeps_active_version(self):
        import zipfile
        from django.conf import settings
        from .models import Project
        root=Path(settings.STUDIO_OUTPUT_ROOT)/"original"
        (root/"dist").mkdir(parents=True)
        (root/"dist"/"index.html").write_text("Original")
        archive=root/"tracknode-agent-site.zip"
        source='<template><main><section id="home" data-tn-section="home">Home</section><section id="contacts" data-tn-section="contacts">Contacts</section></main></template>'
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
            z.writestr("src/App.vue",source)
            z.writestr("src/style.css","body{}")
        p=Project.objects.create(owner=self.a,name="Structure",prompt="Test",engine="cinematic",run_directory="original")
        url=f"/api/studio/projects/{p.id}/"
        catalog=self.client.get(url+"visual-fields/").data
        self.assertTrue(catalog["structure"]["can_add"])
        self.assertFalse(catalog["structure"]["sections"][0]["can_delete"])
        payload={"expected_version":catalog["expected_version"],"source_fingerprint":catalog["source_fingerprint"]}
        bad={**payload,"structure":{"action":"delete","section_id":"home"}}
        self.assertEqual(self.client.post(url+"visual-save/",bad,format="json").status_code,400)
        operation={"action":"add","section_id":"custom-story","title":"Story","body":"A new section with real text."}
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.post(url+"visual-save/",{**payload,"structure":operation},format="json").status_code,404)
        self.client.force_authenticate(self.a)
        self.assertFalse(p.block_edits.exists())
        with self.captureOnCommitCallbacks(execute=True):
            result=self.client.post(url+"visual-save/",{**payload,"structure":operation},format="json")
        self.assertEqual(result.status_code,202)
        edit=p.block_edits.get()
        job=json.loads((Path(settings.STUDIO_JOB_ROOT)/"pending"/f"{edit.id}.json").read_text())
        self.assertEqual(job["changes"],[{"structure":operation}])
        p.refresh_from_db()
        self.assertEqual(p.run_directory,"original")
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.read("src/App.vue").decode(),source)


    @override_settings(STUDIO_WORKER_REQUIRED=True)
    def test_visual_worker_feature_gate(self):
        from django.utils import timezone
        from .worker_health import worker_health
        with tempfile.TemporaryDirectory() as jobs, override_settings(STUDIO_JOB_ROOT=jobs):
            root=Path(jobs)
            (root/"worker-health.json").write_text(json.dumps({"protocol":1,"state":"ready","pid":123,"updated_at":timezone.now().isoformat()}))
            self.assertTrue(worker_health()["available"])
            self.assertFalse(worker_health()["visual_available"])
            (root/"watcher-ready.json").write_text(json.dumps({"protocol":1,"pid":456,"features":["visual-text-v1"]}))
            self.assertFalse(worker_health()["visual_available"])
            (root/"watcher-ready.json").write_text(json.dumps({"protocol":1,"pid":123,"features":["visual-text-v1"]}))
            self.assertTrue(worker_health()["visual_available"])
            self.assertFalse(worker_health()["visual_style_available"])
            self.assertFalse(worker_health()["scope_edit_available"])
            (root/"watcher-ready.json").write_text(json.dumps({"protocol":1,"pid":123,"features":["visual-text-v1","visual-style-v1","scope-edit-v2"]}))
            self.assertTrue(worker_health()["visual_style_available"])
            self.assertTrue(worker_health()["scope_edit_available"])

    @override_settings(STUDIO_CINEMATIC_ENABLED=True, STUDIO_WORKER_REQUIRED=True)
    def test_editor_endpoints_reject_offline_worker_without_queueing(self):
        import zipfile
        from django.conf import settings
        from .models import Project
        root=Path(settings.STUDIO_OUTPUT_ROOT)/"original"
        (root/"dist").mkdir(parents=True)
        (root/"dist"/"index.html").write_text("original")
        with zipfile.ZipFile(root/"tracknode-agent-site.zip","w") as archive:
            archive.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
            archive.writestr("src/App.vue",'<template><section id="home" data-tn-section="home"><h1>Title</h1></section></template>')
        p=Project.objects.create(owner=self.a,name="Offline",prompt="Test",engine="cinematic",run_directory="original")
        url=f"/api/studio/projects/{p.id}/"
        self.assertEqual(self.client.post(url+"blocks/home/regenerate/",{},format="json").status_code,503)
        self.assertEqual(self.client.post(url+"visual-save/",{},format="json").status_code,503)
        self.assertFalse(p.block_edits.exists())
        self.assertFalse((Path(settings.STUDIO_JOB_ROOT)/"pending").exists())

    def test_visual_style_allowlist_and_repeat_edit(self):
        from .manual_edit import apply_changes, fingerprint, public_fields, ManualEditError
        source=b'<template><section data-tn-section="about"><h2>Heading</h2><p :style="dynamic">Protected text</p></section></template>'
        files={"src/App.vue":source,"src/style.css":b"body{color:red}","tracknode-agent.json":b'{"engine":"openhands-sdk"}'}
        fields=public_fields(files)
        h=next(f for f in fields if f["tag"]=="h2")
        p=next(f for f in fields if f["tag"]=="p")
        self.assertEqual(h["styles"],{})
        self.assertIsNone(p["styles"])
        changes=[{"id":h["id"],"text":"New heading","styles":{"color":"#f0a000","font-size":"2rem"}}]
        result=apply_changes(files,fingerprint(files),changes)
        self.assertIn(b'style="color:#f0a000;font-size:2rem" data-tn-editor-style="1"',result["src/App.vue"])
        self.assertIn(b'<p :style="dynamic">Protected text</p>',result["src/App.vue"])
        self.assertEqual(files["src/App.vue"],source)
        self.assertEqual(files["src/style.css"],result["src/style.css"])
        next_h=next(f for f in public_fields(result) if f["tag"]=="h2")
        self.assertEqual(next_h["styles"],changes[0]["styles"])
        restored=apply_changes(result,fingerprint(result),[{"id":next_h["id"],"text":"New heading","styles":{}}])
        self.assertNotIn(b"data-tn-editor-style",restored["src/App.vue"])
        for styles in ({"color":"url(https://example.com)"},{"font-size":"999rem"},{"position":"fixed"},{"color":"#fff;display:none"}):
            with self.assertRaises(ManualEditError):
                apply_changes(files,fingerprint(files),[{"id":h["id"],"text":"Heading","styles":styles}])
        with self.assertRaises(ManualEditError):
            apply_changes(files,fingerprint(files),[{"id":p["id"],"text":"Protected text","styles":{"color":"#ffffff"}}])


    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_dynamic_ai_scope_preflight_and_version_conflict(self):
        import zipfile
        import uuid
        from .models import Project
        with tempfile.TemporaryDirectory() as jobs, tempfile.TemporaryDirectory() as outputs, override_settings(STUDIO_JOB_ROOT=jobs,STUDIO_OUTPUT_ROOT=outputs):
            root=Path(outputs)/"original"
            (root/"dist").mkdir(parents=True)
            (root/"dist"/"index.html").write_text("original")
            with zipfile.ZipFile(root/"tracknode-agent-site.zip","w") as archive:
                archive.writestr("tracknode-agent.json",json.dumps({"engine":"openhands-sdk"}))
                archive.writestr("src/App.vue",'<template><section id="teachers-and-mentors" data-tn-section="teachers-and-mentors"><h2>Teachers</h2></section><section id="faq" data-tn-section="faq"><p>FAQ</p></section><section id="faq" data-tn-section="faq"><p>Duplicate</p></section></template>')
            p=Project.objects.create(owner=self.a,name="School",prompt="Test",engine="cinematic",run_directory="original")
            url=f"/api/studio/projects/{p.id}/blocks/"
            data=self.client.get(url).data
            self.assertEqual([b["id"] for b in data["blocks"]],["teachers-and-mentors"])
            self.assertEqual(data["blocks"][0]["page"],"home")
            payload={"instruction":"Improve design","expected_version":data["expected_version"]}
            self.assertEqual(self.client.post(url+"faq/regenerate/",payload,format="json").status_code,400)
            self.assertEqual(self.client.post(url+"teachers-and-mentors/regenerate/",{**payload,"expected_version":str(uuid.uuid4())},format="json").status_code,409)
            self.assertFalse(p.block_edits.exists())
            self.client.force_authenticate(self.b)
            self.assertEqual(self.client.get(url).status_code,404)
            self.client.force_authenticate(self.a)
            with self.captureOnCommitCallbacks(execute=True):
                result=self.client.post(url+"teachers-and-mentors/regenerate/",payload,format="json")
            self.assertEqual(result.status_code,202)
            edit=p.block_edits.get()
            envelope=json.loads((Path(jobs)/"pending"/f"{edit.id}.json").read_text())
            self.assertEqual(envelope["block"],"teachers-and-mentors")
            self.assertEqual(len(envelope["source_sha256"]),64)
            self.assertEqual(p.run_directory,"original")


    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_legacy_multipage_preview_and_validation(self):
        from .models import Project
        from django.conf import settings
        from .page_catalog import verify_built_pages
        url="/api/studio/projects/"
        pages=[{"slug":"teachers","title":"Teachers"},{"slug":"pricing","title":"Pricing"}]
        payload={"name":"School","prompt":"Education","pages":pages}
        for invalid in ([{"slug":"../bad","title":"Bad"}],[{"slug":"index","title":"Bad"}],pages+pages):
            self.assertEqual(self.client.post(url,{**payload,"pages":invalid},format="json").status_code,400)
        self.assertEqual(self.client.post(url,{**payload,"engine":"quick"},format="json").status_code,400)
        # Legacy projects remain readable and verifiable; no new generation.
        self.assertEqual(self.client.post(url,payload,format="json").status_code,400)
        p=Project.objects.create(owner=self.a,name="School",prompt="Education",
                                 engine="cinematic",pages=pages,site_type="multipage",
                                 generation_status="running",generation_stage="generating")
        root=Path(settings.STUDIO_OUTPUT_ROOT)/"school"/"dist"
        root.mkdir(parents=True)
        (root/"index.html").write_text("<html><body>Home</body></html>")
        (root/"teachers.html").write_text("<html><body>Teachers</body></html>")
        (root/"tn-pages-contract.json").write_text(json.dumps({"version":1,"pages":[{"slug":"home","title":"Главная","file":"index.html"},*[dict(x,file=x["slug"]+".html") for x in pages]]}))
        self.assertFalse(verify_built_pages(root,pages))
        from .jobs import refresh_project
        state=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{p.id}.json"
        state.parent.mkdir(parents=True,exist_ok=True)
        state.write_text(json.dumps({"project_id":str(p.id),"status":"complete","stage":"technical-preview","run_directory":"school"}))
        self.assertEqual(refresh_project(p).generation_status,"failed")
        (root/"pricing.html").write_text("<html><body>Pricing</body></html>")
        self.assertTrue(verify_built_pages(root,pages))
        p.generation_status="complete"
        p.run_directory="school"
        p.save()
        preview=self.client.get(f"/studio-preview/{p.preview_token}/teachers.html?tn_edit=1")
        self.assertContains(preview,"tn-visual-select")
        self.assertEqual(self.client.get(f"/studio-preview/{p.preview_token}/missing.html").status_code,404)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(url+str(p.id)+"/").status_code,404)

    @override_settings(STUDIO_CINEMATIC_ENABLED=True, STUDIO_WORKER_REQUIRED=True)
    def test_new_multipage_rejected_before_worker_and_queue(self):
        from django.conf import settings
        from django.utils import timezone
        root=Path(settings.STUDIO_JOB_ROOT)
        root.mkdir(parents=True)
        (root/"worker-health.json").write_text(json.dumps({"protocol":1,"state":"ready","pid":123,"updated_at":timezone.now().isoformat()}))
        payload={"name":"School","prompt":"Education","pages":[{"slug":"teachers","title":"Teachers"}]}
        from .models import Project
        before=Project.objects.count()
        for request in (payload,{**payload,"site_type":"multipage"},
                        {**payload,"site_type":"landing"},
                        {**payload,"pages":[],"site_type":"multipage"}):
            self.assertEqual(self.client.post("/api/studio/projects/",request,format="json").status_code,400)
        self.assertEqual(Project.objects.count(),before)
        self.assertFalse((root/"pending").exists())

    @override_settings(STUDIO_CINEMATIC_ENABLED=True)
    def test_new_landing_defaults_and_queue_guard(self):
        from .models import Project
        from .jobs import queue_project
        from django.conf import settings
        root=Path(settings.STUDIO_JOB_ROOT)
        with self.captureOnCommitCallbacks(execute=True):
            result=self.client.post("/api/studio/projects/",{"name":"Landing","prompt":"Test"},format="json")
        self.assertEqual(result.status_code,202)
        self.assertEqual(result.data["site_type"],"landing")
        self.assertEqual(result.data["pages"],[])
        job=json.loads((root/"pending"/f'{result.data["id"]}.json').read_text(encoding="utf-8"))
        self.assertEqual(job["site_type"],"landing")
        self.assertEqual(job["pages"],[])
        legacy=Project.objects.create(owner=self.b,name="Old",prompt="Test",engine="cinematic",
            pages=[{"slug":"teachers","title":"Teachers"}],site_type="multipage",
            generation_status="queued")
        queue_project(legacy,profile="standard",asset_style="realistic",hero_mode="auto",require_model=False)
        legacy.refresh_from_db()
        self.assertEqual(legacy.generation_status,"failed")
        self.assertFalse((root/"pending"/f"{legacy.id}.json").exists())


    def test_failed_generation_retains_attempt_directory_without_publishing_preview(self):
        from django.conf import settings
        from .models import Project
        from .jobs import refresh_project, project_dist
        project=Project.objects.create(owner=self.a,name="Interrupted",prompt="Test",engine="cinematic",
            generation_status="running",generation_stage="generating")
        run_name="failed-attempt-20261129"
        run=Path(settings.STUDIO_OUTPUT_ROOT)/run_name
        (run/"quality-report").mkdir(parents=True)
        (run/"quality-report"/"quality-report.json").write_text('{"error":"fixture"}',encoding="utf-8")
        state=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{project.id}.json"
        state.parent.mkdir(parents=True,exist_ok=True)
        state.write_text(json.dumps({"project_id":str(project.id),"status":"failed","stage":"failed",
            "error":"OpenHands stopped after checkpoint","run_directory":run_name}),encoding="utf-8")
        refreshed=refresh_project(project)
        self.assertEqual(refreshed.generation_status,"failed")
        self.assertEqual(refreshed.run_directory,run_name)
        self.assertIsNone(project_dist(refreshed))
        self.assertTrue((run/"quality-report"/"quality-report.json").is_file())

    def test_stale_running_generation_is_marked_failed(self):
        from django.conf import settings
        from django.utils import timezone
        from datetime import timedelta
        from .models import Project
        from .jobs import refresh_project, project_dist
        project=Project.objects.create(owner=self.a,name="Stuck",prompt="Test",engine="cinematic",
            generation_status="running",generation_stage="generating")
        state=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{project.id}.json"
        state.parent.mkdir(parents=True,exist_ok=True)
        state.write_text(json.dumps({"project_id":str(project.id),"status":"running","stage":"generating",
            "updated_at":(timezone.now()-timedelta(seconds=3600)).isoformat()}),encoding="utf-8")
        refreshed=refresh_project(project)
        self.assertEqual(refreshed.generation_status,"failed")
        self.assertEqual(refreshed.generation_stage,"failed")
        self.assertIn("не завершил генерацию",refreshed.generation_error)
        self.assertIsNone(project_dist(refreshed))

    @override_settings(STUDIO_CINEMATIC_ENABLED=True, STUDIO_STALE_RUNNING_SECONDS=1)
    def test_claimed_old_generation_keeps_owner_queue_locked(self):
        from django.conf import settings
        from django.utils import timezone
        from datetime import timedelta
        from .models import Project
        from .jobs import refresh_project
        project=Project.objects.create(owner=self.a,name="Active",prompt="Test",engine="cinematic",
            generation_status="running",generation_stage="generating")
        root=Path(settings.STUDIO_JOB_ROOT)
        state=root/"status"/f"{project.id}.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps({"project_id":str(project.id),"status":"running","stage":"generating",
            "updated_at":(timezone.now()-timedelta(hours=1)).isoformat()}),encoding="utf-8")
        for directory in ("pending","running"):
            envelope=root/directory/f"{project.id}.json"
            envelope.parent.mkdir(parents=True,exist_ok=True)
            envelope.write_text("{}",encoding="utf-8")
            self.assertEqual(refresh_project(project).generation_status,"running")
            result=self.client.post("/api/studio/projects/",{"name":"Duplicate","prompt":"Test"},format="json")
            self.assertEqual(result.status_code,409)
            envelope.unlink()
        self.assertEqual(refresh_project(project).generation_status,"failed")

    @override_settings(STUDIO_STALE_RUNNING_SECONDS=1)
    def test_timeout_failure_reconciles_verified_late_result(self):
        from django.conf import settings
        from django.utils import timezone
        from datetime import timedelta
        from .models import Project
        from .jobs import refresh_project, project_dist, STALE_RUNNING_ERROR
        import zipfile
        project=Project.objects.create(owner=self.a,name="Recovered",prompt="Test",engine="cinematic",
            generation_status="running",generation_stage="generating")
        state=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{project.id}.json"
        state.parent.mkdir(parents=True)
        def write_status(**values):
            state.write_text(json.dumps({"project_id":str(project.id),**values}),encoding="utf-8")
        write_status(status="running",stage="generating",
                     updated_at=(timezone.now()-timedelta(hours=1)).isoformat())
        project=refresh_project(project)
        self.assertEqual(project.generation_error,STALE_RUNNING_ERROR)
        write_status(status="complete",stage="technical-preview",run_directory="late-result")
        self.assertEqual(refresh_project(project).generation_status,"failed")
        run=Path(settings.STUDIO_OUTPUT_ROOT)/"late-result"
        (run/"dist").mkdir(parents=True)
        (run/"dist"/"index.html").write_text("<html>Recovered</html>",encoding="utf-8")
        with zipfile.ZipFile(run/"tracknode-agent-site.zip","w") as archive:
            archive.writestr("src/App.vue","<template>Recovered</template>")
        self.assertEqual(refresh_project(project).generation_status,"failed")
        (run/"studio-result.json").write_text(json.dumps({"technical_passed":True,"status":"skipped"}),encoding="utf-8")
        project=refresh_project(project)
        self.assertEqual(project.generation_status,"complete")
        self.assertEqual(project.generation_error,"")
        self.assertEqual(project_dist(project),run/"dist")
        self.assertEqual(project.versions.count(),1)
        self.assertEqual(refresh_project(project).versions.count(),1)

    def test_worker_failure_is_not_overwritten_by_late_status(self):
        from django.conf import settings
        from .models import Project
        from .jobs import refresh_project
        project=Project.objects.create(owner=self.a,name="Failed",prompt="Test",engine="cinematic",
            generation_status="failed",generation_stage="failed",generation_error="Worker rejected source")
        state=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{project.id}.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps({"project_id":str(project.id),"status":"complete",
            "stage":"verified","run_directory":"wrong"}),encoding="utf-8")
        self.assertEqual(refresh_project(project).generation_error,"Worker rejected source")

    def test_fresh_running_generation_is_not_marked_failed(self):
        from django.conf import settings
        from django.utils import timezone
        from .models import Project
        from .jobs import refresh_project
        project=Project.objects.create(owner=self.a,name="Active",prompt="Test",engine="cinematic",
            generation_status="running",generation_stage="generating")
        state=Path(settings.STUDIO_JOB_ROOT)/"status"/f"{project.id}.json"
        state.parent.mkdir(parents=True,exist_ok=True)
        state.write_text(json.dumps({"project_id":str(project.id),"status":"running","stage":"generating",
            "updated_at":timezone.now().isoformat()}),encoding="utf-8")
        refreshed=refresh_project(project)
        self.assertEqual(refreshed.generation_status,"running")
        self.assertEqual(refreshed.generation_stage,"generating")

    def test_delete_project_removes_database_records_and_unshared_artifacts(self):
        from django.conf import settings
        from .models import Project, Revision, BlockEdit, ProjectVersion
        project=Project.objects.create(owner=self.a,name="Удаляемый",prompt="Тест",engine="cinematic",
            generation_status="complete",generation_stage="verified",run_directory="delete-main")
        Revision.objects.create(project=project,instruction="Исходная версия",html="<h1>Site</h1>")
        edit=BlockEdit.objects.create(project=project,block="home",instruction="Правка",
            base_run="delete-main",decision="accepted")
        ProjectVersion.objects.create(project=project,number=1,run_directory="delete-main",
            generation_stage="verified",kind="initial")
        other=Project.objects.create(owner=self.b,name="Shared",prompt="Другой проект",
            engine="cinematic",generation_status="complete",run_directory="delete-main")

        output=Path(settings.STUDIO_OUTPUT_ROOT)
        dist=output/"delete-main"/"dist"
        dist.mkdir(parents=True)
        (dist/"index.html").write_text("<h1>Site</h1>",encoding="utf-8")
        # A failed candidate may not pass edit_state() validation, but its
        # run_directory in the worker status file still belongs to this project.
        failed_candidate=output/"block-edit-delete-candidate"/"quality-report"
        failed_candidate.mkdir(parents=True)
        (failed_candidate/"quality-report.json").write_text('{"failed":true}',encoding="utf-8")

        jobs=Path(settings.STUDIO_JOB_ROOT)
        for folder in ("pending","running","status","logs"):
            (jobs/folder).mkdir(parents=True,exist_ok=True)
        (jobs/"status"/f"{edit.id}.json").write_text(json.dumps({
            "project_id":str(edit.id),"status":"complete","stage":"complete",
            "error":"","run_directory":"block-edit-delete-candidate"}),encoding="utf-8")
        (jobs/"running"/f"{project.id}.json.done").write_text("done",encoding="utf-8")
        (jobs/"running"/f"{edit.id}.result.txt").write_text("preserved",encoding="utf-8")
        (jobs/"logs"/f"{project.id}.log").write_text("log",encoding="utf-8")

        url=f"/api/studio/projects/{project.id}/"
        with self.captureOnCommitCallbacks(execute=True):
            response=self.client.delete(url)
        self.assertEqual(response.status_code,204)
        self.assertFalse(Project.objects.filter(pk=project.id).exists())
        self.assertFalse(Revision.objects.filter(project_id=project.id).exists())
        self.assertFalse(BlockEdit.objects.filter(project_id=project.id).exists())
        self.assertFalse(ProjectVersion.objects.filter(project_id=project.id).exists())
        self.assertTrue(Project.objects.filter(pk=other.id).exists())
        self.assertTrue((output/"delete-main").is_dir(),"a run shared by another project must be preserved")
        self.assertFalse((output/"block-edit-delete-candidate").exists())
        self.assertFalse((jobs/"running"/f"{project.id}.json.done").exists())
        self.assertFalse((jobs/"running"/f"{edit.id}.result.txt").exists())
        self.assertFalse((jobs/"status"/f"{edit.id}.json").exists())
        self.assertFalse((jobs/"logs"/f"{project.id}.log").exists())

    def test_delete_project_is_blocked_while_generation_job_is_queued_or_running(self):
        from django.conf import settings
        from .models import Project
        project=Project.objects.create(owner=self.a,name="В работе",prompt="Тест",engine="cinematic",
            generation_status="queued",generation_stage="queued")
        pending=Path(settings.STUDIO_JOB_ROOT)/"pending"
        pending.mkdir(parents=True,exist_ok=True)
        job=pending/f"{project.id}.json"
        job.write_text(json.dumps({"project_id":str(project.id)}),encoding="utf-8")
        response=self.client.delete(f"/api/studio/projects/{project.id}/")
        self.assertEqual(response.status_code,409)
        self.assertTrue(Project.objects.filter(pk=project.id).exists())
        self.assertTrue(job.is_file())

    def test_delete_project_is_blocked_while_block_edit_is_running(self):
        from django.conf import settings
        from .models import Project, BlockEdit
        project=Project.objects.create(owner=self.a,name="С правкой",prompt="Тест",engine="cinematic",
            generation_status="complete",run_directory="base-run")
        edit=BlockEdit.objects.create(project=project,block="home",instruction="Правка",
            base_run="base-run",decision="pending")
        running=Path(settings.STUDIO_JOB_ROOT)/"running"
        running.mkdir(parents=True,exist_ok=True)
        job=running/f"{edit.id}.json"
        job.write_text(json.dumps({"project_id":str(edit.id)}),encoding="utf-8")
        response=self.client.delete(f"/api/studio/projects/{project.id}/")
        self.assertEqual(response.status_code,409)
        self.assertTrue(Project.objects.filter(pk=project.id).exists())
        self.assertTrue(job.is_file())

    def test_delete_project_is_owner_scoped(self):
        from .models import Project
        project=Project.objects.create(owner=self.a,name="Private",prompt="Тест")
        self.client.force_authenticate(self.b)
        response=self.client.delete(f"/api/studio/projects/{project.id}/")
        self.assertEqual(response.status_code,404)
        self.assertTrue(Project.objects.filter(pk=project.id).exists())
