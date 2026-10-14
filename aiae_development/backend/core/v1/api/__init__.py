from fastapi import APIRouter

from core.v1.api.auth import router as auth_router
from core.v1.api.system import router as system_router
from core.v1.api.workspace import router as workspace_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth", tags=["Identity"])
router.include_router(
    workspace_router,
    prefix="/workspace",
    tags=["Workspace"],
)
router.include_router(system_router, prefix="/systems", tags=["Systems"])

__all__ = ["router"]
