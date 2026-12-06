"""Usługi miejskie za złoto: leczenie i płatne odświeżenie karczmy (NOWE)."""

import random

from sqlmodel import Session

from app.sqlmodule import config
from app.sqlmodule.characters import refill_recruitment
from app.sqlmodule.exceptions import GameValidationError, InvalidMoveError
from app.sqlmodule.helpers import (
    forbid_active_expedition,
    get_character,
    get_player,
    spend_gold,
    transactional,
)
from app.sqlmodule.models import Character
from app.sqlmodule.results import HealResult
from app.sqlmodule.rules import heal_cost

HEAL_PARTS = ("health", "psyche", "both")


@transactional
def heal_character(
    session: Session, player_id: int, character_id: int, part: str = "both"
) -> HealResult:
    """Leczy postać za złoto: zdrowie 500, psychika 800 (każde za całość)."""
    if part not in HEAL_PARTS:
        raise GameValidationError("part musi być 'health', 'psyche' albo 'both'")
    player = get_player(session, player_id, lock=True)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    missing_health = config.MAX_HEALTH - character.health if part != "psyche" else 0
    missing_psyche = config.MAX_PSYCHE - character.psyche if part != "health" else 0
    if missing_health <= 0 and missing_psyche <= 0:
        raise InvalidMoveError("Postać nie wymaga leczenia")
    cost = heal_cost(max(0, missing_health), max(0, missing_psyche))
    spend_gold(player, cost)
    if part != "psyche":
        character.health = config.MAX_HEALTH
    if part != "health":
        character.psyche = config.MAX_PSYCHE
    return HealResult(character=character, cost=cost)


@transactional
def reroll_recruitment(
    session: Session, player_id: int, rng: random.Random | None = None
) -> list[Character]:
    """Płatne losowanie listy rekrutacji od nowa (REROLL_RECRUITMENT_COST)."""
    player = get_player(session, player_id, lock=True)
    forbid_active_expedition(session, player_id)
    spend_gold(player, config.REROLL_RECRUITMENT_COST)
    return refill_recruitment(session, player, rng)
