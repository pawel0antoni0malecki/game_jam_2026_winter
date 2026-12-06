"""Ulepszenia: broń i pancerz (kuźnia), budynki (3.7, 3.11)."""

from sqlmodel import Session

from app.sqlmodule import config
from app.sqlmodule.characters import top_up_recruitment
from app.sqlmodule.exceptions import GameValidationError, MaxUpgradeLevelError
from app.sqlmodule.helpers import (
    forbid_active_expedition,
    get_character,
    get_player,
    spend_gold,
    transactional,
)
from app.sqlmodule.models import Character, Player

GEAR_FIELDS = {"weapon": "weapon_level", "armor": "armor_level"}
BUILDINGS: dict[str, tuple[str, int, dict[int, int]]] = {
    # nazwa -> (pole gracza, maksimum, koszty: wartość obecna -> koszt)
    "tavern": ("tavern_level", config.MAX_TAVERN_LEVEL, config.TAVERN_UPGRADE_COSTS),
    "infirmary": (
        "infirmary_capacity",
        config.MAX_BUILDING_CAPACITY,
        config.BUILDING_CAPACITY_UPGRADE_COSTS,
    ),
    "psychiatric": (
        "psychiatric_capacity",
        config.MAX_BUILDING_CAPACITY,
        config.BUILDING_CAPACITY_UPGRADE_COSTS,
    ),
}


def building_field(building: str) -> tuple[str, int, dict[int, int]]:
    if building not in BUILDINGS:
        raise GameValidationError(
            f"Nieznany budynek {building!r}: tavern, infirmary, psychiatric"
        )
    return BUILDINGS[building]


@transactional
def upgrade_character_gear(
    session: Session, player_id: int, character_id: int, part: str
) -> Character:
    """Podnosi poziom broni ("weapon") lub pancerza ("armor") o 1 (3.7)."""
    if part not in GEAR_FIELDS:
        raise GameValidationError("part musi być 'weapon' albo 'armor'")
    player = get_player(session, player_id, lock=True)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    field = GEAR_FIELDS[part]
    level = getattr(character, field)
    if level >= config.MAX_GEAR_LEVEL:
        raise MaxUpgradeLevelError(f"Maksymalny poziom to {config.MAX_GEAR_LEVEL}")
    spend_gold(player, config.UPGRADE_COSTS[level])
    setattr(character, field, level + 1)
    return character


@transactional
def upgrade_building(session: Session, player_id: int, building: str) -> Player:
    """Podnosi poziom karczmy albo pojemność lecznicy lub psychiatryka o 1 (3.11)."""
    field, maximum, costs = building_field(building)
    player = get_player(session, player_id, lock=True)
    forbid_active_expedition(session, player_id)
    value = getattr(player, field)
    if value >= maximum:
        raise MaxUpgradeLevelError(f"Maksimum dla {building} to {maximum}")
    spend_gold(player, costs[value])
    setattr(player, field, value + 1)
    if building == "tavern":
        # większa karczma: nowi kandydaci od razu na wolnych miejscach
        top_up_recruitment(session, player)
    return player
