"""Accounts, passwords and access tokens."""

import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthToken, User
from app.profile import Profile

TokenKind = Literal["session", "eval"]
TOKEN_LIFETIME: dict[TokenKind, timedelta] = {
    "session": timedelta(days=7),
    "eval": timedelta(hours=24),
}

hasher = PasswordHasher()
# Checked when the email is unknown, so both failures take about the same time.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe())


class EmailTakenError(Exception):
    pass


class BadCredentialsError(Exception):
    pass


def hash_token(token: str) -> str:
    # A fast hash is enough here: the token is long and random, unlike a password.
    return hashlib.sha256(token.encode()).hexdigest()


def password_matches(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


async def issue_token(session: AsyncSession, user_id: UUID, kind: TokenKind) -> str:
    """Store only the hash, and return the raw token this one time."""
    token = secrets.token_urlsafe(32)
    session.add(
        AuthToken(
            user_id=user_id,
            token_hash=hash_token(token),
            kind=kind,
            expires_at=datetime.now(UTC) + TOKEN_LIFETIME[kind],
        )
    )
    await session.flush()
    return token


async def sign_up(
    session: AsyncSession, email: str, password: str, name: str | None, profile: Profile
) -> tuple[User, str]:
    # argon2 is slow on purpose, so it runs in a thread instead of blocking other requests.
    password_hash = await asyncio.to_thread(hasher.hash, password)
    user = User(
        kind="registered",
        email=email,
        password_hash=password_hash,
        name=name,
        **profile.user_columns(),
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as error:
        await session.rollback()
        # The unique constraint decides, so two signups at once cannot both succeed.
        if "uq_users_email" in str(error.orig):
            raise EmailTakenError from error
        raise
    token = await issue_token(session, user.id, "session")
    await session.commit()
    return user, token


async def log_in(session: AsyncSession, email: str, password: str) -> tuple[User, str]:
    user = await session.scalar(select(User).where(User.email == email))
    password_hash = user.password_hash if user else DUMMY_HASH
    matches = await asyncio.to_thread(password_matches, password_hash, password)
    if user is None or not matches:
        raise BadCredentialsError
    token = await issue_token(session, user.id, "session")
    await session.commit()
    return user, token


async def create_eval_user(session: AsyncSession, profile: Profile) -> str:
    """Create a fresh user with no email or password, reachable only by the returned token."""
    user = User(kind="eval", **profile.user_columns())
    session.add(user)
    await session.flush()
    token = await issue_token(session, user.id, "eval")
    await session.commit()
    return token


async def user_for_token(session: AsyncSession, token: str) -> User | None:
    return await session.scalar(
        select(User)
        .join(AuthToken, AuthToken.user_id == User.id)
        .where(
            AuthToken.token_hash == hash_token(token),
            AuthToken.revoked_at.is_(None),
            AuthToken.expires_at > datetime.now(UTC),
        )
    )


async def revoke_token(session: AsyncSession, token: str) -> None:
    await session.execute(
        update(AuthToken)
        .where(AuthToken.token_hash == hash_token(token), AuthToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await session.commit()


async def update_profile(session: AsyncSession, user: User, profile: Profile) -> None:
    for column, value in profile.user_columns().items():
        setattr(user, column, value)
    await session.commit()
