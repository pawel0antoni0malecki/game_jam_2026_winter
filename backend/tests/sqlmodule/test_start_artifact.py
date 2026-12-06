"""Artefakt miesiąca urodzenia na start gry, na polu 1/1 ekwipunku."""

import random
import uuid
from datetime import date

import pytest
from sqlmodel import Session, select

from app.models import User
from app.sqlmodule import (
    add_inventory_item,
    admin_reset_player,
    check_inventory_placement,
    config,
    create_player_profile,
    equip_artifact,
    place_artifact,
)
from app.sqlmodule.audit import audit_player
from app.sqlmodule.exceptions import InvalidPlacementError
from app.sqlmodule.models import Artifact, Player
from tests.sqlmodule.conftest import add_character
from tests.utils.utils import random_email

SMALL_POTION = 1
BANDAGE = 3  # 2 x 1


def user_born(session: Session, birth_date: date | None) -> uuid.UUID:
    user = User(email=random_email(), hashed_password="x", birth_date=birth_date)
    session.add(user)
    session.commit()
    return user.id


def new_player(session: Session, birth_date: date | None) -> Player:
    return create_player_profile(
        session, user_born(session, birth_date), "Gracz", 1, rng=random.Random(1)
    )


def artifacts(session: Session, player: Player) -> list[Artifact]:
    session.expire_all()
    return list(
        session.exec(select(Artifact).where(Artifact.player_id == player.id)).all()
    )


@pytest.mark.parametrize("month", range(1, 13))
def test_each_month_gives_its_artifact(session: Session, month: int) -> None:
    player = new_player(session, date(1990, month, 15))
    [artifact] = artifacts(session, player)
    assert artifact.definition_id == config.BIRTH_MONTH_ARTIFACTS[month] == month


def test_artifact_lies_on_field_1_1(session: Session) -> None:
    player = new_player(session, date(2001, 3, 1))
    [artifact] = artifacts(session, player)
    assert (artifact.x, artifact.y) == config.START_ARTIFACT_CELL == (0, 0)


@pytest.mark.parametrize(
    ("birth_date", "expected"),
    [
        (date(2000, 1, 1), 1),  # pierwszy dzień roku
        (date(1999, 12, 31), 12),  # ostatni dzień roku
        (date(2000, 2, 29), 2),  # dzień przestępny
        (date(1900, 1, 1), 1),  # najstarsza dopuszczalna data
    ],
)
def test_month_boundaries(session: Session, birth_date: date, expected: int) -> None:
    [artifact] = artifacts(session, new_player(session, birth_date))
    assert artifact.definition_id == expected


def test_account_without_birth_date_gets_nothing(session: Session) -> None:
    assert artifacts(session, new_player(session, None)) == []


def test_artifact_blocks_field_1_1(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    with pytest.raises(InvalidPlacementError):
        add_inventory_item(session, player.id, SMALL_POTION, 0, 0)
    with pytest.raises(InvalidPlacementError):  # bandaż 2 x 1 zahacza o (0, 0)
        add_inventory_item(session, player.id, BANDAGE, 0, 0)
    item = add_inventory_item(session, player.id, SMALL_POTION, 1, 0)
    assert (item.x, item.y) == (1, 0)


def test_moving_item_onto_artifact_is_refused(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    item = add_inventory_item(session, player.id, SMALL_POTION, 2, 2)
    assert not check_inventory_placement(session, player.id, item.id, 0, 0)
    assert check_inventory_placement(session, player.id, item.id, 1, 0)


def test_equipping_frees_field_1_1(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    [artifact] = artifacts(session, player)
    hero = add_character(session, player)
    equip_artifact(session, player.id, hero.id, artifact.id)
    [artifact] = artifacts(session, player)
    assert (artifact.x, artifact.y) == (None, None)
    add_inventory_item(session, player.id, SMALL_POTION, 0, 0)


def test_audit_is_clean_with_start_artifact(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    add_inventory_item(session, player.id, SMALL_POTION, 1, 0)
    assert audit_player(session, player.id).ok


def test_audit_reports_artifact_outside_grid(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    [artifact] = artifacts(session, player)
    artifact.x, artifact.y = config.INVENTORY_WIDTH, 0  # poza siatką
    session.commit()
    assert not audit_player(session, player.id).ok


# --- przenoszenie i zamiana artefaktów -------------------------------------------


def test_move_artifact_to_free_cell(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    [artifact] = artifacts(session, player)
    place_artifact(session, player.id, artifact.id, 3, 2)
    [artifact] = artifacts(session, player)
    assert (artifact.x, artifact.y) == (3, 2)


def test_two_artifacts_swap_places(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))  # artefakt 6 na (0, 0)
    second = Artifact(player_id=player.id, definition_id=9, x=4, y=1)
    session.add(second)
    session.commit()
    [first] = [a for a in artifacts(session, player) if a.definition_id == 6]

    place_artifact(session, player.id, first.id, 4, 1)

    where = {a.definition_id: (a.x, a.y) for a in artifacts(session, player)}
    assert where == {6: (4, 1), 9: (0, 0)}
    assert audit_player(session, player.id).ok


def test_artifact_does_not_swap_with_item(session: Session) -> None:
    player = new_player(session, date(1990, 6, 6))
    [artifact] = artifacts(session, player)
    add_inventory_item(session, player.id, SMALL_POTION, 1, 0)
    with pytest.raises(InvalidPlacementError):
        place_artifact(session, player.id, artifact.id, 1, 0)
    [artifact] = artifacts(session, player)
    assert (artifact.x, artifact.y) == (0, 0)


def test_admin_reset_gives_start_artifact_back(session: Session) -> None:
    player = new_player(session, date(2005, 3, 30))
    [artifact] = artifacts(session, player)
    place_artifact(session, player.id, artifact.id, 4, 2)

    admin_reset_player(session, player.id, confirm=True)

    [artifact] = artifacts(session, player)
    assert artifact.definition_id == 3  # marzec
    assert (artifact.x, artifact.y) == config.START_ARTIFACT_CELL


def test_admin_reset_without_birth_date_gives_nothing(session: Session) -> None:
    player = new_player(session, None)
    admin_reset_player(session, player.id, confirm=True)
    assert artifacts(session, player) == []
