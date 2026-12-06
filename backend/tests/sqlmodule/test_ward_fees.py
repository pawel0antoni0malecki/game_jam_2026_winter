"""Opłata za pobyt w lecznicy / psychiatryku: pobierana przy przeniesieniu,
zwracana przy wyjściu; za mało złota = ruch się nie udaje."""

import pytest
from sqlmodel import Session

from app.sqlmodule import (
    admin_move_character,
    config,
    get_player,
    move_character,
    swap_characters,
)
from app.sqlmodule.exceptions import InsufficientGoldError
from app.sqlmodule.helpers import get_entry
from app.sqlmodule.models import Player
from tests.sqlmodule.conftest import add_character, list_of

HEALTH = config.HEAL_HEALTH_COST  # 500
PSYCHE = config.HEAL_PSYCHE_COST  # 800


def gold(session: Session, player: Player) -> int:
    session.expire_all()
    return get_player(session, player.id).gold


def set_gold(session: Session, player: Player, amount: int) -> None:
    player.gold = amount
    session.commit()


def test_costs_are_heal_prices() -> None:
    assert config.WARD_STAY_COSTS == {"infirmary": 500, "psychiatric": 800}


@pytest.mark.parametrize(
    ("ward", "cost"), [("infirmary", HEALTH), ("psychiatric", PSYCHE)]
)
def test_entering_ward_charges(
    session: Session, player: Player, ward: str, cost: int
) -> None:
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, ward)
    assert gold(session, player) == 1000 - cost
    assert get_entry(session, hero).deposit == cost


@pytest.mark.parametrize("ward", ["infirmary", "psychiatric"])
def test_leaving_ward_refunds(session: Session, player: Player, ward: str) -> None:
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, ward)
    move_character(session, player.id, hero.id, "active")
    assert gold(session, player) == 1000
    assert get_entry(session, hero).deposit == 0


def test_not_enough_gold_fails_and_hero_stays(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    set_gold(session, player, HEALTH - 1)
    with pytest.raises(InsufficientGoldError, match="Za mało złota"):
        move_character(session, player.id, hero.id, "infirmary")
    assert list_of(session, hero.id)[0] == "active"
    assert gold(session, player) == HEALTH - 1


def test_exact_gold_is_enough(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    set_gold(session, player, HEALTH)
    move_character(session, player.id, hero.id, "infirmary")
    assert gold(session, player) == 0


def test_ward_to_ward_refunds_then_charges(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, "infirmary")  # 1000 - 500
    move_character(session, player.id, hero.id, "psychiatric")  # +500 - 800
    assert gold(session, player) == 1000 - PSYCHE
    assert get_entry(session, hero).deposit == PSYCHE
    move_character(session, player.id, hero.id, "active")
    assert gold(session, player) == 1000


def test_ward_to_ward_counts_refund(session: Session, player: Player) -> None:
    """Z lecznicy (zapłacone 500) do psychiatryka (800) przy 300 złota:
    zwrot 500 wystarcza na opłatę."""
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, "infirmary")
    set_gold(session, player, 300)
    move_character(session, player.id, hero.id, "psychiatric")
    assert gold(session, player) == 0


def test_ward_to_ward_not_enough_keeps_everything(
    session: Session, player: Player
) -> None:
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, "infirmary")
    set_gold(session, player, 299)  # 299 + 500 < 800
    with pytest.raises(InsufficientGoldError):
        move_character(session, player.id, hero.id, "psychiatric")
    assert list_of(session, hero.id)[0] == "infirmary"
    assert gold(session, player) == 299
    assert get_entry(session, hero).deposit == HEALTH


def test_swap_inside_ward_costs_nothing(session: Session, player: Player) -> None:
    from app.sqlmodule import admin_set_building_level

    admin_set_building_level(session, player.id, "infirmary", 2)
    set_gold(session, player, 5000)
    a = add_character(session, player)
    b = add_character(session, player)
    move_character(session, player.id, a.id, "infirmary")
    move_character(session, player.id, b.id, "infirmary")
    assert gold(session, player) == 5000 - 2 * HEALTH
    swap_characters(session, player.id, a.id, b.id)
    assert gold(session, player) == 5000 - 2 * HEALTH


def test_admin_move_out_refunds(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, "infirmary")
    admin_move_character(session, hero.id, "active")
    assert gold(session, player) == 1000


def test_admin_move_in_is_free(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    admin_move_character(session, hero.id, "infirmary")
    assert gold(session, player) == 1000
    move_character(session, player.id, hero.id, "active")  # nic do zwrotu
    assert gold(session, player) == 1000


def test_moves_outside_wards_are_free(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    move_character(session, player.id, hero.id, "expedition", position=1)
    move_character(session, player.id, hero.id, "active")
    assert gold(session, player) == 1000
