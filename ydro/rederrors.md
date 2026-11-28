# TrackNode 2.0 — QA audit report

Дата аудита: 2026-11-28 (Europe/Moscow)

## 1. Итоговая оценка

Статус платформы: **BLOCKED / не готова к полному пользовательскому приёмочному тесту**.

Проверен локальный branch `tracknode-2.0`, commit `3fabdc3755a62d94a826a07545f04d0d2ab90760`.
Production-код, существующие проекты и volumes не изменялись. Полный путь регистрации → Studio → генерация → визуальное редактирование → принятие версии → экспорт не завершён: для живого сценария не был предоставлен отдельный тестовый аккаунт, а доступный Studio требует авторизации.

## 2. Окружение и выполненные проверки

Фактически работающий Compose-проект: `tracknode20`.

- Backend `http://localhost:8000/api/health/`: **PASS**, HTTP 200.
- Frontend `http://localhost:8001/` и `/studio`: **PASS**, HTTP 200.
- PostgreSQL/Redis текущего проекта: **PASS**, containers healthy.
- Изолированный проект `tracknode20-audit`: образы backend/frontend собраны успешно; PostgreSQL/Redis healthy. Backend не стартовал из-за занятых портов 8000/8001 существующим проектом. Не выполнялся `down -v`.
- PowerShell syntax/contract: **PASS**, `STUDIO_SCRIPTS_OK: 23 PowerShell files`.
- Django `manage.py check`: **PASS**.
- Agent tests: **PASS**, 93 passed, 1 warning.
- Browser audit: выполнен Chrome headless на 1920×1080, 1366×768, 834×1112, 390×844, 360×800.
- Node audit tests: **PASS**, 8 capture tests и 16 cinematic-motion tests.

## 3. Подтверждённые дефекты

### TN-AUDIT-001 — Неработающая загрузка favicon в локальном frontend

- Severity: **LOW**
- Stage: 5 Studio Interface / общая оболочка
- Component: `vue-admin/index.html`, frontend dev-server/proxy
- Status: **FAIL**
- Reproduction: открыть `http://localhost:8001/studio` в Chromium; повторить на любом из пяти viewport.
- Expected: favicon загружается без network error.
- Actual: console error `Failed to load resource: net::ERR_CONNECTION_REFUSED`; failed request `http://localhost:5173/favicon.svg`.
- Evidence: `qa-audit/browser-results.json`, `qa-audit/{desktop,laptop,tablet,mobile,smallMobile}.png`.
- Likely cause: абсолютные ссылки в `vue-admin/index.html` и CSS указывают на 5173, тогда как пользовательский вход идёт через 8001.
- Impact: визуальный/ресурсный дефект, не блокирует форму входа.
- Regression: открыть страницу на каждом viewport и assert отсутствия `requestfailed`.

### TN-AUDIT-002 — Неприменённые Django migrations

- Severity: **HIGH**
- Stage: Infrastructure / backend
- Component: `seo_audit`
- Status: **FAIL**
- Evidence: `python manage.py showmigrations --plan` показал `[ ] seo_audit.0009_siteseoaudit_external_target` и `[ ] seo_audit.0010_siteseoaudit_error_message`.
- Impact: schema/runtime drift возможен на чистом или обновлённом окружении; backend нельзя считать миграционно готовым.
- Regression: в isolated Compose выполнить `python manage.py migrate --check` и затем полный migration plan.

### TN-AUDIT-003 — Падающий тест Visual Editor из-за системной кодировки Windows

- Severity: **MEDIUM**
- Stage: 9 Visual Editor
- Component: `ai_builder/tests.py`, чтение `studio-jobs/pending/<id>.json`
- Status: **FAIL**
- Reproduction: `python manage.py test ai_builder`.
- Expected: 30 тестов проходят.
- Actual: 29 passed, 1 error: `UnicodeDecodeError: 'charmap' codec can't decode byte 0x98`; failure at `ai_builder/tests.py:425`.
- Evidence: command output captured during audit; warning also reports missing `staticfiles/` in local non-container run.
- Impact: regression suite не подтверждает Visual Editor на Windows default code page.
- Regression: запускать `python manage.py test ai_builder` на Windows без ручной установки UTF-8 locale.

### TN-AUDIT-004 — Изолированный audit stack не может занять documented ports

- Severity: **MEDIUM**
- Stage: Infrastructure / Docker
- Component: `docker-compose.yml` + `docker-compose.studio.yml`
- Status: **BLOCKED**
- Reproduction: `docker compose -p tracknode20-audit ... up --build -d postgres redis backend frontend`.
- Expected: отдельный audit project стартует без влияния на работающий stack.
- Actual: `Bind for 0.0.0.0:8000 failed: port is already allocated`; existing `tracknode20-backend-1` owns 8000 and frontend owns 8001.
- Impact: параллельная безопасная acceptance-проверка невозможна без configurable host ports или отдельного окружения.
- Note: образы были собраны, volumes не удалялись.

## 4. Функциональные и архитектурные риски

- Stage 9/10 по `docs/ROADMAP.md` явно являются частичными инкрементами; расширенное WYSIWYG и multi-section AI editing помечены pending. Это не дефект теста, но ограничение готовности.
- Полный auth/project/version/visual editor flow: **NOT TESTED** — отсутствует авторизованный тестовый аккаунт/сессия в текущем браузерном контексте.
- Платные DeepSeek/OpenHands генерации: **NOT TESTED** — запуск не выполнялся, токены не расходованы.
- Existing sites (LUMERA, Перспектива, AUREON Motors, NOIR CHRONOS): **NOT TESTED** в этом проходе, поскольку не было безопасной авторизованной сессии и полного fixture selection flow.
- Docker runtime recovery, watcher interruption/recovery, heartbeat stale state, version conflict/restore/export, worker unavailability: **NOT TESTED** end-to-end; unit/agent coverage не заменяет живую проверку.

## 5. UI/UX и адаптивность

На login route все viewport прошли базовую геометрию: `body.scrollWidth == viewport width`, JS page errors отсутствуют, HTTP 200.

Скриншот mobile показывает читаемую форму, видимые поля, кнопку и ссылку регистрации. Это подтверждает только login surface; Studio workspace и responsive preview не принимались.

## 6. Приоритет исправлений

1. **P0/P1:** применить и проверить `seo_audit.0009–0010` в isolated окружении; затем повторить миграционный smoke.
2. **P1:** исправить UTF-8 чтение job envelope в Visual Editor test/fixture и повторить весь `ai_builder` suite.
3. **P2:** убрать абсолютную зависимость favicon/static metadata от 5173 либо настроить dev proxy/base URL.
4. **P2:** добавить configurable audit host ports, чтобы isolated Compose stack не конфликтовал с `tracknode20`.
5. Получить отдельный test account и пройти авторизованные сценарии с Playwright, включая версии, worker failure, Visual Editor и export.

## 7. Материалы

- Browser evidence: `qa-audit/browser-results.json`
- Screenshots: `qa-audit/*.png`
- Browser runner: `qa-audit/browser-audit.mjs`
- Commit/branch and test outputs recorded in this report.

## 8. Заключение

Инфраструктурная сборка и большая часть автоматических проверок работоспособны, но acceptance нельзя объявить PASS: есть pending migrations, воспроизводимый Windows encoding failure в Visual Editor test, resource error favicon и незавершённый авторизованный пользовательский путь. Следующий этап — исправления по приоритетам и повторный живой аудит с отдельным тестовым аккаунтом.
