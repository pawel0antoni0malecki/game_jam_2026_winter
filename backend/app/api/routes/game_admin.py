"""Endpointy administratora gry (Część 3): tylko superuser, do użycia ze Swaggera.

Gracza wskazuje się przez player_id w ścieżce. Każde wywołanie trafia do logu
razem z e-mailem administratora (log_admin_call); same funkcje admin_* logują
argumenty i wynik.
"""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app import sqlmodule as game
from app.api.deps import SessionDep, get_current_active_superuser
from app.api.game_schemas import (
    ActiveExpeditionPublic,
    AdminCharacterCreate,
    AdminCharacterUpdate,
    AdminMoveRequest,
    AdminPlayerListEntry,
    AdminResultPublic,
    AuditReportPublic,
    Building,
    BuildingLevelUpdate,
    CloseExpeditionRequest,
    ConfirmRequest,
    GoldChange,
    GrantRequest,
    IdPath,
    PlayerDumpPublic,
    ProgressUpdate,
    ResetAllRequest,
    ServerOverviewPublic,
)
from app.models import User
from app.sqlmodule import config

logger = logging.getLogger("app.api.game_admin")

AdminUser = Annotated[User, Depends(get_current_active_superuser)]


def log_admin_call(request: Request, admin: AdminUser) -> None:
    logger.info("admin %s: %s %s", admin.email, request.method, request.url.path)


router = APIRouter(
    prefix="/admin/game", tags=["admin"], dependencies=[Depends(log_admin_call)]
)


def result(value: Any) -> AdminResultPublic:
    return AdminResultPublic.model_validate(value)


# --- wgląd --------------------------------------------------------------------------


@router.get("/players", response_model=list[AdminPlayerListEntry])
def list_players(
    session: SessionDep,
    search: str | None = None,
    limit: int = Query(default=50, ge=1, le=config.ADMIN_LIST_MAX_LIMIT),
    offset: int = Query(default=0, ge=0, le=config.MAX_DB_INT),
) -> Any:
    return [
        AdminPlayerListEntry.model_validate(p)
        for p in game.admin_list_players(
            session, search=search, limit=limit, offset=offset
        )
    ]


@router.get("/players/{player_id}", response_model=PlayerDumpPublic)
def player_dump(session: SessionDep, player_id: IdPath) -> Any:
    return PlayerDumpPublic.model_validate(
        game.admin_get_player_dump(session, player_id)
    )


@router.get("/overview", response_model=ServerOverviewPublic)
def overview(session: SessionDep) -> Any:
    return ServerOverviewPublic.model_validate(game.admin_get_overview(session))


@router.get("/expeditions", response_model=list[ActiveExpeditionPublic])
def active_expeditions(session: SessionDep) -> Any:
    return [
        ActiveExpeditionPublic.model_validate(e)
        for e in game.admin_list_active_expeditions(session)
    ]


@router.get("/players/{player_id}/audit", response_model=AuditReportPublic)
def audit_player(session: SessionDep, player_id: IdPath) -> Any:
    return AuditReportPublic.model_validate(game.admin_audit_player(session, player_id))


@router.get("/audit", response_model=list[AuditReportPublic])
def audit_all(session: SessionDep, only_problems: bool = True) -> Any:
    reports = game.admin_audit_all(session).values()
    return [
        AuditReportPublic.model_validate(r)
        for r in reports
        if not (only_problems and r.ok)
    ]


# --- zasoby gracza --------------------------------------------------------------------


@router.post("/players/{player_id}/gold", response_model=AdminResultPublic)
def grant_gold(session: SessionDep, player_id: IdPath, body: GoldChange) -> Any:
    return result(game.admin_grant_gold(session, player_id, body.amount))


@router.put("/players/{player_id}/progress", response_model=AdminResultPublic)
def set_progress(session: SessionDep, player_id: IdPath, body: ProgressUpdate) -> Any:
    return result(
        game.admin_set_player_progress(session, player_id, body.level, body.xp)
    )


@router.put(
    "/players/{player_id}/buildings/{building}", response_model=AdminResultPublic
)
def set_building(
    session: SessionDep,
    player_id: IdPath,
    building: Building,
    body: BuildingLevelUpdate,
) -> Any:
    return result(
        game.admin_set_building_level(session, player_id, building, body.level)
    )


@router.post("/players/{player_id}/artifacts", response_model=AdminResultPublic)
def grant_artifact(session: SessionDep, player_id: IdPath, body: GrantRequest) -> Any:
    return result(
        game.admin_grant_artifact(session, player_id, body.definition_id, body.count)
    )


@router.post("/players/{player_id}/items", response_model=AdminResultPublic)
def grant_item(session: SessionDep, player_id: IdPath, body: GrantRequest) -> Any:
    return result(
        game.admin_grant_item(session, player_id, body.definition_id, body.count)
    )


@router.delete("/artifacts/{artifact_id}", response_model=AdminResultPublic)
def delete_artifact(session: SessionDep, artifact_id: IdPath) -> Any:
    return result(game.admin_delete_artifact(session, artifact_id))


@router.delete("/players/{player_id}/inventory", response_model=AdminResultPublic)
def clear_inventory(session: SessionDep, player_id: IdPath) -> Any:
    return result(game.admin_clear_inventory(session, player_id))


# --- postacie ----------------------------------------------------------------------------


@router.post("/players/{player_id}/characters", response_model=AdminResultPublic)
def create_character(
    session: SessionDep, player_id: IdPath, body: AdminCharacterCreate
) -> Any:
    return result(
        game.admin_create_character(
            session, player_id, body.list_type, class_id=body.class_id, name=body.name
        )
    )


@router.patch("/characters/{character_id}", response_model=AdminResultPublic)
def update_character(
    session: SessionDep, character_id: IdPath, body: AdminCharacterUpdate
) -> Any:
    return result(
        game.admin_set_character(
            session, character_id, **body.model_dump(exclude_none=True)
        )
    )


@router.post("/characters/{character_id}/heal", response_model=AdminResultPublic)
def heal_character(session: SessionDep, character_id: IdPath) -> Any:
    return result(game.admin_heal_character(session, character_id))


@router.post("/characters/{character_id}/move", response_model=AdminResultPublic)
def move_character(
    session: SessionDep, character_id: IdPath, body: AdminMoveRequest
) -> Any:
    return result(
        game.admin_move_character(
            session, character_id, body.target_list, body.position
        )
    )


@router.post("/characters/{character_id}/kill", response_model=AdminResultPublic)
def kill_character(session: SessionDep, character_id: IdPath) -> Any:
    return result(game.admin_kill_character(session, character_id))


@router.delete("/characters/{character_id}", response_model=AdminResultPublic)
def delete_character(session: SessionDep, character_id: IdPath) -> Any:
    return result(game.admin_delete_character(session, character_id))


@router.post(
    "/players/{player_id}/recruitment/refresh", response_model=AdminResultPublic
)
def refresh_recruitment(session: SessionDep, player_id: IdPath) -> Any:
    return result(game.admin_refresh_recruitment(session, player_id))


# --- wyprawa, reset, dane stałe ----------------------------------------------------------------


@router.post("/players/{player_id}/expedition/close", response_model=AdminResultPublic)
def close_expedition(
    session: SessionDep, player_id: IdPath, body: CloseExpeditionRequest
) -> Any:
    return result(game.admin_close_expedition(session, player_id, body.mode))


@router.post("/players/{player_id}/reset", response_model=AdminResultPublic)
def reset_player(session: SessionDep, player_id: IdPath, body: ConfirmRequest) -> Any:
    return result(game.admin_reset_player(session, player_id, confirm=body.confirm))


@router.delete("/players/{player_id}", response_model=AdminResultPublic)
def delete_player_profile(
    session: SessionDep, player_id: IdPath, confirm: bool = Query(default=False)
) -> Any:
    """Usuwa profil gry (konto zostaje). Wymaga ?confirm=true."""
    return result(game.admin_delete_player_profile(session, player_id, confirm=confirm))


@router.post("/reset-all", response_model=AdminResultPublic)
def reset_all(session: SessionDep, body: ResetAllRequest) -> Any:
    """Usuwa dane gry wszystkich graczy. Wymaga frazy "RESET ALL"."""
    return result(game.admin_reset_all_game_data(session, body.confirm_phrase))


@router.post("/static-data/reseed", response_model=AdminResultPublic)
def reseed(session: SessionDep) -> Any:
    return result(game.admin_reseed_static_data(session))
