"""Endpointy wyprawy. Klient liczy walki, serwer zapisuje skutki i stan."""

import json
from typing import Any

from fastapi import APIRouter

from app import sqlmodule as game
from app.api.deps import CurrentPlayerId, SessionDep
from app.api.game_schemas import (
    ExpeditionEndPublic,
    ExpeditionStartPublic,
    ExpeditionStartRequest,
    ExpeditionStatePublic,
    ExpeditionStateUpdate,
    FightRewardsRequest,
    FinishRequest,
    IdPath,
    ListEntryPublic,
    ManaPublic,
    RewardsPublic,
)

router = APIRouter(prefix="/game/expedition", tags=["expedition"])


def dump_state(state: dict[str, Any]) -> str:
    """Stan jako zwarty JSON (limit EXPEDITION_STATE_MAX_BYTES liczy sqlmodule)."""
    return json.dumps(state, separators=(",", ":"), ensure_ascii=False)


@router.get("", response_model=ExpeditionStatePublic | None)
def read_expedition(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    """Stan aktywnej wyprawy (wznowienie po zalogowaniu) albo null."""
    state = game.get_expedition_state(session, player_id)
    return ExpeditionStatePublic.model_validate(state) if state is not None else None


@router.post("/start", response_model=ExpeditionStartPublic)
def start(
    session: SessionDep, player_id: CurrentPlayerId, body: ExpeditionStartRequest
) -> Any:
    return ExpeditionStartPublic.model_validate(
        game.start_expedition(session, player_id, dump_state(body.state))
    )


@router.put("/state", response_model=ExpeditionStatePublic)
def save_state(
    session: SessionDep, player_id: CurrentPlayerId, body: ExpeditionStateUpdate
) -> Any:
    return ExpeditionStatePublic.model_validate(
        game.save_expedition_state(session, player_id, dump_state(body.state))
    )


@router.post("/fights", response_model=RewardsPublic)
def fight_rewards(
    session: SessionDep, player_id: CurrentPlayerId, body: FightRewardsRequest
) -> Any:
    """Nagrody za wygraną walkę; powtórzone fight_id daje 409."""
    return RewardsPublic.model_validate(
        game.apply_fight_rewards(session, player_id, body.fight_id, body.gold, body.xp)
    )


@router.post("/mana-regen", response_model=list[ManaPublic])
def mana_regen(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    """Po każdym pokoju: regeneracja many magów z drużyny."""
    return [
        ManaPublic(character_id=cid, mana=mana)
        for cid, mana in game.regenerate_mana(session, player_id)
    ]


@router.post("/evacuate/{character_id}", response_model=ListEntryPublic)
def evacuate(
    session: SessionDep, player_id: CurrentPlayerId, character_id: IdPath
) -> Any:
    """Umiejętność Przeniesienie: postać na skraju śmierci wraca na listę active."""
    return game.evacuate_character(session, player_id, character_id)


@router.post("/finish", response_model=ExpeditionEndPublic)
def finish(session: SessionDep, player_id: CurrentPlayerId, body: FinishRequest) -> Any:
    """Koniec wyprawy (success=false także dla porzucenia)."""
    return ExpeditionEndPublic.model_validate(
        game.finish_expedition(session, player_id, body.success)
    )
