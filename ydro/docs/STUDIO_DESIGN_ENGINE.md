# TrackNode Design Engine v1

New generations enable Tailwind CSS 4.1.17, with the matching Vite plugin in
the prebuilt offline builder. Only the theme and utility layers are imported;
Preflight is not loaded. Class scanning is restricted to source files.
Vue style.css and artistic CSS remain supported; do not generate Tailwind
config, arbitrary dependencies, CSS imports or directives. Use literal class
names. New exports and checkpoints carry tailwind_contract=1. Restored legacy
exports without this marker keep their original compiler. The runtime
promotion runs an offline two-page Vite build with the actual CSS and Vue
components before any active tags change.

Own, local reusable Vue primitives:
- TnContainer: slot; wide boolean for larger max-width.
- TnGrid: slot; columns 1–4, dense boolean; responsive static utilities.
- TnDisclosure: label string, closeOutside boolean; native details/summary,
  keyboard focus, Escape and optional outside/link close. In-flow disclosure,
  not a replacement for the protected header or a floating ARIA menu.

Use for normal commercial sections, not for CinemaModel, SceneStory,
SceneCarousel or the trusted header; existing strict audits remain unchanged.
No CDN, runtime npm installation, remote component registry or paid templates.
PrebuiltUI is a design reference only. Its site license dated 2026-11-30
restricts raw source redistribution and competing component libraries;
its GitHub repository advertises MIT, which must be checked on the actual
source and revision before any vendoring. No PrebuiltUI code has been copied.
New components here are original TrackNode code.

Validation: python -m unittest -v test_tailwind_runtime; Docker builder
smoke test at runtime promotion; actual generated sites still require full
Playwright and visual review. This is a foundation, not a fully typed layout
compiler or a guarantee of first-pass success.

Runtime promotion also checks the actual built two-page fixture in Chromium: responsive columns, overflow, keyboard/outside dismissal, page navigation and preserved native heading styles. The fixture is retained if verification fails.
