"""Arena: walka gracz kontra gracz. Klient wysyła tylko akcje, serwer liczy
skutki i podbija wersję stanu; klienci co 0,5 s pytają o wersję."""

from typing import Any

from fastapi import APIRouter

from app import sqlmodule as game
from app.api.deps import CurrentPlayerId, SessionDep
from app.api.game_schemas import (
    ArenaActionRequest,
    ArenaMatchPublic,
    ArenaPlayerPublic,
    ArenaStatusPublic,
    ArenaVersionPublic,
    IdPath,
)
from app.sqlmodule import config
from app.sqlmodule.helpers import utc_now
from app.sqlmodule.models import ArenaMatch, Player

router = APIRouter(prefix="/game/arena", tags=["arena"])


def seconds_left(match: ArenaMatch) -> float:
    if match.status != "active":
        return 0.0
    elapsed = (utc_now() - match.turn_started_at).total_seconds()
    return round(max(0.0, config.ARENA_TURN_SECONDS - elapsed), 1)


def player_public(session: SessionDep, player_id: int) -> ArenaPlayerPublic:
    player = session.get(Player, player_id)
    if player is None:  # konto usunięte w trakcie walki
        return ArenaPlayerPublic(player_id=player_id, nick="?", avatar=1)
    return ArenaPlayerPublic(
        player_id=player_id, nick=player.nick, avatar=player.avatar
    )


def match_public(
    session: SessionDep, match: ArenaMatch, player_id: int
) -> ArenaMatchPublic:
    assert match.id is not None
    state = game.load_state(match)
    other = match.player2_id if player_id == match.player1_id else match.player1_id
    return ArenaMatchPublic.model_validate(
        {
            "id": match.id,
            "version": match.version,
            "status": match.status,
            "winner_id": match.winner_id,
            "end_reason": match.end_reason,
            "round": state["round"],
            "turn": state["turn"],
            "seconds_left": seconds_left(match),
            "turn_seconds": config.ARENA_TURN_SECONDS,
            "you": player_public(session, player_id),
            "opponent": player_public(session, other),
            "units": state["units"],
            "log": state["log"],
            "rewards": state.get("rewards", {}),
        }
    )


@router.get("", response_model=ArenaStatusPublic)
def read_status(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    """Czekam w kolejce / mam walkę (match_id) / nic. Odpytywane w kolejce."""
    status = game.arena_status(session, player_id)
    return ArenaStatusPublic.model_validate(status, from_attributes=True)


@router.post("/join", response_model=ArenaStatusPublic)
def join(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    """„Walcz”: walka z pierwszym czekającym graczem albo miejsce w kolejce."""
    status = game.join_arena(session, player_id)
    return ArenaStatusPublic.model_validate(status, from_attributes=True)


@router.post("/leave", response_model=ArenaStatusPublic)
def leave(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    status = game.leave_arena_queue(session, player_id)
    return ArenaStatusPublic.model_validate(status, from_attributes=True)


@router.get("/matches/{match_id}/version", response_model=ArenaVersionPublic)
def read_version(
    session: SessionDep, player_id: CurrentPlayerId, match_id: IdPath
) -> Any:
    """Wersja stanu walki: starsza u klienta = pobierz pełny stan."""
    match = game.arena_match_version(session, player_id, match_id)
    assert match.id is not None
    state = game.load_state(match)
    return ArenaVersionPublic.model_validate(
        {
            "match_id": match.id,
            "version": match.version,
            "status": match.status,
            "turn": state["turn"],
            "seconds_left": seconds_left(match),
        }
    )


@router.get("/matches/{match_id}", response_model=ArenaMatchPublic)
def read_match(
    session: SessionDep, player_id: CurrentPlayerId, match_id: IdPath
) -> Any:
    match = game.get_arena_match(session, player_id, match_id)
    return match_public(session, match, player_id)


@router.post("/matches/{match_id}/action", response_model=ArenaMatchPublic)
def action(
    session: SessionDep,
    player_id: CurrentPlayerId,
    match_id: IdPath,
    body: ArenaActionRequest,
) -> Any:
    """Ruch jedną postacią; serwer liczy trafienie i obrażenia."""
    match = game.arena_action(
        session, player_id, match_id, body.unit, body.skill_id, body.target
    )
    return match_public(session, match, player_id)
