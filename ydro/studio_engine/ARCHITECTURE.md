# TAGE — Stage 1: contract foundation

Baseline: `openhands/stabilize` at `2221c8f722f99f169c7ecf4dbc1306b53f32caec`.
This package is isolated; legacy jobs, previews, billing, database and renderer remain unchanged.

## Non-negotiable design rules

- AI proposes content, composition trees and design tokens, not arbitrary core code.
- The trusted request policy is resolved before the AI proposal. Explicit 3D cannot be downgraded by the proposal or by recovery. Conflicting explicit inputs are errors.
- Standard sites use nested layouts, not one template per industry. A future registry maps each node kind to a tested implementation; the contract does not certify a renderer.
- Vue, Vite, Tailwind and scoped Custom CSS are planned for compilation; navigation, forms, layout, motion and scene runtime have separate ownership. No arbitrary CSS/JS is accepted by this contract.
- Model assets are intents, not proof of a downloaded model. A later asset manifest must verify bytes, format, licensing and actual rendered scene.
- Build, browser verification and preview publication must use immutable accepted revisions. Optional enhancements can roll back; missing required capabilities block completion.
- Legacy projects keep their existing engine and artifacts. Enable TAGE only with an explicit feature flag after end-to-end acceptance.

## Stages and acceptance gates

1. Contracts and defaults (this package): strict schema, reference and graph validation, explicit 3D policy, nested layouts. JSON Schema is generated with SiteSpec.model_json_schema(); cross-field rules are enforced server-side.
2. Deterministic compiler and actual component implementations: diverse landing and multipage fixtures; pinned Vue/Vite/Tailwind toolchain; real browser audit. No AI calls.
3. Design, assets and protected motion/3D: local verified resources, scene isolation, failure injection, safe rollback without losing mandatory content.
4. Durable orchestration: versioned checkpoints, idempotency, billing protection, bounded recovery and last-known-good preview. Integrate with Django/Celery/PostgreSQL.
5. AI adapter and feature-flagged Studio UI: trusted intent plus validated proposal, real preview/export, edit/version/rollback, no unrestricted agent in standard mode.
6. Production acceptance: diverse sites including same-industry variants, mandatory 3D, multipage, concurrent jobs and failure injection. Advanced custom code only in an isolated sandbox after standard mode passes.

## Known baseline findings

`docker/studio-agent/component_registry.py` contains recipe metadata, not proof of browser-tested implementations. `ai_builder/jobs.py::queue_project` rejects multipage jobs. `ProjectVersion` provides an existing history model worth adapting later. `CinemaModel.vue` and other protected scene components are reuse candidates, not yet validated in TAGE.

## Run contract tests

From the `ydro` directory in an isolated Python environment:

```powershell
python -m pip install -r studio_engine/requirements.txt
python -m unittest studio_engine.test_contracts -v
```

This stage does not generate a website, fetch media, run a browser, change the existing production engine, or call a paid API. The contract still needs complete content/capability schemas, trusted page requirements and verified asset manifests before production integration.
