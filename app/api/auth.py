from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import AfterValidator, BaseModel, Field

from app.api.deps import SESSION_COOKIE, CurrentUser, Session, Token
from app.models import User
from app.profile import Profile
from app.services import auth

router = APIRouter(prefix="/api", tags=["auth"])

Email = Annotated[
    str,
    Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(str.lower),  # Asha@x.com and asha@x.com are one account
]


class SignupRequest(Profile):
    email: Email
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class ProfileResponse(BaseModel):
    """What a user may see about themselves. Has no password hash by design."""

    email: str | None
    name: str | None
    city: str
    address: str
    diet: str
    allergens: list[str]
    default_budget: int


def profile_response(user: User) -> ProfileResponse:
    return ProfileResponse(
        email=user.email,
        name=user.name,
        city=user.city,
        address=user.address_text,
        diet=user.diet,
        allergens=user.allergens,
        default_budget=user.default_budget,
    )


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth.TOKEN_LIFETIME["session"].total_seconds()),
        httponly=True,  # page scripts cannot read it
        secure=True,  # HTTPS only; browsers make an exception for localhost
        samesite="lax",  # other sites cannot send it with a POST
    )


@router.post("/auth/signup", status_code=201)
async def signup(body: SignupRequest, session: Session, response: Response) -> ProfileResponse:
    try:
        user, token = await auth.sign_up(session, body.email, body.password, body.name, body)
    except auth.EmailTakenError:
        raise HTTPException(409, "An account with this email already exists") from None
    set_session_cookie(response, token)
    return profile_response(user)


@router.post("/auth/login")
async def login(body: LoginRequest, session: Session, response: Response) -> ProfileResponse:
    try:
        user, token = await auth.log_in(session, body.email, body.password)
    except auth.BadCredentialsError:
        # The same answer for a wrong email and a wrong password.
        raise HTTPException(401, "Wrong email or password") from None
    set_session_cookie(response, token)
    return profile_response(user)


@router.post("/auth/logout", status_code=204)
async def logout(session: Session, token: Token, response: Response) -> None:
    if token:
        await auth.revoke_token(session, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me")
async def read_profile(user: CurrentUser) -> ProfileResponse:
    return profile_response(user)


@router.put("/me")
async def replace_profile(body: Profile, user: CurrentUser, session: Session) -> ProfileResponse:
    await auth.update_profile(session, user, body)
    return profile_response(user)
