FROM python:3.12-slim
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=5
WORKDIR /opt/studio-agent
COPY requirements.txt .
# Keep verified downloads cached. If a proxy/CDN serves a broken response,
# retry without the HTTP cache; never bypass PyPI's SHA-256 checks.
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    set -eu; \
    if python -m pip install --index-url https://pypi.org/simple -r requirements.txt; then \
        python -m pip check; \
        exit 0; \
    fi; \
    echo "Initial dependency install failed; retrying with fresh downloads"; \
    for attempt in 1 2; do \
        sleep 5; \
        if python -m pip install --no-cache-dir --index-url https://pypi.org/simple -r requirements.txt; then \
            python -m pip check; \
            exit 0; \
        fi; \
        echo "Fresh dependency download failed (attempt $attempt of 2)"; \
    done; \
    echo "Dependency installation failed. Integrity checks remain enabled."; \
    exit 1
COPY runner.py test_runner.py autonomous_repair.py test_autonomous_repair.py motion_failsafe.js test_motion_runtime.py component_registry.py test_component_registry.py tailwind_runtime.py test_tailwind_runtime.py tn-tailwind.css TnContainer.vue TnGrid.vue TnDisclosure.vue layout_guard.py test_layout_guard.py tn-layout.css skill_engine.py test_skill_engine.py site_store.py test_site_store.py tn-navigation.js navigation_runtime.py test_navigation_runtime.py test_scene_components.py test_budget.py art_direction.py media.py test_media.py landing-progress.js quality.py models3d.py test_models3d.py sketchfab_probe.py test_sketchfab_probe.py sketchfab_models.py test_sketchfab_models.py CinemaModel.vue cinematic-motion.js SceneCarousel.vue SceneStory.vue HeroObjectStage.vue AboutMetrics.vue storyboard.py section_catalog.py test_section_catalog.py asset_quality.py visual_critic.py test_visual_critic.py repair_input.py technical-checks.json test_repair_input.py asset_preflight.py test_asset_preflight.py block_edit.py section_scope.py site_pages.py test_block_edit.py test_site_pages.py offline_recovery.py test_offline_recovery.py photo_recovery.py test_photo_recovery.py ./
RUN python -m unittest -v test_runner test_autonomous_repair test_motion_runtime test_component_registry test_tailwind_runtime test_layout_guard test_skill_engine test_site_store test_navigation_runtime test_scene_components test_budget test_media test_models3d test_sketchfab_probe test_sketchfab_models test_visual_critic test_repair_input test_asset_preflight test_block_edit test_site_pages test_offline_recovery test_photo_recovery test_section_catalog && python runner.py --check
USER 10001:10001
ENTRYPOINT ["python", "/opt/studio-agent/runner.py"]
