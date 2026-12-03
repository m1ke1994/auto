import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from models3d import ModelLibrary
from sketchfab_models import SketchfabLibrary, unpack_model, license_info
from site_store import SiteStore
from asset_quality import rank_asset

def archive_bytes(uri="mesh.bin", extra=None, extensions=None):
    scene={"asset":{"version":"2.0"},"meshes":[{}],"buffers":[{"uri":uri,"byteLength":4}]}
    if extensions is not None:
        scene["extensionsUsed"]=extensions
        scene["extensionsRequired"]=extensions
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as archive:
        archive.writestr("scene.gltf",json.dumps(scene))
        archive.writestr("mesh.bin",b"mesh")
        if extra:
            archive.writestr(extra,b"bad")
    return buf.getvalue()

class SketchfabImportTests(unittest.TestCase):
    def test_realistic_ranking(self):
        self.assertIsNone(rank_asset({"name":"Low-poly toy car"},"sports car",25000))
        self.assertIsNone(rank_asset({"name":"Car"},"car",100))
        self.assertIsNone(rank_asset({"name":"Chair"},"car",30000))
        self.assertIsNone(rank_asset({"name":"car racer driver, T pose","description":"realistic sports car PBR"},"realistic sports car",19677))
        self.assertIsNone(rank_asset({"name":"Car steering wheel","description":"sports car realistic"},"car",20000))
        self.assertIsNotNone(rank_asset({"name":"Car steering wheel realistic"},"car steering wheel",20000))
        self.assertIsNotNone(rank_asset({"name":"Rigged Metallic Red Sports Car"},"sports car",77108))
        detailed=rank_asset({"name":"Photorealistic sports car PBR","isPBR":True,"isTextured":True},"sports car",42000)
        plain=rank_asset({"name":"Sports car"},"sports car",5000)
        self.assertGreater(detailed["metadata_score"],plain["metadata_score"])
        self.assertFalse(detailed["visual_verified"])
        self.assertIsNotNone(rank_asset({"name":"Toy car"},"car",500,"stylized"))

    @patch("sketchfab_models.api")
    def test_search_ranks_realistic_over_toy(self,api):
        toy={"uid":"a"*32,"name":"Toy car","faceCount":20000}
        car={"uid":"b"*32,"name":"Realistic sports car PBR","faceCount":40000}
        api.side_effect=[{"results":[toy,car]},
                         {**car,"isDownloadable":True,"user":{"username":"Artist"},
                          "license":{"url":"https://creativecommons.org/licenses/by/4.0/"}}]
        result=SketchfabLibrary("fake",ModelLibrary()).search("car")
        self.assertEqual([x["id"] for x in result],["b"*32])
        self.assertEqual(api.call_count,2)
    def test_unsafe_paths(self):
        for raw in [archive_bytes("../mesh.bin"),archive_bytes("https://other.test/mesh.bin"),archive_bytes(extra="../bad.bin")]:
            with self.assertRaises(ValueError):
                unpack_model(raw,"public/test/",10000)
        with self.assertRaises(ValueError):
            unpack_model(archive_bytes(),"public/test/",4)
    def test_license(self):
        self.assertIsNone(license_info({"license":{"slug":"by-nc","url":"https://creativecommons.org/licenses/by-nc/4.0/"}}))
        self.assertEqual(license_info({"license":{"url":"http://creativecommons.org/licenses/by/4.0/"}})[0],"CC BY 4.0")
    @patch("sketchfab_models.request_bytes",return_value=archive_bytes())
    @patch("sketchfab_models.api")
    def test_export(self,api,download):
        uid="a"*32
        detail={"name":"Chair","faceCount":30,"isDownloadable":True,"user":{"username":"Artist"},
                "license":{"url":"https://creativecommons.org/licenses/by/4.0/"}}
        api.side_effect=[{"results":[{"uid":uid,"faceCount":30,"name":"Chair"}]},detail,detail,
                         {"gltf":{"url":"https://sketchfab-prod-media.s3.amazonaws.com/archives/a"}}]
        models=ModelLibrary()
        library=SketchfabLibrary("fake-test-token",models)
        self.assertEqual(library.search("chair")[0]["id"],uid)
        item=library.save(uid)
        self.assertEqual(models.downloads,1)
        self.assertNotIn("headers",download.call_args.kwargs)
        store=SiteStore(models=models)
        store.write("src/App.vue","<template><main>Test</main></template>")
        store.write("src/style.css","main { color: red; }")
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"site.zip"
            store.export(target,"test")
            with zipfile.ZipFile(target) as z:
                self.assertIn("public/"+item["path"],z.namelist())
                html=z.read("index.html").decode()
                self.assertIn("Artist",html)
                self.assertIn("Sketchfab",html)
                self.assertIn("CC BY 4.0",html)
                self.assertNotIn("fake-test-token",z.read("MODEL_CREDITS.json").decode())

    @patch("sketchfab_models.api")
    def test_preflight_can_expand_search_and_cache_details(self,api):
        uid="a"*32
        item={"uid":uid,"name":"Mechanical wristwatch","faceCount":20000}
        detail={**item,"isDownloadable":True,"user":{"username":"Artist"},
                "license":{"url":"https://creativecommons.org/licenses/by/4.0/"}}
        def response(path,token,params=None):
            return {"results":[item]} if path=="/search" else detail
        api.side_effect=response
        library=SketchfabLibrary("test",ModelLibrary())
        library.max_searches=6
        for _ in range(6):
            self.assertEqual(library.search("wristwatch")[0]["id"],uid)
        self.assertEqual(api.call_count,7)
        with self.assertRaises(ValueError):
            library.search("watch")
        self.assertEqual(library.max_download_attempts,2)

    def test_supported_material_extensions_import_and_decoder_names_reported(self):
        for extension in ("KHR_materials_iridescence","KHR_materials_anisotropy","KHR_materials_dispersion","EXT_texture_webp"):
            with self.subTest(extension=extension):
                data=unpack_model(archive_bytes(extensions=[extension]),"public/test/",10000)
                self.assertIn("public/test/model.gltf",data)
        for extension in ("KHR_draco_mesh_compression","KHR_texture_basisu","EXT_meshopt_compression","KHR_materials_pbrSpecularGlossiness"):
            with self.subTest(extension=extension), self.assertRaisesRegex(ValueError,extension):
                unpack_model(archive_bytes(extensions=[extension]),"public/test/",10000)
        with self.assertRaisesRegex(ValueError,"Invalid glTF extension list"):
            unpack_model(archive_bytes(extensions=["https://example.test/secret?token=hidden"]),"public/test/",10000)
