import json,tempfile,unittest
from pathlib import Path
from navigation_runtime import CALL,IMPORT,normalize_source
class NavigationRuntimeTests(unittest.TestCase):
 def test_normalizes_legacy_source_and_is_idempotent(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/"src").mkdir();(root/"public").mkdir();main=root/"src"/"main.js"
   main.write_text("import {createApp} from 'vue';\ncreateApp({}).mount('#app');\n",encoding="utf-8")
   (root/"index.html").write_text("<html></html>",encoding="utf-8")
   normalize_source(root);first=main.read_text(encoding="utf-8")
   self.assertEqual(first.count(IMPORT),1);self.assertEqual(first.count(CALL),1)
   self.assertTrue((root/"src"/"tn-navigation.js").is_file())
   self.assertEqual(json.loads((root/"public"/"tn-navigation-contract.json").read_text()),{"version":1,"controller":"trusted-mobile-navigation-v2"})
   normalize_source(root);second=main.read_text(encoding="utf-8")
   self.assertEqual(second.count(IMPORT),1);self.assertEqual(second.count(CALL),1);self.assertEqual(first,second)
 def test_rejects_missing_entry_without_partial_output(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/"src").mkdir()
   with self.assertRaises(ValueError):normalize_source(root)
   self.assertFalse((root/"src"/"tn-navigation.js").exists())
 def test_normalizes_multipage_entry_too(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/"src").mkdir();(root/"public").mkdir()
   (root/"src"/"main.js").write_text("createApp({}).mount('#app');\n",encoding="utf-8")
   page=root/"src"/"tn-page-main.js"
   page.write_text("createApp({}).mount('#app');\n",encoding="utf-8")
   normalize_source(root)
   result=page.read_text(encoding="utf-8")
   self.assertEqual(result.count(IMPORT),1)
   self.assertEqual(result.count(CALL),1)

 def test_repairs_extracted_commercial_source_and_preserves_legacy_heading(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/"src").mkdir();(root/"public").mkdir()
   (root/"src/main.js").write_text("createApp({}).mount('#app');",encoding="utf-8")
   app=root/"src/App.vue"
   app.write_text('<template><section data-tn-section="reviews"><p class="kicker" data-tn-motion data-tn-motion="rule">Отзывы</p></section></template>',encoding="utf-8")
   normalize_source(root)
   self.assertIn('<p class="kicker" data-tn-motion="rule">',app.read_text(encoding="utf-8"))
   (root/"public/tn-commercial-contract.json").write_text('{"version":1}',encoding="utf-8")
   normalize_source(root)
   self.assertIn('<h2 class="kicker" data-tn-motion="rule">Отзывы</h2>',app.read_text(encoding="utf-8"))
   self.assertIn('max-width:1366px',(root/"src/tn-navigation.js").read_text(encoding="utf-8"))
if __name__=="__main__":unittest.main()
