"""Source heuristics: enforce structural requirements, not artistic quality."""
import re
import posixpath
from html.parser import HTMLParser
from pathlib import PurePosixPath

REQUIRED_SECTIONS = ("home", "about", "services", "benefits", "contacts")


class _VueStructure(HTMLParser):
    """Bounded template structure reader used for component placement checks."""
    def __init__(self, semantic_only=False):
        super().__init__(convert_charrefs=False)
        self.semantic_only=semantic_only
        self.stack=[]
        self.uses=[]
        self.sections=[]

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        parent=self.stack[-1] if self.stack else None
        active=parent[1] if parent else None
        marker=attrs.get("data-tn-section") or (None if self.semantic_only else attrs.get("data-tn-scene"))
        if marker and tag not in ("script","style"):
            active=marker
            self.sections.append(marker)
        if tag.lower() not in ("template",) and tag[:1].isalpha() and tag.lower() not in {"main","section","div","span","header","footer","nav","a","p","h1","h2","h3","figure","figcaption","img","button","ul","li","article"}:
            self.uses.append((tag,active))
        if tag not in {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}:
            self.stack.append((tag,active))

    def handle_startendtag(self, tag, attrs):
        attrs=dict(attrs)
        if tag.lower() not in {"img","input","br"}:
            parent=self.stack[-1] if self.stack else None
            self.uses.append((tag, parent[1] if parent else None))

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                return


def scene_component_locations(files, targets, allowed_sections, *, semantic_only=False):
    """Resolve local Vue imports and report trusted scene component placement."""
    imports={}
    parsed={}
    for path,source in files.items():
        if not path.startswith("src/") or not path.endswith(".vue"):
            continue
        parser=_VueStructure(semantic_only=semantic_only)
        try:
            parser.feed(source); parser.close()
        except Exception:
            continue
        parsed[path]=parser
        imports[path]={name: posixpath.normpath(str(PurePosixPath(path).parent.joinpath(rel))).replace("\\","/")
                       for name,rel in re.findall(r"import\s+([A-Z][A-Za-z0-9_]*)\s+from\s+['\"](\.?\.?/[^'\"]+\.vue)['\"]",source)}
    result=[]
    def walk(path, inherited=None, trail=()):
        if path in trail or path not in parsed:
            return
        parser=parsed[path]
        for name,active in parser.uses:
            current=active or inherited
            child=next((value for key,value in imports.get(path,{}).items() if key.lower()==name.lower()),None)
            target=next((item for item in targets if item.lower()==name.lower() or (semantic_only and child=="src/components/"+item+".vue")),None)
            if target:
                result.append({"component":target,"file":path,"section":current,"valid":current in allowed_sections})
            if child:
                walk(child,current,trail+(path,))
    if "src/App.vue" in parsed:
        walk("src/App.vue")
    else:
        for path in parsed:
            walk(path)
    return result

def literal_attribute(tag, name, value):
    return bool(re.search(r"(?<![\w:-])" + re.escape(name) + r"\s*=\s*(['\"])" + re.escape(value) + r"\1", tag))

class _DuplicateAttributes(HTMLParser):
    """Keep the original attribute tokens; dict(attrs) silently loses duplicates."""
    def __init__(self, path):
        super().__init__(convert_charrefs=False)
        self.path=path
        self.issues=[]
        self.template_depth=0
    def handle_starttag(self, tag, attrs):
        if tag=="template":
            self.template_depth+=1
        if not self.template_depth:
            return
        self.check(tag)
    def handle_endtag(self, tag):
        if tag=="template":
            self.template_depth=max(0,self.template_depth-1)
    def handle_startendtag(self, tag, attrs):
        if self.template_depth or tag=="template":
            self.check(tag)
    def check(self, tag):
        # HTMLParser lowercases attribute names. Use original tokens to match
        # Vue's exact spelling and do not confuse quoted values with attributes.
        raw=self.get_starttag_text()
        start=re.match(r"<[^\s/>]+",raw)
        if not start:
            return
        token=re.compile(r"""\s+([^\s=/>]+)(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?""")
        pos=start.end()
        seen=set()
        while pos<len(raw):
            m=token.match(raw,pos)
            if not m:
                break
            key=m.group(1)
            if key in seen:
                line,col=self.getpos()
                offset=m.start(1)
                prefix=raw[:offset]
                row=line+prefix.count("\n")
                column=(len(prefix.rsplit("\n",1)[-1])+1 if "\n" in prefix else col+offset+1)
                self.issues.append(f"{self.path}:{row}:{column}: Duplicate attribute {key} on <{tag}>. Remove identical duplicates or merge conflicting values without losing behavior.")
            seen.add(key)
            pos=m.end()

class _SafeTemplateRepair(_DuplicateAttributes):
    """Only deterministic, local repairs; never discard conflicting values."""
    def __init__(self, source):
        super().__init__("")
        self.source=source
        self.offsets=[0]+[m.end() for m in re.finditer("\n",source)]
        self.edits=[]
        self.sections=[]
        self.active=[]
    def source_offset(self):
        line,col=self.getpos()
        return self.offsets[line-1]+col
    def check(self, tag):
        raw=self.get_starttag_text()
        start=re.match(r"<[^\s/>]+",raw)
        if not start:
            return
        token=re.compile(r"""\s+([^\s=/>]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?""")
        pos=start.end()
        matches=[]
        while pos<len(raw):
            m=token.match(raw,pos)
            if not m:
                break
            matches.append(m)
            pos=m.end()
        motion=[m for m in matches if m.group(1)=="data-tn-motion"]
        if len(motion)>1:
            values={m.group(2).strip("\"'") for m in motion if m.group(2) is not None}
            if len(values)<=1:
                keep=next((m for m in motion if m.group(2) is not None),motion[0])
                for m in motion:
                    if m is not keep:
                        self.edits.append((self.source_offset()+m.start(),self.source_offset()+m.end(),""))
        attrs=dict(self._attrs)
        if tag=="section":
            key=attrs.get("data-tn-section")
            row={"id":key,"heading":False,"component":False,"kicker":None}
            self.active.append(row)
        elif self.active:
            row=self.active[-1]
            if tag in (("h1",) if row["id"]=="home" else ("h2","h3")):
                row["heading"]=True
            if re.match(r"<[A-Z]",raw):
                row["component"]=True
            if tag=="p" and "kicker" in (attrs.get("class") or "").split() and row["kicker"] is None:
                # Promote only existing plain, visible label text, not Vue
                # expressions or invented testimonials. Preserve its attributes.
                tail=self.source[self.source_offset()+len(raw):]
                m=re.match(r"([^<>{}]{3,100})</p\s*>",tail,re.I)
                if m and m.group(1).strip() and not any(k in attrs for k in ("v-if","v-show","hidden","aria-hidden")):
                    row["kicker"]=(self.source_offset(),self.source_offset()+len(raw)+m.end())
    def handle_starttag(self, tag, attrs):
        self._attrs=attrs
        super().handle_starttag(tag,attrs)
    def handle_startendtag(self, tag, attrs):
        self._attrs=attrs
        super().handle_startendtag(tag,attrs)
    def handle_endtag(self, tag):
        if tag=="section" and self.template_depth and self.active:
            row=self.active.pop()
            if row["id"]:
                self.sections.append(row)
        super().handle_endtag(tag)

def repair_template(source, *, headings=True):
    parser=_SafeTemplateRepair(source)
    parser.feed(source);parser.close()
    edits=list(parser.edits)
    if headings:
        for row in parser.sections:
            if row["id"]=="home" or row["heading"] or row["component"] or not row["kicker"]:
                continue
            start,end=row["kicker"]
            # Edit tag names separately so motion-attribute cleanup can coexist.
            closing=source.rfind("</",start,end)
            edits.extend([(start+1,start+2,"h2"),(closing+2,closing+3,"h2")])
    for start,end,value in sorted(edits,reverse=True):
        source=source[:start]+value+source[end:]
    return source

def missing_section_heading_issues(files, planned):
    issues=[]
    for path,source in files.items():
        if not path.endswith(".vue") or path.startswith("src/pages/"):
            continue
        parser=_SafeTemplateRepair(source)
        parser.feed(source);parser.close()
        for row in parser.sections:
            if row["id"] in planned and not row["heading"] and not row["component"]:
                issues.append(f"{path}: section {row['id']} needs a visible semantic heading (h1 for home, h2/h3 otherwise).")
    return issues

def duplicate_attribute_issues(files):
    issues=[]
    for path,source in files.items():
        if path.endswith(".vue"):
            parser=_DuplicateAttributes(path)
            parser.feed(source)
            parser.close()
            issues.extend(parser.issues)
    return issues

def quality_issues(files, profile, *, compiled_caption_count=None):
    issues=duplicate_attribute_issues(files)
    app=files.get("src/App.vue","")
    footer=files.get("src/components/SiteFooter.vue","")
    header=files.get("src/components/SiteHeader.vue","")
    source="\n".join(v for p,v in files.items() if p.endswith(".vue"))
    # Vite does not rewrite runtime strings such as ./media/foo.webp in
    # template attributes or data arrays. Local media must be imported.
    if re.search(r"(?:src|image|poster|background(?:Image)?|url)\s*[:=]\s*['\"](?:\.\.?/)?media/", source, re.I):
        issues.append("Import local src/media assets from JavaScript/Vue modules; do not use runtime ./media/... strings.")
    styles="\n".join(v for p,v in files.items() if p.endswith((".vue",".css")))
    if re.search(r"overflow-x\s*:\s*(?:auto|scroll)", styles, re.I) and not re.search(r"scrollbar-width\s*:\s*none|::-webkit-scrollbar\s*\{[^}]*display\s*:\s*none", styles, re.I|re.S):
        issues.append("Do not expose a visible horizontal scrollbar; make tables responsive or use the trusted SceneCarousel contract.")
    if not re.search(r"<header\b[^>]*\bdata-tn-header\b",header) or not re.search(r"<nav\b",header):
        issues.append("Create SiteHeader.vue with <header data-tn-header> and semantic navigation.")
    if not re.search(r"\bimport\s+SiteHeader\s+from\s+['\"]\./components/SiteHeader\.vue['\"]",app) or not re.search(r"<SiteHeader\b",app):
        issues.append("Import and render SiteHeader in App.vue before main.")
    if not re.search(r"<main\b",app):
        issues.append("App.vue must contain a main element wrapping the landing sections.")
    tags=re.findall(r"<section\b[^>]*>",source)
    for key in REQUIRED_SECTIONS:
        if not any(literal_attribute(tag,"id",key) and literal_attribute(tag,"data-tn-section",key) for tag in tags):
            issues.append("Add a distinct section with id="+key+" and data-tn-section="+key+".")
    if not re.search(r"<h1\b",source):
        issues.append("Hero needs an actual h1 heading.")
    # A full-bleed editorial hero may intentionally place readable content
    # above a local image/veil. The browser contract accepts that composition;
    # split heroes still need separate, bounded media and content boxes.
    if re.search(r"class\s*=\s*['\"][^'\"]*hero-media[^'\"]*['\"]",source) and not re.search(r"class\s*=\s*['\"][^'\"]*hero-veil[^'\"]*['\"]",source):
        issues.append("Hero media overlays require a local .hero-veil behind readable hero content.")
    for key in ("home","about","services","contacts"):
        if not literal_attribute(header,"href","#"+key):
            issues.append("Header must link to #"+key+" with a literal anchor.")
    if not re.search(r"\bdata-tn-service\b",source):
        issues.append("Mark real service/product cards with data-tn-service (at least three rendered cards).")
    nav_tag=re.search(r"<nav\b[^>]*>", header, re.S)
    if nav_tag and re.search(r"\bv-if\s*=", nav_tag.group(0)):
        issues.append("Keep the semantic header nav mounted; do not use v-if on nav. The trusted mobile navigation runtime controls visibility.")
    menu_toggle=re.search(r"<button\b[^>]*\bdata-tn-menu-toggle\b[^>]*>", header, re.S)
    if menu_toggle:
        toggle_tag=menu_toggle.group(0)
        if not re.search(r"(?:v-bind:|:)aria-expanded\s*=", toggle_tag):
            issues.append("Bind aria-expanded to the live mobile menu state; a literal aria-expanded value breaks menu verification.")
        if not re.search(r"aria-controls\s*=", toggle_tag):
            issues.append("Mobile menu toggle must have aria-controls pointing to the navigation element.")
    if not re.search(r"<footer\b[^>]*\bdata-tn-footer\b",footer):
        issues.append("Create src/components/SiteFooter.vue with <footer data-tn-footer>.")
    if not re.search(r"<SiteFooter\b|<site-footer\b",app):
        issues.append("Render SiteFooter in App.vue after the main content.")
    if not re.search(r"\bimport\s+SiteFooter\s+from\s+['\"]\./components/SiteFooter\.vue['\"]",app):
        issues.append("Import SiteFooter from ./components/SiteFooter.vue in App.vue.")
    if not re.search(r"<a\b|<nav\b",footer):
        issues.append("Footer needs useful navigation or contact links, not only copyright.")
    # The trusted model renderer already eases motion; a second page-scroll
    # controller competes with it. Reject obvious Lenis imports on model pages.
    if re.search(r"<CinemaModel\b",source):
        scripts="\n".join(v for p,v in files.items() if p.endswith((".vue",".js",".ts")))
        if re.search(r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?)['"]lenis(?:/[^'"]*)?['"]""",scripts,re.I):
            issues.append("Remove Lenis from pages with CinemaModel; use native scroll and the trusted model renderer.")
    if profile=="cinema":
        # A primary 3D Hero is a film contract, not a decorative model embed.
        home_match=re.search(r"<section\b(?=[^>]*\bid\s*=\s*['\"]home['\"])[^>]*>(.*?)</section>",app,re.S)
        home=home_match.group(1) if home_match else ""
        has_model=bool(re.search(r"<CinemaModel\b",source))
        model_in_home=bool(re.search(r"<CinemaModel\b",home))
        if has_model and not model_in_home:
            issues.append("A primary CinemaModel must be rendered inside the home Hero, not only in a later section.")
        if model_in_home:
            if len(re.findall(r"<CinemaModel\b",home))!=1:
                issues.append("The film Hero must contain exactly one persistent primary CinemaModel.")
            if not re.search(r'class\s*=\s*["\'][^"\']*\bhero-stage\b',home):
                issues.append("The film Hero needs one full-screen .hero-stage containing the primary CinemaModel.")
            if not re.search(r'class\s*=\s*["\'][^"\']*\bhero-content\b',home):
                issues.append("The film Hero needs a semantic .hero-content overlay.")
            if not re.search(r'class\s*=\s*["\'][^"\']*\btn-film-captions\b',home):
                issues.append("Add the five-beat .tn-film-captions overlay to the Hero.")
            caption_tags=re.findall(r'<[^>]*\bdata-tn-film-caption\b[^>]*>',home)
            expected=compiled_caption_count if compiled_caption_count is not None else 5
            if len(caption_tags)!=expected or not 1<=expected<=5:
                issues.append(f"The film Hero requires {expected} independent scroll captions (1–5).")
            else:
                intervals=[]
                for tag in caption_tags:
                    start=re.search(r"data-tn-film-start\s*=\s*['\"](0(?:\.\d+)?|1(?:\.0+)?)['\"]",tag)
                    end=re.search(r"data-tn-film-end\s*=\s*['\"](0(?:\.\d+)?|1(?:\.0+)?)['\"]",tag)
                    if not start or not end:
                        intervals=[]
                        break
                    a,b=float(start.group(1)),float(end.group(1))
                    if not 0<=a<b<=1:
                        intervals=[]
                        break
                    intervals.append((a,b))
                if len(intervals)!=expected or intervals[0][0]!=0 or (expected>1 and intervals[-1][1]!=1) or any(intervals[i][1]>intervals[i+1][0] for i in range(expected-1)):
                    issues.append("Hero captions need ordered, non-overlapping scroll intervals.")
        # A custom desktop SceneStory visual is not enough: each chapter needs a
        # matching mobile visual slot or the mobile story silently renders empty.
        if re.search(r"<SceneStory\b",app) and re.search(r"<template\s+#visual\b",app):
            if not re.search(r"<template\s+#mobile-visual\b",app):
                issues.append("SceneStory custom #visual requires a per-chapter #mobile-visual slot; otherwise mobile chapters render empty.")
        source="\n".join(v for p,v in files.items() if p.endswith((".vue",".js",".ts")))
        scenes=set(re.findall(r'\bdata-tn-scene\s*=\s*["\']([a-zA-Z0-9_-]+)["\']',source))
        if len(scenes)<3:
            issues.append("Mark at least 3 distinct cinematic chapters with literal data-tn-scene names.")
        if not re.search(r"from\s*['\"]gsap/ScrollTrigger['\"]",source):
            issues.append("Import GSAP ScrollTrigger for real scroll-driven scenes.")
        if not re.search(r"\bscrub\s*:\s*(?:true|[0-9]+(?:\.[0-9]+)?)\b",source):
            issues.append("Implement a scrubbed scroll timeline, not only on-enter fade-ins.")
        if len(re.findall(r"\bdata-tn-motion\b",source))<2:
            issues.append("Mark at least two actually animated visual layers with data-tn-motion.")
    return issues
