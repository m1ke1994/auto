"""Multipage v1: explicit bounded page plan and trusted static Vite entries.

The model writes Vue content, never the entrypoint, navigation manifest or
Vite config. Flat .html paths work under a preview UUID and static hosting.
"""
import json
import re
from html import escape, unescape

MAX_PAGES = 5
SLUG = re.compile(r"[a-z][a-z0-9-]{0,31}")
RESERVED_SLUGS = {"index", "home", "assets", "api", "admin", "tn-pages-contract"}
TRUSTED_FILES = {"src/tn-page-main.js"}
CONTRACT_FILE = "public/tn-pages-contract.json"


def validate_pages(value):
    if not isinstance(value, list) or len(value) > MAX_PAGES:
        raise ValueError("Choose up to five additional pages.")
    result, slugs, titles = [], set(), {"главная"}
    for page in value:
        if not isinstance(page, dict) or set(page) != {"slug", "title"}:
            raise ValueError("Each page needs a slug and title.")
        slug, title = page["slug"], page["title"]
        if (not isinstance(slug, str) or not SLUG.fullmatch(slug)
                or slug in RESERVED_SLUGS or slug in slugs):
            raise ValueError("Page addresses must be unique lowercase Latin slugs, not reserved names.")
        if (not isinstance(title, str) or not 2 <= len(title.strip()) <= 80
                or any(ord(c) < 32 or ord(c) == 127 for c in title)
                or any(c in title for c in "<>{}")):
            raise ValueError("Page title must be plain text, 2–80 characters.")
        title = title.strip()
        if title.casefold() in titles:
            raise ValueError("Page titles must be unique.")
        slugs.add(slug)
        titles.add(title.casefold())
        result.append({"slug": slug, "title": title})
    return result


def page_file(slug):
    return "src/pages/" + slug + ".vue"


def contract(pages):
    return {"version": 1, "pages": [{"slug":"home","title":"Главная","file":"index.html"}]
            + [{**p, "file":p["slug"]+".html"} for p in validate_pages(pages)]}


def plain_text(markup):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def page_description(source):
    match = re.search(r'<p\b[^>]*\bclass\s*=\s*["\'][^"\']*\bpage-lede\b[^"\']*["\'][^>]*>(.*?)</p>', source, re.I | re.S)
    return plain_text(match.group(1))[:200] if match else ""


def page_issues(files, pages):
    if not pages:
        return []
    from section_scope import discover
    scopes=discover({k:v for k,v in files.items() if k.endswith(".vue")})
    issues = []
    header = files.get("src/components/SiteHeader.vue", "")
    footer = files.get("src/components/SiteFooter.vue", "")
    for p in pages:
        slug = p["slug"]
        path = page_file(slug)
        source = files.get(path, "")
        if not source:
            issues.append("Missing page: " + path)
            continue
        headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", source, re.I | re.S)
        if len(headings) != 1 or len(plain_text(headings[0])) < 3 or "{{" in headings[0]:
            issues.append(path + ": exactly one meaningful static h1 required.")
        if len(page_description(source)) < 20 or "{{" in page_description(source):
            issues.append(path + ": provide a descriptive static p.page-lede (20+ characters).")
        tag = re.search(r'<section\b(?=[^>]*\bid\s*=\s*["\']page-'+re.escape(slug)+r'["\'])(?=[^>]*\bdata-tn-section\s*=\s*["\']page-'+re.escape(slug)+r'["\'])[^>]*>', source)
        if not tag or not scopes.get("page-"+slug) or scopes["page-"+slug][0]!=path:
            issues.append(path + ": use a unique non-nested static section id/data-tn-section=page-" + slug + " for editing.")
        if re.search(r"<(?:SiteHeader|SiteFooter|main|CinemaModel|HeroObjectStage)\b", source, re.I):
            issues.append(path + ": shared layout and primary 3D Hero are owned by the runtime.")
        for label, component in (("header",header),("footer",footer)):
            if not re.search(r'\bhref\s*=\s*["\'](?:\./)?'+re.escape(slug)+r'\.html["\']', component):
                issues.append(label + ": missing literal link to ./" + slug + ".html")
    expected = {page_file(p["slug"]) for p in pages}
    unexpected = {p for p in files if p.startswith("src/pages/") and p.endswith(".vue")} - expected
    if unexpected:
        issues.append("Unplanned page components: " + ", ".join(sorted(unexpected)))
    return issues


def prompt_contract(pages):
    if not pages:
        return ""
    return (
        "\nMULTIPAGE CONTRACT (mandatory, real separate HTML documents, not tabs or anchors): "
        + json.dumps(pages, ensure_ascii=False)
        + "\nKeep the existing App.vue cinematic home and its required overview sections; provide a static p.hero-lede (meaningful home description) and a single h1.  "
        "Create exactly src/pages/<slug>.vue for every additional page in the plan. "
        "Each component contains substantive unique content, exactly one literal h1, a static "
        "p.page-lede describing the page, and one non-nested semantic section with literal "
        "id and data-tn-section both page-<slug>. Do not include main, header, footer, or primary 3D model "
        "in these components: trusted code wraps them in the existing SiteHeader and SiteFooter. "
        "Header/footer must work without required props. Add literal relative links ./<slug>.html "
        "to EVERY planned page in BOTH SiteHeader.vue and SiteFooter.vue; retain existing home anchors "
        "#home, #about, #services, #contacts for the home audit. The secondary entry rewrites those "
        "shared layout anchors to ./index.html#... . On secondary page content use explicit "
        "./index.html#contacts or local valid anchors, never root-relative URLs or hash routing. "
        "Use normal anchors without preventing navigation. No vue-router dependency, no arbitrary "
        "HTML entrypoints, no fake backend. Make navigation and content responsive and consistent "
        "with the brand. Reuse trusted SceneCarousel for any gallery. Secondary pages should have "
        "their own composition and content, not duplicate the landing page. Use unique section IDs "
        "across the entire project. The trusted exporter owns all page entries, titles and Vite inputs."
    )


def add_entries(trusted, files, pages, *, contacts=False, checkpoint=False):
    if not pages:
        return
    pages = validate_pages(pages)
    manifest = contract(pages)
    trusted[CONTRACT_FILE] = json.dumps(manifest, ensure_ascii=False)
    trusted["PAGES.json"] = json.dumps(pages, ensure_ascii=False)
    # Even checkpoints retain the entire plan, but may be missing page content.
    inputs = [p["file"] for p in manifest["pages"]]
    trusted["vite.config.js"] = (
        "import {defineConfig} from 'vite';\nimport vue from '@vitejs/plugin-vue';\n"
        "export default defineConfig({plugins:[vue()],base:'./',build:{rollupOptions:{input:"
        + json.dumps(inputs) + "}}});\n"
    )
    imports = ["import {createApp,h} from 'vue';", "import './style.css';",
               "import SiteHeader from './components/SiteHeader.vue';",
               "import SiteFooter from './components/SiteFooter.vue';",
               "import {installMobileNavigation} from './tn-navigation.js';",
               "import {installLandingProgress} from './landing-progress.js';",
               "import {installMotionFailsafe} from './tn-motion-failsafe.js';"]
    entries = []
    for i, p in enumerate(pages):
        slug = p["slug"]
        imports.append("import Page"+str(i)+" from './pages/"+slug+".vue';")
        entries.append(json.dumps(slug)+":Page"+str(i))
        description = page_description(files.get(page_file(slug), "")) or p["title"]
        html = trusted["index.html"]
        html = re.sub(r"<title>.*?</title>", lambda _: "<title>"+escape(p["title"])+"</title>", html, count=1, flags=re.S)
        html = re.sub(r'<meta name="description" content="[^"]*">', "", html, count=1)
        html = html.replace("</head>", '<meta name="description" content="'+escape(description, quote=True)+'"></head>', 1)
        html = html.replace("<html ", '<html data-tn-page="'+slug+'" ', 1)
        html = html.replace('src="/src/main.js"', 'src="/src/tn-page-main.js"', 1)
        trusted[slug+".html"] = html
    if contacts:
        imports.append("import {installContacts} from './tn-contacts.js';")
    main = "\n".join(imports)+"\nconst pages={"+",".join(entries)+"};\n"
    main += """const slug=document.documentElement.dataset.tnPage;
const Page=Object.hasOwn(pages,slug)?pages[slug]:null;
if(!Page)throw new Error('Unknown TrackNode page');
createApp({render:()=>[h(SiteHeader),h('main',{'data-tn-page-content':slug},[h(Page)]),h(SiteFooter)]}).mount('#app');
for(const a of document.querySelectorAll('header[data-tn-header] a[href^="#"],footer[data-tn-footer] a[href^="#"]')){
  const href=a.getAttribute('href');
  if(href&&href.length>1)a.setAttribute('href','./index.html'+href);
}
for(const a of document.querySelectorAll('header[data-tn-header] a,footer[data-tn-footer] a')){
  if(a.getAttribute('href')===slug+'.html'||a.getAttribute('href')==='./'+slug+'.html')a.setAttribute('aria-current','page');
}
"""
    if contacts:
        main += "installContacts();\n"
    main += "installLandingProgress();\ninstallMobileNavigation();\ninstallMotionFailsafe();\n"
    trusted["src/tn-page-main.js"] = main
