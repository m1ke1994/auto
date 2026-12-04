FROM mcr.microsoft.com/playwright:v1.64.1-noble
WORKDIR /opt/audit
RUN npm install --no-audit --no-fund --ignore-scripts playwright@1.64.1
COPY tailwind-smoke.test.mjs layout-guard.test.mjs asset-preview-angle.mjs asset-preview-angle.test.mjs menu-probe.mjs menu-probe.test.mjs service-cards.mjs hero-pointer-probe.mjs hero-actions-probe.mjs hero-actions-probe.test.mjs audit.mjs preflight.mjs multipage.mjs multipage.test.mjs audit-contract.test.mjs asset-preview.mjs capture.mjs capture.test.mjs hero-smoke.mjs studio-flow.mjs cinematic-studio-flow.mjs queue-cinematic.mjs inspect-cinematic.mjs ./
RUN node --check service-cards.mjs && node --check hero-pointer-probe.mjs && node --check hero-actions-probe.mjs && node --check audit.mjs && node --check preflight.mjs && node --check hero-smoke.mjs && node --check studio-flow.mjs && node --check cinematic-studio-flow.mjs && node --check queue-cinematic.mjs && node --check inspect-cinematic.mjs && node --test asset-preview-angle.test.mjs hero-actions-probe.test.mjs menu-probe.test.mjs capture.test.mjs multipage.test.mjs audit-contract.test.mjs
USER pwuser
ENV HOME=/tmp
ENTRYPOINT ["node","/opt/audit/audit.mjs"]
