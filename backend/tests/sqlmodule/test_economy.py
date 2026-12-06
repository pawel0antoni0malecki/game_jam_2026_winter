"""Kuźnia, budynki, leczenie za złoto i płatna karczma (3.7, 3.11, NOWE)."""

import random

import pytest
from sqlmodel import Session

from app.sqlmodule import (
    config,
    heal_character,
    reroll_recruitment,
    start_expedition,
    upgrade_building,
    upgrade_character_gear,
)
from app.sqlmodule.exceptions import (
    ExpeditionActiveError,
    InsufficientGoldError,
    InvalidMoveError,
    MaxUpgradeLevelError,
    NotFoundError,
)
from app.sqlmodule.models import Player
from tests.sqlmodule.conftest import add_character, make_player, recruitment_ids


def test_upgrade_gear(session: Session, rich_player: Player) -> None:
    hero = add_character(session, rich_player)
    upgrade_character_gear(session, rich_player.id, hero.id, "weapon")
    upgrade_character_gear(session, rich_player.id, hero.id, "weapon")
    upgrade_character_gear(session, rich_player.id, hero.id, "armor")
    assert (hero.weapon_level, hero.armor_level) == (3, 2)
    assert rich_player.gold == 1_000_000 - 2500 - 4000 - 2500
    with pytest.raises(MaxUpgradeLevelError):
        upgrade_character_gear(session, rich_player.id, hero.id, "weapon")
    with pytest.raises(ValueError):
        upgrade_character_gear(session, rich_player.id, hero.id, "helmet")


def test_upgrade_gear_without_gold(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    with pytest.raises(InsufficientGoldError):
        upgrade_character_gear(session, player.id, hero.id, "weapon")
    assert hero.weapon_level == 1
    assert player.gold == 1000
    other = make_player(session, "Obcy", gold=10_000)
    with pytest.raises(NotFoundError):
        upgrade_character_gear(session, other.id, hero.id, "weapon")


def test_upgrade_buildings(session: Session, rich_player: Player) -> None:
    upgrade_building(session, rich_player.id, "tavern")
    upgrade_building(session, rich_player.id, "infirmary")
    upgrade_building(session, rich_player.id, "psychiatric")
    upgrade_building(session, rich_player.id, "psychiatric")
    assert rich_player.tavern_level == 2
    assert rich_player.infirmary_capacity == 2
    assert rich_player.psychiatric_capacity == 3
    assert rich_player.gold == 1_000_000 - 10_000 - 7_500 - 7_500 - 15_000
    with pytest.raises(MaxUpgradeLevelError):
        upgrade_building(session, rich_player.id, "psychiatric")
    with pytest.raises(ValueError):
        upgrade_building(session, rich_player.id, "forge")


def test_upgrade_building_without_gold(session: Session, player: Player) -> None:
    with pytest.raises(InsufficientGoldError):
        upgrade_building(session, player.id, "tavern")
    assert player.tavern_level == 1


def test_heal_character_costs(session: Session, rich_player: Player) -> None:
    player = rich_player
    hero = add_character(session, player, health=50, psyche=80)
    result = heal_character(session, player.id, hero.id, "health")
    assert result.cost == 500
    assert (hero.health, hero.psyche) == (100, 80)
    result = heal_character(session, player.id, hero.id)
    assert result.cost == 800
    assert hero.psyche == 100
    assert player.gold == 1_000_000 - 500 - 800
    with pytest.raises(InvalidMoveError):
        heal_character(session, player.id, hero.id)
    with pytest.raises(ValueError):
        heal_character(session, player.id, hero.id, "mana")


def test_heal_without_gold(session: Session, player: Player) -> None:
    hero = add_character(session, player, health=1, psyche=1)  # 500 + 800
    with pytest.raises(InsufficientGoldError):
        heal_character(session, player.id, hero.id)
    assert (hero.health, hero.psyche, player.gold) == (1, 1, 1000)


def test_reroll_recruitment(session: Session, player: Player) -> None:
    old = set(recruitment_ids(session, player))
    new = reroll_recruitment(session, player.id, rng=random.Random(9))
    assert player.gold == 500
    assert len(new) == 2 and old.isdisjoint({c.id for c in new})
    reroll_recruitment(session, player.id)
    with pytest.raises(InsufficientGoldError):
        reroll_recruitment(session, player.id)


def test_reroll_uses_tavern_level(session: Session, rich_player: Player) -> None:
    upgrade_building(session, rich_player.id, "tavern")
    assert len(reroll_recruitment(session, rich_player.id)) == 5


def test_town_actions_forbidden_during_expedition(
    session: Session, rich_player: Player
) -> None:
    hero = add_character(session, rich_player, "expedition", health=50)
    start_expedition(session, rich_player.id)
    for call in (
        lambda: upgrade_character_gear(session, rich_player.id, hero.id, "weapon"),
        lambda: upgrade_building(session, rich_player.id, "tavern"),
        lambda: heal_character(session, rich_player.id, hero.id),
        lambda: reroll_recruitment(session, rich_player.id),
    ):
        with pytest.raises(ExpeditionActiveError):
            call()
    assert rich_player.gold == 1_000_000


def test_tavern_upgrade_adds_candidates_keeping_current(session: Session) -> None:
    """Rozbudowa karczmy: obecni kandydaci zostają, dochodzą nowi do limitu."""
    from app.sqlmodule import upgrade_building
    from tests.sqlmodule.conftest import make_player, recruitment_ids

    player = make_player(session, gold=100_000)
    before = recruitment_ids(session, player)
    assert len(before) == config.TAVERN_LIMITS[1]

    upgrade_building(session, player.id, "tavern")
    after = recruitment_ids(session, player)
    assert set(before) <= set(after)
    assert len(after) == config.TAVERN_LIMITS[2]

    upgrade_building(session, player.id, "tavern")
    assert len(recruitment_ids(session, player)) == config.TAVERN_LIMITS[3]
    assert player.gold == 100_000 - sum(config.TAVERN_UPGRADE_COSTS.values())


def test_tavern_upgrade_after_recruiting_fills_all_free(session: Session) -> None:
    """Po werbunku karczma ma wolne miejsce: rozbudowa dopełnia do nowego limitu."""
    from app.sqlmodule import recruit_character, upgrade_building
    from tests.sqlmodule.conftest import make_player, recruitment_ids

    player = make_player(session, gold=100_000)
    recruit_character(session, player.id, recruitment_ids(session, player)[0])
    assert len(recruitment_ids(session, player)) == 1
    upgrade_building(session, player.id, "tavern")
    assert len(recruitment_ids(session, player)) == config.TAVERN_LIMITS[2]
