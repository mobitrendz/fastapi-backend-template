from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.config import Settings, parse_list
from app.models.user import UserCreate, UserRole

STRONG = "x" * 40


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "PROJECT_NAME": "test",
        "STACK_NAME": "test",
        "FRONTEND_HOST": "http://localhost:5173",
        "SECRET_KEY": STRONG,
        "SUPER_USER_NAME": "admin",
        "SUPER_USER_EMAIL": "admin@example.com",
        "SUPER_USER_PASSWORD": STRONG,
        "POSTGRES_SERVER": "localhost",
        "POSTGRES_DB": "db",
        "POSTGRES_USER": "user",
        "POSTGRES_PASSWORD": STRONG,
        "ENVIRONMENT": "production",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_parse_list():
    assert parse_list("a, b,,c") == ["a", "b", "c"]
    assert parse_list(["a"]) == ["a"]
    assert parse_list('["a"]') == '["a"]'
    with pytest.raises(ValueError, match="123"):
        parse_list(123)


def test_production_rejects_default_secrets():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(SECRET_KEY="changethis")
    with pytest.raises(ValidationError, match="POSTGRES_PASSWORD"):
        make_settings(POSTGRES_PASSWORD="changethis")


def test_production_requires_long_secret_key():
    with pytest.raises(ValidationError, match="at least 32"):
        make_settings(SECRET_KEY="short-but-not-default")


def test_local_only_warns_about_default_secrets():
    with pytest.warns(UserWarning, match="SECRET_KEY"):
        s = make_settings(ENVIRONMENT="local", SECRET_KEY="changethis")
    assert s.SECRET_KEY == "changethis"


def test_unknown_environment_rejected():
    with pytest.raises(ValidationError):
        make_settings(ENVIRONMENT="dev")


def test_derived_values():
    s = make_settings(BACKEND_CORS_ORIGINS="http://a.test/, http://b.test")
    assert s.all_cors_origins == [
        "http://a.test",
        "http://b.test",
        "http://localhost:5173",
    ]
    assert s.jwt_issuer == "test"
    assert s.jwt_audience == "test-api"
    assert s.EMAILS_FROM_NAME == "test"
    assert str(s.SQLALCHEMY_DATABASE_URI).startswith("postgresql+psycopg://user:")
    assert s.emails_enabled is False
    assert make_settings(SMTP_HOST="smtp", EMAILS_FROM_EMAIL="a@b.co").emails_enabled


# NUL and surrogates are rejected (see tests/api/test_input_validation.py).
VALID_CHARACTERS = st.characters(exclude_characters="\x00", exclude_categories=["Cs"])


@given(
    email=st.emails(),
    password=st.text(VALID_CHARACTERS, min_size=8, max_size=64),
)
def test_user_create_normalizes_email(email: str, password: str):
    user = UserCreate(email=email.upper(), password=password, role=UserRole.USER)
    assert user.email == user.email.lower()
