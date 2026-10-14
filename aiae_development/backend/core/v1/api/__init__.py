from fastapi import APIRouter

from core.v1.api.auth import router as auth_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth", tags=["Identity"])

__all__ = ["router"]
