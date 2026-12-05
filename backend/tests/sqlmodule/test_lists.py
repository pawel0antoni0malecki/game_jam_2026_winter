"""Rekrutacja, przenoszenie i zamiana miejsc (3.5, 3.6, 3.20)."""

import pytest
from sqlmodel import Session

from app.sqlmodule import (
    move_character,
    recruit_character,
    start_expedition,
    swap_characters,
)
from app.sqlmodule.exceptions import (
    ExpeditionActiveError,
    InsufficientGoldError,
    InvalidMoveError,
    ListFullError,
    NotFoundError,
)
from app.sqlmodule.models import Player
from tests.sqlmodule.conftest import (
    add_character,
    list_of,
    make_player,
    recruitment_ids,
)


def test_recruit_character(session: Session, player: Player) -> None:
    add_character(session, player, "active")
    candidate_id = recruitment_ids(session, player)[0]
    recruit_character(session, player.id, candidate_id)
    session.expire_all()
    assert player.gold == 0
    assert list_of(session, candidate_id) == ("active", 2)
    assert candidate_id not in recruitment_ids(session, player)


def test_recruit_without_gold_changes_nothing(session: Session, player: Player) -> None:
    player.gold = 999
    session.commit()
    candidate_id = recruitment_ids(session, player)[0]
    with pytest.raises(InsufficientGoldError):
        recruit_character(session, player.id, candidate_id)
    assert player.gold == 999
    assert list_of(session, candidate_id) == ("recruitment", 1)


def test_recruit_errors(session: Session, player: Player) -> None:
    hero = add_character(session, player, "active")
    with pytest.raises(InvalidMoveError):
        recruit_character(session, player.id, hero.id)
    other = make_player(session, "Obcy")
    with pytest.raises(NotFoundError):
        recruit_character(session, player.id, recruitment_ids(session, other)[0])


def test_recruit_when_active_full(session: Session, rich_player: Player) -> None:
    for _ in range(16):
        add_character(session, rich_player, "active")
    with pytest.raises(ListFullError):
        recruit_character(
            session, rich_player.id, recruitment_ids(session, rich_player)[0]
        )
    assert rich_player.gold == 1_000_000


def test_move_to_expedition_positions(session: Session, player: Player) -> None:
    a, b, c, d, e = (add_character(session, player) for _ in range(5))
    move_character(session, player.id, a.id, "expedition")
    move_character(session, player.id, b.id, "expedition", position=3)
    move_character(session, player.id, c.id, "expedition")
    assert list_of(session, a.id) == ("expedition", 1)
    assert list_of(session, b.id) == ("expedition", 3)
    assert list_of(session, c.id) == ("expedition", 2)
    with pytest.raises(ListFullError):  # miejsce zajęte
        move_character(session, player.id, d.id, "expedition", position=1)
    with pytest.raises(ValueError):
        move_character(session, player.id, d.id, "expedition", position=5)
    move_character(session, player.id, d.id, "expedition")
    with pytest.raises(ListFullError):  # 4 / 4
        move_character(session, player.id, e.id, "expedition")
    assert list_of(session, e.id) == ("active", 5)


def test_reposition_within_list(session: Session, player: Player) -> None:
    a = add_character(session, player)
    move_character(session, player.id, a.id, "expedition")
    move_character(session, player.id, a.id, "expedition", position=4)
    assert list_of(session, a.id) == ("expedition", 4)
    move_character(session, player.id, a.id, "expedition")  # bez position: nic
    assert list_of(session, a.id) == ("expedition", 4)


def test_moves_go_to_end_of_other_lists(session: Session, player: Player) -> None:
    a = add_character(session, player)
    b = add_character(session, player)
    move_character(session, player.id, a.id, "infirmary", position=7)
    assert list_of(session, a.id) == ("infirmary", 1)
    with pytest.raises(ListFullError):  # lecznica: pojemność 1
        move_character(session, player.id, b.id, "infirmary")
    move_character(session, player.id, a.id, "psychiatric")
    move_character(session, player.id, a.id, "active")
    assert list_of(session, a.id) == ("active", 3)


def test_recruitment_list_is_closed_for_moves(session: Session, player: Player) -> None:
    a = add_character(session, player)
    with pytest.raises(InvalidMoveError):
        move_character(session, player.id, a.id, "recruitment")
    with pytest.raises(InvalidMoveError):
        move_character(
            session, player.id, recruitment_ids(session, player)[0], "active"
        )
    with pytest.raises(ValueError):
        move_character(session, player.id, a.id, "cemetery")


def test_infirmary_cannot_go_straight_to_expedition(
    session: Session, player: Player
) -> None:
    a = add_character(session, player, "infirmary")
    with pytest.raises(InvalidMoveError):
        move_character(session, player.id, a.id, "expedition")


def test_move_forbidden_during_expedition(session: Session, player: Player) -> None:
    a = add_character(session, player, "expedition")
    b = add_character(session, player)
    start_expedition(session, player.id)
    with pytest.raises(ExpeditionActiveError):
        move_character(session, player.id, b.id, "infirmary")
    with pytest.raises(ExpeditionActiveError):
        move_character(session, player.id, a.id, "active")


def test_swap_characters(session: Session, player: Player) -> None:
    a = add_character(session, player)
    b = add_character(session, player)
    c = add_character(session, player, "infirmary")
    swap_characters(session, player.id, a.id, b.id)
    assert list_of(session, a.id) == ("active", 2)
    assert list_of(session, b.id) == ("active", 1)
    with pytest.raises(InvalidMoveError):
        swap_characters(session, player.id, a.id, c.id)
    with pytest.raises(InvalidMoveError):
        swap_characters(session, player.id, a.id, a.id)
    assert list_of(session, a.id) == ("active", 2)


def test_swap_on_expedition_list(session: Session, player: Player) -> None:
    party = [add_character(session, player, "expedition") for _ in range(4)]
    swap_characters(session, player.id, party[0].id, party[3].id)
    assert list_of(session, party[0].id) == ("expedition", 4)
    assert list_of(session, party[3].id) == ("expedition", 1)
