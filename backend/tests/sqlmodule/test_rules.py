"""Testy czystych reguł gry (rules.py), puli imion i stałych (bez bazy)."""

from types import SimpleNamespace

import pytest

from app.sqlmodule import config, static_data
from app.sqlmodule.names import NAMES, available_names
from app.sqlmodule.rules import (
    apply_level_ups,
    ceil_mul,
    character_combat_stats,
    effect_number,
    expedition_level,
    heal_cost,
    is_near_death,
    parse_effects,
    placement_cells,
    placement_fits,
    player_level_reward,
    player_xp_required,
    psyche_modifiers,
    rotated_shape,
    xp_required,
)


def test_parse_effects_numbers_signs_and_text() -> None:
    assert parse_effects("a=1; b=+8; c=-5; target=character") == {
        "a": 1.0,
        "b": 8.0,
        "c": -5.0,
        "target": "character",
    }
    assert parse_effects("") == {}
    assert parse_effects("-") == {}


@pytest.mark.parametrize("text", ["a", "=1", "a=", "a=1; a=2"])
def test_parse_effects_rejects_bad_text(text: str) -> None:
    with pytest.raises(ValueError):
        parse_effects(text)


def test_effect_number_default_for_missing_or_text() -> None:
    fx = parse_effects("x=2; target=character")
    assert effect_number(fx, "x", 1.0) == 2.0
    assert effect_number(fx, "y", 1.0) == 1.0
    assert effect_number(fx, "target", 0.0) == 0.0


@pytest.mark.parametrize(
    ("value", "mult", "expected"),
    [(10, 1.1, 11), (7, 0.7, 5), (10, 1.0, 10), (0, 1.5, 0), (100, 1.15, 115)],
)
def test_ceil_mul_exact(value: int, mult: float, expected: int) -> None:
    assert ceil_mul(value, mult) == expected


def test_xp_required_curves() -> None:
    assert [xp_required(lvl) for lvl in (2, 3, 4, 5)] == [1000, 1500, 2250, 3375]
    assert player_xp_required(2) == 10000
    assert player_xp_required(3) == 15000
    with pytest.raises(ValueError):
        xp_required(1)


def test_apply_level_ups() -> None:
    assert apply_level_ups(1, 999) == (1, 999, 0)
    assert apply_level_ups(1, 1000) == (2, 0, 1)
    assert apply_level_ups(1, 2600) == (3, 100, 2)
    assert apply_level_ups(1, 25_000, player_xp_required) == (3, 0, 2)


def test_player_level_reward() -> None:
    assert player_level_reward(2) == (1000, 0)
    assert player_level_reward(3) == (1500, 1)
    assert player_level_reward(6) == (3000, 1)


@pytest.mark.parametrize(
    ("psyche", "expected"),
    [(100, (1.0, 0.0)), (95, (1.0, 0.0)), (90, (1.4, -0.1)), (5, (4.6, -0.9))],
)
def test_psyche_modifiers(psyche: int, expected: tuple[float, float]) -> None:
    assert psyche_modifiers(psyche) == expected


def test_near_death_and_heal_cost() -> None:
    assert is_near_death(20, 100)
    assert is_near_death(100, 20)
    assert not is_near_death(21, 21)
    assert heal_cost(10, 10) == 500 + 800
    assert heal_cost(0, 0) == 0
    # stałe ceny, niezależnie od tego, ile brakuje
    assert heal_cost(1, 0) == heal_cost(99, 0) == 500
    assert heal_cost(0, 1) == heal_cost(0, 99) == 800


def test_rotated_shape() -> None:
    assert rotated_shape(((0, 0), (1, 0)), 1) == [(0, 0), (0, 1)]
    assert rotated_shape(((0, 0), (1, 0)), 2) == [(0, 0), (1, 0)]
    with pytest.raises(ValueError):
        rotated_shape(((0, 0),), 4)


@pytest.mark.parametrize(
    "item", static_data.get_item_definitions(), ids=lambda i: i.name
)
def test_rotation_is_consistent_for_every_item(
    item: static_data.ItemDefinitionData,
) -> None:
    once = rotated_shape(item.shape, 1)
    assert rotated_shape(once, 1) == rotated_shape(item.shape, 2)
    assert rotated_shape(rotated_shape(item.shape, 2), 2) == rotated_shape(
        item.shape, 0
    )
    assert len(set(once)) == len(item.shape)


def test_placement_in_grid_and_collisions() -> None:
    w, h = config.INVENTORY_WIDTH, config.INVENTORY_HEIGHT
    assert placement_fits([(0, 0), (w - 1, h - 1)], set())
    assert not placement_fits([(w, 0)], set())
    assert not placement_fits([(0, h)], set())
    assert not placement_fits([(-1, 0)], set())
    assert not placement_fits([(3, 3)], {(3, 3)})
    assert placement_cells(((0, 0), (1, 0)), 5, 2, 1) == [(5, 2), (5, 3)]


def test_list_limit() -> None:
    from app.sqlmodule.rules import list_limit

    player = SimpleNamespace(
        infirmary_capacity=2, psychiatric_capacity=3, tavern_level=2
    )
    assert list_limit("active", player) == 16
    assert list_limit("expedition", player) == 4
    assert list_limit("infirmary", player) == 2
    assert list_limit("psychiatric", player) == 3
    assert list_limit("recruitment", player) == 5
    with pytest.raises(ValueError):
        list_limit("cemetery", player)


def member(level: int = 1, weapon: int = 1, armor: int = 1) -> SimpleNamespace:
    return SimpleNamespace(level=level, weapon_level=weapon, armor_level=armor)


def test_expedition_level() -> None:
    assert expedition_level([member()]) == 12
    assert expedition_level([member(), member(2)]) == 14
    assert expedition_level([member(), member(), member(armor=2)]) == 14  # 13.33 w górę
    with pytest.raises(ValueError):
        expedition_level([])


def test_combat_stats() -> None:
    tank = static_data.get_class(1)
    base = character_combat_stats(tank, 1, 1, 1, 100)
    assert base["attack"] == tank.attack
    assert base["defense"] == tank.defense
    assert base["damage_dealt_mult"] == 1.0
    assert base["damage_taken_mult"] == 1.0

    upgraded = character_combat_stats(
        tank, 3, 3, 3, 100, parse_effects("defense_bonus=8")
    )
    assert upgraded["attack"] == pytest.approx(tank.attack * 1.1)
    assert upgraded["damage_dealt_mult"] == pytest.approx(1.3)
    assert upgraded["defense"] == min(75, tank.defense + 10 + 8)

    capped = character_combat_stats(tank, 1, 1, 1, 100, {"defense_bonus": 1000.0})
    assert capped["defense"] == config.MAX_CHARACTER_DEFENSE
    low_psyche = character_combat_stats(tank, 1, 1, 1, 0, {"accuracy_bonus": -1000.0})
    assert low_psyche["accuracy"] == 0.0


def test_names_pool() -> None:
    assert len(NAMES) == 100
    assert len(set(NAMES)) == 100
    pool = available_names(["James", "Nieznany"])
    assert "James" not in pool
    assert len(pool) == 99
    assert pool[0] == "Michael"


def test_config_consistency() -> None:
    assert set(config.TAVERN_LIMITS) == set(range(1, config.MAX_TAVERN_LEVEL + 1))
    assert set(config.UPGRADE_COSTS) == set(range(1, config.MAX_GEAR_LEVEL))
    assert set(config.TAVERN_UPGRADE_COSTS) == set(range(1, config.MAX_TAVERN_LEVEL))
    assert set(config.BUILDING_CAPACITY_UPGRADE_COSTS) == set(
        range(1, config.MAX_BUILDING_CAPACITY)
    )
    assert static_data.get_class(4).name == config.MAGE_CLASS_NAME
