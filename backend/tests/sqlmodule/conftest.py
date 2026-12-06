"""Wspólne fixtures testów logiki sqlmodule.

Każdy test działa w zewnętrznej transakcji wycofywanej na końcu. Sesja używa
join_transaction_mode="create_savepoint", więc commit i rollback wewnątrz
funkcji publicznych (@transactional) dotyczą tylko savepointu: logika działa
jak w produkcji, a baza po teście zostaje czysta.
"""

import random
import uuid
from collections.abc import Generator

import pytest
from sqlmodel import Session, select

from app.core.db import engine
from app.models import User
from app.sqlmodule import helpers as h
from app.sqlmodule.characters import new_character
from app.sqlmodule.models import (
    Artifact,
    Character,
    CharacterListEntry,
    ExpeditionState,
    Player,
)
from app.sqlmodule.players import create_player_profile
from tests.utils.game import without_start_characters
from tests.utils.utils import random_email

TANK = 1
MAGE = 4


@pytest.fixture
def session() -> Generator[Session]:
    connection = engine.connect()
    outer = connection.begin()
    s = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield s
    finally:
        s.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def rng() -> random.Random:
    return random.Random(1234)


def new_user(session: Session) -> uuid.UUID:
    user = User(email=random_email(), hashed_password="nie-hasło")
    session.add(user)
    session.commit()  # zatwierdzony (savepoint), żeby przetrwał rollback po błędzie
    return user.id


def make_player(
    session: Session, nick: str = "Gracz", gold: int | None = None
) -> Player:
    player = create_player_profile(
        session, new_user(session), nick, 1, rng=random.Random(7)
    )
    assert player.id is not None
    without_start_characters(session, player.id)  # testy liczą od pustej drużyny
    if gold is not None:
        player.gold = gold
        session.commit()
    return player


@pytest.fixture
def player(session: Session) -> Player:
    return make_player(session)


@pytest.fixture
def rich_player(session: Session) -> Player:
    return make_player(session, "Bogacz", gold=1_000_000)


def add_character(
    session: Session,
    player: Player,
    list_type: str = "active",
    class_id: int = TANK,
    **fields: object,
) -> Character:
    """Postać na liście (z pominięciem złota), z opcjonalnie zmienionymi polami."""
    character = new_character(
        session,
        h.get_player(session, player.id or 0),
        list_type,
        class_id,
        random.Random(),
    )
    for name, value in fields.items():
        setattr(character, name, value)
    session.commit()
    return character


def add_artifact(session: Session, player: Player, definition_id: int) -> Artifact:
    artifact = Artifact(player_id=player.id or 0, definition_id=definition_id)
    session.add(artifact)
    session.commit()
    return artifact


def equip(session: Session, character: Character, artifact: Artifact) -> None:
    character.artifact_id = artifact.id
    session.commit()


def list_of(session: Session, character_id: int) -> tuple[str, int] | None:
    entry = session.get(CharacterListEntry, character_id)
    return (entry.list_type, entry.position) if entry is not None else None


def recruitment_ids(session: Session, player: Player) -> list[int]:
    return [
        c.id or 0 for c in h.characters_on_list(session, player.id or 0, "recruitment")
    ]


def expedition_row(session: Session, player: Player) -> ExpeditionState | None:
    session.expire_all()
    return session.exec(
        select(ExpeditionState).where(ExpeditionState.player_id == player.id)
    ).first()
