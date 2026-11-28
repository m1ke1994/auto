# Multipage Engine v1

The existing full-site engine gains an explicit optional page plan: home plus
one to five additional pages (unique ASCII slug and plain title). Quick
concepts remain single-page. Project.pages is immutable in this increment.

The AI writes src/pages/<slug>.vue; the trusted exporter owns Vite multi-entry
configuration, flat <slug>.html entries, shared header/footer and metadata,
PAGES.json and public/tn-pages-contract.json. Relative URLs work under preview
UUIDs and ordinary static hosting; no server routing or new JS dependency.
The landing's existing cinematic rules still apply. The secondary pages have
their own layouts and content, not duplicate Hero scenes. Dynamic forms and
backend functionality are not fabricated.

The API validates the plan before queueing. Worker feature negotiation and
offline runtime probes reject outdated images before paid asset preflight.
The source gate checks components, headings, descriptions and navigation.
Build/audit gates verify every planned file and per-device route report.
The browser audit records navigation clicks, direct URLs, internal anchors,
content, metadata, JS/network/assets, overflow, contact groups, carousels,
and three screenshots per secondary page at desktop and mobile widths.
AI visual review samples first and middle viewport of each secondary page
in addition to home images; the existing two-call review policy is retained.
No new automatic paid retries. Home still has the full cinematic audit.

Studio has a structure selector and editable page plan when creating a
project, and a page selector in current/candidate/historical previews.
Visual editor continues to edit static Vue leaves; switch pages via toolbar
during editing. Ambiguous identical text is not guessed. AI section editor
can select page-<slug> roots; source edits and version restoration preserve
the page plan and require all built files. Changing the page plan of an
already-generated site is not yet supported; create a new project instead.

Update while queue is idle: git pull, then start-studio.ps1 -RefreshRuntime
-RestartWatcher -Test. Migration 0009 adds a default empty plan for all old
projects. Existing artifacts are not rewritten. Limitations: no dynamic
routing/CMS, no arbitrary additional pages after creation, no SSR/prerender,
no new secondary 3D hero contracts, no guaranteed real-provider visual
acceptance without a paid generation. Test offline before real AI use.

Per-page visual fields distinguish direct page components and shared components.
The browser audit runs under a nested preview prefix; requests escaping that
prefix fail. CI exports a deterministic page fixture in the real agent image,
builds it with the real site-builder and checks the result in Chromium,
including a deliberately missing route. This is not a paid AI generation.

The generated and edited source archives carry normal regular-file permissions
(0644) for the public website files so isolated non-root Linux build containers
can read extracted entries; the private run directory still controls access.
CI also runs the production browser auditor on a complete standard fixture.

The offline agent capability check validates the exact encoded page plan
before any asset preflight. Source validation also requires the page editing
scope to be unique and discoverable. Browser page failures identify device,
filename and failed checks in the job error; the detailed report is retained.
