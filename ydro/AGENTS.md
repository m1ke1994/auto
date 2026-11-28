# TrackNode Studio development contract

- Work in tracknode-2.0. Preserve production main, existing project artifacts, DB volumes and secrets.
- Read docs/ROADMAP.md, docs/PROJECT_VERSION_ENGINE.md, docs/STUDIO_WORKER_RELIABILITY.md, docs/VISUAL_EDITOR.md and docs/AI_BLOCK_EDITOR_V2.md before changing the Studio.
- Implement a bounded change, add regression tests, run the relevant existing tests and new tests; inspect actual logs and fix failures before calling a stage verified.
- Keep old sites and the cinematic runtime compatible. Never mutate accepted source/dist in place; build candidates, audit them and preserve explicit accept/discard.
- No automatic paid generation/repair/retry or external publish. Use demo fixtures for automated tests; report real paid tests separately.
- Check PowerShell syntax, Django migrations, backend tests, Vue build, worker recovery, agent patch tests and real browser checks. Inspect screenshot artifacts for UI changes; a green build alone is not visual acceptance.
- Use only the workspace's Docker/Studio services, no destructive cleanup. Do not print .env, tokens, credentials or full resolved compose configs.
- Keep tests and docs current. Record exact commit and actual verification evidence, list remaining limitations. Do not mark an unexecuted local integration test as passed.

- Every generated gallery/slider uses trusted SceneCarousel. Hide only internal horizontal scrollbar chrome; preserve native touch/trackpad, keyboard and buttons. Wheel is local to the track and releases page scrolling at boundaries. Never hide document overflow to mask defects. Inspect carousel diagnostics in quality-report.json.

- When changing a Dockerfile or runtime file, check `.dockerignore` and build the actual agent/audit/builder images. Do not equate source-only tests with a successful container build. Keep the existing backend online during staged runtime builds; report failures and verify recovery.

- Multipage mode uses the explicit immutable page plan (one home plus 1–5 pages), trusted Vite entries, relative links, and page-specific audit. Never simulate separate pages by anchors alone. Every requested route must be built and audited before accepting a candidate.

- Studio creation uses the description prompt as the only public contact input. Do not reintroduce a contacts form, required contact fields or a no-contacts checkbox. New generated layouts integrate only explicitly supplied public contact details; absent details are omitted. Retain the legacy structured contact API/export contract for existing projects and their versions.
