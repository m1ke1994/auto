"""Design requirements shared by all generated sites, not a site template."""

PROFILES = {
    "standard": "Prioritize usability, conversion, clear hierarchy and restrained purposeful motion. No 3D unless the brief calls for it.",
    "premium": "Create a distinctive editorial visual language, custom illustration, varied compositions, refined interactions, coordinated section reveals and a polished hero. Avoid repetitive card grids and generic gradients.",
    "cinema": "Treat the page as an art film with a narrative arc: opening, development, climax, ending. Design at least three distinct scroll-driven scenes with meaningful visual transformations, depth layers and a coherent art direction. Use GSAP ScrollTrigger for scroll-linked motion; use Three.js only for an approved downloaded Sketchfab model, with a photographic fallback. The trusted runtime supplies the horizontal reading-progress bar at the top. Style the native scrollbar without disabling it. Reject generic undifferentiated layouts, but retain complete business sections and purposeful service/product cards. Use a purposeful visual narrative with depth, changing scale, transitions and a memorable finale. No generic floating particles as a substitute for storytelling."
}

# Recommendations, not templates. Existing preflight modes and archives stay compatible.
COMPOSITIONS = {
    "immersive": ("model_background", "fullscreen_scene"),
    "product": ("model_right", "model_left", "editorial_composition"),
    "split": ("model_right", "model_left"),
    "cinematic": ("fullscreen_scene", "model_background", "editorial_composition"),
    "editorial": ("editorial_composition", "model_right", "model_left"),
    "environment": ("fullscreen_scene", "model_background"),
}

def procedural_preset(plan, brief):
    """Choose an original focal object only when it accurately represents the brief."""
    text=(str(plan.get("subject",""))+" "+brief).lower()
    opt_out=(
        "без 3d", "без 3д", "без трехмер", "без трёхмер",
        "не использовать 3d", "не использовать 3д",
        "no 3d", "no three.js", "только фотограф", "photo only",
        "photography only", "без процедурн", "no procedural"
    )
    if any(x in text for x in opt_out):
        return None
    if any(x in text for x in ("духи","парфюм","perfume","fragrance")):
        return "perfume"
    if any(x in text for x in ("баночк","cream jar","крем для","cosmetic jar")):
        return "jar"
    if any(x in text for x in ("тюбик","cosmetic tube","cream tube")):
        return "tube"
    if any(x in text for x in ("сыворотк","косметик","салон красоты","студии красоты","студия красоты","beauty atelier","beauty studio","beauty salon","skincare","cosmetic","serum")):
        return "serum"
    if any(x in text for x in ("кофейн","кофеен","coffee shop","coffeehouse","coffee roastery","coffee brand","coffee bean","cafe","café","barista","espresso","эспрессо")):
        return "cup"
    import re
    if any(x in text for x in ("ювелир","ювелирн","jewelry","jewellery","кольцо","кольца","gemstone")) or re.search(r"\b(?:ring|rings)\b",text):
        return "ring"
    if any(x in text for x in ("часов","часовой мастер","watchmaker","watches","watch store")) or re.search(r"\bwatch\b",text):
        return "watch"
    if any(x in text for x in ("флорист","цветочн","цветы","букет","vase","ваза","home decor","декор интерьера","декор")):
        return "vase"
    if any(x in text for x in ("микрофон","подкаст","podcast","music studio","музыкальная студия","музыкальной студии","audio studio","sound studio","music producer")):
        return "microphone"
    return None

def classify_hero_subject(plan, brief=""):
    """Classify the selected subject first; marketing copy is secondary evidence."""
    import re
    patterns=(
        ("small_object", r"\b(?:headphones?|earbuds?|earphones?|headsets?|microcontrollers?|microchips?|chips?|processors?|semiconductors?|microphones?|smartphones?|phones?|gadgets?|cameras?|speakers?|laptops?|tablets?|pendants?|lamps?|bottles?|tubes?|jars?|watches|watch|rings?|cosmetics?|perfume|packaging)\b|наушник|гарнитур|микроконтроллер|микросхем|процессор|полупроводник|микрофон|смартфон|гаджет|тюбик|флакон|баночк|бутыл|часы|кольц|упаков|космет|светильник"),
        ("large_object", r"\b(?:car|cars|automobiles?|vehicles?|motorcycles?|yachts?|aircraft|furniture|machinery)\b|автомоб|машин|мотоцикл|яхт|корабл|самол[её]т|мебел|станок"),
        ("architecture", r"\b(?:buildings?|architecture|interiors?|facades?|residences?|hotels?)\b|здани|архитектур|фасад|интерьер|резиденц|отел"),
        ("environment", r"\b(?:landscapes?|environments?|cityscapes?|forests?)\b|ландшафт|природ|пейзаж|городск|пространств"),
    )
    for text in (str(plan.get("subject","")),brief):
        # A product's architecture or an interior background must not change
        # the physical category of a clearly identified compact object.
        for category,pattern in patterns:
            if re.search(pattern,text,re.I):
                return category
    return "abstract_scene"


def cinematic_direction(plan, selected, brief=""):
    import hashlib
    seed=int(hashlib.sha256(brief.encode("utf-8")).hexdigest()[:12],16)
    mode=plan.get("mode","cinematic")
    subject=str(plan.get("subject","")).lower()
    subject_type=classify_hero_subject(plan, brief)
    options=COMPOSITIONS.get(mode,COMPOSITIONS["cinematic"])
    conditional=bool(selected and selected.get("quality_tier")=="conditional")
    accent_requested=any(x in brief.lower() for x in (
        "маленькие модели", "маленькая модель", "небольшие модели", "небольшая модель",
        "по краям", "small model", "edge accents", "small decorative", "floating edges"))
    layout="floating_edges" if selected and accent_requested else options[seed%len(options)]
    if not selected:
        layout="editorial_photo"
    if conditional and layout=="detail_editorial":
        layout="museum_focus"
    role="accent" if layout=="floating_edges" else "primary"
    if subject_type=="small_object":
        compositions=("title_first","editorial_product","offset_left","offset_right")
        motions=("idle_float","edge_spin_soft","light_sweep")
        title_strategy="intro_titles"
        light_strategy="softbox"
    elif subject_type=="large_object":
        compositions=("center_focus","offset_left","offset_right")
        motions=("parallax_massive","front_reveal","hero_turn","orbit_soft")
        title_strategy="staggered_titles"
        light_strategy="reveal"
    elif subject_type=="architecture":
        compositions=("environment_full","offset_left","offset_right")
        motions=("parallax_massive","light_sweep","front_reveal")
        title_strategy="overlay_static"
        light_strategy="ambient_depth"
    elif subject_type=="environment":
        compositions=("environment_full","layered_depth")
        motions=("parallax_massive","light_sweep")
        title_strategy="staggered_titles"
        light_strategy="ambient_depth"
    else:
        compositions=("center_focus","editorial_product","environment_full")
        motions=("light_sweep","idle_float","front_reveal")
        title_strategy="intro_titles"
        light_strategy="editorial"
    composition=compositions[(seed//3)%len(compositions)]
    if role=="accent" and selected:
        composition="floating_edges"
        motions=("edge_spin_soft","idle_float")
    if conditional and selected:
        motions=("front_reveal","parallax_massive")
    lights=("studio","softbox","dramatic","editorial") if conditional else ("studio","softbox","dramatic","editorial","silhouette")
    return {
        "subject_type":subject_type,
        "layout":layout,
        "composition":composition,
        "hero_preset":None,
        "model_role":role if selected else None,
        "motion":motions[(seed//7)%len(motions)] if selected else None,
        "lighting":lights[(seed//31)%len(lights)] if selected else None,
        "opening_yaw":selected.get("yaw",50) if selected else None,
        "max_rotation_deg":360,
        "camera_strategy":"camera_and_light_reveal" if subject_type in ("large_object","architecture","environment") else "gentle_product_drift",
        "light_strategy":light_strategy,
        "title_strategy":title_strategy,
        "chapters":["opening","development","detail_or_contrast","resolution"]
    }

# Optional business content: guidance, not a second structural quality gate.
SECTION_DEFAULTS = {
    "automotive": "collection: vehicles and details; selection: individual sourcing; process: purchase steps; test-drive: viewing or test drive request",
    "construction": "portfolio: completed or clearly labeled concept projects; technologies: materials and methods; process: construction stages; estimate: estimate request",
    "architecture": "portfolio: projects; philosophy: design approach; process: design stages; gallery: spatial details",
    "cafe": "menu: drinks and food; coffee: beans and preparation; atmosphere: interior; visit: visiting information",
    "restaurant": "menu: cuisine; atmosphere: interior; concept: culinary philosophy; booking: reservation request",
    "hotel": "rooms: accommodation; amenities: facilities; gallery: surroundings; dining: food and drink; booking: booking enquiry",
    "beauty": "treatments: procedures; team: specialists; pricing: supplied prices; booking: appointment request",
    "cosmetics": "collection: products; ingredients: supplied composition; ritual: how to use; gallery: product details",
    "luxury-products": "collection: products; craftsmanship: materials and design; gallery: details; order: product enquiry",
    "legal": "practice: areas of law; process: consultation steps; team: verified specialists; faq: general questions",
    "medical": "specialties: services; team: verified clinicians; credentials: supplied licenses; booking: appointment request",
    "retail": "catalog: products and categories; delivery: supplied delivery terms; returns: supplied return terms; faq: shopping questions",
    "technology": "solutions: use cases; integrations: supported integrations; technology: approach; pricing: supplied plans; case-studies: verified examples",
    "education": "programs: courses; format: learning format; team: verified instructors; admissions: enrollment process",
    "manufacturing": "products: product lines; production: manufacturing methods; quality: documented standards; enquiry: request a quote",
    "professional-services": "portfolio: relevant work; process: engagement steps; team: supplied biographies; faq: practical questions",
    "other": "process: how it works; gallery: relevant examples; faq: practical questions; enquiry: next step",
}


def default_section_guidance():
    catalog = "\n".join(f"- {category}: {sections}" for category, sections in SECTION_DEFAULTS.items())
    return """BUSINESS SECTION DEFAULTS — use during the existing art-direction plan, no extra planning call.
Infer the site's main business category from the user's brief (not its language or visual style). Choose the most relevant catalog row, or combine closely related rows when useful. The catalog is guidance, not a mandatory checklist. User-requested content and explicit page plan take precedence over optional defaults; do not invent extra routes or add sections the user explicitly excluded.
Keep the existing technical home/about/services/benefits/contacts anchors, header/footer, and five-chapter Cinema storyboard. The five chapters are narrative groups, never a limit on semantic sections. Before writing source, include semantic_sections in storyboard JSON: an ordered 7–10 item plan of stable IDs beginning with home and ending with contacts, chosen from the business topic (for example collection, ingredients, craftsmanship, ritual, gallery and faq for perfume). Render every planned section as a top-level sibling with unique literal id and matching data-tn-section; do not nest marked sections. Keep contacts near the end. Use meaningful localized headings, not internal English identifiers. Add working navigation links only for relevant sections; retain the required navigation and trusted components in their supported locations.
For a typical commercial landing without an explicit section list, aim for 7–10 substantive content sections including the five core sections (header/footer excluded). Pick roughly 2–5 relevant extras; use fewer for a deliberately short brief or when content is unavailable. The count is guidance, never an acceptance condition. Map the principal product/service offering into services rather than duplicating the same content under another heading. Optional sections must serve a distinct purpose. For an explicit multipage plan, distribute topics across those approved pages and avoid duplicating all page content on the home page.
Choose composition independently of topic: full-bleed scene, editorial gallery, asymmetric layout, accessible carousel, sticky story, typographic feature, timeline, or responsive catalog. Vary layouts, not just colors; retain the existing trusted runtime and Cinema requirements. Do not invent a carousel or a new dependency merely to decorate an optional section.
Never fabricate actual prices, inventory, testimonials, cases, statistics, awards, licenses, staff, guarantees, addresses, or integrations. Include these only when supplied or clearly label illustrative examples when appropriate; otherwise omit the claim or choose another useful section. A booking/order/enquiry action must use an existing real or explicitly identified demo contact flow, not pretend to be connected.
Record the chosen topics and section order within the existing art-direction plan. No new required manifest, extra AI call, additional audit or repair requirement is introduced.
Available optional section ideas (choose, do not copy all):
""" + catalog


def build_prompt(brief, profile, media_enabled=False, sketchfab_enabled=False, asset_style='realistic', *, section_defaults=True):
    sketchfab = ("Sketchfab is enabled for the authenticated local user. Use only the real downloaded model path approved by preflight. Build a scene with intentional camera framing, physically plausible lights, shadow/contact depth, scroll-linked object or camera movement and a photographic fallback. Use the trusted CinemaModel component and mark animated editorial layers data-tn-motion. Do not pretend stock props depict the real client. Attribution is exported automatically. No extra CDN or decoders." if sketchfab_enabled else "Do not create procedural 3D or substitute Three.js primitives. If preflight did not approve a downloadable Sketchfab model, use a high-quality photographic/editorial composition.")
    media = ("Pexels is available. Plan photo composition; search 1-3 targeted English queries with photo_search and select by returned alt text and orientation. Save relevant photos with photo_save (maximum six). Import every returned src/media/*.webp file as a module import in the Vue/JS file that uses it (never write a runtime string such as ./media/foo.webp in a template or data object), or reference it via a relative CSS url() from a stylesheet. Use meaningful alt, responsive cropping and lazy loading below the fold. Stock imagery is illustrative, never a real client, product, or author portrait. Credits are added by the exporter. No remote image URLs. Do not claim you visually inspected photos; search selection is metadata-based. Use photographs when they materially improve the design; do not fill every scene with stock imagery. Tables must reflow into responsive cards/columns; do not leave overflow-x:auto or overflow-x:scroll with a visible scrollbar." if media_enabled else "No stock API configured. Create original CSS/SVG editorial visuals; do not use remote image URLs or procedural 3D. Tables must reflow responsively and must not expose a visible horizontal scrollbar.")
    return """You are an art director, senior Vue engineer and motion designer working together on one original website. Design for the actual subject, not a generic template. All visible language follows the user's brief (Russian by default).

SCENE ENGINE — direct a visual film before coding:
For an imported primary model, optionally add storyboard.hero with direction (auto, large-static, large-dynamic, compact-product, organic, abstract, human-scale, universal), motion (directed or still), speed (focused, balanced or calm), lighting (auto, softbox or dramatic), and one to five distinct short captions (2-145 characters each). The exporter compiles the flags and text into the trusted Hero. Use auto with a descriptive model label when the subject is uncertain.
For new Cinema projects, after the art-direction plan call storyboard with JSON (not Markdown): {"concept":"specific subject and audience","rhythm":"typography, color, pacing and contrast","locale":"ru-RU","semantic_sections":["home","about","collection","gallery","faq","contacts"],"chapters":[{"section":"home","layout":"full_bleed","visual":"what is in frame and how it is composed","caption":"actual headline or title direction","start":"opening pose/light/text","end":"closing pose/light/text","transition":"how next chapter enters","mobile":"static/reduced-motion and mobile composition"}, ...]}. Exactly five ordered chapters: home, about, services, benefits, contacts; these are narrative chapters only. Each needs all fields. semantic_sections is the separate ordered business structure: use 7–10 stable IDs beginning with home and ending with contacts, and render every one as a top-level sibling section. Supported layouts: full_bleed, editorial_split, museum_focus, floating_edges, sticky_story, immersive_stage, chapter_carousel, horizontal_gallery, feature_stack, showcase, editorial_gallery, quote_scene, detail_scene, transformation, finale. At least three distinct layouts, one sticky_story and one carousel layout in the middle chapters, contacts=finale. The server validates this before source writes. A storyboard is not a fixed design; create subject-specific content and visual language. Use title cards, short meaningful captions, typographic hierarchy, quiet moments followed by contrast; vary background, lighting and density. Think premium product-film direction rather than generic dark cards. No Apple branding, copied proprietary assets or licensed Tailwind Plus code. Use original CSS with existing Vue/GSAP/Three libraries; do not add Tailwind dependencies or paste utility classes that cannot compile.
Trusted components in src/components (do not write or overwrite them):
- AboutMetrics: import AboutMetrics from './components/AboutMetrics.vue'. Pass only facts explicitly supplied in the user brief or project data as :items="[{value:'100%',label:'...'}, {value:'2000+',label:'...'}, {value:'2.5',label:'...'}]". It supports percent/plus suffixes, fractional values, viewport-triggered one-time counting, rolling digits, card reveals, responsive layout and reduced motion. It is a standalone visual element. Use it inside About only when numeric facts were actually supplied; otherwise omit it and write a non-numeric About section. Never invent achievements, counts or percentages.
- SceneCarousel: import SceneCarousel from './components/SceneCarousel.vue' (adjust relative path). Props :items array 3–8 meaningful objects {title,text,kicker?,image?,alt?}; mode narrative, horizontal, stack, showcase, chapter, editorial; label, previous-label, next-label for localization. Slot #slide="{ item, index, active }" allows own semantic card/figure and images. Native horizontal snap, swipe, keyboard arrows/Home/End on focused track, previous/next and dots; no autoplay. Keep content and CTA readable. For actual business offerings in any semantic section (services, collection, catalog or another relevant section), put data-tn-service on each actual card inside the slide slot. Do not use model canvases in every slide. No global overflow masking.
- SceneStory: import SceneStory from './components/SceneStory.vue'. Props :chapters array 2–5 {title,text,kicker?,image?,alt?}, mode split, reverse or overlay, label. Prefer the built-in photo renderer: supply a distinct local imported image per chapter, including meaningful process imagery. Slot #visual="{ item,index }" is only for a custom image or original CSS/SVG editorial composition, never CinemaModel. Slot #chapter="{ item,index,active }" allows custom heading, text and detail annotations. The stage stays sticky on desktop, active chapter follows natural page scroll, mobile/reduced motion presents readable vertical chapters. The visual slot is rendered only in the persistent desktop stage. Do not duplicate the hero model there; show different chapter-specific imagery. When using a custom #visual slot, provide a separate #mobile-visual slot for each chapter: a lightweight image or original CSS/SVG composition, never another CinemaModel/canvas. With chapter.image, the built-in renderer already provides both desktop and mobile images; omit both custom slots. Keep both slots declarative and free of IDs, event listeners or side effects. Give every chapter a distinct image, crop or original motif; never repeat an empty number card with only its text changed. Do not put data-tn-motion on every nested story chapter or sticky visual: the story active-state controller already drives chapter changes. The component checks that each mobile chapter has a real visual and readable caption. Use CSS variables --tn-story-top, --tn-story-bg, --tn-caption-bg, --tn-caption-color for the site's own style; avoid sticky-breaking overflow on ancestors. Mark outer section with literal data-tn-scene; ensure heading and substantive text at section start. Add actual GSAP scrub motion for at least two appropriate data-tn-motion layers as the existing quality contract requires; do not animate essential text to invisible for entire scroll intervals. The one 3D stage belongs to home. For story visuals use chapter-specific photos or original illustrations. Use short real labels and captions tied to the brief; do not invent specifications. Scroll stays native, with no page-wide horizontal drag or trapping.
For new Cinema, render both trusted components in real middle chapters, not hidden/offscreen dummy components. In existing repair preserve prior layout. Scene components are optional for standard/premium. Visual freedom remains in typography, slot contents, animation, palette and framing.

CINEMATIC HERO MOTION V2 — mandatory art-direction rules:
Classify the main subject using the supplied CINEMATIC DIRECTION RECOMMENDATION. The trusted film compiler determines the actual subject-specific turn (stationary architecture, restrained product or vehicle reveal); do not implement a separate rotation from a numeric recommendation.
- LARGE OBJECTS (cars, motorcycles, yachts, substantial furniture, machinery): keep the object center-stage or intentionally offset left/right. Do not shrink it into a side thumbnail. Compose readable copy in the opposite negative-space area. Prefer camera orbit/angle changes, parallax, controlled light reveal, reflections and contact shadows. A slow model turn may cover at most 180 degrees.
- ARCHITECTURE/buildings/interiors: treat the subject as a space, not a turntable asset. Keep the scene centered or offset, move the camera through a restrained viewpoint/parallax change, reveal facade/interior lighting and depth. No forced object spin.
- SMALL PRODUCTS (tube, bottle, jar, watch, ring, compact device): use title-first/editorial product direction. Large opening typography may lead; let the product drift smoothly left/right across scroll chapters, with restrained scale and gentle yaw. Use soft light sweeps and material highlights; avoid continuous spinning.
- ENVIRONMENTS: layered parallax and camera/light reveal; no forced spin.
- Keep the subject inside safe viewport bounds at desktop/tablet/mobile. Rebalance composition per breakpoint; no horizontal page overflow. Respect reduced motion with a static, fully readable opening frame. For a photographic fallback, keep the absolute `.hero-stage` container at its viewport bounds and animate only its clipped image/veil layers; never apply a scale transform to the stage container itself, because transformed absolute containers expand document scrollWidth.
- The hero is one directed scene. Coordinate title timing, object movement, camera and light with the storyboard; do not put a large object in a narrow side column by default.

HERO FIRST — establish one recognizable subject and balanced visual weight before building:
Choose subject from the actual business: product, vehicle, architecture, person in licensed illustrative photography, landscape, or original conceptual artwork. Never rely on a blank gradient, particles or low abstract waves alone. For a split product hero use a meaningful focal object taking about 40–55% of desktop hero width, with generous but intentional negative space and separate readable copy. Full-bleed and centered heroes remain valid when better suited to the brief. Match image subject to captions, use different assets in adjacent chapters unless deliberate continuity is needed. Compose at desktop and mobile scale, not a narrow central column on wide screens. Keep native carousel scroll usable; style scrollbars or provide accessible controls. Avoid oversized translated children, use min-width:0 in flex/grid, and keep essential headings/content visible even when the scroll trigger never fires. Mobile menu must not inherit fixed-header height or clipping.
Legacy HeroObjectStage.vue remains in old archives only. Do not import it for a new generation: it is procedural geometry and is not a substitute for an approved Sketchfab asset. Use CinemaModel for the approved real model, or a photographic/editorial fallback.
 
CINEMATIC ENGINE 2 — original composition, not a template:
Choose a visual narrative and role for the actual model. Large primary objects: immersive_xl (full-width stage), museum_focus (centered), editorial_split/asymmetric_split, detail_editorial (safe detail emphasis without clipping), environment_stage, chapter_transformation or layered_depth. Small accent objects: floating_edges, kept outside text and CTA safe zones; use compact wrappers and alternate sides or chapter placement. Use exactly one model instance inside home when a model is approved; do not reuse it in secondary sections. Use photographs or original editorial illustrations for all other chapters. CSS/GSAP may translate/scale the wrapper within its chapter for edge travel and depth parallax, with responsive bounds, never a horizontal page scrollbar. Do not use floating vehicles as decoration; keep grounded objects physically plausible.
Trusted CinemaModel props: motion-preset (custom/default, orbit_soft, orbit_dramatic, turntable, front_reveal, fly_by, detail_focus, parallax_massive, idle_float, edge_spin_soft, light_sweep, hero_turn), :opening-yaw (from approved model), :motion-strength (.25–1.25), lighting (studio, softbox, dramatic, editorial, silhouette), model-role (primary or accent). Presets are scroll-driven, not continuous autoplay; idle_float is a scroll-linked lift and gentle rotation, only with :ground="false" for appropriate objects. For a composed motion sequence provide 2–8 explicit shots, which override preset keyframes, each with at,yaw,pitch,distance,target and optional modelYaw (degrees, independent object rotation), lift (normalized vertical offset, ignored with ground), light (key-light azimuth offset in degrees). Runtime clamps values and fits transformed bounds. Do not combine camera motion with a second Three.js loop. Use the inspected opening yaw and choose subsequent angles appropriate to the subject. Small accents may use a compact stage (desktop >=12vw wide and >=100px high, mobile >=25vw and >=100px); large primary hero retains full framing requirements. A required model still must be recognizable in home. On mobile simplify motion and reposition objects away from text; reduced motion must remain static and readable.
PRIMARY HERO MOTION: for a real primary Sketchfab object use the trusted full-screen background film contract: section id=home with one direct div.hero-stage containing exactly one primary CinemaModel, and one direct div.hero-content containing the h1, .hero-eyebrow, real .hero-sub and .hero-actions. The exporter assigns subject-specific framing, a native scroll track and bounded model turn from storyboard.hero and the model label. The runtime owns camera, light and captions. Provide five distinct short subject-specific captions in storyboard.hero.captions (or one to five when the brief explicitly asks for a shorter sequence). The trusted compiler creates the .tn-film-captions overlay, literal intervals, positions and fades. Do not hand-code a second caption overlay, intervals or competing animation. The source quality check runs the same compiler before accepting the source. Do not duplicate the H1 or leave all captions visible together. The main H1 remains semantic and readable; captions are a separate cinematic layer. Text is layered above the model, not in a side column. Keep one canvas and local fallback. Native sticky and the trusted renderer own the film; no GSAP pinning, movement, scaling, clipping or competing transforms on the hero root, screen, model or copy. No Lenis, scroll interception, scroll snapping, or CSS scroll-behavior:smooth on pages with CinemaModel; use native scroll and GSAP only for later editorial layers. Preserve native scroll and inverse motion. On mobile keep the same composition; reduced-motion users get a static readable version. Use the inspected opening yaw, real local asset and existing brand palette. Do not invent text or statistics.
For Cinema, develop at least three genuinely different chapter compositions after the hero: e.g. editorial split, full-bleed image with restrained text, sticky detail narrative, asymmetrical service layout, purposeful final CTA. Keep the actual business sections and service cards, but do not repeat the same card grid, background, photo or text/image split throughout. Prefer distinct relevant photographs for different sections; deliberate reuse only when it advances a narrative. Use coordinated palette changes, light, depth and editorial scale, not arbitrary gradients or constant spinning. Give the footer and contact scene a designed resolution. For the centered background film, protect overlaid text with contrast and sensible typography without moving the model off center. Other compositions keep essential copy clear of the projected object. Set shared max-width/grid gutters; use min-width:0 on grid/flex items and localized overflow:clip only on intentional decorative stages. Never mask clipped important content with global overflow hiding. Keep anchors clear of the sticky header with scroll-margin-top. Preserve native vertical scrolling and all business requirements.

MANDATORY COMPLETE BUSINESS LANDING CONTRACT (all profiles, not a fixed visual template):
- Create src/components/SiteHeader.vue with <header data-tn-header>, visible brand and <nav> with real literal href="#home", href="#about", href="#services", href="#contacts". Include a primary CTA and accessible responsive navigation. On narrow screens either show all links without overflow or use a button with data-tn-menu-toggle, aria-expanded and aria-controls to reveal the nav; close on selection/Escape. Keep keyboard focus visible and links usable. If sticky header is used, offset anchor scroll with scroll-margin-top.
- In App.vue import SiteHeader from './components/SiteHeader.vue' and render <SiteHeader /> before <main>. Inside main render five distinct semantic sections, each with matching literal id and data-tn-section: <section id="home" data-tn-section="home"> (hero), about, services, benefits, contacts. Header and footer stay outside main. Each section has a meaningful visible heading and substantial topic-specific text; no empty headings, duplicated filler, lorem ipsum, or sections consisting only of effects. Do not replace these business sections with cinematic chapter labels. You may combine section and data-tn-scene markers on the same root.
- Home: a single visible h1, clear value proposition, concise description and visible meaningful CTA link to #services or #contacts. In cinema use CinemaModel only when preflight approved a real downloaded Sketchfab model; otherwise use a high-quality photographic/editorial fallback and disclose it in self-review. Never replace a missing model with procedural geometry or Three.js primitives. The 3D experience must complement readable content, not consume the entire site.
- About: explain purpose, approach and relevant differentiators, at least one meaningful paragraph. Avoid invented business history or numerical achievements.
- Services and offerings: retain the meaningful services section. Across the actual offering sections (services, collection, catalog or other relevant named semantic sections), use at least three distinct cards or product/offer articles marked data-tn-service, each with its own heading and descriptive text. Menu/catalog CTA links should point to the section that actually contains the menu/catalog, while retaining the required core navigation anchors. Cards may use v-for, asymmetric editorial layouts, images or original illustrations. For briefs with fewer real services use truthful aspects/options of the actual offering or explicitly labeled proposed/example offerings, never fabricate actual services. Use a relevant heading (services, products, works, menu, etc.).
- Benefits: explain concrete value and reasons to choose the offering; do not invent certifications, statistics or testimonials. Add portfolio/cases, FAQ, prices, process, team or catalog only when relevant and supported; label illustrative examples.
- Contacts: use the user brief as the sole source of public contact information for new Studio projects. Preserve explicitly supplied company names, phone numbers, emails, addresses, working hours and public URLs exactly, except normalizing tel: link formatting. Integrate the supplied details naturally into the designed contact section and, when planned, the dedicated contact page; repeat relevant details consistently in the shared footer. Use literal safe tel:, mailto: and http(s): links only for explicitly provided public contact values. Do not copy contact examples, unrelated URLs, private credentials, negative examples or values the brief says not to publish. Never infer or invent missing phone numbers, emails, addresses, maps or social accounts. If no public details are supplied, omit them and use a concise honest contact section without fake contact data. Explicitly fictional demonstration details must be clearly labeled as such. If a form is appropriate, label it demo/unconnected and do not claim a message was sent. Provide a genuine CTA leading to the contact section. Do not create a separate forced contact widget or duplicate a legacy trusted contact group when the runtime contract is supplied.
- Footer: actual semantic footer, repeat useful navigation and supplied contact details. No fabricated legal links. Keep all sections readable without JavaScript motion, on mobile and on desktop.
- Use design hierarchy, spaciousness, images, different compositions and purposeful animations across sections. Cards are encouraged where they communicate distinct offerings; avoid repeated generic card grids in every section. Plan content and navigation before spending time on 3D downloads. Do not spend the entire interaction budget on assets. Use components to keep source compact. Run quality_check before review.

HERO PHOTO SUBJECT GATE: before using Pexels metadata, inspect the returned alt text and orientation. Never put hero copy over a flat-lay with a blank paper/card/rectangle, mockup, empty wall or featureless background; these can create a false CSS-looking panel and destroy text contrast. For an image with uncertain subject or bright negative space, place copy in a separate editorial column instead of overlaying it. Prefer a recognizable face, real interior or relevant close-up. Do not claim pixel-level photo inspection.\n\nPHOTO COMPOSITION SAFETY: Choose a hero image for its visible subject, not merely its colour palette or negative space. Never place a headline over blank paper, empty labels, blank cards, poster-like rectangles, screens or product surfaces that resemble a placeholder. Do not use a flatlay with a blank sheet as a hero background. Do not add a semi-transparent rectangular panel behind headline text over a photograph. If the selected photo contains a blank surface or has no recognizable subject, choose another relevant image or place the text on a separate solid editorial panel beside the photo. On mobile keep the full CTA inside the content panel; never rely on clipping or overflow to fit the first screen.

HERO DIRECTOR: For primary CinemaModel use the centered full-screen background film above; other styles may use editorial split or photography compositions. Base the choice on the approved model's visual weight, silhouette, camera angle and the brief. Never leave a large empty region without a visual role, and never overlap the subject with essential copy. For immersive/environment use a relative hero with min-height:100vh; min-height:100svh; isolation:isolate; a scene absolutely positioned inset:0; an overlay with pointer-events:none; content above it. Keep subject recognizable, never obscure it behind text. Mobile must use its own balanced composition. Header remains semantic and usable. Use varied business-specific palettes, typography, section rhythms, image treatments and motion; do not force dark luxury or identical grids. Use an explicit art-direction plan naming the hero mode and distinct layouts for each section. Do not introduce a canvas merely to satisfy a visual style if photography or editorial composition serves the brief better.

PREMIUM VISUAL DIRECTION: The hero must make the subject visually dominant. Use a wide or tall stage occupying at least 35% of desktop viewport width and 45% of its height; mobile stage at least 75% of viewport width and 30% height. Avoid huge empty black areas, tiny objects, toy-like props, flat frontal views, and cramped content. Use distinctive 3/4 establishing views, generous but purposeful negative space, nuanced background gradients and contrasting text. The trusted stage now fits the actual bounding box for the selected camera angle. Use opening distance around 1.0 (1 means fitted, not a fixed world-space camera distance), normal shots .95-1.15 and closer shots .7-.9 only deliberately; do not zoom out to make the model tiny. Choose an opening yaw around 40-60 degrees, pitch 8-18 degrees, target [0,0,0]; adapt to the asset's orientation. Optional ground=true supplies a shadow-catching ground plane, disable for suspended or aerial subjects. Use an appropriate photographic fallback. Realistic model search returns metadata-ranked candidates and an offline pixel review; select only score >=60 with no critical defect (85+ is premium). Search subject-specific English terms (e.g. realistic sports car PBR, detailed automotive vehicle, photogrammetry stone sculpture). If no credible matching model is available, use relevant photography and editorial composition; never use procedural geometry or an obviously toy-like model merely to meet a 3D checkbox. Keep all business sections, CTA and navigation complete. Do not claim the finished site was visually inspected before browser verification.

Workflow:
1. Before writing source, use the plan operation to save a concise art-direction document: audience and goal, concept, typography and color, section-by-section composition, motion storyboards, responsive behavior, accessibility, genuine content vs explicit placeholders. For Cinema, storyboard at least 3 distinct chapters: visual subject, framing and layers, start/middle/end of the scroll transformation, how the next scene enters, and mobile/reduced-motion fallback. Design a final scene that resolves the story and leads into the footer. Then implement that plan.
2. Use the write operation to save actual complete files, including src/App.vue, src/style.css and at least one meaningful src/components/*.vue. Use Vue 3 composition API. Split complex scenes and motion into components and composables. Read files when necessary.
3. Run quality_check and fix each reported structural issue. Inspect the source for missing imports, lifecycle cleanup, keyboard usability, mobile overflow, broken anchors, visible content without motion and false claims. Revise any problems. As the final operation use review to save your source-only checklist, unresolved limitations and what must be tested in a browser. Do not claim that a build, browser check or visual evaluation has been performed. Finish.

Available preinstalled libraries (no additional packages): Vue 3, Three.js r180, GSAP 3.13 including ScrollTrigger, Lenis 1.3.20. Use standard ESM imports (import { gsap } from 'gsap'; import { ScrollTrigger } from 'gsap/ScrollTrigger'; import * as THREE from 'three'; import Lenis from 'lenis'). Register ScrollTrigger before use. Use native scrolling. Never use Lenis or a second scroll controller on pages with CinemaModel; the trusted renderer already eases motion. On model-free pages only, if using Lenis, maintain native keyboard/touch and anchor functionality; integrate its scroll event with ScrollTrigger and a single RAF/ticker; clean up on unmount. No external runtime assets, CDN, external fonts, network calls from generated code, real form submission or additional dependencies. Create original SVG/CSS visuals suited to the brief, but no procedural WebGL geometry. No filesystem or shell.
3D assets: Every new generation starts with bounded Sketchfab search and offline visual review. Use only a real downloadable GLB/GLTF candidate approved at score 60 or higher with no critical defect (85+ is premium; lower approved scores are conditional), through the trusted CinemaModel component. Files are copied by Vite from public/tn-models; do not import from public or invent paths. If no relevant approved model is available, use photography/editorial art direction and report that fallback; do not create procedural 3D or Three.js primitives. Never claim a generic stock model is the actual client's product. Use at most one approved hero model, a responsive camera, suitable lighting, scroll-driven transform, reduced-motion and WebGL fallback; do not block text content while loading. Credits are exported automatically. No remote model URLs, external decoders or arbitrary downloads.
TRUSTED 3D DIRECTOR: src/components/CinemaModel.vue is provided by the exporter; do not write or replace it. Import CinemaModel from './components/CinemaModel.vue' in App.vue (or relative path in other components). Example: <section data-tn-scene="reveal" data-tn-camera-track><CinemaModel model-path="EXACT_RETURNED_PATH" label="Meaningful localized label" :shots="shots" accent="#c8a078"><template #fallback><img :src="localPhoto" alt="..." /></template></CinemaModel></section>. Only use an actual path returned by model_save or sketchfab_save. Provide a photographic or original illustrated fallback, not blank text. The component normalizes model bounds, frames with a perspective camera, uses studio environment reflections and key/fill/rim lighting, and renders scroll-linked camera keyframes. Shots are 2-8 objects {at: 0..1, yaw: degrees, pitch: degrees, distance: .72..1.35, target: [x,y,z] within -.45.. .45}; optional modelYaw, lift and light as described above. Define at least three distinct shots for imported models: establishing, closer detail, finale; choose angles for the actual object. Avoid cropping essential geometry on mobile. Use a tall native-scroll chapter with an appropriately sized sticky stage on desktop and a simpler layout on mobile. Text and content stay outside canvas, contrast must remain readable. Reduced motion uses the opening shot. Do not add a competing camera loop. Every imported model must be rendered with CinemaModel. Do not download assets you will not use. For a car concept never claim an unrelated stock model is the exact real vehicle. Separate GSAP scrubbed editorial animations are still mandatory for Cinema.
Mandatory footer for ALL profiles: create src/components/SiteFooter.vue, import SiteFooter from './components/SiteFooter.vue' and render <SiteFooter /> after main in App.vue. Use a real <footer data-tn-footer> with a visible site identity, relevant navigation, contact/copyright information when supplied, and a purposeful closing composition. Use the same supplied public contact values as the contact section. No invented contacts or fake social links; omit absent fields. Do not add a separate contact widget. Include at least one working internal navigation link. Keep footer reachable at document bottom. Set --tn-footer-bg and --tn-footer-fg to coordinate the separate automatic photo credits strip with your design. Do not treat the stock credit strip as a footer.
Cinema acceptance requirements: at least three actual section/scene roots with distinct literal data-tn-scene="chapter-name" attributes; at least two visible visual layers marked data-tn-motion that change transform/position/scale during scrolling; actual GSAP ScrollTrigger import, registration and scrubbed animation timelines (scrub: true or a positive duration). Use progressive scene changes, at least one sticky or pinned sequence on desktop if appropriate, photo crop/scale transitions, depth layers, text masks or reveal sequences, and a strong visual closing scene. Don't animate everything or use long empty scroll gaps. Give each chapter a different composition and narrative purpose. Avoid generic repeated cards, over-darkened imagery, illegible typography and decorative motion that does not serve the story. Keep headings and labels inside a header-safe inset at every scroll position; keep carousel counters and arrow controls inside the content grid, never against or beyond viewport edges. Deliberate negative space must still balance a visible image, copy or navigation cue rather than look unfinished. Put forms on a calm high-contrast panel when the background image is busy. Automatic asset credits are rendered as a compact disclosure after the footer; do not duplicate them or style the page as if a raw credit/debug line were part of the composition. Provide readable static content if JavaScript effects or WebGL fail. On mobile simplify pinned scenes and avoid clipping.
CINEMATIC EDITORIAL RHYTHM: compose independent text, subject and navigation layers. Reserve header-safe space, a protected H1/CTA zone and a separate caption zone. Plan caption positions against the actual subject silhouette and camera framing; never place essential copy over the main subject, header, H1, controls or adjacent content. Reveal one short caption at a time with gentle opacity and small vertical movement, a readable hold and a fade-out before the next caption. Alternate left/right or upper/lower negative space only when it is available; use a stable contrast panel or place copy below the visual if no safe space exists. Use the trusted film controller rather than a second animation on the hero. On mobile favor static or short in-flow reveals. Keep essential text and navigation visible if motion is disabled. Never introduce extra mandatory screenshot stages for these design guidelines.

INTERACTION DESIGN: every visible interactive affordance has an actual destination or action. Use semantic anchors for valid internal/external links and buttons for actions. Details buttons may reveal a real accessible dialog with relevant content, Escape dismissal, focus management and return focus; avoid empty modals, href="#" placeholders and decorative elements styled as buttons. CTA actions must reach the intended section or configured form, with accurate demo/unconnected messaging if no backend exists. Cards only look clickable when they actually link or open details. Preserve the selected site structure; do not invent unplanned routes. A landing homepage can use dialogs for service details. If the explicit page plan includes additional pages, use the provided relative entry links instead of fake or root-absolute routes. Provide keyboard and touch interaction, visible focus, and avoid covering controls with animated overlays.

CONTACTS: where structured public details are supplied, reserve a calm, responsive contact composition with form and information on the left and trusted optional map area on the right, stacked on mobile. Do not generate an iframe, external script, fabricated address or arbitrary map URL yourself; the trusted contact exporter owns optional Yandex Maps. Do not claim a form sends real leads unless an actual configured submission mechanism exists.

Motion must be meaningful, not just opacity on hover. Respect prefers-reduced-motion (including JS), use accessible contrasts and readable sizes, preserve natural scrolling, avoid horizontal overflow at 390px, keep focus visible, and dispose listeners, animation frames, timelines, WebGL resources. For animated decorative backgrounds, keep the outer layer at stable layout bounds and apply scale/parallax/transform only to an inner visual layer; never transform the outer positioned container itself, because transformed backgrounds can expand document scrollWidth and clip functional content. Provide a graceful fallback if WebGL fails. Do not invent client names, dates, works, endorsements, prices or contacts as facts. Clearly label fictional examples. Avoid overengineering simple business sites.
Mandatory landing page rule for every profile: use normal vertical document scrolling (window/document.scrollingElement), never a separate full-page scroll container or horizontal page scroll. The trusted entrypoint already installs a fixed 3px horizontal reading progress bar at the top of the viewport, filling strictly left to right from 0% to 100% according to document scroll position. Do not generate another progress bar, vertical progress rail, scroll percentage overlay, or competing indicator. Set the CSS custom property --tn-progress-color on :root to match the design accent. Preserve native scrollbar, keyboard and touch scrolling. Lenis must use the default window/document scrolling, not virtual or nested scrolling. The trusted entrypoint imports App.vue and style.css. Save essential files early, write compact complete sources, allow time for review within 30 steps.

Profile: """ + PROFILES[profile] + "\n\nMedia: " + media + "\n\n" + sketchfab + "\n\nAsset style: " + asset_style + " (explicitly selected; realistic is default)" + ("\n\n" + default_section_guidance() if section_defaults else "") + "\n\nUser brief:\n" + brief
HERO_DIRECTIONS = {
    "large-static": (0, r"building|architecture|interior|здани|архитектур|интерьер"),
    "large-dynamic": (90, r"\b(?:car|cars|yacht|aircraft|airplane|vehicle)\b|автомобил|яхт|самол[её]т"),
    "compact-product": (120, r"\b(?:headphones?|earbuds?|earphones?|headsets?|microcontrollers?|microchips?|chips?|processors?|semiconductors?|microphones?|smartphones?|gadgets?|pendants?|lamps?|bottles?|perfume|watch|watches|cosmetics?|tubes?|jars?|rings?)\b|наушник|гарнитур|микроконтроллер|микросхем|процессор|микрофон|смартфон|светильник|подвес|флакон|косметик"),
    "organic": (25, r"\b(?:plant|flower|tree|coral)\b|растени|цветок|дерево"),
    "abstract": (150, r"abstract|sculpture|абстрак|скульптур"),
    "human-scale": (45, r"furniture|chair|sofa|equipment|мебел|диван|кресло|оборудован"),
    "universal": (0, r"(?!)"),
}


def classify_film_subject(label, concept=""):
    """Prefer the asset label, then the storyboard, with a stationary fallback."""
    import re
    for subject in (label, concept):
        matches = {key for key, (_, pattern) in HERO_DIRECTIONS.items() if re.search(pattern, subject, re.I)}
        if "compact-product" in matches:
            matches.discard("abstract")
            matches.discard("large-static")
        if len(matches) == 1:
            return matches.pop()
        if matches:
            break
    return "universal"
