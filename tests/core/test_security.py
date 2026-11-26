import re
from datetime import timedelta

import jwt
import pytest
from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from app.core import security
from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.security import TokenType


def _argon2_params(h: str) -> str:
    match = re.search(r"\$m=\d+,t=\d+,p=\d+\$", h)
    assert match
    return match.group(0)


def test_dummy_hash_uses_same_parameters_as_real_hashes():
    """Regression: a mismatched dummy hash made unknown emails measurably faster."""
    assert _argon2_params(security.DUMMY_HASH) == _argon2_params(
        security.hash_password("x")
    )


def test_hash_and_verify():
    hashed = security.hash_password("s3cret-value")
    assert hashed != "s3cret-value"
    assert security.verify_password("s3cret-value", hashed)
    assert not security.verify_password("other", hashed)


def test_verify_garbage_hash_returns_false():
    assert security.verify_password("x", "not-a-hash") is False


def test_hash_empty_password_rejected():
    with pytest.raises(ValueError, match="must not be empty"):
        security.hash_password("")


def test_needs_rehash():
    assert security.password_needs_rehash(security.hash_password("x")) is False
    weak = security.PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("x")
    assert security.password_needs_rehash(weak) is True
    assert security.password_needs_rehash("garbage") is True


@pytest.mark.parametrize(
    ("factory", "token_type"),
    [
        (security.create_access_token, TokenType.ACCESS),
        (security.create_refresh_token, TokenType.REFRESH),
        (security.create_password_reset_token, TokenType.RESET),
    ],
)
def test_token_roundtrip(factory, token_type):
    payload = security.decode_token(factory("user-id", 3), token_type)
    assert payload["sub"] == "user-id"
    assert payload["typ"] == token_type
    assert payload["ver"] == 3
    assert payload["jti"]


def test_token_type_is_enforced():
    token = security.create_password_reset_token("user-id")
    with pytest.raises(AuthenticationError):
        security.decode_token(token, TokenType.ACCESS)


def test_expired_token():
    token = security.create_access_token("u", expires_delta=timedelta(seconds=-5))
    with pytest.raises(AuthenticationError, match="Token expired"):
        security.decode_token(token, TokenType.ACCESS)


@pytest.mark.parametrize("claim", [{"aud": "someone-else"}, {"iss": "evil"}])
def test_wrong_audience_or_issuer(claim):
    payload = {
        "sub": "u",
        "typ": "access",
        "ver": 0,
        "iat": 0,
        "exp": 9_999_999_999,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        **claim,
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    with pytest.raises(AuthenticationError):
        security.decode_token(token, TokenType.ACCESS)


def test_token_with_other_secret_rejected():
    token = jwt.encode({"sub": "u"}, "another-secret-key-of-sufficient-length", "HS256")
    with pytest.raises(AuthenticationError):
        security.decode_token(token, TokenType.ACCESS)


@given(st.text(min_size=1, max_size=64))
@hypothesis_settings(deadline=None, max_examples=15)
def test_password_hash_property(password: str):
    hashed = security.hash_password(password)
    assert security.verify_password(password, hashed)
    assert not security.verify_password(password + "x", hashed)
