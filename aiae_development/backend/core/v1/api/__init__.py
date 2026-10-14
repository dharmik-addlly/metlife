from fastapi import APIRouter

from core.v1.api.auth import router as auth_router
from core.v1.api.workspace import router as workspace_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth", tags=["Identity"])
router.include_router(
    workspace_router,
    prefix="/workspace",
    tags=["Workspace"],
)

__all__ = ["router"]
