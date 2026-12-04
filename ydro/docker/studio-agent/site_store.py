"""All tool-controlled files live in memory; no user-supplied filesystem paths."""
import json
import os
import re
import zipfile
from pathlib import Path
from html import escape, unescape
from urllib.parse import urlsplit
from quality import quality_issues, scene_component_locations, literal_attribute, duplicate_attribute_issues, repair_template, missing_section_heading_issues
from section_catalog import commercial_sections, locked_sections
from storyboard import validate_storyboard
from site_pages import validate_pages, page_issues, add_entries, TRUSTED_FILES
from layout_guard import normalize_bundle, CSS_PATH
from tailwind_runtime import enable_tailwind, validate_generated_css, RESERVED_FILES as TAILWIND_RESERVED

ALLOWED = re.compile(r"src/(?:[A-Za-z0-9_-]+/){0,3}[A-Za-z0-9_-]+\.(?:vue|js|ts|css|svg)")
MAX_FILE = 64_000
MAX_TOTAL = 300_000
MAX_FILES = 30
DEPENDENCIES = {"vue":"3.5.34", "three":"0.180.0", "gsap":"3.13.0", "lenis":"1.3.20"}
REQUIRED = {"src/App.vue", "src/style.css"}
SCENE_ALLOWED_SECTIONS = ("about", "services", "benefits", "portfolio")
RESERVED = {CSS_PATH, "src/tn-contacts.js", "src/main.js", "src/main.ts", "src/landing-progress.js", "src/tn-navigation.js", "src/tn-motion-failsafe.js", "src/components/CinemaModel.vue", "src/cinematic-motion.js", "src/components/SceneCarousel.vue", "src/components/SceneStory.vue", "src/components/HeroObjectStage.vue", "src/components/AboutMetrics.vue"} | TRUSTED_FILES | TAILWIND_RESERVED

class SiteStore:
    def __init__(self, media=None, models=None):
        self.files = {}
        self.media = media
        self.models = models
        self.profile = None
        self.design_brief = ""
        self.self_review = ""
        self.review_origin = None
        self.scene_required = False
        self.storyboard = None
        self.locale = "ru-RU"
        self.explicit_semantic_sections = False
        self.commercial_contract = False
        self.hero_preset = None
        self.contacts = {}
        self.pages = []
        self.required_model = False
        self.hero_only_model = False
        self.photo_minimum = 0
        self.tailwind_enabled = False

    def set_pages(self, raw):
        self.pages = validate_pages(raw)
        self.self_review = ""

    def page_issues(self):
        return page_issues(self.files, self.pages)

    def set_contacts(self, raw):
        limits={"phone":32,"email":180,"address":250,"telegram":250,"vk":250,"whatsapp":250,"website":250,"yandex_map":1000}
        if not isinstance(raw,dict) or set(raw)-set(limits):
            raise ValueError("Invalid contact data")
        out={}
        for key,value in raw.items():
            if not isinstance(value,str) or len(value)>limits[key] or any(ord(c)<32 or ord(c)==127 for c in value):
                raise ValueError("Invalid contact value")
            value=value.strip()
            if not value:
                continue
            if key=="phone" and (not re.fullmatch(r"\+?[0-9 ()-]{5,32}",value) or not 5<=sum(c.isdigit() for c in value)<=15):
                raise ValueError("Invalid contact phone")
            if key=="email" and not re.fullmatch(r"[^\s@<>\x22\x27:;,?&#%]+@[^\s@<>\x22\x27:;,?&#%]+\.[^\s@<>\x22\x27:;,?&#%]+",value):
                raise ValueError("Invalid contact email")
            if key in ("telegram","vk","whatsapp","website"):
                u=urlsplit(value)
                if u.scheme not in ("http","https") or not u.hostname or u.username or u.password or "\\" in value or any(c.isspace() for c in value):
                    raise ValueError("Invalid public contact URL")
            if key=="yandex_map":
                u=urlsplit(value)
                if not (u.scheme=="https" and u.netloc in ("api-maps.yandex.ru","yandex.ru") and ((u.netloc=="api-maps.yandex.ru" and re.fullmatch(r"/frame/v1/-/[A-Za-z0-9_-]+/?",u.path)) or (u.netloc=="yandex.ru" and u.path=="/map-widget/v1/")) and not u.fragment and not any(c.isspace() or c in "\\<>\"'" for c in value)):
                    raise ValueError("Invalid Yandex Maps widget URL")
            out[key]=value
        if out.get("yandex_map") and not out.get("address"):
            raise ValueError("Yandex Maps requires a public address")
        self.contacts=out

    def set_plan(self, content):
        if not 80 <= len(content.strip()) <= 8000:
            raise ValueError("Art direction plan must contain 80-8000 characters.")
        self.design_brief = content.strip()
        self.self_review = ""

    def set_storyboard(self, content):
        raw = json.loads(content) if isinstance(content,str) else content
        candidate=validate_storyboard(content)
        if self.commercial_contract:
            if "semantic_sections" not in raw:
                raise ValueError("Provide explicit semantic_sections including the commercial core.")
            previous=self.storyboard["semantic_sections"] if self.storyboard else None
            candidate["semantic_sections"]=locked_sections(previous,candidate["semantic_sections"])
        self.explicit_semantic_sections = isinstance(raw,dict) and "semantic_sections" in raw
        self.storyboard=candidate
        self.locale=self.storyboard.get("locale","ru-RU")
        self.self_review=""

    def scene_issues(self):
        issues=[]
        if self.hero_preset:
            app=self.files.get("src/App.vue","")
            home=re.search(r'<section\b[^>]*\bid\s*=\s*["\']home["\'][^>]*>(.*?)</section>',app,re.S)
            tag=re.search(r'<HeroObjectStage\b[^>]*>',home.group(1)) if home else None
            imported=re.search(r'import\s+HeroObjectStage\s+from\s*["\']\./components/HeroObjectStage\.vue["\']',app)
            if not imported or not tag or not re.search(r'\bpreset\s*=\s*["\']'+re.escape(self.hero_preset)+r'["\']',tag.group(0)) or len(re.findall(r'<HeroObjectStage\b',app))!=1:
                issues.append("Render one trusted HeroObjectStage with literal preset="+self.hero_preset+" inside home in App.vue.")
        if not self.scene_required:
            return issues
        if not self.storyboard:
            issues.append("Save a valid storyboard before source generation.")
        elif self.explicit_semantic_sections:
            from section_catalog import normalize_sections
            planned=normalize_sections(self.storyboard.get("semantic_sections"),topic=self.storyboard.get("concept",""))
            source_sections=set(re.findall(r'<section\b[^>]*\bid=["\']([a-z][a-z0-9-]{0,47})["\'][^>]*\bdata-tn-section=["\']\1["\']',"\n".join(self.files.values())))
            missing=[name for name in planned if name not in source_sections]
            if missing: issues.append("Missing planned semantic sections: "+", ".join(missing))
        source="\n".join(v for p,v in self.files.items() if p.endswith(".vue"))
        if self.locale == "ru-RU":
            visible=re.sub(r"<[^>]+>|\{\{.*?\}\}"," ",source)
            cyrillic=len(re.findall(r"[А-Яа-яЁё]",visible))
            foreign=len(re.findall(r"\b(?:la|le|les|une|dans|avec|l'art|parfum|lumière|maison|de|du|des)\b",visible,re.I))
            if cyrillic < 20 and foreign >= 3:
                issues.append("Site copy does not match locale ru-RU; translate visible content before export.")
        allowed=set(SCENE_ALLOWED_SECTIONS)|set((self.storyboard or {}).get("semantic_sections") or ())
        allowed-={"home","contacts"}
        locations=scene_component_locations(self.files,{"SceneCarousel","SceneStory"},allowed)
        for name in ("SceneCarousel","SceneStory"):
            if not re.search(r"<"+name+r"\b",source) or not re.search(r"import\s+"+name+r"\s+from\s+['\"][^'\"]*/"+name+r"\.vue['\"]",source):
                issues.append("Import and render trusted "+name+" in a middle chapter.")
            elif not any(row["component"]==name and row["valid"] for row in locations):
                issues.append(name+" must be rendered inside a themed data-tn-section/data-tn-scene container.")
        return issues

    def model_issues(self):
        if not self.models:
            return ["Required 3D model was not imported."] if self.required_model else []
        source="\n".join(self.files.values())
        refs=set(re.findall(r"tn-models/[A-Za-z0-9_-]+/model\.gltf",source))
        paths={c["path"] for c in self.models.credits.values()}
        issues=[]
        if self.required_model and not paths:
            issues.append("Required 3D model was not imported.")
        if self.required_model and not re.search(r"<CinemaModel\b",source):
            issues.append("Required 3D model must be rendered by CinemaModel, not a photographic fallback.")
        if refs-paths:
            issues.append("Remove stale model references: "+", ".join(sorted(refs-paths)))
        if paths-refs:
            issues.append("Unused imported models: "+", ".join(sorted(paths-refs)))
        if paths and not re.search(r"<CinemaModel\b",source):
            issues.append("Use the trusted CinemaModel component.")
        if len(paths)>2:
            issues.append("At most two imported models per project.")
        if self.hero_only_model:
            locations=scene_component_locations(self.files,{"CinemaModel"},{"home"},semantic_only=True)
            if len(paths)!=1 or len(locations)!=1 or not locations[0]["valid"]:
                issues.append("Hero-only model contract: render exactly one CinemaModel inside the home section; replace every other model use (including SceneStory visual slots) with chapter-specific local photographs or original illustrations. Keep the approved hero asset.")
        return issues

    def remove_model(self,key):
        if not self.models or key not in self.models.credits:
            raise ValueError("Choose an exact key from model_inventory.")
        if len(self.models.rejected)>=12:
            raise ValueError("Rejected model history limit.")
        prefix="public/tn-models/"+key+"/"
        self.models.assets={p:b for p,b in self.models.assets.items() if not p.startswith(prefix)}
        del self.models.credits[key]
        self.models.rejected.add(key)
        self.self_review=""

    def commercial_issues(self):
        if not self.commercial_contract:
            return []
        planned=commercial_sections((self.storyboard or {}).get("semantic_sections"))
        source="\n".join(v for p,v in self.files.items() if p.endswith(".vue") and not p.startswith("src/pages/"))
        tags=re.findall(r"<section\b[^>]*>",source)
        issues=[]
        for key in planned:
            matches=[tag for tag in tags if literal_attribute(tag,"id",key) and literal_attribute(tag,"data-tn-section",key)]
            if len(matches)!=1:
                issues.append("Commercial section "+key+" must have exactly one literal id and matching data-tn-section (found "+str(len(matches))+").")
        issues.extend(missing_section_heading_issues(self.files,planned))
        locations=scene_component_locations(self.files,{"SceneCarousel"},{"gallery"},semantic_only=True)
        if not any(row["valid"] for row in locations):
            issues.append("Render trusted SceneCarousel inside the mandatory gallery section.")
        return issues

    def source_issues(self, profile=None):
        """One source contract for the agent, review and final export.

        Compile a disposable copy before checking the generated film. The
        actual files and approved assets are never mutated by a quality probe.
        """
        profile=profile or self.profile or "premium"
        files=self.files
        caption_count=None
        compiler_issues=duplicate_attribute_issues(self.files)
        if profile=="cinema" and self.models and self.models.credits:
            from block_edit import apply_hero_film, primary_hero_film, BlockEditError, FilmMarkup, find_block
            from storyboard import validate_hero_options
            vue={k:v for k,v in files.items() if k.endswith(".vue")}
            if primary_hero_film(vue):
                try:
                    options=validate_hero_options((self.storyboard or {}).get("hero",{}))
                    # Explicit copy is authoritative; otherwise use five
                    # distinct storyboard captions, not arbitrary headings.
                    captions=options.get("captions")
                    if captions is None and self.scene_required:
                        captions=[c["caption"] for c in (self.storyboard or {}).get("chapters",[])]
                        if len(captions)!=5:
                            raise BlockEditError("Provide five storyboard captions for the primary Hero.")
                        try:
                            captions=validate_hero_options({"captions":captions})["captions"]
                        except ValueError:
                            raise BlockEditError("Provide five distinct storyboard captions (2–145 characters each) or explicit storyboard.hero.captions.") from None
                    if captions is not None:
                        options["captions"]=captions
                    if "src/style.css" not in files:
                        raise BlockEditError("Add src/style.css before compiling the primary Hero.")
                    probe={k:v.encode("utf-8") for k,v in files.items()}
                    probe["STORYBOARD.json"]=json.dumps(self.storyboard or {}).encode()
                    probe["tracknode-agent.json"]=b"{}"
                    compiled=apply_hero_film(probe,options)
                    files={k:compiled[k].decode("utf-8") for k in files}
                    name,start,end=find_block({k:v for k,v in files.items() if k.endswith(".vue")},"home")
                    nodes=FilmMarkup(files[name][start:end]).nodes
                    caption_count=len(captions) if captions is not None else sum("data-tn-film-caption" in n["attrs"] for n in nodes)
                except BlockEditError as exc:
                    compiler_issues.append("Hero compiler: "+str(exc))
                except (ValueError,KeyError,IndexError,TypeError):
                    compiler_issues.append("Hero compiler: invalid static layout or storyboard options; use one static home, stage, content layer and model.")
            elif re.search(r"<CinemaModel\b",files.get("src/App.vue","")) and not re.search(r"""model-role\s*=\s*['"]accent['"]""",files.get("src/App.vue","")):
                compiler_issues.append("Hero compiler: the primary model must belong to one unique, non-nested static home section.")
        issues=quality_issues(files,profile,compiled_caption_count=caption_count)+self.model_issues()+self.scene_issues()+self.page_issues()+self.commercial_issues()+compiler_issues
        if self.photo_minimum:
            from media import referenced_photos
            used=referenced_photos(self.media.credits if self.media else {},files)
            if len(used)<self.photo_minimum:
                issues.append(f"Photographic coverage: use at least {self.photo_minimum} distinct prepared local photographs in the actual page; found {len(used)}. List saved assets, import them and bind to SceneStory chapters, SceneCarousel items and editorial sections. Do not substitute repeated SVG outlines.")
        try:
            self.validate()
        except ValueError as exc:
            issues.append(str(exc))
        return list(dict.fromkeys(issues))

    def hero_options_for_export(self):
        options=dict((self.storyboard or {}).get("hero",{}))
        if "captions" not in options and self.scene_required:
            options["captions"]=[c["caption"] for c in (self.storyboard or {}).get("chapters",[])]
        return options

    def set_review(self, content, *, origin="agent"):
        if origin not in ("agent","automated_structural"):
            raise ValueError("Invalid source review origin.")
        self.validate()
        if self.profile:
            issues = self.source_issues(self.profile)
            if issues:
                raise ValueError("Fix before review: " + " | ".join(issues))
        if not 40 <= len(content.strip()) <= 6000:
            raise ValueError("Self review must contain 40-6000 characters.")
        self.self_review = content.strip()
        self.review_origin = origin

    def write(self, path, content):
        if not ALLOWED.fullmatch(path) or path in RESERVED:
            raise ValueError("Path not allowed. Use src/App.vue, src/style.css or src/components/Name.vue.")
        if not content.strip() or len(content.encode("utf-8")) > MAX_FILE:
            raise ValueError("File must be nonempty and at most 64 KB.")
        if self.tailwind_enabled:
            validate_generated_css(path,content)
        if path.endswith('.vue'):
            repaired=repair_template(content,headings=self.commercial_contract)
            if repaired!=content:
                print('STUDIO_LOCAL_SOURCE_REPAIR: '+path,flush=True)
                content=repaired
        candidate = dict(self.files)
        candidate[path] = content
        if len(candidate) > MAX_FILES or sum(len(s.encode("utf-8")) for s in candidate.values()) > MAX_TOTAL:
            raise ValueError("Project exceeds file count or size limit.")
        self.files = candidate
        self.self_review = ""

    def read(self, path):
        if path not in self.files:
            raise ValueError("No such project file.")
        return self.files[path]

    def validate(self):
        missing = REQUIRED - self.files.keys()
        if missing:
            raise ValueError("Missing required files: " + ", ".join(sorted(missing)))
        if "<template" not in self.files["src/App.vue"]:
            raise ValueError("App.vue needs a Vue template.")
        issues=self.page_issues()
        if issues:
            raise ValueError("Page contract: " + " | ".join(issues))

    def checkpoint(self, output, model, profile):
        """Atomically replace a separate, explicitly unapproved recovery archive."""
        if not self.design_brief or not self.files:
            return False
        dest=Path(output)
        temp=dest.with_name(dest.name+".tmp")
        # Fixed paths in a disposable output directory, never tool-controlled.
        if temp.exists():
            temp.unlink()
        try:
            self.export(temp,model,profile,checkpoint=True)
            os.replace(temp,dest)
        finally:
            if temp.exists():
                temp.unlink()
        return True

    def export(self, output, model, profile=None, *, checkpoint=False):
        if not checkpoint:
            self.validate()
        if profile is not None and not checkpoint:
            issues = self.source_issues(profile)
            if issues:
                raise ValueError("Source quality gate: " + " | ".join(issues))
            if self.models and self.models.credits:
                source = "\n".join(self.files.values())
                if not re.search(r"<CinemaModel\b", source):
                    raise ValueError("Imported models must use the trusted CinemaModel component.")
                for credit in self.models.credits.values():
                    if credit["path"] not in source:
                        raise ValueError("Imported model is not referenced by generated source.")
            if not self.design_brief or not self.self_review:
                raise ValueError("Art direction plan and final self-review are required.")
            if not any(p.startswith("src/components/") and p.endswith(".vue") for p in self.files):
                raise ValueError("At least one Vue component is required.")
        # Derive the document title and description from visible page copy.
        # The H1 remains the source of truth; never ship a generic studio tab title.
        app_source = self.files.get("src/App.vue", "")
        h1_match = re.search(r"<h1\b[^>]*>(.*?)</h1>", app_source, re.IGNORECASE | re.DOTALL)
        def visible_text(value):
            value = re.sub(r"<[^>]+>", " ", value)
            value = re.sub(r"\{\{.*?\}\}", " ", value)
            return " ".join(unescape(value).split())
        page_title = visible_text(h1_match.group(1))[:90] if h1_match else "Сайт"
        hero_match = re.search(r'<p\b[^>]*class="[^"]*hero-lede[^"]*"[^>]*>(.*?)</p>', app_source, re.IGNORECASE | re.DOTALL)
        page_description = visible_text(hero_match.group(1))[:200] if hero_match else ""
        if not page_description and h1_match:
            intro = re.match(r"\s*<p\b[^>]*>(.*?)</p>", app_source[h1_match.end():], re.I | re.S)
            if intro and "{{" not in intro.group(1):
                page_description = visible_text(intro.group(1))[:200]
        if self.pages and not checkpoint and len(page_description) < 10:
            raise ValueError("Multipage home needs a descriptive static hero paragraph.")
        description_tag = '<meta name="description" content="' + escape(page_description, quote=True) + '">' if page_description else ""
        # Only trusted code controls the package manifest and Vite entrypoint.
        trusted = {
            "package.json": json.dumps({"name":"tracknode-agent-site","private":True,"version":"0.1.0","type":"module","scripts":{"dev":"vite","build":"vite build"},"dependencies":DEPENDENCIES,"devDependencies":{"vite":"6.4.1","@vitejs/plugin-vue":"5.2.4"}},indent=2),
            "index.html": '<!doctype html><html lang="' + escape(self.locale.split("-")[0]) + '"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>' + escape(page_title) + '</title>' + description_tag + '</head><body><div id="app"></div><script type="module" src="/src/main.js"></script></body></html>',
            "vite.config.js": "import {defineConfig} from 'vite';\nimport vue from '@vitejs/plugin-vue';\nexport default defineConfig({plugins:[vue()],base:'./'});\n",
            "src/main.js": "import {createApp} from 'vue';\nimport App from './App.vue';\nimport './style.css';\nimport {installLandingProgress} from './landing-progress.js';\nimport {installMobileNavigation} from './tn-navigation.js';\nimport {installMotionFailsafe} from './tn-motion-failsafe.js';\ncreateApp(App).mount('#app');\ninstallLandingProgress();\ninstallMobileNavigation();\ninstallMotionFailsafe();\n",
            "src/landing-progress.js": Path(__file__).with_name("landing-progress.js").read_text(encoding="utf-8"),
            "src/tn-navigation.js": Path(__file__).with_name("tn-navigation.js").read_text(encoding="utf-8"),
            "src/tn-motion-failsafe.js": Path(__file__).with_name("motion_failsafe.js").read_text(encoding="utf-8"),
            "src/components/CinemaModel.vue": Path(__file__).with_name("CinemaModel.vue").read_text(encoding="utf-8"),
            "src/cinematic-motion.js": Path(__file__).with_name("cinematic-motion.js").read_text(encoding="utf-8"),
            "src/components/SceneCarousel.vue": Path(__file__).with_name("SceneCarousel.vue").read_text(encoding="utf-8"),
            "src/components/SceneStory.vue": Path(__file__).with_name("SceneStory.vue").read_text(encoding="utf-8"),
            "src/components/HeroObjectStage.vue": Path(__file__).with_name("HeroObjectStage.vue").read_text(encoding="utf-8"),
            "src/components/AboutMetrics.vue": Path(__file__).with_name("AboutMetrics.vue").read_text(encoding="utf-8"),
            "README.md": "# TrackNode OpenHands source\nUntrusted AI-generated source. Inspect it and build only in an isolated, credential-free environment. No build or visual verification has been performed.\n",
            "tracknode-agent.json": json.dumps({"engine":"openhands-sdk","model":model,"build_verified":False,"visual_verified":False,"checkpoint":checkpoint,"scene_engine":1 if self.scene_required else 0,"commercial_contract":1 if self.commercial_contract else 0,"required_model":self.required_model,"hero_only_model":self.hero_only_model,"photo_minimum":self.photo_minimum,"tailwind_contract":1 if self.tailwind_enabled else 0,"component_registry":"1.0.0","hero_preset":self.hero_preset,"review_origin":self.review_origin if self.self_review else None,"profile":profile,"files":sorted(self.files),"rejected_models":sorted(self.models.rejected) if self.models else []},indent=2),
        }
        if self.photo_minimum>=4 and self.media:
            trusted["public/tn-photo-contract.json"]=json.dumps({"version":1,"minimum":self.photo_minimum,"ids":sorted(c["id"] for c in self.media.credits.values())})
        if self.hero_only_model:
            trusted["public/tn-model-placement-contract.json"]=json.dumps({"version":1,"section":"home","count":1})
        if self.contacts:
            entries=[]
            labels={"phone":"Телефон","email":"Email","address":"Адрес","telegram":"Telegram","vk":"ВКонтакте","whatsapp":"WhatsApp","website":"Сайт"}
            for key,label in labels.items():
                if key not in self.contacts:
                    continue
                value=self.contacts[key]
                href=("tel:"+re.sub(r"[^0-9+]","",value) if key=="phone" else "mailto:"+value if key=="email" else "" if key=="address" else value)
                entries.append({"key":key,"label":label,"value":value,"href":href})
            trusted["CONTACTS.json"]=json.dumps(self.contacts,ensure_ascii=False)
            trusted["public/tn-contact-contract.json"]=json.dumps(entries,ensure_ascii=False)
            trusted["src/tn-contacts.js"]="const entries="+json.dumps(entries,ensure_ascii=True)+";\nconst mapUrl="+json.dumps(self.contacts.get("yandex_map",""),ensure_ascii=True)+";\n"+r"""
export function installContacts(){
  for(const target of document.querySelectorAll('#contacts, footer[data-tn-footer]')){
    const group=document.createElement('div')
    group.dataset.tnContactGroup=''
    group.setAttribute('aria-label','Контактные данные')
    group.style.cssText='display:flex;flex-wrap:wrap;gap:.65rem 1.3rem;align-items:flex-start;margin-block:1.2rem;max-width:100%;min-width:0;overflow-wrap:anywhere;font-size:clamp(.875rem,1.2vw,1rem);line-height:1.5'
    for(const entry of entries){
      const node=document.createElement(entry.href?'a':'span')
      node.dataset.tnContact=entry.key
      node.textContent=entry.label+': '+entry.value
      node.style.cssText='min-width:0;max-width:100%;overflow-wrap:anywhere;color:inherit'
      if(entry.href){
        node.setAttribute('href',entry.href)
        if(/^https?:/.test(entry.href)){node.target='_blank';node.rel='noopener noreferrer'}
      }
      group.append(node)
    }
    target.append(group)
    if(mapUrl && target.id==='contacts'){
      const panel=document.createElement('div')
      panel.dataset.tnMapPanel=''
      panel.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr));gap:clamp(1rem,3vw,2.5rem);align-items:start;max-width:100%;margin-block:1.5rem'
      const map=document.createElement('div')
      map.dataset.tnYandexMap=''
      map.style.cssText='min-width:0;min-height:320px;display:grid;align-content:center;justify-items:center;gap:1rem;padding:1rem;box-sizing:border-box;border:1px solid currentColor;border-radius:12px'
      const address=entries.find(e=>e.key==='address')?.value || ''
      const title=document.createElement('h3')
      title.textContent='Как нас найти'
      const button=document.createElement('button')
      button.type='button'
      button.textContent='Показать Яндекс Карту'
      button.style.cssText='cursor:pointer;max-width:100%;padding:.75rem 1rem;font:inherit'
      const link=document.createElement('a')
      link.href='https://yandex.ru/maps/?text='+encodeURIComponent(address)
      link.target='_blank'
      link.rel='noopener noreferrer'
      link.textContent='Открыть в Яндекс Картах'
      link.style.cssText='color:inherit;text-decoration:underline'
      button.addEventListener('click',()=>{
        if(map.querySelector('iframe'))return
        const frame=document.createElement('iframe')
        frame.title='Яндекс Карты — '+address
        frame.src=mapUrl
        frame.loading='lazy'
        frame.referrerPolicy='no-referrer'
        frame.style.cssText='width:100%;height:320px;border:0;border-radius:8px'
        button.replaceWith(frame)
      })
      map.append(title,button,link)
      panel.append(group,map)
      target.append(panel)
    }
  }
}
"""
            trusted["src/main.js"] += "import {installContacts} from './tn-contacts.js';\ninstallContacts();\n"
        if self.storyboard:
            trusted["STORYBOARD.json"]=json.dumps(self.storyboard,ensure_ascii=False,indent=2)
        # New exports declare the shared carousel behavior independently of profile.
        trusted["public/tn-navigation-contract.json"]=json.dumps({"version":1,"controller":"trusted-mobile-navigation-v2"})
        trusted["public/tn-carousel-contract.json"]=json.dumps({"version":2,"hiddenScrollbar":True,"wheel":True})
        if self.commercial_contract:
            trusted["public/tn-commercial-contract.json"]=json.dumps({"version":1,"sections":commercial_sections((self.storyboard or {}).get("semantic_sections"))})
        if self.scene_required:
            allowed=list(dict.fromkeys((*SCENE_ALLOWED_SECTIONS,*((self.storyboard or {}).get("semantic_sections") or ()))) )
            allowed=[section for section in allowed if section not in ("home","contacts")]
            trusted["public/tn-scene-contract.json"]=json.dumps({"version":1,"carousel":True,"story":True,"allowedSections":allowed,"semanticSections":(self.storyboard or {}).get("semantic_sections",[]),"heroPreset":self.hero_preset})
        if self.design_brief:
            trusted["ART_DIRECTION.md"] = "# AI art direction (unverified)\n\n" + self.design_brief
        if self.self_review:
            heading = "# Automated structural source check (not AI, build or browser review)" if self.review_origin == "automated_structural" else "# AI source review (not build or browser testing)"
            trusted["SELF_REVIEW.md"] = heading + "\n\n" + self.self_review
        assets = self.media.assets if self.media else {}
        credits = list(self.media.credits.values()) if self.media else []
        if credits:
            trusted["MEDIA_CREDITS.json"] = json.dumps(credits,ensure_ascii=False,indent=2)
            links = " · ".join(
                '<a href="' + escape(c["url"],quote=True) + '" rel="noopener noreferrer">'
                + escape(c["photographer"] or "Pexels photographer") + '</a>' for c in credits
            )
            footer = ('<details class="tn-photo-credits" style="padding:12px clamp(20px,4vw,64px);border-top:1px solid color-mix(in srgb,var(--tn-footer-fg,#e5e5e5) 16%,transparent);background:var(--tn-footer-bg,#171717);color:var(--tn-footer-fg,#e5e5e5);font:11px/1.6 system-ui">'
                      '<summary style="width:max-content;margin:0 auto;cursor:pointer;letter-spacing:.12em;text-transform:uppercase;opacity:.72">Photography credits</summary>'
                      '<aside aria-label="Photo credits" style="padding-top:10px;display:flex;flex-wrap:wrap;justify-content:center;gap:4px 8px;text-align:center;opacity:.72">'
                      '<a href="https://www.pexels.com/" style="color:inherit">Photos provided by Pexels</a> · '
                      + links + '</aside></details>')
            trusted["index.html"] = trusted["index.html"].replace("</body>",footer+"</body>")
        if self.models and self.models.credits:
            assets = {**assets, **self.models.assets}
            model_credits = list(self.models.credits.values())
            trusted["MODEL_CREDITS.json"] = json.dumps(model_credits,ensure_ascii=False,indent=2)
            links = []
            for c in model_credits:
                provider = c.get("source","Poly Haven")
                name = escape(c["name"])
                author = escape(c.get("author",""))
                license = escape(c.get("license","CC0"))
                model_link = '<a href="' + escape(c["url"],quote=True) + '" style="color:inherit">' + name + '</a>'
                license_url = c.get("license_url","https://creativecommons.org/publicdomain/zero/1.0/")
                license_link = '<a href="' + escape(license_url,quote=True) + '" style="color:inherit">' + license + '</a>'
                provider_url = "https://sketchfab.com/" if provider=="Sketchfab" else "https://polyhaven.com/"
                links.append(model_link + (" — " + author if author else "") + " — " + license_link +
                             ' · <a href="' + provider_url + '" style="color:inherit">' + escape(provider) + '</a>' +
                             (" · " + escape(c["changes"]) if c.get("changes") else ""))
            strip = '<aside class="tn-model-credits" aria-label="3D model credits" style="padding:10px 20px;display:flex;flex-wrap:wrap;justify-content:center;gap:4px 8px;text-align:center;opacity:.72;background:var(--tn-footer-bg,#171717);color:var(--tn-footer-fg,#e5e5e5);font:10px/1.5 system-ui">3D: ' + " | ".join(links) + '</aside>'
            trusted["index.html"] = trusted["index.html"].replace("</body>",strip+"</body>")
        add_entries(trusted,self.files,self.pages,contacts=bool(self.contacts),checkpoint=checkpoint)
        bundle={**self.files, **assets, **trusted}
        if self.tailwind_enabled:
            bundle=enable_tailwind(bundle)
        bundle=normalize_bundle(bundle)
        if profile=="cinema" and not checkpoint and self.models and self.models.credits:
            from block_edit import apply_hero_film, primary_hero_film
            if primary_hero_film(self.files):
                # Never silently publish a split-column primary hero.
                bundle=apply_hero_film({k:v.encode("utf-8") if isinstance(v,str) else v for k,v in bundle.items()},self.hero_options_for_export())
        dest = Path(output)
        # Refuse to overwrite a previous artifact or a symlink.
        with dest.open("xb") as stream, zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as archive:
            for name, content in sorted(bundle.items()):
                # Build as an unprivileged user on Linux too. ZIP metadata is
                # portable; the archive itself remains in the private run directory.
                entry=zipfile.ZipInfo(name)
                entry.create_system=3
                entry.external_attr=0o100644 << 16
                archive.writestr(entry, content, compress_type=zipfile.ZIP_DEFLATED)
