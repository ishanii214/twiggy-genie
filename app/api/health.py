from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Report that the process is up. Must never touch the database (Neon quota)."""
    return {"status": "ok"}
