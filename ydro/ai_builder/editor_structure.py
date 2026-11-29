"""Conservative deterministic editing of direct home-page sections."""
import re
from collections import Counter
from html import escape
from html.parser import HTMLParser

HOME = "src/App.vue"
SLUG = re.compile(r"[a-z][a-z0-9-]{0,47}")
REQUIRED = {"home", "about", "services", "benefits", "contacts"}
FIXED = {"home", "contacts", "header", "footer", "manual"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
CSS = "\n/* TrackNode editor: new semantic section */\n.tn-editor-section{padding:clamp(3rem,8vw,7rem) clamp(1.25rem,5vw,5rem);min-width:0}\n.tn-editor-section-inner{max-width:72rem;margin-inline:auto;overflow-wrap:anywhere}\n.tn-editor-section-inner h2{margin-block:0 1rem}\n.tn-editor-section-inner p{max-width:65ch;line-height:1.6}\n"

class HomeSections(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source=source
        self.offsets=[0]+[m.end() for m in re.finditer("\n",source)]
        self.stack=[]
        self.sections=[]
        self.main_count=0
        self.ids=Counter()
        self.feed(source)
        self.close()

    def source_offset(self):
        row,col=self.getpos()
        return self.offsets[row-1]+col

    def handle_starttag(self,tag,attrs):
        pairs=dict(attrs)
        if pairs.get("id"):
            self.ids[pairs["id"]]+=1
        if tag in VOID:
            return
        parent=self.stack[-1] if self.stack else None
        template=tag=="template" or bool(parent and parent["template"])
        blocked=bool(parent and parent["blocked"]) or tag in ("script","style","svg","math","pre","code") or any(k in pairs for k in ("v-if","v-else-if","v-else","v-for","v-pre","v-html","v-slot","v-bind")) or any(k.startswith(("v-slot:","#")) for k in pairs)
        is_main=tag=="main" and template and not blocked
        if is_main:
            self.main_count+=1
        slug=pairs.get("id")
        eligible=tag=="section" and parent and parent["main"] and not blocked and len(pairs)==len(attrs) and isinstance(slug,str) and SLUG.fullmatch(slug) and pairs.get("data-tn-section")==slug
        self.stack.append({"tag":tag,"start":self.source_offset(),"template":template,"blocked":blocked,"main":is_main,"slug":slug if eligible else None})

    def handle_startendtag(self,tag,attrs):
        value=dict(attrs).get("id")
        if value:
            self.ids[value]+=1

    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            node=self.stack[i]
            if node["tag"]!=tag:
                continue
            exact=i==len(self.stack)-1
            del self.stack[i:]
            if exact and node["slug"]:
                self.sections.append({"id":node["slug"],"start":node["start"],"end":self.source.index(">",self.source_offset())+1})
            return


def home_sections(files):
    raw=files.get(HOME)
    if not raw or len(raw)>64000:
        return "",[]
    source=raw.decode("utf-8")
    parser=HomeSections(source)
    if parser.main_count!=1:
        return source,[]
    rows=sorted((row for row in parser.sections if parser.ids[row["id"]]==1),key=lambda row:row["start"])
    return source,rows


def referenced(files,source,row):
    # Conservative: never delete a block with references in other source,
    # including selectors and dynamic JavaScript. False positives are safe.
    ids=HomeSections(source[row["start"]:row["end"]]).ids
    if not ids or len(ids)>40:
        return True
    pattern=re.compile(r"(?<![A-Za-z0-9_-])(?:"+"|".join(re.escape(slug) for slug in ids)+r")(?![A-Za-z0-9_-])")
    for name,value in files.items():
        if name==HOME:
            text=source[:row["start"]]+source[row["end"]:]
        elif name.startswith("src/") and name.endswith((".vue",".js",".ts",".css",".svg")) or name in ("STORYBOARD.json","PAGES.json"):
            text=value.decode("utf-8")
        else:
            continue
        if pattern.search(text):
            return True
    return False


def can_swap(source,first,second):
    return first["id"] not in FIXED and second["id"] not in FIXED and not source[first["end"]:second["start"]].strip()


def structure_catalog(files):
    source,rows=home_sections(files)
    return {"can_add":any(row["id"]=="contacts" for row in rows),"sections":[
        {"id":row["id"],"can_up":i>0 and can_swap(source,rows[i-1],row),"can_down":i+1<len(rows) and can_swap(source,row,rows[i+1]),"can_delete":row["id"] not in REQUIRED|FIXED and not row["id"].startswith("page-") and not referenced(files,source,row)}
        for i,row in enumerate(rows)]}


def plain(value,minimum,maximum):
    if not isinstance(value,str) or not minimum<=len(value.strip())<=maximum or any(c in "{}" or ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("Invalid plain text")
    return escape(value.strip(),quote=False)


def apply_structure(files,operation):
    if not isinstance(operation,dict) or operation.get("action") not in ("add","up","down","delete"):
        raise ValueError("Invalid structure operation")
    action=operation["action"]
    slug=operation.get("section_id")
    if not isinstance(slug,str) or not SLUG.fullmatch(slug):
        raise ValueError("Invalid section id")
    source,rows=home_sections(files)
    capabilities=structure_catalog(files)
    result=dict(files)
    if action=="add":
        if set(operation)!={"action","section_id","title","body"} or not capabilities["can_add"] or slug in REQUIRED|FIXED or slug.startswith("page-"):
            raise ValueError("Cannot add this section")
        pattern=re.compile(r"(?<![A-Za-z0-9_-])"+re.escape(slug)+r"(?![A-Za-z0-9_-])")
        for name,value in files.items():
            if name.startswith("src/") and name.endswith((".vue",".js",".ts",".css",".svg")) and pattern.search(value.decode("utf-8")):
                raise ValueError("Section identifier already used")
        title=plain(operation["title"],2,120)
        body=plain(operation["body"],10,1200)
        before=next(row["start"] for row in rows if row["id"]=="contacts")
        markup=f'<section id="{slug}" data-tn-section="{slug}" class="tn-editor-section"><div class="tn-editor-section-inner"><h2>{title}</h2><p>{body}</p></div></section>'
        edited=source[:before]+markup+source[before:]
        css=result.get("src/style.css",b"").decode("utf-8")
        if CSS not in css:
            result["src/style.css"]=(css+CSS).encode("utf-8")
    else:
        if set(operation)!={"action","section_id"}:
            raise ValueError("Invalid structure operation")
        idx=next((i for i,row in enumerate(rows) if row["id"]==slug),None)
        if idx is None or not capabilities["sections"][idx]["can_"+action]:
            raise ValueError("Section is protected or operation unavailable")
        row=rows[idx]
        if action=="delete":
            edited=source[:row["start"]]+source[row["end"]:]
        else:
            i=idx-1 if action=="up" else idx
            first,second=rows[i:i+2]
            edited=source[:first["start"]]+source[second["start"]:second["end"]]+source[first["end"]:second["start"]]+source[first["start"]:first["end"]]+source[second["end"]:]
    result[HOME]=edited.encode("utf-8")
    if len(result[HOME])>64000 or len(result.get("src/style.css",b""))>64000 or sum(map(len,result.values()))>40*1024*1024:
        raise ValueError("Edited source exceeds limits")
    return result
