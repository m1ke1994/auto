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
   self.assertEqual(json.loads((root/"public"/"tn-navigation-contract.json").read_text())["version"],1)
   normalize_source(root);second=main.read_text(encoding="utf-8")
   self.assertEqual(second.count(IMPORT),1);self.assertEqual(second.count(CALL),1);self.assertEqual(first,second)
 def test_rejects_missing_entry_without_partial_output(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/"src").mkdir()
   with self.assertRaises(ValueError):normalize_source(root)
   self.assertFalse((root/"src"/"tn-navigation.js").exists())
if __name__=="__main__":unittest.main()
