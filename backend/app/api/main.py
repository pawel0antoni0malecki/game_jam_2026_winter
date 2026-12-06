from fastapi import APIRouter

from app.api.routes import (
    game,
    game_admin,
    game_arena,
    game_expedition,
    items,
    login,
    private,
    users,
    utils,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(game.router)
api_router.include_router(game_expedition.router)
api_router.include_router(game_arena.router)
api_router.include_router(game_admin.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
