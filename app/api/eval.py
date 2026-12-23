"""The contest grader's entry point. The path, `budget` and `token` names are fixed."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import AliasChoices, BaseModel, Field

from app.api.deps import Session
from app.profile import Profile
from app.services import auth

router = APIRouter(prefix="/api/eval", tags=["eval"])


class EvalTokenRequest(Profile):
    city: str = "Bengaluru"
    # The grader calls it "budget"; the rest of the app calls it default_budget.
    default_budget: int = Field(
        default=500, gt=0, le=100_000, validation_alias=AliasChoices("budget", "default_budget")
    )


class EvalTokenResponse(BaseModel):
    token: str


@router.post("/token")
async def create_eval_token(
    body: EvalTokenRequest, request: Request, session: Session
) -> EvalTokenResponse:
    # Anyone can call this without signing in, so one client cannot fill the database.
    client = request.client.host if request.client else "unknown"
    limiter = request.app.state.eval_token_limiter
    if not limiter.allow(client):
        raise HTTPException(
            429, "Too many test tokens. Try again soon", {"Retry-After": str(limiter.seconds)}
        )
    return EvalTokenResponse(token=await auth.create_eval_user(session, body))
