"""Local, license-safe component contracts for the TrackNode design engine.

This is a recipe registry, not a remote package index. Every entry is backed by
an existing trusted runtime primitive or native CSS/Vue implementation.
"""
from dataclasses import dataclass, asdict
import re

VERSION = "1.0.0"
SUPPORTED_CATEGORIES = (
    "Navigation", "Hero", "Services", "Products", "Gallery", "Testimonials",
    "Pricing", "FAQ", "Forms", "Contacts", "Footer", "Backgrounds",
    "Text Effects", "Card Effects", "Scroll Effects", "3D Effects", "Microinteractions",
)

@dataclass(frozen=True)
class Component:
    id: str
    name: str
    category: str
    purpose: str
    source: str = "TrackNode native"
    license: str = "MIT"
    source_version: str = "1.0.0"
    dependencies: tuple = ()
    params: tuple = ()
    usage: str = "Use the documented semantic HTML/Vue recipe with literal classes."
    mobile: str = "responsive"
    load: str = "low"
    test_status: str = "contract-tested"
    implementation: str = "native"

def _component(cid, name, category, purpose, *, deps=(), params=(), load="low", implementation="native"):
    return Component(cid, name, category, purpose, dependencies=deps, params=params,
                     load=load, implementation=implementation)

_SPECS = (
    ("Navigation", "Header", "semantic responsive site navigation"), ("Navigation", "Mobile menu", "accessible compact navigation"),
    ("Navigation", "Breadcrumbs", "hierarchical page context"), ("Hero", "Editorial hero", "headline, lede and primary action"),
    ("Hero", "Split hero", "copy and visual two-column introduction"), ("Hero", "Object hero", "single protected product stage"),
    ("Services", "Service grid", "scannable service offerings"), ("Services", "Service timeline", "ordered service process"),
    ("Services", "Service comparison", "side-by-side service distinctions"), ("Products", "Product grid", "responsive product catalogue"),
    ("Products", "Product feature", "focused product benefit"), ("Products", "Product detail", "product facts and action"),
    ("Gallery", "Scene carousel", "keyboard and touch image sequence"), ("Gallery", "Mosaic gallery", "editorial image mosaic"),
    ("Gallery", "Lightbox trigger", "accessible image enlargement trigger"), ("Testimonials", "Review cards", "honest customer quote layout"),
    ("Testimonials", "Review carousel", "bounded review sequence"), ("Testimonials", "Trust metrics", "proof metrics without fabrication"),
    ("Pricing", "Pricing cards", "clear tier comparison"), ("Pricing", "Price emphasis", "single offer emphasis"),
    ("Pricing", "Feature matrix", "plan feature matrix"), ("FAQ", "Disclosure list", "native keyboard FAQ disclosure"),
    ("FAQ", "FAQ grid", "grouped frequently asked questions"), ("FAQ", "Inline answer", "in-flow answer reveal"),
    ("Forms", "Contact form", "honest contact request surface"), ("Forms", "Field group", "labeled accessible fields"),
    ("Forms", "Form status", "non-fake submission status"), ("Contacts", "Contact group", "trusted public contact links"),
    ("Contacts", "Address panel", "address and opening details"), ("Contacts", "Social links", "explicit external contact links"),
    ("Footer", "Site footer", "closing navigation and legal content"), ("Footer", "Footer columns", "grouped footer links"),
    ("Footer", "Footer CTA", "final conversion prompt"), ("Backgrounds", "Gradient wash", "subtle native background depth"),
    ("Backgrounds", "Grid texture", "low-cost editorial grid texture"), ("Backgrounds", "Film grain", "restrained cinematic texture"),
    ("Text Effects", "Kicker label", "small uppercase section marker"), ("Text Effects", "Display reveal", "reduced-motion-safe text entrance"),
    ("Text Effects", "Gradient text", "controlled display accent"), ("Card Effects", "Lift card", "hover/focus elevation"),
    ("Card Effects", "Border card", "quiet editorial card boundary"), ("Card Effects", "Media card", "image-led content card"),
    ("Scroll Effects", "Progress rail", "reading progress indicator"), ("Scroll Effects", "Story chapters", "cinematic chapter progression"),
    ("Scroll Effects", "Reveal sections", "intersection-based section reveal"), ("3D Effects", "Cinema model", "trusted single model stage"),
    ("3D Effects", "Hero object", "procedural protected object stage"), ("3D Effects", "Depth panel", "CSS depth without extra renderer"),
    ("Microinteractions", "Button feedback", "focus and press feedback"), ("Microinteractions", "Toast status", "non-blocking status message"),
    ("Microinteractions", "Cursor cue", "pointer cue with reduced motion fallback"),
)

COMPONENTS = tuple(_component("TN-C%03d" % (i + 1), name, category, purpose,
                              deps=("Vue 3" if category in ("Navigation", "FAQ", "Gallery", "3D Effects") else "CSS",),
                              params=("variant", "className"),
                              load="medium" if category in ("3D Effects", "Scroll Effects") else "low",
                              implementation="trusted-vue" if name in ("Scene carousel", "Cinema model", "Hero object", "Disclosure list", "Header") else "native-css")
                      for i, (category, name, purpose) in enumerate(_SPECS))

def validate_registry():
    errors = []
    ids = [c.id for c in COMPONENTS]
    if len(COMPONENTS) < 50:
        errors.append("registry must contain at least 50 verified recipes")
    if len(ids) != len(set(ids)):
        errors.append("component IDs must be unique")
    for c in COMPONENTS:
        if c.category not in SUPPORTED_CATEGORIES:
            errors.append(f"unsupported category: {c.category}")
        if c.source != "TrackNode native" or c.license != "MIT":
            errors.append(f"unverified source/license: {c.id}")
        if not c.test_status or not c.implementation:
            errors.append(f"incomplete contract: {c.id}")
        if re.search(r"https?://|cdn|npm install", c.usage, re.I):
            errors.append(f"remote dependency in usage: {c.id}")
    return tuple(errors)

def select_components(*, brief="", subject_type="", profile="", max_items=12):
    """Select a compact deterministic context; never returns the full catalog."""
    text = f"{brief} {subject_type} {profile}".casefold()
    wanted = {"Navigation", "Hero", "Footer"}
    if re.search(r"faq|question|вопрос", text): wanted.add("FAQ")
    if re.search(r"price|pricing|цена|тариф", text): wanted.add("Pricing")
    if re.search(r"product|товар|perfume|parfum|продукт", text): wanted.update(("Products", "Gallery"))
    if re.search(r"service|услуг|transport|residence|архитект", text): wanted.update(("Services", "Contacts"))
    if profile == "cinema": wanted.update(("Scroll Effects", "Backgrounds", "3D Effects"))
    chosen = []
    # Reserve one representative for every relevant category before filling
    # remaining slots in catalog order; this keeps the compact context useful.
    for category in SUPPORTED_CATEGORIES:
        if category in wanted:
            representative = next((c for c in COMPONENTS if c.category == category), None)
            if representative:
                chosen.append(representative)
    chosen_ids = {c.id for c in chosen}
    chosen.extend(c for c in COMPONENTS if c.category in wanted and c.id not in chosen_ids)
    chosen = chosen[:max_items]
    return chosen

def manifest(chosen):
    return {"version": VERSION, "count": len(chosen), "ids": [c.id for c in chosen],
            "categories": sorted({c.category for c in chosen}),
            "components": [asdict(c) for c in chosen]}
