import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
import zipfile
from PIL import Image
from media import MediaLibrary, allowed_url, MAX_PHOTOS
from site_store import SiteStore

def response(data):
    r=MagicMock()
    r.__enter__.return_value=r
    r.status_code=200
    r.iter_content.return_value=[data]
    return r

class MediaTests(unittest.TestCase):
    def test_urls(self):
        self.assertTrue(allowed_url("https://images.pexels.com/photos/1/test.jpg",{"images.pexels.com"}))
        for url in ("http://images.pexels.com/x","https://images.pexels.com.evil.test/x","https://images.pexels.com@evil.test/x","https://127.0.0.1/x"):
            self.assertFalse(allowed_url(url,{"images.pexels.com"}))
    @patch("media.requests.get")
    def test_photo_export(self,get):
        photo={"id":123,"url":"https://www.pexels.com/photo/example-123/","photographer":"A & B",
               "alt":"Forest","width":40,"height":20,"src":{"large2x":"https://images.pexels.com/photos/123/x.jpg"}}
        img=io.BytesIO()
        Image.new("RGB",(40,20),"green").save(img,"JPEG")
        get.side_effect=[response(json.dumps({"photos":[photo]}).encode()),response(img.getvalue())]
        library=MediaLibrary("secret-test")
        candidates=library.search("misty forest")
        self.assertEqual(candidates[0]["id"],123)
        self.assertNotIn("download",candidates[0])
        asset=library.save(123)
        self.assertEqual(asset["path"],"src/media/pexels-123.webp")
        self.assertNotIn("headers",get.call_args.kwargs)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        store=SiteStore(library)
        store.write("src/App.vue","<template><main>Site</main></template>")
        store.write("src/style.css","main { color: red; }")
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"site.zip"
            store.export(path,"deepseek-v4-pro")
            with zipfile.ZipFile(path) as z:
                self.assertIn(asset["path"],z.namelist())
                self.assertIn("A &amp; B",z.read("index.html").decode())
                self.assertIn('class="tn-photo-credits"',z.read("index.html").decode())
                self.assertIn("Photography credits",z.read("index.html").decode())
                self.assertIn("flex-wrap:wrap",z.read("index.html").decode())
                self.assertIn("MEDIA_CREDITS.json",z.namelist())
                self.assertNotIn(b"secret-test",b"".join(z.read(n) for n in z.namelist()))
    @patch("media.requests.get")
    def test_replace_keeps_photo_limit_and_credits(self,get):
        img=io.BytesIO()
        Image.new("RGB",(40,20),"tan").save(img,"JPEG")
        get.return_value=response(img.getvalue())
        library=MediaLibrary("secret-test")
        for i in range(MAX_PHOTOS):
            path=f"src/media/pexels-{100+i}.webp"
            library.assets[path]=b"old"
            library.credits[path]={"path":path,"id":100+i,"photographer":"Old","url":"https://www.pexels.com/photo/old/"}
        library.downloads=MAX_PHOTOS
        library.candidates[456]={"id":456,"photographer":"New Artist","alt":"Warm salon portrait",
                                 "url":"https://www.pexels.com/photo/example-456/",
                                 "download":"https://images.pexels.com/photos/456/x.jpg",
                                 "width":40,"height":20}
        self.assertEqual(MAX_PHOTOS,12)
        with self.assertRaisesRegex(ValueError, "Photo download limit reached"):
            library.save(456)
        replaced=library.replace("src/media/pexels-100.webp",456)
        self.assertEqual(replaced["id"],456)
        self.assertEqual(len(library.assets),MAX_PHOTOS)
        self.assertEqual(library.downloads,MAX_PHOTOS)
        self.assertNotIn("src/media/pexels-100.webp",library.assets)
        self.assertIn("src/media/pexels-456.webp",library.assets)
        self.assertEqual(library.credits["src/media/pexels-456.webp"]["photographer"],"New Artist")

    def test_disabled_and_unknown(self):
        lib=MediaLibrary("")
        with self.assertRaises(ValueError):
            lib.search("forest")
        with self.assertRaises(ValueError):
            lib.save(123)


    def test_prefetch_deduplicates_and_prefers_automotive_photos(self):
        from media import prepare_editorial_photos, referenced_photos
        lib=MediaLibrary("test")
        calls=[]
        def search(query):
            calls.append(query)
            offset=100*len(calls)
            return [{"id":1,"alt":"A flower","width":1200}]+[
                {"id":offset+i,"alt":"Sports car exterior","width":1200}
                for i in range(1,5)]
        def save(pid):
            path=f"src/media/pexels-{pid}.webp"
            lib.credits[path]={"id":pid,"path":path}
            return lib.credits[path]
        with patch.object(lib,"search",side_effect=search),patch.object(lib,"save",side_effect=save):
            photos=prepare_editorial_photos(lib,"isolated realistic sports car concept coupe")
        self.assertEqual(len(photos),9)
        self.assertEqual(len(calls),3)
        self.assertNotIn("src/media/pexels-1.webp",lib.credits)
        files={"src/App.vue":"import photo from './media/pexels-101.webp'; import other from './media/pexels-201.webp'"}
        self.assertEqual(referenced_photos(lib.credits,files),{"src/media/pexels-101.webp","src/media/pexels-201.webp"})

    def test_photo_prefetch_failure_is_bounded_and_nonfatal(self):
        from media import prepare_editorial_photos
        lib=MediaLibrary("test")
        with patch.object(lib,"search",side_effect=ValueError("provider unavailable")) as search:
            self.assertEqual(prepare_editorial_photos(lib,"sports car"),[])
            self.assertEqual(search.call_count,3)
        self.assertEqual(prepare_editorial_photos(MediaLibrary(""),"sports car"),[])

    def test_photo_source_contract_reports_missing_imports(self):
        lib=MediaLibrary("test")
        lib.credits={"src/media/pexels-123.webp":{"id":123},"src/media/pexels-456.webp":{"id":456}}
        store=SiteStore(lib)
        store.photo_minimum=2
        store.files={"src/App.vue":"<template><main>Site</main></template>","src/style.css":"body{color:red}"}
        self.assertTrue(any("Photographic coverage:" in x for x in store.source_issues("standard")))
        store.files["src/App.vue"]+="\n<script setup>import a from './media/pexels-123.webp';import b from './media/pexels-456.webp'</script>"
        self.assertFalse(any("Photographic coverage:" in x for x in store.source_issues("standard")))
