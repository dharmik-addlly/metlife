from core.v1.api.system.system_api import router as system_router
from core.v1.api.system.system_member_api import router as member_router
from core.v1.api.system.system_version_api import router as version_router

router = system_router
router.include_router(member_router)
router.include_router(version_router)

__all__ = ["router"]
