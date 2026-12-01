"""Add trusted mobile navigation to extracted source without an AI request."""
import json,re,shutil,sys
from pathlib import Path
IMPORT="import {installMobileNavigation} from './tn-navigation.js';"
CALL="installMobileNavigation();"
CONTRACT={"version":1,"controller":"trusted-mobile-navigation-v1"}
def normalize_source(source_root):
 root=Path(source_root).resolve(strict=True);runtime=Path(__file__).with_name("tn-navigation.js");target=root/"src"/"tn-navigation.js";public=root/"public"
 entries=[root/"src"/"main.js"]
 page_entry=root/"src"/"tn-page-main.js"
 if page_entry.is_file() and not page_entry.is_symlink(): entries.append(page_entry)
 main=entries[0]
 if not main.is_file() or main.is_symlink():raise ValueError("Generated source is missing a safe src/main.js entry.")
 if not runtime.is_file() or target.is_symlink() or public.is_symlink():raise ValueError("Trusted mobile-navigation runtime is unavailable or unsafe.")
 for entry in entries:
  source=entry.read_text(encoding="utf-8-sig")
  if IMPORT not in source:source=IMPORT+"\n"+source
  if not re.search(r"(?m)^\s*installMobileNavigation\s*\(\s*\)\s*;?\s*$",source):source=source.rstrip()+"\n"+CALL+"\n"
  entry.write_text(source,encoding="utf-8",newline="\n")
 shutil.copyfile(runtime,target);public.mkdir(parents=True,exist_ok=True)
 (public/"tn-navigation-contract.json").write_text(json.dumps(CONTRACT,separators=(",",":"))+"\n",encoding="utf-8")
 return root
def main():
 if len(sys.argv)!=2:print("Usage: navigation_runtime.py SOURCE_DIRECTORY",file=sys.stderr);return 2
 try:root=normalize_source(sys.argv[1])
 except (OSError,ValueError) as exc:print("STUDIO_NAVIGATION_NORMALIZATION_FAILED: "+type(exc).__name__,flush=True);return 2
 print("STUDIO_NAVIGATION_RUNTIME_READY: "+str(root),flush=True);return 0
if __name__=="__main__":raise SystemExit(main())
