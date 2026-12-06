"""Ekwipunek (rozmiar z config, teraz 4 x 6): dodawanie, układanie, używanie, niszczenie (3.10, 3.21)."""

import pytest
from sqlmodel import Session

from app.sqlmodule import (
    add_inventory_item,
    check_inventory_placement,
    config,
    discard_inventory_item,
    get_inventory,
    place_inventory_item,
    remove_inventory_item,
    use_inventory_item,
)
from app.sqlmodule.exceptions import (
    InvalidMoveError,
    InvalidPlacementError,
    NotFoundError,
)
from app.sqlmodule.models import InventoryItem, Player
from tests.sqlmodule.conftest import add_character, make_player

SMALL_POTION = 1  # 1 komórka, heal_health=30
BANDAGE = 3  # 2 x 1
CLEANSE = 6  # tylko w walce
FIELD_KIT = 9  # 2 x 2, heal_health_party=25
CRYSTAL = 11  # heal_health=60; heal_psyche=20

W, H = config.INVENTORY_WIDTH, config.INVENTORY_HEIGHT
RX, BY = W - 1, H - 1  # prawa kolumna, dolny wiersz


def test_add_items_and_collisions(session: Session, player: Player) -> None:
    add_inventory_item(session, player.id, SMALL_POTION, 0, 0)
    with pytest.raises(InvalidPlacementError):
        add_inventory_item(session, player.id, SMALL_POTION, 0, 0)
    with pytest.raises(InvalidPlacementError):
        add_inventory_item(session, player.id, SMALL_POTION, W, 0)
    with pytest.raises(InvalidPlacementError):
        add_inventory_item(session, player.id, BANDAGE, RX, 0)
    item = add_inventory_item(session, player.id, BANDAGE, RX, 0, rotation=1)
    assert (item.x, item.y, item.rotation) == (RX, 0, 1)
    with pytest.raises(ValueError):
        add_inventory_item(session, player.id, BANDAGE, 2, 2, rotation=4)
    with pytest.raises(NotFoundError):
        add_inventory_item(session, player.id, 999, 2, 2)
    assert len(get_inventory(session, player.id)) == 2


def test_place_move_and_rotate(session: Session, player: Player) -> None:
    bandage = add_inventory_item(session, player.id, BANDAGE, 0, 0)
    add_inventory_item(session, player.id, SMALL_POTION, RX, BY)
    place_inventory_item(session, player.id, bandage.id, 1, 0)  # nachodzi na siebie: OK
    assert (bandage.x, bandage.y) == (1, 0)
    with pytest.raises(InvalidPlacementError):
        place_inventory_item(session, player.id, bandage.id, RX - 1, BY)  # kolizja
    assert (bandage.x, bandage.y) == (1, 0)
    place_inventory_item(session, player.id, bandage.id, 0, BY - 1, rotation=1)
    assert (bandage.x, bandage.y, bandage.rotation) == (0, BY - 1, 1)


def test_check_placement_does_not_save(session: Session, player: Player) -> None:
    bandage = add_inventory_item(session, player.id, BANDAGE, 0, 0)
    add_inventory_item(session, player.id, SMALL_POTION, 3, 0)
    assert check_inventory_placement(session, player.id, bandage.id, 1, 3)
    assert not check_inventory_placement(session, player.id, bandage.id, 2, 0)
    assert check_inventory_placement(session, player.id, bandage.id, 2, 0, rotation=1)
    session.expire_all()
    assert (bandage.x, bandage.y) == (0, 0)


def test_remove_and_discard(session: Session, player: Player) -> None:
    a = add_inventory_item(session, player.id, SMALL_POTION, 0, 0)
    b = add_inventory_item(session, player.id, SMALL_POTION, 1, 0)
    other = make_player(session, "Obcy")
    with pytest.raises(NotFoundError):
        remove_inventory_item(session, other.id, a.id)
    remove_inventory_item(session, player.id, a.id)
    discard_inventory_item(session, player.id, b.id)
    assert get_inventory(session, player.id) == []


def test_use_healing_item(session: Session, player: Player) -> None:
    hero = add_character(session, player, health=20, psyche=50)
    crystal = add_inventory_item(session, player.id, CRYSTAL, 0, 0)
    result = use_inventory_item(session, player.id, crystal.id, hero.id)
    assert (hero.health, hero.psyche) == (80, 70)
    assert result.characters == [hero]
    session.expire_all()
    assert session.get(InventoryItem, crystal.id) is None


def test_use_item_errors_keep_item(session: Session, player: Player) -> None:
    potion = add_inventory_item(session, player.id, SMALL_POTION, 0, 0)
    scroll = add_inventory_item(session, player.id, CLEANSE, 0, 1)
    with pytest.raises(ValueError):
        use_inventory_item(session, player.id, potion.id)
    with pytest.raises(InvalidMoveError):
        use_inventory_item(
            session, player.id, scroll.id, add_character(session, player).id
        )
    assert len(get_inventory(session, player.id)) == 2


def test_use_combat_item_returns_effect(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    scroll = add_inventory_item(session, player.id, CLEANSE, 0, 0)
    result = use_inventory_item(session, player.id, scroll.id, hero.id, in_combat=True)
    assert result.effect["cleanse"] == 1.0
    assert get_inventory(session, player.id) == []


def test_party_item_heals_expedition_list(session: Session, player: Player) -> None:
    in_party = add_character(session, player, "expedition", health=50)
    at_home = add_character(session, player, "active", health=50)
    kit = add_inventory_item(session, player.id, FIELD_KIT, 0, 0)
    result = use_inventory_item(session, player.id, kit.id)
    assert in_party.health == 75
    assert at_home.health == 50
    assert [c.id for c in result.characters] == [in_party.id]
