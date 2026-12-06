"""Bohaterowie startowi (Mag i Tank w drużynie) i niepowtarzalne awatary."""

import random
from collections import Counter

from sqlmodel import Session, select

from app.models import User
from app.sqlmodule import config
from app.sqlmodule.audit import audit_player
from app.sqlmodule.characters import new_character, pick_avatar
from app.sqlmodule.helpers import kill_character
from app.sqlmodule.models import Character, CharacterListEntry, Player
from app.sqlmodule.players import create_player_profile
from tests.utils.utils import random_email

TANK, MAG = 1, 4


def fresh_player(session: Session, seed: int = 1) -> Player:
    """Gracz prosto z create_player_profile (z bohaterami startowymi)."""
    user = User(email=random_email(), hashed_password="x")
    session.add(user)
    session.commit()
    return create_player_profile(session, user.id, "Gracz", 1, rng=random.Random(seed))


def on_list(session: Session, player: Player, list_type: str) -> list[Character]:
    session.expire_all()
    return list(
        session.exec(
            select(Character)
            .join(CharacterListEntry)
            .where(
                Character.player_id == player.id,
                CharacterListEntry.list_type == list_type,
            )
            .order_by(CharacterListEntry.position)
        ).all()
    )


def test_new_player_has_mage_and_tank_in_party(session: Session) -> None:
    player = fresh_player(session)
    party = on_list(session, player, "active")
    assert [c.class_id for c in party] == [MAG, TANK]
    assert config.START_CHARACTER_CLASSES == ("Mag", "Tank")


def test_start_characters_are_fresh(session: Session) -> None:
    mage, tank = on_list(session, fresh_player(session), "active")
    for hero in (mage, tank):
        assert (hero.level, hero.xp, hero.health, hero.psyche) == (1, 0, 100, 100)
        assert (hero.weapon_level, hero.armor_level) == (1, 1)
        assert hero.artifact_id is None
    assert mage.mana == config.MAX_MANA  # mag ma manę
    assert tank.mana is None


def test_start_characters_have_unique_names(session: Session) -> None:
    player = fresh_player(session)
    names = [
        c.name
        for c in session.exec(
            select(Character).where(Character.player_id == player.id)
        ).all()
    ]
    assert len(names) == len(set(names))


def test_recruitment_still_filled(session: Session) -> None:
    player = fresh_player(session)
    assert len(on_list(session, player, "recruitment")) == 2  # karczma poziom 1


def test_new_player_passes_audit(session: Session) -> None:
    assert audit_player(session, fresh_player(session).id).ok


def test_different_seeds_same_start_classes(session: Session) -> None:
    for seed in range(5):
        party = on_list(session, fresh_player(session, seed), "active")
        assert [c.class_id for c in party] == [MAG, TANK]


# --- awatary ------------------------------------------------------------------


def test_avatar_in_range(session: Session) -> None:
    for hero in on_list(session, fresh_player(session), "active"):
        assert 1 <= hero.avatar <= config.AVATARS_PER_CLASS


def sixteen_mages(session: Session) -> tuple[Player, list[Character]]:
    """Gracz z 16 magami w drużynie i niczym więcej: startowy Tank i
    kandydaci z karczmy (wśród nich może być mag) usunięci."""
    player = fresh_player(session)
    mage, tank = on_list(session, player, "active")
    for other in [tank, *on_list(session, player, "recruitment")]:
        session.delete(other)
    session.commit()
    mages = [mage]
    for _ in range(15):
        mages.append(new_character(session, player, "active", class_id=MAG))
    session.commit()
    return player, mages


def test_sixteen_of_one_class_have_all_different_avatars(session: Session) -> None:
    _, mages = sixteen_mages(session)
    assert sorted(m.avatar for m in mages) == list(range(1, 17))


def test_avatars_unique_across_lists(session: Session) -> None:
    player = fresh_player(session)  # Tank startowy w drużynie
    for list_type in ("active", "active", "expedition", "infirmary"):
        new_character(session, player, list_type, class_id=TANK)
    session.commit()
    tanks = session.exec(
        select(Character.avatar).where(
            Character.player_id == player.id, Character.class_id == TANK
        )
    ).all()
    assert len(tanks) == 5
    assert len(tanks) == len(set(tanks))


def test_other_class_avatars_independent(session: Session) -> None:
    player, _ = sixteen_mages(session)
    # wszystkie awatary magów zajęte, a tank dostaje dowolny ze swoich 16
    tank = new_character(session, player, "recruitment", class_id=TANK)
    assert 1 <= tank.avatar <= config.AVATARS_PER_CLASS


def test_dead_hero_frees_avatar(session: Session) -> None:
    player, mages = sixteen_mages(session)
    freed = mages[3].avatar
    kill_character(session, mages[3])
    session.commit()
    assert pick_avatar(session, player.id, MAG, random.Random(0)) == freed


def test_seventeenth_gets_least_used(session: Session) -> None:
    player, _ = sixteen_mages(session)
    new_character(session, player, "recruitment", class_id=MAG)  # 17. mag
    session.commit()
    counts = Counter(
        session.exec(
            select(Character.avatar).where(
                Character.player_id == player.id, Character.class_id == MAG
            )
        ).all()
    )
    assert sum(counts.values()) == 17
    assert max(counts.values()) == 2  # tylko jeden awatar powtórzony
