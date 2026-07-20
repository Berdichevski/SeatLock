import uuid

import pytest

from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_digest,
    verify_password,
)
from app.services.utils import as_utc, stable_hash


def test_password_hash_and_tokens() -> None:
    password_hash = hash_password("correct-horse")
    assert password_hash != "correct-horse"
    assert verify_password("correct-horse", password_hash)
    assert not verify_password("wrong-password", password_hash)

    user_id = uuid.uuid4()
    access = create_access_token(user_id)
    refresh = create_refresh_token(user_id)
    assert decode_token(access, "access")["sub"] == str(user_id)
    assert decode_token(refresh, "refresh")["sub"] == str(user_id)
    assert token_digest(refresh) == token_digest(refresh)
    assert token_digest(refresh) != refresh
    with pytest.raises(AuthenticationError):
        decode_token(access, "refresh")


def test_stable_hash_and_naive_datetime() -> None:
    from datetime import datetime

    assert stable_hash({"b": 2, "a": 1}) == stable_hash({"a": 1, "b": 2})
    assert as_utc(datetime(2026, 1, 1)).tzinfo is not None
