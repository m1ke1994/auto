"""Conservative offline repair of non-Hero illustration slots using saved stock photos."""
import json
import re
from html import escape
from pathlib import Path, PurePosixPath

from block_edit import FilmMarkup, find_block
from section_scope import discover
from media import MediaLibrary, referenced_photos
from models3d import ModelLibrary
from repair_input import restore
from site_store import SiteStore

CSS = """
/* TrackNode offline editorial photography */
.tn-photo-repair {display:block!important;width:100%!important;max-width:100%!important;min-width:0!important;height:auto!important;aspect-ratio:4/3;object-fit:cover!important;box-sizing:border-box;}
.tn-story-visual > .tn-photo-repair,.tn-story-mobile-visual > .tn-photo-repair {height:100%!important;aspect-ratio:auto;}
.tn-photo-repair-label {font-size:.75rem;line-height:1.4;opacity:.8;}
"""

def parents(node):
    p=node["parent"]
    while p is not None:
        yield p
        p=p["parent"]

def slot_name(node):
    if node["tag"]!="template":
        return None
    for name in ("visual","mobile-visual","slide"):
        if "#"+name in node["attrs"] or "v-slot:"+name in node["attrs"]:
            return name
    return None

def slot_index(markup,node):
    name=slot_name(node)
    key=next(k for k in ("#"+name,"v-slot:"+name) if k in node["attrs"])
    value=(node["attrs"][key] or "").strip()
    raw=markup[node["start"]:node["open_end"]]
    if re.fullmatch(r"[A-Za-z_$][\w$]*",value):
        return value+".index",None
    if value.startswith("{") and value.endswith("}"):
        inner=value[1:-1].strip()
        match=re.search(r"(?:^|,)\s*index(?:\s*:\s*([A-Za-z_$][\w$]*))?\s*(?=,|$)",inner)
        if match:
            return match.group(1) or "index",None
        if not re.fullmatch(r"(?:[A-Za-z_$][\w$]*(?:\s*:\s*[A-Za-z_$][\w$]*)?\s*,?\s*)*",inner):
            raise ValueError("Unsupported slot destructuring: "+name)
        replacement="{ "+inner.rstrip(", ") + (", " if inner else "")+"index: tnPhotoIndex }"
    elif not value:
        replacement="{ index: tnPhotoIndex }"
    else:
        raise ValueError("Unsupported visual slot scope: "+name)
    pattern=re.compile(r"(?<![\w-])"+re.escape(key)+r"(?:\s*=\s*([\"'])(.*?)\1)?(?=\s|>)",re.S)
    new,n=pattern.subn(lambda m:key+'="'+escape(replacement,quote=True)+'"',raw,count=1)
    if n!=1:
        raise ValueError("Cannot safely bind photo to slot: "+name)
    return "tnPhotoIndex",(node["start"],node["open_end"],new)

def large_svg(node):
    if node["tag"]!="svg" or node["end"] is None:
        return False
    a=node["attrs"]
    view=(a.get("viewbox") or "").replace(","," ").split()
    try:
        if len(view)==4:
            return float(view[2])>=160 and float(view[3])>=70
        return float(a.get("width","0"))>=160 and float(a.get("height","0"))>=70
    except (ValueError,TypeError):
        return False

def visual_component(node):
    return node["end"]==node["open_end"] and bool(re.fullmatch(
        r"(?:car|auto|vehicle|design|concept|detail|studio)?(?:visual|silhouette|outline|sketch|illustration|diagram)",node["tag"]))

def photo_img(expr,attrs=None):
    attrs=attrs or {}
    kept=[]
    for k,v in attrs.items():
        if k in ("v-if","v-else-if","v-else","v-for",":key","v-bind:key","data-tn-motion","aria-hidden"):
            kept.append(" "+k+('="'+escape(v,quote=True)+'"' if v is not None else ""))
    classes="tn-photo-repair "+(attrs.get("class") or "")
    return '<img class="'+escape(classes.strip(),quote=True)+'" :src="'+escape(expr,quote=True)+'" alt="Иллюстративная автомобильная фотография" loading="lazy" decoding="async"'+''.join(kept)+' />'

def patch_section(markup,section,photo_count):
    parsed=FilmMarkup(markup)
    edits=[]
    replaced=[]
    covered=[]
    slot_edits={}
    def add(a,b,value,role):
        edits.append((a,b,value))
        covered.append((a,b))
        replaced.append(role)
    def in_covered(n):
        return any(a<=n["start"] and n["end"]<=b for a,b in covered)
    def expression(slot,offset):
        idx,edit=slot_index(markup,slot)
        if edit:
            slot_edits[slot["start"]]=edit
        return f"tnRepairPhotos[(({idx}) + {offset}) % {photo_count}]"
    # The visual slots contain only imagery; preserve the separate caption slot.
    for n in parsed.nodes:
        role=slot_name(n)
        if role not in ("visual","mobile-visual") or n["end"] is None:
            continue
        if not any(p["tag"]=="scenestory" for p in parents(n)):
            continue
        children=[c for c in parsed.nodes if c["end"] is not None and n["open_end"]<=c["start"]<n["close_start"]]
        if any(c["tag"]=="img" for c in children):
            continue
        # A visual slot can be an SVG, CSS illustration or a small custom
        # visual component. It does not own the narrative chapter text.
        if not children or any(c["tag"] in ("a","button","input","form","h1","h2","h3","video","canvas") for c in children):
            continue
        add(n["open_end"],n["close_start"],photo_img(expression(n,3)),"story:"+role)
    for n in parsed.nodes:
        if n["end"] is None or in_covered(n) or not (large_svg(n) or visual_component(n)):
            continue
        ancestors=list(parents(n))
        if any(p["tag"] in ("svg","button","a","nav","header","footer") for p in ancestors):
            continue
        if any(p["tag"]=="scenestory" for p in ancestors):
            continue
        slot=next((p for p in ancestors if slot_name(p)=="slide"),None)
        if slot and any(p["tag"]=="scenecarousel" for p in parents(slot)):
            # Visual cards may live in projects/services/design, not just
            # the semantic gallery. Keep the existing slot text and controls.
            role="gallery" if section=="gallery" else "carousel:"+section
            offset=0 if section=="gallery" else 3
            add(n["start"],n["end"],photo_img(expression(slot,offset),n["attrs"]),role)
        elif section!="gallery" and not slot and not any("v-for" in p["attrs"] for p in [n,*ancestors]):
            add(n["start"],n["end"],photo_img(f"tnRepairPhotos[{(len(replaced)+1)%photo_count}]",n["attrs"]),"editorial")
    if section=="gallery" and "gallery" not in replaced:
        return markup,[]
    if edits:
        # A visible disclosure prevents stock reference photos from being
        # mistaken for photographs of the fictional branded concept itself.
        end=next((n["close_start"] for n in parsed.nodes if n["tag"]=="section" and n["attrs"].get("id")==section),None)
        if end is None:
            raise ValueError("Missing semantic section closing tag: "+section)
        edits.append((end,end,'<p class="tn-photo-repair-label">Фотографии — иллюстративные референсы автомобильного дизайна.</p>'))
    edits.extend(slot_edits.values())
    for a,b,value in sorted(edits,reverse=True):
        markup=markup[:a]+value+markup[b:]
    return markup,replaced

def patch_sources(files,photo_paths):
    if len(photo_paths)<6:
        raise ValueError("Offline photography repair needs six or more saved photos.")
    if any("tnRepairPhotos" in value or "tnPhotoIndex" in value for value in files.values()):
        raise ValueError("Photo repair identifiers already present; use original archive.")
    locations=discover(files)
    changes={}
    roles=[]
    for section,(name,start,end) in locations.items():
        if section in ("home","contacts","reviews","header","footer"):
            continue
        block,found=patch_section(files[name][start:end],section,len(photo_paths))
        if found:
            roles.extend(found)
            changes.setdefault(name,[]).append((start,end,block))
            print("OFFLINE_PHOTO_SECTION: "+section+"; "+", ".join(found),flush=True)
    if not {"gallery","story:visual","story:mobile-visual"}.issubset(roles):
        raise ValueError("Cannot safely locate all photo placeholders. Found: "+", ".join(roles)+"; inspect original gallery/story markup.")
    result=dict(files)
    for name,edits in changes.items():
        source=result[name]
        for start,end,block in sorted(edits,reverse=True):
            source=source[:start]+block+source[end:]
        script=re.search(r"<script\b[^>]*\bsetup\b[^>]*>",source,re.I)
        if not script:
            raise ValueError("Photo repair requires Vue script setup in "+name)
        import posixpath
        imports=[]
        for i,path in enumerate(photo_paths):
            relative=posixpath.relpath(path,str(PurePosixPath(name).parent))
            if not relative.startswith("."):
                relative="./"+relative
            imports.append(f"import tnRepairPhoto{i} from {json.dumps(relative)}")
        imports.append("const tnRepairPhotos = ["+", ".join(f"tnRepairPhoto{i}" for i in range(len(photo_paths)))+"]")
        result[name]=source[:script.end()]+"\n"+"\n".join(imports)+"\n"+source[script.end():]
    result["src/style.css"]+=CSS
    old=find_block(files,"home")
    new=find_block(result,"home")
    if old[0]!=new[0] or files[old[0]][old[1]:old[2]]!=result[new[0]][new[1]:new[2]]:
        raise ValueError("Protected Hero changed; refusing recovery.")
    return result

def recover_photos(source,checkpoint,output):
    original=SiteStore(MediaLibrary(""),ModelLibrary())
    info=restore(original,source)
    if info.get("profile")!="cinema":
        raise ValueError("Expected existing cinema site.")
    saved=SiteStore(MediaLibrary(""),ModelLibrary())
    saved_info=restore(saved,checkpoint,allow_checkpoint=True)
    if saved_info.get("checkpoint") is not True or saved_info.get("profile")!="cinema":
        raise ValueError("Expected saved cinema repair checkpoint.")
    if original.models.assets!=saved.models.assets or original.models.credits!=saved.models.credits:
        raise ValueError("Checkpoint model does not match the original project.")
    if original.design_brief!=saved.design_brief or original.storyboard!=saved.storyboard:
        raise ValueError("Checkpoint belongs to another design or storyboard.")
    # Use only saved images; never accept source edits from the rejected run.
    new_photos=[p for p in saved.media.credits if p not in original.media.credits]
    for p in new_photos:
        original.media.assets[p]=saved.media.assets[p]
        original.media.credits[p]=saved.media.credits[p]
    if len(original.media.credits)>12:
        raise ValueError("Photo limit exceeded.")
    original.media.downloads=len(original.media.credits)
    photo_paths=list(original.media.credits)
    # Pexels download order is preserved in checkpoint credits.
    original.files=patch_sources(original.files,photo_paths)
    original.photo_minimum=min(6,len(photo_paths))
    original.profile="cinema"
    original.set_review("Offline targeted replacement of non-Hero illustration placeholders with credited local photography. Browser and visual acceptance remain unverified.",origin="automated_structural")
    original.export(output,info["model"],"cinema")

if __name__=="__main__":
    try:
        recover_photos(Path("/recovery-source.zip"),Path("/photo-checkpoint.zip"),Path("/output/tracknode-agent-site.zip"))
    except (ValueError, OSError, KeyError) as exc:
        # Inputs are local source archives and no network credentials are mounted.
        print("OFFLINE_PHOTO_REJECTED: "+str(exc)[:700],flush=True)
        raise SystemExit(2) from None
    print("OFFLINE_PHOTO_SOURCE_READY: full build and audit required",flush=True)
