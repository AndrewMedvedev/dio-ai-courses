from fastapi import APIRouter

from src.shared.api.include_routers import include_routers

router = APIRouter()
progress_router = APIRouter(prefix="/progress")
include_routers(progress_router, __name__, __path__)

from .course import learning_router  # noqa: E402

router.include_router(progress_router)
router.include_router(learning_router)
