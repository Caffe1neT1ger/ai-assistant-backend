"""
Тесты безопасности (4.1, 4.2): пароли Argon2, JWT create/verify.
"""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from shared.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    verify_token,
)


def test_hash_password_returns_different_from_plain():
    hashed = hash_password("secret123")
    assert hashed != "secret123"
    assert len(hashed) > 0


def test_verify_password_correct():
    hashed = hash_password("secret123")
    assert verify_password("secret123", hashed) is True


def test_verify_password_incorrect():
    hashed = hash_password("secret123")
    assert verify_password("wrong", hashed) is False


def test_verify_password_none_hash():
    assert verify_password("any", None) is False


def test_create_access_token_and_verify():
    token = create_access_token("user-uuid", "u@b.c", "user")
    payload = verify_token(token, require_type="access")
    assert payload["sub"] == "user-uuid"
    assert payload["email"] == "u@b.c"
    assert payload["role"] == "user"
    assert payload["type"] == "access"
    assert "exp" in payload
    assert "iat" in payload


def test_create_refresh_token_and_verify():
    token = create_refresh_token("user-uuid")
    payload = verify_token(token, require_type="refresh")
    assert payload["sub"] == "user-uuid"
    assert payload["type"] == "refresh"


def test_verify_token_rejects_access_when_refresh_required():
    token = create_access_token("u", "e@b.c", "user")
    with pytest.raises(Exception):  # HTTPException from verify_token
        verify_token(token, require_type="refresh")


def test_verify_token_rejects_refresh_when_access_required():
    token = create_refresh_token("u")
    with pytest.raises(Exception):
        verify_token(token, require_type="access")
