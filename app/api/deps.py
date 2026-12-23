"""Things routes ask for: a database session and the signed-in user."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.services import auth

SESSION_COOKIE = "session"

bearer = HTTPBearer(auto_error=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    engine = request.app.state.engine
    if engine is None:
        raise HTTPException(503, "Database is not configured")
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session


Session = Annotated[AsyncSession, Depends(get_session)]


async def get_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str | None:
    """API clients send a bearer token. The browser sends a cookie."""
    if credentials:
        return credentials.credentials
    return request.cookies.get(SESSION_COOKIE)


Token = Annotated[str | None, Depends(get_token)]


async def get_current_user(session: Session, token: Token) -> User:
    user = await auth.user_for_token(session, token) if token else None
    if user is None:
        raise HTTPException(401, "Sign in first", headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
