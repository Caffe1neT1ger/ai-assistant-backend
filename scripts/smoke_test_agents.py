"""
Смоук-тест: health агентов, модели LLM/RAG, маршрутизация agent-master.
Использует httpx (корректные cookie после логина).

Запуск в контейнере: python scripts/smoke_test_agents.py
С хоста: python scripts/smoke_test_agents.py http://127.0.0.1:8005
"""
from __future__ import annotations

import json
import os
import sys

import httpx

BASE = os.environ.get("SMOKE_API_BASE", sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@cloud.ru")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin123!")

AGENT_IDS = [
    "agent-master",
    "agent-llm",
    "agent-rag",
    "agent-atlassian",
    "agent-web-search",
    "agent-fstec-kb",
]


def main() -> int:
    print(f"API base: {BASE}\n")
    timeout = httpx.Timeout(120.0, connect=30.0)

    with httpx.Client(base_url=BASE.rstrip("/"), timeout=timeout, follow_redirects=True) as client:
        r = client.get("/health")
        print(f"[GET /health] -> {r.status_code}")
        if r.status_code != 200:
            print(r.text[:500])
            return 1

        r = client.post(
            "/api/v1/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        print(f"[POST /api/v1/auth/login] -> {r.status_code}")
        try:
            body = r.json()
        except json.JSONDecodeError:
            body = {}
        if body.get("mfa_required"):
            print("MFA включён — выполните scripts/disable_mfa_for_email.py или введите TOTP.")
            return 2
        if r.status_code != 200:
            print(r.text[:800])
            return 1

        r = client.get("/api/v1/agents")
        print(f"[GET /api/v1/agents] -> {r.status_code}")
        if r.status_code != 200:
            print(r.text[:800])
            return 1
        agents_payload = r.json()
        items = agents_payload.get("items") or []
        print(f"  агентов в списке: {len(items)}")
        for it in items:
            print(f"    - {it.get('id')}: {it.get('name')}")

        print("\n--- Health по агентам ---")
        health_ok = 0
        for aid in AGENT_IDS:
            hr = client.get(f"/api/v1/agents/{aid}/health")
            snippet = (hr.text or "")[:200].replace("\n", " ")
            ok = "OK" if hr.status_code == 200 else f"HTTP {hr.status_code}"
            print(f"  [{aid}] {ok} {snippet}")
            if hr.status_code == 200:
                health_ok += 1

        print("\n--- Модели (LLM / RAG) ---")
        for aid in ("agent-llm", "agent-rag"):
            mr = client.get(f"/api/v1/agents/{aid}/models")
            print(f"  [{aid}/models] -> {mr.status_code}")
            if mr.status_code == 200:
                try:
                    m = mr.json()
                    models = m.get("models") or []
                    print(f"    моделей: {len(models)}; примеры: {models[:5]}")
                except json.JSONDecodeError:
                    print(f"    {mr.text[:300]}")
            else:
                print(f"    {mr.text[:400]}")

        print("\n--- Чат: маршрутизация agent-master (ключевые слова из master_agent.json) ---")
        r = client.post("/api/v1/chat/sessions", json={"title": "smoke-master-routing"})
        print(f"[POST /api/v1/chat/sessions] -> {r.status_code}")
        if r.status_code != 201:
            print(r.text[:800])
            return 1
        session_id = r.json()["id"]

        scenarios = [
            ("Кратко: что такое корпоративный регламент доступа к документам?", "RAG keywords"),
            ("Найди в интернете актуальную версию Python 3.12", "web-search keywords"),
            ("Задача JIRA-42 в Confluence", "Atlassian keywords"),
        ]
        for text, note in scenarios:
            pr = client.post(
                "/api/v1/chat/messages",
                json={"session_id": str(session_id), "message": text, "agent_id": "agent-master"},
            )
            print(f"\n  Сценарий ({note}): POST /messages -> {pr.status_code}")
            if pr.status_code != 200:
                print(pr.text[:500])
                continue
            msg = pr.json()
            content = (msg.get("content") or "")[:400]
            print(f"  ответ (обрезка): {content!r}")

        print("\n--- Прямой вызов agent-llm ---")
        pr = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(session_id),
                "message": "Ответь одним словом: OK",
                "agent_id": "agent-llm",
            },
        )
        print(f"[POST /messages agent-llm] -> {pr.status_code}")
        if pr.status_code == 200:
            print(f"  {pr.json().get('content', '')[:500]!r}")
        else:
            print(pr.text[:600])

        print(
            f"\nИтого: health 200 у {health_ok}/{len(AGENT_IDS)} агентов "
            "(если сервисы агентов не запущены — ожидаются 503 на health)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
