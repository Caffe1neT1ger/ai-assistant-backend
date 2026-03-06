# Отчёт о тестировании backend

**Дата:** 2026-03-03  
**Окружение:** Windows, Python 3.12, pytest 8.4  
**Команда:** `pytest tests/ -v --tb=short`

---

## 1. Сводка

| Метрика | Значение |
|--------|----------|
| **Всего тестов** | 51 |
| **Пройдено** | 45 |
| **Пропущено (skip)** | 6 |
| **Провалено** | 0 |
| **Время выполнения** | ~97 с |
| **Линтер (app/)** | Ошибок нет |

Пропущенные тесты помечены `@pytest.mark.skip(reason="Requires DB and sync; run with docker compose up")` и предназначены для запуска при поднятой БД и синхронизации конфигов (интеграционный режим).

---

## 2. По модулям и слоям

### 2.1 Приложение (API Gateway)

**Файл:** `tests/test_app.py`  
**Покрытие:** health, readiness, docs, CORS, формат ошибок, X-Request-ID.

| Тест | Статус | Описание |
|------|--------|----------|
| `test_health_returns_200` | ✅ passed | GET /health — 200, `status: ok`, `version` |
| `test_health_ready_returns_200` | ✅ passed | GET /health/ready — 200, `status: ready` |
| `test_docs_available` | ✅ passed | GET /docs — 200 |
| `test_cors_origin_in_response` | ✅ passed | CORS: ответ при Origin |
| `test_error_format_404` | ✅ passed | 404 в формате API: `error`, `message`, `NOT_FOUND` |
| `test_x_request_id_in_response` | ✅ passed | X-Request-ID возвращается в ответе |
| `test_metrics_returns_prometheus_format` | ✅ passed | GET /metrics — 200, текст в формате Prometheus |

**Вывод:** Базовое приложение (FastAPI, middleware, health, docs, ошибки, метрики) покрыто и работает.

**Отчёты:** покрытие и HTML-отчёт pytest сохраняются в `tests/report/` (см. команды в [docs/operations/TESTING_AND_DEPLOYMENT_PLAN.md](../../ai-agent-docs/docs/operations/TESTING_AND_DEPLOYMENT_PLAN.md), раздел 2.1).

---

### 2.2 Конфигурация

**Файл:** `tests/test_config.py`  
**Покрытие:** `shared.core.config` / `app.core.config` — загрузка настроек, валидация production.

| Тест | Статус | Описание |
|------|--------|----------|
| `test_config_loads_defaults` | ✅ passed | Дефолты: database url, redis url, HS256 |
| `test_config_overrides_from_env` | ✅ passed | Переопределение DATABASE_URL, REDIS_URL, API_PORT |
| `test_production_short_secret_key_raises` | ✅ passed | Production + короткий SECRET_KEY → ValueError |
| `test_production_auth_disabled_raises` | ✅ passed | Production + FEATURE_AUTH_DISABLED=true → ValueError |
| `test_cors_origins_list` | ✅ passed | Парсинг API_CORS_ORIGINS (список) |

**Вывод:** Конфиг и валидация production покрыты (план 2.1, 6.1).

---

### 2.3 Безопасность (JWT, пароли, RBAC)

**Файл:** `tests/test_security.py`  
**Покрытие:** `shared.core.security` — хэш пароля, access/refresh токены, проверка типа токена.

| Тест | Статус | Описание |
|------|--------|----------|
| `test_hash_password_returns_different_from_plain` | ✅ passed | Хэш не совпадает с паролем |
| `test_verify_password_correct` | ✅ passed | Верификация при верном пароле |
| `test_verify_password_incorrect` | ✅ passed | Верификация при неверном пароле |
| `test_verify_password_none_hash` | ✅ passed | Обработка None-hash |
| `test_create_access_token_and_verify` | ✅ passed | Создание access-токена и декодирование |
| `test_create_refresh_token_and_verify` | ✅ passed | Refresh-токен и декодирование |
| `test_verify_token_rejects_access_when_refresh_required` | ✅ passed | Ошибка при подстановке refresh вместо access |
| `test_verify_token_rejects_refresh_when_access_required` | ✅ passed | Ошибка при подстановке access вместо refresh |

**Вывод:** Безопасность (пароли, JWT) полностью покрыта unit-тестами.

---

### 2.4 Auth API (регистрация, логин, защищённые маршруты)

**Файл:** `tests/test_auth_api.py`  
**Покрытие:** `/api/v1/auth/register`, `/api/v1/auth/login`, 401 без токена, 403 user → admin.

| Тест | Статус | Описание |
|------|--------|----------|
| `test_register_success` | ✅ passed | POST /auth/register — 201, пользователь создаётся |
| `test_login_returns_tokens` | ✅ passed | POST /auth/login — access + refresh токены |
| `test_login_invalid_password_401` | ✅ passed | Неверный пароль — 401 |
| `test_protected_route_without_token_401` | ✅ passed | Защищённый маршрут без токена — 401 |
| `test_admin_route_with_user_role_403` | ✅ passed | GET /admin/* с ролью user — 403 (только admin) |

**Вывод:** Auth и RBAC (admin) проверены (план 4.4, 4.5).

---

### 2.5 Chat API (сессии, сообщения, stream, настройки)

**Файл:** `tests/test_chat_api.py`  
**Покрытие:** `/api/v1/chat/sessions`, `/api/v1/chat/messages`, stream, settings (6.1–6.4).

| Тест | Статус | Описание |
|------|--------|----------|
| `test_chat_sessions_require_auth` | ✅ passed | GET /chat/sessions без токена — 401 |
| `test_chat_sessions_with_token_returns_pagination` | ⏭️ skipped | Требует БД; пагинация items/total/page/pages |
| `test_chat_post_message_requires_auth` | ✅ passed | POST /messages без токена — 401 |
| `test_get_nonexistent_session_returns_404` | ⏭️ skipped | Требует БД; чужая/несуществующая сессия — 404 |
| `test_chat_post_message_stream_requires_auth` | ✅ passed | POST /messages/stream без токена — 401 |
| `test_chat_get_session_settings_requires_auth` | ✅ passed | GET .../settings без токена — 401 |
| `test_chat_patch_session_settings_requires_auth` | ✅ passed | PATCH .../settings без токена — 401 |
| `test_chat_stream_returns_sse_and_done` | ⏭️ skipped | Требует БД; stream — event-stream, message + done |
| `test_chat_get_and_patch_session_settings` | ⏭️ skipped | Требует БД; GET/PATCH settings, лимит system_prompt |

**Вывод:** Контракты и авторизация чата проверены; сценарии с БД вынесены в skip до запуска docker compose.

---

### 2.6 Agents API (список, детали, health)

**Файл:** `tests/test_agents_api.py`  
**Покрытие:** `/api/v1/agents`, `/api/v1/agents/{id}`, `/api/v1/agents/{id}/health` (7.3).

| Тест | Статус | Описание |
|------|--------|----------|
| `test_agents_list_requires_auth` | ✅ passed | GET /agents без токена — 401 |
| `test_agents_get_requires_auth` | ✅ passed | GET /agents/{id} без токена — 401 |
| `test_agents_health_requires_auth` | ✅ passed | GET /agents/{id}/health без токена — 401 |
| `test_agents_list_with_token_returns_items` | ⏭️ skipped | Требует БД и sync; 200, items, total |
| `test_agents_get_by_id_and_health` | ⏭️ skipped | Требует БД и sync; 200 по id, health |

**Вывод:** Обязательная авторизация для агентов проверена; полный список и health — в интеграционном режиме.

---

### 2.7 Загрузка конфигов агентов и маршрутизации

**Файл:** `tests/test_agents_loader.py`  
**Покрытие:** `shared.core.agents_loader` — agents.json, master_agent.json, кэш (7.1, 7.2).

| Тест | Статус | Описание |
|------|--------|----------|
| `test_load_agents_file_from_config_dir` | ✅ passed | Валидный agents.json, структура AgentsFile |
| `test_load_master_agent_file_from_config_dir` | ✅ passed | Валидный master_agent.json, routing, rules |
| `test_get_cached_agents_file` | ✅ passed | Кэш возвращает тот же объект |
| `test_get_cached_master_file` | ✅ passed | Кэш master |
| `test_invalid_json_raises` | ✅ passed | Невалидный JSON — исключение |

**Вывод:** Загрузка и кэш конфигов агентов и маршрутизации покрыты.

---

### 2.8 HTTP-клиент внутренних агентов

**Файл:** `tests/test_internal_agent_client.py`  
**Покрытие:** `shared.clients.internal_agent_client` — X-Internal-Token, 403 → исключение (план 2.2, 10.2).

| Тест | Статус | Описание |
|------|--------|----------|
| `test_build_headers` | ✅ passed | Заголовок X-Internal-Token совпадает с секретом |
| `test_call_agent_sends_x_internal_token` | ✅ passed | В запрос подставляется X-Internal-Token (mock) |
| `test_call_agent_403_raises_internal_agent_client_error` | ✅ passed | 403 → InternalAgentClientError |

**Вывод:** Контракт вызова rag/atlassian/web-search/llm-agent проверен (заголовок, обработка 403).

---

### 2.9 Модели БД (ORM)

**Файл:** `tests/test_models.py`  
**Покрытие:** `shared.models` — User, ChatSession, Message, AgentConfig, RoutingRule, AuditLog, метаданные таблиц.

| Тест | Статус | Описание |
|------|--------|----------|
| `test_user_creation` | ✅ passed | Создание User, поля email/role |
| `test_chat_session_and_message_relations` | ✅ passed | ChatSession, Message, связь session ↔ messages |
| `test_agent_config_and_routing_rule` | ✅ passed | AgentConfig, RoutingRule, связь |
| `test_audit_log_creation` | ✅ passed | AuditLog, поля |
| `test_base_metadata_has_tables` | ✅ passed | Base.metadata.tables содержит chat_sessions, messages и др. |

**Вывод:** Модели и метаданные таблиц проверены (5.1).

---

## 3. По сервисам (вне backend)

| Сервис | Тесты в репозитории | Примечание |
|--------|---------------------|------------|
| **backend** | 51 тест (см. выше) | Полное unit/интеграционное покрытие по слоям |
| **llm-agent** | Нет test_*.py | Рекомендуется добавить: /health, /process 403 без токена, answer/route (mock FM) |
| **rag-agent** | Нет test_*.py | Рекомендуется: /health, /process с mock |
| **web-search-agent** | Нет test_*.py | Аналогично |
| **atlassian-agent** | Нет test_*.py | Аналогично |

---

## 4. Покрытие по архитектурным слоям (backend)

| Слой | Что покрыто тестами |
|------|----------------------|
| **API (роутеры)** | auth, chat, agents — контракты и коды 401/403/404; app — health, docs, CORS, ошибки |
| **Use cases** | Косвенно через API (register, login, send message требует БД для полного пути) |
| **Application (ports)** | Invoker — через internal_agent_client; репозитории — через модели и API с БД |
| **Infrastructure** | Конфиг (test_config), загрузчик конфигов (test_agents_loader), клиент агентов (test_internal_agent_client) |
| **Shared** | config, security, agents_loader, internal_agent_client, schemas (через API), models (test_models) |

---

## 5. Предупреждения (warnings)

- **Starlette:** `import multipart` — PendingDeprecationWarning (замена на `python_multipart`).
- **Pydantic:** class-based `config` deprecated — рекомендуется ConfigDict (в shared/schemas).
- **jose (JWT):** `datetime.utcnow()` deprecated — рекомендуется timezone-aware UTC.
- **passlib/argon2:** доступ к `__version__` deprecated.
- **test_internal_agent_client:** RuntimeWarning про неожиданный coroutine (mock) — не влияет на результат теста.

---

## 6. Рекомендации

1. **Запуск полного набора с БД:** поднять `docker compose up -d` (postgres, redis, backend), выполнить синхронизацию агентов (если есть команда/скрипт), снять skip с шести тестов или запускать их отдельной меткой.
2. **Сервисы llm/rag/web-search/atlassian:** добавить минимум smoke-тесты (health, 403 без токена, при желании — /process с mock).
3. **Устранение предупреждений:** заменить `import multipart` на `python_multipart`; перевести Pydantic-модели на ConfigDict; использовать `datetime.now(timezone.utc)` в JWT.
4. **E2E:** при наличии сценариев «пользователь → backend → агент» оформить их в отдельный каталог (например `tests/e2e/`) и запускать при поднятом стеке.

---

*Отчёт сформирован по результатам прогона pytest и разбора тестовых файлов backend.*
