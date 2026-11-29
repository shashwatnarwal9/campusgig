from fastapi import APIRouter

from app.api.v1 import (
    admin,
    applications,
    auth,
    contracts,
    gigs,
    internal,
    profile,
    stats,
    storage,
    users,
    wallet,
)
from app.core.config import settings

api_router = APIRouter(prefix=settings.api_v1_prefix)
api_router.include_router(auth.router)
api_router.include_router(gigs.router)
api_router.include_router(applications.router)
api_router.include_router(contracts.router)
api_router.include_router(wallet.router)
api_router.include_router(profile.router)
api_router.include_router(storage.router)
api_router.include_router(users.router)
api_router.include_router(stats.router)
api_router.include_router(admin.router)
api_router.include_router(internal.router)

__all__ = ["api_router"]
