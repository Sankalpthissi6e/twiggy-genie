"""Accounts and tokens. We store only hashes, never real passwords or tokens."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from psycopg.errors import UniqueViolation

from backend.db.connection import reading, transaction
from backend.services import profiles
from backend.services.errors import AppError

LOGIN_TOKEN_LIFE = timedelta(days=7)
EVAL_TOKEN_LIFE = timedelta(hours=24)

hasher = PasswordHasher()
# Checked when the email is unknown, so both kinds of wrong login take the same time.
DUMMY_HASH = hasher.hash("not a real password")


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token(db, user_id, life: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    db.execute("insert into api_tokens (user_id, token_hash, expires_at) values (%s, %s, %s)",
               [user_id, _fingerprint(token), datetime.now(timezone.utc) + life])
    return token


def signup(*, email: str, password: str, **profile) -> tuple[str, dict]:
    password_hash = hasher.hash(password)
    try:
        with transaction() as db:
            user = profiles.create_user(db, email=email.lower(), password_hash=password_hash,
                                        **profile)
            return _new_token(db, user["id"], LOGIN_TOKEN_LIFE), user
    except UniqueViolation:
        raise AppError("EMAIL_TAKEN", "This email already has an account.", "Log in instead.", 409)


def login(email: str, password: str) -> tuple[str, dict]:
    with transaction() as db:
        user = db.execute("select * from users where email = %s", [email.lower()]).fetchone()
        try:
            hasher.verify(user["password_hash"] if user else DUMMY_HASH, password)
        except VerifyMismatchError:
            user = None
        if user is None:
            raise AppError("LOGIN_FAILED", "Wrong email or password.", status=401)
        return _new_token(db, user["id"], LOGIN_TOKEN_LIFE), user


def eval_token(**profile) -> str:
    """A brand new user on every call, for the automated tests."""
    with transaction() as db:
        user = profiles.create_user(db, is_eval=True, **profile)
        return _new_token(db, user["id"], EVAL_TOKEN_LIFE)


def user_from_token(token: str) -> dict | None:
    """The only way the system learns who is calling."""
    with reading() as db:
        return db.execute(
            """select users.* from api_tokens join users on users.id = api_tokens.user_id
               where token_hash = %s and expires_at > now() and revoked_at is null""",
            [_fingerprint(token)],
        ).fetchone()


def logout(token: str) -> None:
    with transaction() as db:
        db.execute("update api_tokens set revoked_at = now() where token_hash = %s",
                   [_fingerprint(token)])
