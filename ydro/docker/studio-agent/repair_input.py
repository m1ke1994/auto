"""Restore only bounded, previously exported source and local credited assets."""
import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import Path
from site_store import ALLOWED, RESERVED
from models3d import MAX_BYTES, MAX_POLYS, safe_relative, validate_gltf_extensions
from media import MAX_PHOTOS, MAX_OUTPUT, allowed_url
from sketchfab_models import LICENSES

MODEL_KEY=re.compile(r"[A-Za-z0-9_-]{1,100}")
PHOTO=re.compile(r"src/media/pexels-([0-9]{1,15})\.webp")
MODEL_PATH=re.compile(r"tn-models/([A-Za-z0-9_-]{1,100})/model\.gltf")

def require(ok,message):
    if not ok:
        raise ValueError(message)

def restore(store,path,*,allow_checkpoint=False,model_only=False):
    require(Path(path).stat().st_size<=40*1024*1024,"Source archive exceeds limit.")
    with zipfile.ZipFile(path) as z:
        members={}
        seen=set()
        entries=z.infolist()
        require(len(entries)<=180 and sum(x.file_size for x in entries)<=40*1024*1024,"Archive bounds exceeded.")
        for e in entries:
            name=e.filename
            require(len(name)<=450 and all(re.fullmatch(r"[A-Za-z0-9_.-]+",p) and not p.startswith(".") for p in name.split("/")) and not stat.S_ISLNK(e.external_attr>>16),"Unsafe archive member.")
            require(name.lower() not in seen,"Duplicate archive path.")
            seen.add(name.lower())
            members[name]=e
        def read(name,limit):
            require(name in members and 0<members[name].file_size<=limit,"Missing or oversized archive member.")
            return z.read(members[name])
        def metadata(name,default):
            return json.loads(read(name,128*1024)) if name in members else default
        info=metadata("tracknode-agent.json",{})
        require(isinstance(info,dict) and info.get("engine")=="openhands-sdk","Expected a TrackNode export.")
        checkpoint=info.get("checkpoint",False)
        require(type(checkpoint) is bool and (not checkpoint or allow_checkpoint),"Checkpoint is not an approved source export.")
        if not model_only:
            # A model-only candidate archive carries no page plan, contacts or
            # storyboard. Preserve the plan set before preflight (multipage,
            # contacts, required model) instead of clobbering it with the
            # placeholder source of the trusted asset preview.
            if "PAGES.json" in members:
                store.set_pages(metadata("PAGES.json",[]))
            commercial=info.get("commercial_contract",0)
            require(type(commercial) is int and commercial in (0,1),"Unsupported commercial section contract.")
            store.commercial_contract=commercial==1
            tailwind=info.get("tailwind_contract",0)
            require(type(tailwind) is int and tailwind in (0,1),"Unsupported Tailwind contract.")
            store.tailwind_enabled=tailwind==1
            for name in sorted(members):
                if ALLOWED.fullmatch(name) and name not in RESERVED:
                    store.write(name,read(name,64000).decode("utf-8"))
            if checkpoint:
                require(bool(store.files),"Empty checkpoint.")
            else:
                store.validate()
            plan=read("ART_DIRECTION.md",16000).decode("utf-8")
            plan=plan.partition("\n\n")[2] or plan
            store.set_plan(plan[:8000])
            scene_engine=info.get("scene_engine",0)
            require(type(scene_engine) is int and scene_engine in (0,1),"Unsupported scene engine version.")
            store.scene_required=scene_engine==1
            required_model=info.get("required_model",False)
            require(type(required_model) is bool,"Invalid required model flag.")
            store.required_model=required_model
            hero_only_model=info.get("hero_only_model",False)
            require(type(hero_only_model) is bool,"Invalid hero-only model flag.")
            store.hero_only_model=hero_only_model
            minimum=info.get("photo_minimum",0)
            require(type(minimum) is int and 0<=minimum<=MAX_PHOTOS,"Invalid photo coverage contract.")
            store.photo_minimum=minimum
            store.set_contacts(metadata("CONTACTS.json",{}))
            preset=info.get("hero_preset")
            require(preset is None or isinstance(preset,str) and preset in ("serum","jar","tube","perfume","cup","vase","watch","ring","microphone"),"Invalid hero preset.")
            store.hero_preset=preset
            if "STORYBOARD.json" in members:
                store.set_storyboard(metadata("STORYBOARD.json",{}))
            require(not store.scene_required or store.storyboard is not None or checkpoint,"Missing required storyboard.")
        history=info.get("rejected_models",[])
        require(isinstance(history,list) and len(history)<=12 and all(isinstance(x,str) and MODEL_KEY.fullmatch(x) for x in history),"Invalid rejected model history.")
        store.models.rejected.update(history)
        media=metadata("MEDIA_CREDITS.json",[])
        require(isinstance(media,list) and len(media)<=MAX_PHOTOS,"Invalid photo credits.")
        for c in media:
            require(isinstance(c,dict),"Invalid photo credit.")
            p=c.get("path","")
            m=PHOTO.fullmatch(p) if isinstance(p,str) else None
            require(m and type(c.get("id")) is int and int(m.group(1))==c["id"] and allowed_url(c.get("url"),{"www.pexels.com","pexels.com"}) and isinstance(c.get("photographer"),str) and p not in store.media.credits,"Invalid photo metadata.")
            store.media.assets[p]=read(p,MAX_OUTPUT)
            store.media.credits[p]={k:c[k] for k in ("path","id","photographer","url","alt","width","height") if k in c}
        # User images are content-addressed, re-encoded WebP from the manual
        # editor. They are not Pexels assets and never consume its quota.
        user_images=[name for name in members if name.startswith("public/tn-editor-media/")]
        require(len(user_images)<=30,"Too many user images.")
        from PIL import Image
        for name in user_images:
            match=re.fullmatch(r"public/tn-editor-media/([a-f0-9]{64})\.webp",name)
            require(match is not None,"Invalid user image path.")
            raw=read(name,900000)
            require(hashlib.sha256(raw).hexdigest()==match.group(1),"User image digest mismatch.")
            try:
                with Image.open(io.BytesIO(raw)) as image:
                    require(image.format=="WEBP" and getattr(image,"n_frames",1)==1 and min(image.size)>=16 and max(image.size)<=1920,"Invalid user image.")
                    image.load()
            except (OSError,Image.DecompressionBombError) as exc:
                raise ValueError("Invalid user image.") from exc
            store.media.assets[name]=raw
        store.media.downloads=len(media)
        models=metadata("MODEL_CREDITS.json",[])
        require(isinstance(models,list) and len(models)<=2,"Invalid model credits.")
        for c in models:
            require(isinstance(c,dict),"Invalid model credit.")
            p=c.get("path","")
            m=MODEL_PATH.fullmatch(p) if isinstance(p,str) else None
            require(m and isinstance(c.get("name"),str) and isinstance(c.get("author",""),str),"Invalid model metadata.")
            key=m.group(1)
            require(key not in store.models.credits and key not in store.models.rejected,"Duplicate or rejected model.")
            if c.get("source")=="Sketchfab":
                require(key=="sketchfab-"+str(c.get("id","")) and re.fullmatch(r"sketchfab-[a-f0-9]{32}",key) and LICENSES.get(c.get("license_url"))==c.get("license") and c.get("license_url") in LICENSES and allowed_url(c.get("url"),{"sketchfab.com"}),"Invalid Sketchfab credit.")
            else:
                require(key==c.get("id") and c.get("license")=="CC0" and allowed_url(c.get("url"),{"polyhaven.com"}),"Invalid Poly Haven credit.")
            prefix="public/tn-models/"+key+"/"
            raw=read(prefix+"model.gltf",2*1024*1024)
            scene=json.loads(raw)
            require(scene.get("asset",{}).get("version")=="2.0" and bool(scene.get("meshes")),"Invalid model scene.")
            validate_gltf_extensions(scene,include_used=c.get("source")=="Sketchfab")
            pending={prefix+"model.gltf":raw}
            for kind in ("buffers","images"):
                for item in scene.get(kind,[]):
                    uri=item.get("uri")
                    if uri is None:
                        continue
                    require(safe_relative(uri),"Unsafe model dependency.")
                    pending[prefix+uri]=read(prefix+uri,MAX_BYTES)
            require(len(pending)<=25 and sum(map(len,pending.values()))+sum(map(len,store.models.assets.values()))<=MAX_BYTES,"Model budget exceeded.")
            store.models.assets.update(pending)
            credit={k:c[k] for k in ("id","name","author","path","source","url","license","license_url","changes","polycount","metadata_score","visual_verified","visual_score","visual_quality_tier") if k in c}
            if credit.get("source")!="Sketchfab":
                credit["license_url"]="https://creativecommons.org/publicdomain/zero/1.0/"
            credit["bytes"]=sum(map(len,pending.values()))
            store.models.credits[key]=credit
        store.self_review=""
    return info

def critic_notes(path):
    """Return bounded visual evidence, including criterion scores for repair policy."""
    p=Path(path)
    require(0<p.stat().st_size<=512*1024,"Invalid visual report size.")
    report=json.loads(p.read_text(encoding="utf-8"))
    require(report.get("model")=="deepseek-flash" and report.get("status")=="needs_revision" and report.get("passed") is False,"Only a completed rejected visual review can trigger repair.")
    limits={"asset_quality":25,"composition":20,"originality":15,"typography":10,
            "sections":10,"lighting_palette":10,"usability":10}
    notes={}
    devices=report.get("devices")
    require(isinstance(devices,dict) and "desktop" in devices,"Missing desktop visual review.")
    for device in ("desktop","mobile"):
        d=devices.get(device)
        if device=="mobile" and isinstance(d,dict) and d.get("status")=="skipped_desktop_failed":
            notes[device]={"status":"skipped","summary":"Mobile visual review was skipped because desktop did not pass; this avoids spending tokens before the desktop defects are fixed.","issues":[]}
            continue
        require(isinstance(d,dict),"Missing device visual review.")
        raw_scores=d.get("scores")
        require(isinstance(raw_scores,dict) and set(raw_scores)==set(limits),"Invalid visual score fields.")
        require(all(type(raw_scores[k]) is int and 0<=raw_scores[k]<=limit for k,limit in limits.items()),"Invalid visual score range.")
        issues=[]
        for item in d["issues"][:20]:
            require(item["severity"] in ("critical","major","minor"),"Invalid issue severity.")
            issues.append({k:str(item[k])[:1000] for k in ("severity","image","problem","fix")})
        notes[device]={"score":d["score"],"scores":raw_scores,
                       "summary":str(d["summary"])[:1500],"issues":issues}
    return json.dumps(notes,ensure_ascii=False)[:18000]


def photo_repair_allowed(model_credits, notes):
    """Photo repair is allowed only for a model-free site with a critic-identified asset deficit."""
    if model_credits:
        return False
    try:
        data=json.loads(notes)
    except (TypeError,ValueError):
        return False
    return any(
        isinstance(device,dict)
        and isinstance(device.get("scores"),dict)
        and type(device["scores"].get("asset_quality")) is int
        and device["scores"]["asset_quality"] < 18
        for device in data.values()
    )


_technical_checks=json.loads(Path(__file__).with_name("technical-checks.json").read_text(encoding="utf-8"))
if not isinstance(_technical_checks,list) or not _technical_checks or any(not isinstance(x,str) or not x for x in _technical_checks) or len(_technical_checks)!=len(set(_technical_checks)):
    raise RuntimeError("Invalid shared technical-repair allowlist.")
TECHNICAL_CHECKS=frozenset(_technical_checks)

def bounded_page_failures(audit, device, checks):
    """Accept only a complete route audit; never repair a missing manifest."""
    if "multipage" not in checks:
        require(not audit.get("pagePlan"),"Multipage device audit missing.")
        return []
    from site_pages import contract
    plan=audit.get("pagePlan")
    require(audit.get("multipageVersion")==1 and isinstance(plan,list) and 2<=len(plan)<=6
            and all(isinstance(p,dict) for p in plan),"Invalid multipage audit plan.")
    expected=contract([{"slug":p.get("slug"),"title":p.get("title")} for p in plan[1:]])["pages"]
    require(plan==expected,"Invalid multipage audit plan.")
    rows=device.get("pages")
    require(isinstance(rows,list) and len(rows)==len(plan) and all(isinstance(r,dict) for r in rows),
            "Incomplete multipage device audit.")
    require([r.get("file") for r in rows]==[p["file"] for p in expected],"Incomplete or mismatched page list.")
    failures=[]
    for row in rows:
        result=row.get("checks")
        require(isinstance(result,dict) and bool(result) and all(
            isinstance(k,str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}",k) and type(v) is bool
            for k,v in result.items()),"Invalid page audit checks.")
        failed=[k for k,v in result.items() if not v]
        require(type(row.get("passed")) is bool and row["passed"]== (not failed),"Inconsistent page audit.")
        if failed:
            raw_issues=row.get("issues")
            issues=[x[:240] for x in raw_issues[:3] if isinstance(x,str)] if isinstance(raw_issues,list) else []
            raw_links=row.get("brokenLinks")
            links=[{k:x[k][:180] for k in ("raw","file","fragment") if isinstance(x.get(k),str)}
                   for x in raw_links[:5] if isinstance(x,dict)] if isinstance(raw_links,list) else []
            failures.append({"file":row["file"],"failed":failed,"issues":issues,"brokenLinks":links})
    require(checks["multipage"]== (not failures),"Inconsistent multipage audit result.")
    return failures


def hero_repair_targets(device, failed):
    """Bounded observed geometry, never instructions supplied by generated HTML."""
    def record(value, keys):
        if not isinstance(value, dict):
            return {}
        return {k:(v[:160] if isinstance(v,str) else v) for k,v in value.items()
                if k in keys and isinstance(v,(str,int,float,bool,type(None)))}
    def box(value):
        return record(value,("left","right","top","bottom","width","height"))
    def rows(value,limit):
        return value[:limit] if isinstance(value,list) else []
    result={}
    if any(k in failed for k in ("heroCTA","heroLayout")):
        a=device.get("heroActions")
        if isinstance(a,dict):
            result["heroActions"]={**record(a,("cta","layout","headingOk","stage","progress","actions","reason")),
                "selector":"#home .hero-content",
                "copy":box(a.get("copy")),"heading":box(a.get("heading")),"screen":box(a.get("screen")),
                "copyStyle":record(a.get("copyStyle"),("height","minHeight","maxHeight","display","position","gridRow","justifyContent","paddingTop","paddingBottom")),
                "screenStyle":record(a.get("screenStyle"),("gridTemplateRows","height","paddingTop","overflow")),
                "links":[{**record(x,("href","valid","visible","inside","hit")),"box":box(x.get("box")),
                          "blocker":record(x.get("blocker"),("tag","id","className"))}
                         for x in rows(a.get("links"),6) if isinstance(x,dict)]}
    if "heroCaptions" in failed:
        samples=[]
        for s in rows(device.get("filmSamples"),10):
            if not isinstance(s,dict): continue
            captions=rows(s.get("captions"),5)
            active=[c for c in captions if isinstance(c,dict) and isinstance(c.get("opacity"),(int,float)) and c["opacity"]>.05]
            f=s.get("fraction")
            expected=None
            if type(f) in (float,int) and f in (0,.25,.5,.75,1):
                i=round(f*4)
                if i<len(captions): expected=record(captions[i],("text","opacity","left","right","top","bottom","fontSize"))
            samples.append({**record(s,("fraction","viewportWidth","viewportHeight")),
                "count":len(captions),"expected":expected,
                "active":[record(c,("text","opacity","left","right","top","bottom","fontSize")) for c in active]})
        result["heroCaptions"]={"selector":"#home .tn-film-captions [data-tn-film-caption]","samples":samples}
    if "heroFraming" in failed:
        result["heroFraming"]={"selector":"#home [data-tn-model]","normalMinimumCoverage":.62,
            "models":[record(m,("path","role","state","coverage","editorialScale","premium","clipped","width","height","viewportWidth","viewportHeight"))
                      for m in rows(device.get("heroFraming"),4) if isinstance(m,dict)]}
    if "storyVisuals" in failed:
        def geometry(value):
            return record(value,("width","height","scrollHeight","clientHeight","display","position","overflow"))
        stories=[]
        for s in rows(device.get("storyVisualLayouts"),6):
            if not isinstance(s,dict) or s.get("ok") is not False:
                continue
            entry=record(s,("index","section","mode","chapters","sticky","visualOk","visualsOk","captionsOk","viewportHeight"))
            for k in ("stage","visual","child"):
                if isinstance(s.get(k),dict): entry[k]=geometry(s[k])
            details=[]
            for c in rows(s.get("chapterDetails"),5):
                if not isinstance(c,dict): continue
                visual,child,heading,paragraph=(c.get(k) for k in ("visual","child","heading","paragraph"))
                def positive(x):
                    return isinstance(x,dict) and isinstance(x.get("height"),(int,float)) and x["height"]>0
                good=all(positive(x) for x in (visual,child,heading,paragraph))
                if good and visual.get("display")!="none" and isinstance(child.get("scrollHeight"),(int,float)) and isinstance(child.get("clientHeight"),(int,float)) and child["scrollHeight"]<=child["clientHeight"]+4:
                    continue
                details.append({"chapter":c.get("chapter"),**{k:geometry(c.get(k)) for k in ("visual","child","heading","paragraph")}})
            if details: entry["chapterDetails"]=details
            stories.append(entry)
        result["storyVisuals"]={"selector":"[data-tn-story]","stories":stories}
    if "responsiveNavigation" in failed:
        navigation=device.get("navigation")
        if isinstance(navigation,dict):
            samples=[]
            for sample in rows(navigation.get("responsiveNavigation"),9):
                if not isinstance(sample,dict) or sample.get("ok") is not False: continue
                samples.append({"viewport":record(sample.get("viewport"),("width","height")),
                    "error":str(sample.get("error",""))[:240],
                    "failedConditions":[str(x)[:48] for x in rows(sample.get("failedConditions"),10)],
                    "settleTimeouts":[record(x,("expected","error")) for x in rows(sample.get("settleTimeouts"),3) if isinstance(x,dict)],
                    "overflowCandidates":[record(x,("tag","id","className","section","left","right","width","parentWidth","cssWidth","minWidth","maxWidth","marginLeft","marginRight","transform","position","excess")) for x in rows((sample.get("opened") or {}).get("overflowCandidates") if isinstance(sample.get("opened"),dict) else [],3) if isinstance(x,dict)],
                    "invisibleLinks":[record(x,("index","href","visible","opacity","visibility","display")) for x in rows((sample.get("opened") or {}).get("linkStates") if isinstance(sample.get("opened"),dict) else [],12) if isinstance(x,dict) and x.get("visible") is False],
                    **{k:record(sample.get(k),("runtime","toggleCount","toggleVisible","toggleHit","icon","expanded","controls","hidden","inert","navVisible","navOpacity","links","visibleLinks","firstHit","panelInside","overflow","nav")) for k in ("initial","opened","closed","animation")}})
            result["responsiveNavigation"]={"selector":"header[data-tn-header]","samples":samples}
    if "photographicCoverage" in failed:
        coverage=device.get("photoCoverage")
        if isinstance(coverage,dict):
            sections=[]
            for row in rows(coverage.get("sections"),16):
                if not isinstance(row,dict): continue
                sections.append({"section":str(row.get("section",""))[:48],
                    **{k:[str(v)[:16] for v in rows(row.get(k),12)] for k in ("photos","gallery","story")}})
            result["photographicCoverage"]={"selector":"[data-tn-section]:not(#home) img",
                "actual":record(coverage.get("actual"),("total","gallery","story")),
                "required":record(coverage.get("required"),("total","gallery","story")),"sections":sections,
                "placeholderCarousels":[{**record(row,("section","carousel","reason")),
                    "slides":[i for i in rows(row.get("slides"),12) if type(i) is int]}
                    for row in rows(coverage.get("placeholderCarousels"),8) if isinstance(row,dict)]}
    return result


def technical_notes(path):
    """Validate bounded diagnostics, never accept a raw prompt as repair control."""
    p=Path(path)
    require(0<p.stat().st_size<=2*1024*1024,"Invalid technical report size.")
    report=json.loads(p.read_text(encoding="utf-8-sig"))
    require(isinstance(report,dict) and report.get("kind")=="tracknode-technical-failure","Expected technical failure report.")
    stage=report.get("stage")
    require(stage in ("source","build","audit","preflight"),"Unsupported technical failure stage.")
    if stage in ("source","build"):
        diagnostic=report.get("diagnostic")
        require(isinstance(diagnostic,str) and 0<len(diagnostic)<=12000,"Invalid failure diagnostic.")
        return json.dumps({"stage":stage,"diagnostic":diagnostic},ensure_ascii=False)
    audit=report.get("audit") if stage=="audit" else report.get("preflight")
    require(isinstance(audit,dict) and audit.get("passed") is False and not audit.get("error"),"Browser infrastructure failure is not a repair.")
    devices=audit.get("checks")
    require(isinstance(devices,list) and len(devices)==2 and all(isinstance(d,dict) for d in devices),"Incomplete audit.")
    require({d.get("name") or d.get("device") for d in devices}=={"desktop","mobile"},"Incomplete device audit.")
    notes=[]
    for d in devices:
        checks=d.get("checks")
        require(isinstance(checks,dict) and bool(checks) and all(type(v) is bool for v in checks.values()),"Invalid audit checks.")
        failed=[k for k,v in checks.items() if not v]
        require(all(k in TECHNICAL_CHECKS for k in failed),"Non-repairable or unknown audit failure.")
        name=d.get("name") or d.get("device")
        metrics=d.get("metrics") if isinstance(d.get("metrics"),dict) else {}
        actual=d.get("actual") if isinstance(d.get("actual"),dict) else {}
        overflow=metrics.get("overflow")
        if not isinstance(overflow,(int,float)):
            overflow=actual.get("overflow") if isinstance(actual.get("overflow"),(int,float)) else None
        scalar_keys=("fraction","progress","targetProgress","objectYaw","turn","direction","coverage","clipped","framed","compositionShift",
                     "screenTop","screenHeight","viewportHeight","screenWidth","viewportWidth","cameraMode","cameraDistance","editorialScale","editorialOk","premium","premiumCrop","macroValid","depthClipped","premiumMaxHeight","directorVersion","directorMode","directorFamily","directorPrimary","directorSecondary","directorParts","directorFocus","directorWeight","directorApplied","directorPointOk",
                     "pinMode","screenPosition","bufferResizes","bufferWidth","bufferHeight","canvasHeight","canvasWidth")
        film_samples=[]
        raw_samples=d.get("filmSamples")
        if isinstance(raw_samples,list):
            for sample in raw_samples[:10]:
                if isinstance(sample,dict):
                    entry={key:sample[key] for key in scalar_keys if key in sample and isinstance(sample[key],(str,int,float,bool,type(None)))}
                    if isinstance(sample.get("directorScreen"),list):
                        entry["directorScreen"]=[v for v in sample["directorScreen"][:3] if type(v) in (int,float)]
                    if sample.get("editorialOk") is False:
                        entry["editorialIssues"]=[v[:80] for v in sample.get("editorialIssues",[])[:5] if isinstance(v,str)]
                        entry["editorialZone"]=[v for v in sample.get("editorialZone",[])[:4] if type(v) in (int,float)]
                        box=sample.get("editorialModelBox")
                        if isinstance(box,dict):
                            entry["editorialModelBox"]={k:box[k] for k in ("left","top","right","bottom") if type(box.get(k)) in (int,float)}
                    film_samples.append(entry)
        def compact_record(value,keys):
            if not isinstance(value,dict):
                return None
            return {key:value[key] for key in keys if key in value and isinstance(value[key],(str,int,float,bool,type(None)))}
        raw_navigation=d.get("navigation")
        navigation=None
        if isinstance(raw_navigation,dict):
            raw_links=raw_navigation.get("links");links=[]
            if isinstance(raw_links,list):
                for item in raw_links[:8]:
                    if isinstance(item,dict) and isinstance(item.get("id"),str): links.append({"id":item["id"][:32],"visible":item.get("visible") is True})
            interaction=raw_navigation.get("menuInteraction")
            if not isinstance(interaction,dict): interaction={}
            def nav_snapshot(key):
                value=interaction.get(key)
                if not isinstance(value,dict): return None
                return {"allLinks":value.get("allLinks") is True,"expanded":value.get("expanded") if isinstance(value.get("expanded"),str) else None,"toggleVisible":value.get("toggleVisible") is True}
            navigation={"header":raw_navigation.get("header") is True,"allLinks":raw_navigation.get("allLinks") is True,
                "toggleVisible":raw_navigation.get("toggleVisible") is True,"expanded":raw_navigation.get("expanded") if isinstance(raw_navigation.get("expanded"),str) else None,
                "menuOperable":raw_navigation.get("menuOperable") is True,"navCount":raw_navigation.get("navCount") if type(raw_navigation.get("navCount")) is int else None,
                "toggleCount":raw_navigation.get("toggleCount") if type(raw_navigation.get("toggleCount")) is int else None,
                "navDisplay":raw_navigation.get("navDisplay")[:32] if isinstance(raw_navigation.get("navDisplay"),str) else None,"links":links,
                "menuInteraction":{"tested":interaction.get("tested") is True,"initialExpanded":interaction.get("initialExpanded") if isinstance(interaction.get("initialExpanded"),str) else None,
                    "toggleCount":interaction.get("toggleCount") if type(interaction.get("toggleCount")) is int else None,"closed":nav_snapshot("closed"),"opened":nav_snapshot("opened"),
                    "error":interaction.get("error")[:240] if isinstance(interaction.get("error"),str) else None}}
        tablet=compact_record(d.get("tabletFilm"),("overflow","clipped","top","width","height","viewportWidth","viewportHeight"))
        if tablet is not None:
            raw_tablet=d["tabletFilm"]
            tablet["overflowCandidates"]=[compact_record(c,("tag","id","className","section","left","right","width","minWidth","whiteSpace","transform","position","marginLeft","marginRight","cssWidth","excess")) for c in (raw_tablet.get("overflowCandidates") or [])[:5] if isinstance(c,dict)]
        # Retain small, actionable scene failures even when a large film report
        # must be compacted before it reaches the technical repair agent.
        scene_failures={}
        raw_scenes=d.get("sceneDiagnostics")
        if isinstance(raw_scenes,dict):
            for kind in ("carousels","stories"):
                rows=raw_scenes.get(kind)
                compact=[]
                if isinstance(rows,list):
                    for row in rows:
                        if not isinstance(row,dict) or row.get("ok") is not False:
                            continue
                        entry=compact_record(row,("index","stage","reason","runtime","count"))
                        if isinstance(entry.get("reason"),str):
                            entry["reason"]=entry["reason"][:240]
                        for key in ("before","after","afterButton","first","last"):
                            state=row.get(key)
                            if isinstance(state,dict):
                                item=compact_record(state,("active","scrollLeft","maxScroll","scrollY","section"))
                                for field in ("slideCenters","centers"):
                                    if isinstance(state.get(field),list):
                                        item[field]=[x for x in state[field][:12] if type(x) in (int,float)]
                                entry[key]=item
                        compact.append(entry)
                        if len(compact)>=3:
                            break
                if compact:
                    scene_failures[kind]=compact
        detail={"name":name,"failed":failed,"pageFailures":bounded_page_failures(audit,d,checks),"navigation":navigation,"overflow":overflow,
                "errors":d.get("errors",[]),"missing":d.get("missing",[]),
                "heroFraming":d.get("heroFraming",[]),"repairTargets":hero_repair_targets(d,failed),
                "overflowCandidates":[{"fraction":step.get("actual"),"overflow":step.get("horizontalOverflow"),"elements": [compact_record(c,("tag","id","className","left","right","width","position","minWidth","whiteSpace","transform","excess")) for c in step.get("overflowCandidates",[])[:5] if isinstance(c,dict)]} for step in d.get("steps",[])[:5] if isinstance(step,dict) and step.get("overflowCandidates")],
                "sections":d.get("sections",[]),"diagnostics":d.get("diagnostics",[]),"sceneDiagnostics":d.get("sceneDiagnostics",{}),"sceneFailures":scene_failures,
                "film":compact_record(d.get("film"),("enabled","pinned","compact","smooth","stableCamera","product")),
                "filmSamples":film_samples,
                "filmRelease":compact_record(d.get("filmRelease"),("top","bottom","viewport")),
                "shortFilm":compact_record(d.get("shortFilm"),("top","height","hostTop","hostHeight","viewport","progress","clipped")),
                "tabletFilm":tablet}
        notes.append(detail)
    require(any(d["failed"] for d in notes),"No failed technical check.")
    # Keep valid, bounded JSON rather than truncating in the middle of a
    # device or failing route. Compact optional diagnostics first.
    payload={"stage":stage,"devices":notes}
    serialized=json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    if len(serialized)>18000:
        payload["devices"]=[{k:d[k] for k in (
            "name","failed","repairTargets","pageFailures","navigation","overflow","overflowCandidates","filmSamples","filmRelease","shortFilm","tabletFilm","sections","sceneFailures"
        )} for d in notes]
        serialized=json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    if len(serialized)>18000:
        payload["devices"]=[{"name":d["name"],"failed":d["failed"],"repairTargets":d["repairTargets"],"navigation":d["navigation"],
            "tabletFilm":d["tabletFilm"],"sceneFailures":d["sceneFailures"],
            "sections":[s for s in d["sections"] if isinstance(s,dict) and not (s.get("exists") and s.get("visible") and s.get("reachable") and s.get("heading") and s.get("textLength",0)>=45)][:16],
            "overflow":d["overflow"],"overflowCandidates":[{"overflow":step["overflow"],"elements":step["elements"][:2]} for step in d["overflowCandidates"][:2]],
            "pageFailures":[{"file":p["file"],"failed":p["failed"]} for p in d["pageFailures"]],
            "filmSamples":[{k:sample[k] for k in ("fraction","coverage","clipped","framed") if k in sample}
                for sample in d["filmSamples"]]} for d in notes]
        serialized=json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    if len(serialized)>18000:
        # Exact failure targets take precedence over successful sample telemetry.
        for device in payload["devices"]:
            device.pop("filmSamples",None)
        serialized=json.dumps(payload,ensure_ascii=False,separators=(",",":"))
    require(len(serialized)<=18000,"Technical diagnostics exceed bounded repair context.")
    return serialized
