"""
Ручная проверка полного MFA-потока с использованием TOTP (совместим с Google Authenticator).

Запуск (из контейнера backend):

    python scripts/check_mfa_totp_flow.py

Сценарий:
 1. Регистрирует или переиспользует тестового пользователя mfa-test@local.
 2. Выполняет обычный login (MFA ещё не включена).
 3. Вызывает /auth/mfa/setup, получает секрет, генерирует TOTP-код и включает MFA.
 4. Делает logout.
 5. Выполняет login ещё раз — сервер должен вернуть mfa_required=true и только session cookie.
 6. Генерирует новый TOTP-код и вызывает /auth/mfa/verify, ожидая успешную выдачу access-cookie.

При успехе печатает краткий отчёт и завершает работу с кодом 0; при ошибке поднимает исключение.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pyotp


BASE_URL = "http://localhost:8000/api/v1"
TEST_EMAIL = "mfa.test@example.com"
TEST_PASSWORD = "Test1234!"


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE_URL, follow_redirects=True) as client:
        # 1. Register user (idempotent: если уже есть, переиспользуем).
        print("STEP 1: register (idempotent)...")
        try:
            r = await client.post(
                "/auth/register",
                json={"email": TEST_EMAIL, "name": "MFA Test", "password": TEST_PASSWORD},
                timeout=10,
            )
            if r.status_code not in (201, 400):
                raise RuntimeError(f"Unexpected status on register: {r.status_code} {r.text}")
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"Register failed: {e}") from e

        # 2. First login (MFA disabled, expect mfa_required=false).
        print("STEP 2: first login (MFA disabled)...")
        r = await client.post(
            "/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
            timeout=10,
        )
        if r.status_code != 200:
            raise RuntimeError(f"Login failed: {r.status_code} {r.text}")
        body: dict[str, Any] = r.json()
        if body.get("mfa_required"):
            raise RuntimeError("Expected mfa_required=false on first login, got true")
        if not client.cookies.get("session_id"):
            raise RuntimeError("Session cookie not set after login")

        # 3. Setup MFA: get secret and enable with TOTP code.
        print("STEP 3: setup MFA (get secret)...")
        r = await client.post("/auth/mfa/setup", timeout=10)
        if r.status_code != 200:
            raise RuntimeError(f"MFA setup failed: {r.status_code} {r.text}")
        secret = r.json().get("secret")
        if not secret:
            raise RuntimeError("MFA setup did not return secret")
        totp = pyotp.TOTP(secret)
        code = totp.now()

        print("STEP 4: enable MFA with TOTP code...")
        r = await client.post("/auth/mfa/enable", json={"code": code}, timeout=10)
        if r.status_code != 200:
            raise RuntimeError(f"MFA enable failed: {r.status_code} {r.text}")

        # 5. Logout
        print("STEP 5: logout...")
        r = await client.post("/auth/logout", timeout=10)
        if r.status_code != 200:
            raise RuntimeError(f"Logout failed: {r.status_code} {r.text}")
        # cookies очищаются, но клиент может ещё держать старые значения — это не критично.

        # 6. Second login: expect mfa_required=true and only session cookie.
        print("STEP 6: second login (MFA enabled, expect mfa_required=true)...")
        r = await client.post(
            "/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
            timeout=10,
        )
        if r.status_code != 200:
            raise RuntimeError(f"Second login failed: {r.status_code} {r.text}")
        body = r.json()
        if not body.get("mfa_required"):
            raise RuntimeError("Expected mfa_required=true on second login, got false")
        session_cookie = client.cookies.get("session_id")
        if not session_cookie:
            raise RuntimeError("Session cookie not set after second login with MFA")

        # 7. Verify MFA code and expect access cookie.
        print("STEP 7: verify MFA code via /auth/mfa/verify...")
        code = totp.now()
        r = await client.post("/auth/mfa/verify", json={"code": code}, timeout=10)
        if r.status_code != 200:
            raise RuntimeError(f"MFA verify failed: {r.status_code} {r.text}")
        access_cookie = client.cookies.get("access_token")
        if not access_cookie:
            raise RuntimeError("Access cookie not set after MFA verify")

        print("MFA TOTP flow OK: register → login → setup → enable → login(mfa_required) → verify.")


if __name__ == "__main__":
    asyncio.run(main())

