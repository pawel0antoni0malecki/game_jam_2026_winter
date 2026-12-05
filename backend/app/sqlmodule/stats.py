"""Zdrowie, psychika, mana i śmierć (3.8)."""

from sqlmodel import Session

from app.sqlmodule.helpers import change_stats, get_character, transactional
from app.sqlmodule.results import StatsResult


@transactional
def change_character_stats(
    session: Session,
    player_id: int,
    character_id: int,
    health_delta: int = 0,
    psyche_delta: int = 0,
    mana_delta: int = 0,
    artifact_guard_available: bool = True,
) -> StatsResult:
    """Jedyny sposób zmiany zdrowia, psychiki i many; śmierć jest automatyczna.

    Wartości dodatnie leczą, ujemne ranią lub zużywają manę. Działa na każdej
    liście, także podczas wyprawy.
    """
    character = get_character(session, player_id, character_id)
    return change_stats(
        session,
        character,
        health_delta=health_delta,
        psyche_delta=psyche_delta,
        mana_delta=mana_delta,
        artifact_guard_available=artifact_guard_available,
    )
