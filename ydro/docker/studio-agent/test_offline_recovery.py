import json
import tempfile
import unittest
from pathlib import Path
import zipfile
from offline_recovery import recover_checkpoint, refresh_runtime, RUNTIME_FILES
from block_edit import read_archive
from site_store import SiteStore
from test_site_pages import fixture


class OfflineRecoveryTests(unittest.TestCase):
    def test_partial_checkpoint_is_never_promoted(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            store=SiteStore()
            store.set_plan("A clear editorial layout for the original site, with an accessible menu, consistent typography and readable content on mobile.")
            store.write("src/style.css","body{color:red}")
            source=root/"checkpoint.zip"
            self.assertTrue(store.checkpoint(source,"fixture","standard"))
            original=source.read_bytes()
            with self.assertRaises(ValueError):
                recover_checkpoint(source,root/"out.zip","standard")
            self.assertFalse((root/"out.zip").exists())
            self.assertEqual(source.read_bytes(),original)

    def test_complete_checkpoint_recovers_pages_without_ai(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            store=fixture()
            store.set_plan("A clear editorial layout for the original school site, with an accessible menu, consistent typography and readable content on mobile.")
            source=root/"checkpoint.zip"
            self.assertTrue(store.checkpoint(source,"fixture","standard"))
            original=source.read_bytes()
            recover_checkpoint(source,root/"out.zip","standard")
            files=read_archive(root/"out.zip")
            self.assertIn("teachers.html",files)
            self.assertIn("pricing.html",files)
            self.assertEqual(json.loads(files["PAGES.json"]),store.pages)
            self.assertEqual(json.loads(files["tracknode-agent.json"])["review_origin"],"automated_structural")
            self.assertEqual(source.read_bytes(),original)

    def test_camera_refresh_preserves_every_other_file_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source.zip"
            output=root/"out.zip"
            fixture().export(source,"fixture")
            files=read_archive(source)
            meta=json.loads(files["tracknode-agent.json"])
            meta["profile"]="cinema"
            files["tracknode-agent.json"]=json.dumps(meta).encode()
            with zipfile.ZipFile(source,"w") as z:
                for name,data in files.items():
                    z.writestr(name,data)
            original=source.read_bytes()
            refresh_runtime(source,output,"cinema")
            result=read_archive(output)
            self.assertEqual(set(result),set(files))
            for name in files:
                if name not in RUNTIME_FILES:
                    self.assertEqual(result[name],files[name],name)
                else:
                    self.assertEqual(result[name],Path(__file__).with_name(RUNTIME_FILES[name]).read_bytes())
            with self.assertRaises(FileExistsError):
                refresh_runtime(source,output,"cinema")
            self.assertEqual(source.read_bytes(),original)

    def test_camera_refresh_refuses_wrong_profile(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source.zip"
            fixture().export(source,"fixture")
            with self.assertRaises(ValueError):
                refresh_runtime(source,root/"out.zip","standard")
            self.assertFalse((root/"out.zip").exists())

    def test_hero_recovery_recompiles_film_preserving_other_source_and_assets(self):
        from offline_recovery import refresh_hero
        from block_edit import apply_hero_film
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source.zip"
            output=root/"out.zip"
            home='<section id="home" data-tn-section="home"><div class="hero-stage"><CinemaModel model-path="tn-models/car/model.gltf" label="Sports car" /></div><div class="hero-content"><h1>Engineering</h1></div></section>'
            contacts='<section id="contacts" data-tn-section="contacts"><h2>Contact</h2></section>'
            files={"src/App.vue":("<template>"+home+contacts+"</template>").encode(),"src/style.css":b"body{color:red}","tracknode-agent.json":b'{"engine":"openhands-sdk","profile":"cinema"}',"public/photo.webp":b"unchanged"}
            compiled=apply_hero_film(files)
            compiled["src/components/SceneCarousel.vue"]=b"old trusted carousel"
            compiled["src/components/SceneStory.vue"]=b"old trusted story"
            with zipfile.ZipFile(source,"w") as z:
                for name,data in compiled.items():
                    z.writestr(name,data)
            original=source.read_bytes()
            refresh_hero(source,output,"cinema")
            result=read_archive(output)
            self.assertIn(contacts.encode(),result["src/App.vue"])
            self.assertIn(b'href="#contacts"',result["src/App.vue"])
            self.assertEqual(result["public/photo.webp"],b"unchanged")
            from offline_recovery import SCENE_RUNTIME_FILES
            for name,local in SCENE_RUNTIME_FILES.items():
                self.assertEqual(result[name],Path(__file__).with_name(local).read_bytes())
            self.assertEqual(source.read_bytes(),original)
            with self.assertRaises(FileExistsError):
                refresh_hero(source,output,"cinema")

    def test_fast_hero_refresh_repairs_stale_trusted_runtime_once(self):
        from offline_recovery import fast_hero_refresh, write_archive
        from block_edit import apply_hero_film
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            home='<section id="home" data-tn-section="home"><div class="hero-stage"><CinemaModel model-path="tn-models/watch/model.gltf" label="Wristwatch" /></div><div class="hero-content"><h1>AUREL</h1></div></section>'
            contact='<section id="contacts" data-tn-section="contacts"><h2>Contact</h2></section>'
            files=apply_hero_film({"src/App.vue":("<template>"+home+contact+"</template>").encode(),"src/style.css":b"body{color:red}","tracknode-agent.json":b'{"engine":"openhands-sdk","profile":"cinema"}',"public/photo.webp":b"original"})
            files["src/components/CinemaModel.vue"]=b"old runtime"
            write_archive(files,root/"source.zip")
            original=(root/"source.zip").read_bytes()
            self.assertTrue(fast_hero_refresh(root/"source.zip",root/"fixed.zip","cinema"))
            self.assertEqual(read_archive(root/"fixed.zip")["public/photo.webp"],b"original")
            self.assertFalse(fast_hero_refresh(root/"fixed.zip",root/"noop.zip","cinema"))
            self.assertFalse((root/"noop.zip").exists())
            self.assertEqual((root/"source.zip").read_bytes(),original)
