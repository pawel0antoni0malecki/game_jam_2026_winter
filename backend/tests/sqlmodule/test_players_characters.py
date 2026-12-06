"""Profil gracza, tworzenie postaci i lista rekrutacji (3.1-3.4)."""

import random
import uuid

import pytest
from sqlmodel import Session, func, select

from app.sqlmodule import (
    change_nick,
    create_character,
    create_player_profile,
    get_player_by_user_id,
    refresh_recruitment_list,
    static_data,
)
from app.sqlmodule import names as names_module
from app.sqlmodule.exceptions import (
    AlreadyExistsError,
    ListFullError,
    NoNamesAvailableError,
    NotFoundError,
)
from app.sqlmodule.models import (
    CemeteryEntry,
    Character,
    CharacterSkill,
    Player,
    PlayerStats,
)
from tests.sqlmodule.conftest import (
    MAGE,
    TANK,
    add_character,
    list_of,
    new_user,
    recruitment_ids,
)


def test_create_profile_defaults(session: Session) -> None:
    user_id = new_user(session)
    player = create_player_profile(
        session, user_id, "  Nowy  ", 3, rng=random.Random(1)
    )
    assert player.nick == "Nowy"
    assert player.avatar == 3
    assert player.gold == 1000
    assert (player.level, player.xp, player.tavern_level) == (1, 0, 1)
    assert session.get(PlayerStats, player.id) is not None
    candidates = recruitment_ids(session, player)
    assert len(candidates) == 2
    for character_id in candidates:
        character = session.get(Character, character_id)
        assert character is not None
        skills = session.exec(
            select(CharacterSkill).where(CharacterSkill.character_id == character_id)
        ).all()
        assert sorted(s.slot for s in skills) == [1, 2, 3, 4]
        assert len({s.skill_id for s in skills}) == 4
        assert {static_data.get_skill(s.skill_id).class_id for s in skills} == {
            character.class_id
        }
        assert (character.mana == 100) == (character.class_id == MAGE)
    assert get_player_by_user_id(session, user_id) == player


def test_create_profile_errors(session: Session) -> None:
    user_id = new_user(session)
    with pytest.raises(ValueError):
        create_player_profile(session, user_id, "Nick", 0)
    with pytest.raises(ValueError):
        create_player_profile(session, user_id, "Nick", 11)
    with pytest.raises(ValueError):
        create_player_profile(session, user_id, "   ", 1)
    with pytest.raises(ValueError):
        create_player_profile(session, user_id, "x" * 33, 1)
    with pytest.raises(NotFoundError):
        create_player_profile(session, uuid.uuid4(), "Nick", 1)
    create_player_profile(session, user_id, "x" * 32, 1)
    with pytest.raises(AlreadyExistsError):
        create_player_profile(session, user_id, "Drugi", 1)
    assert (
        session.exec(
            select(func.count()).select_from(Player).where(Player.user_id == user_id)
        ).one()
        == 1
    )
    assert get_player_by_user_id(session, uuid.uuid4()) is None


def test_change_nick(session: Session, player: Player) -> None:
    assert change_nick(session, player.id, " Inny ").nick == "Inny"
    with pytest.raises(ValueError):
        change_nick(session, player.id, "")
    session.expire_all()
    assert session.get(Player, player.id).nick == "Inny"
    with pytest.raises(NotFoundError):
        change_nick(session, 10**9, "X")


def test_create_character_on_list(session: Session, player: Player) -> None:
    mage = create_character(session, player.id, "active", class_id=MAGE)
    assert mage.mana == 100
    assert list_of(session, mage.id) == ("active", 1)
    tank = create_character(session, player.id, "active", class_id=TANK)
    assert tank.mana is None
    assert list_of(session, tank.id) == ("active", 2)
    assert mage.name != tank.name
    with pytest.raises(NotFoundError):
        create_character(session, player.id, "active", class_id=99)
    with pytest.raises(ValueError):
        create_character(session, player.id, "cemetery")
    with pytest.raises(NotFoundError):
        create_character(session, 10**9, "active")


def test_create_character_respects_limits(session: Session, player: Player) -> None:
    with pytest.raises(ListFullError):  # karczma poziom 1: 2 kandydatów
        create_character(session, player.id, "recruitment")
    add_character(session, player, "infirmary")
    with pytest.raises(ListFullError):
        create_character(session, player.id, "infirmary")


def test_create_character_is_deterministic_with_rng(session: Session) -> None:
    from tests.sqlmodule.conftest import make_player

    a = create_character(
        session, make_player(session).id, "active", rng=random.Random(5)
    )
    b = create_character(
        session, make_player(session).id, "active", rng=random.Random(5)
    )
    assert (a.name, a.class_id) == (b.name, b.class_id)


def test_names_unique_per_player(session: Session, player: Player) -> None:
    for _ in range(14):
        create_character(session, player.id, "active")
    names = session.exec(
        select(Character.name).where(Character.player_id == player.id)
    ).all()
    assert len(names) == len(set(names)) == 16


def test_no_names_available(
    session: Session, player: Player, monkeypatch: pytest.MonkeyPatch
) -> None:
    used = session.exec(
        select(Character.name).where(Character.player_id == player.id)
    ).all()
    monkeypatch.setattr(names_module, "NAMES", tuple(used))
    with pytest.raises(NoNamesAvailableError):
        create_character(session, player.id, "active")


def test_refresh_recruitment_list(session: Session, player: Player) -> None:
    old = set(recruitment_ids(session, player))
    new = refresh_recruitment_list(session, player.id, rng=random.Random(3))
    assert len(new) == 2
    assert old.isdisjoint({c.id for c in new})
    assert all(session.get(Character, cid) is None for cid in old)
    graves = session.exec(
        select(func.count())
        .select_from(CemeteryEntry)
        .where(CemeteryEntry.player_id == player.id)
    ).one()
    assert graves == 0
