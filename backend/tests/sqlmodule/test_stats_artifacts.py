"""Zdrowie, psychika, mana, śmierć (3.8) i artefakty (3.9)."""

import pytest
from sqlmodel import Session, select

from app.sqlmodule import (
    change_character_stats,
    delete_artifact,
    equip_artifact,
    get_cemetery,
    get_player_stats,
    place_artifact,
    unequip_artifact,
)
from app.sqlmodule.audit import audit_player
from app.sqlmodule.exceptions import (
    ArtifactAlreadyEquippedError,
    InsufficientManaError,
    InvalidMoveError,
    NotFoundError,
)
from app.sqlmodule.models import Artifact, Character, CharacterSkill, Player
from tests.sqlmodule.conftest import (
    MAGE,
    add_artifact,
    add_character,
    equip,
    list_of,
    make_player,
)

PSYCHE_LOSS = 5  # psyche_loss_mult=0.70
GUARD = 12  # min_health=1


def test_damage_and_heal_with_caps(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    result = change_character_stats(
        session, player.id, hero.id, health_delta=-30, psyche_delta=-5
    )
    assert not result.died
    assert (hero.health, hero.psyche) == (70, 95)
    change_character_stats(
        session, player.id, hero.id, health_delta=500, psyche_delta=500
    )
    assert (hero.health, hero.psyche) == (100, 100)


def test_death_from_health(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    hero_id, name = hero.id, hero.name
    artifact = add_artifact(session, player, 1)
    equip(session, hero, artifact)
    artifact_id = artifact.id
    result = change_character_stats(session, player.id, hero_id, health_delta=-100)
    assert result.died and result.character is None and result.name == name
    session.expire_all()
    assert session.get(Character, hero_id) is None
    assert list_of(session, hero_id) is None
    assert not session.exec(
        select(CharacterSkill).where(CharacterSkill.character_id == hero_id)
    ).all()
    assert session.get(Artifact, artifact_id) is None
    assert get_cemetery(session, player.id) == [name]
    assert get_player_stats(session, player.id).characters_lost == 1


def test_death_from_psyche(session: Session, player: Player) -> None:
    hero = add_character(session, player, psyche=10)
    assert change_character_stats(session, player.id, hero.id, psyche_delta=-10).died


def test_mana_rules(session: Session, player: Player) -> None:
    tank = add_character(session, player)
    mage = add_character(session, player, class_id=MAGE, mana=40)
    with pytest.raises(InvalidMoveError):
        change_character_stats(session, player.id, tank.id, mana_delta=-10)
    with pytest.raises(InsufficientManaError):
        change_character_stats(
            session, player.id, mage.id, health_delta=-50, mana_delta=-41
        )
    assert (mage.health, mage.mana) == (100, 40)  # nic nie zapisano
    change_character_stats(session, player.id, mage.id, mana_delta=-40)
    assert mage.mana == 0
    change_character_stats(session, player.id, mage.id, mana_delta=500)
    assert mage.mana == 100


def test_invalid_deltas(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    with pytest.raises(ValueError):
        change_character_stats(session, player.id, hero.id, health_delta=1.5)  # type: ignore[arg-type]
    other = make_player(session, "Obcy")
    with pytest.raises(NotFoundError):
        change_character_stats(session, other.id, hero.id, health_delta=-1)


def test_psyche_loss_artifact_rounds_up(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    equip(session, hero, add_artifact(session, player, PSYCHE_LOSS))
    change_character_stats(session, player.id, hero.id, psyche_delta=-10)
    assert hero.psyche == 93
    change_character_stats(session, player.id, hero.id, psyche_delta=-1)
    assert hero.psyche == 92  # 0.7 w górę = 1
    change_character_stats(session, player.id, hero.id, psyche_delta=5)
    assert hero.psyche == 97  # leczenie bez mnożnika


def test_guard_artifact(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    equip(session, hero, add_artifact(session, player, GUARD))
    result = change_character_stats(session, player.id, hero.id, health_delta=-500)
    assert result.guard_triggered and not result.died
    assert hero.health == 1
    result = change_character_stats(
        session, player.id, hero.id, health_delta=-5, artifact_guard_available=False
    )
    assert result.died


def test_guard_does_not_save_from_psyche(session: Session, player: Player) -> None:
    hero = add_character(session, player, psyche=5)
    equip(session, hero, add_artifact(session, player, GUARD))
    assert change_character_stats(session, player.id, hero.id, psyche_delta=-5).died


def test_equip_unequip_delete(session: Session, player: Player) -> None:
    a = add_character(session, player)
    b = add_character(session, player)
    first = add_artifact(session, player, 1)
    second = add_artifact(session, player, 2)
    equip_artifact(session, player.id, a.id, first.id)
    assert a.artifact_id == first.id
    with pytest.raises(ArtifactAlreadyEquippedError):
        equip_artifact(session, player.id, b.id, first.id)
    with pytest.raises(InvalidMoveError):
        delete_artifact(session, player.id, first.id)
    unequip_artifact(session, player.id, a.id)
    assert a.artifact_id is None
    delete_artifact(session, player.id, first.id)
    session.expire_all()
    assert session.get(Artifact, first.id) is None
    assert session.get(Artifact, second.id) is not None


def test_artifacts_of_other_player(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    other = make_player(session, "Obcy")
    foreign = add_artifact(session, other, 1)
    with pytest.raises(NotFoundError):
        equip_artifact(session, player.id, hero.id, foreign.id)
    with pytest.raises(NotFoundError):
        delete_artifact(session, player.id, foreign.id)


def test_equip_swaps_with_worn_artifact(session: Session, player: Player) -> None:
    """Nowy artefakt z szuflady (3, 2) na postać z artefaktem: stary
    trafia do tej szuflady, nowy na postać."""
    hero = add_character(session, player)
    worn = add_artifact(session, player, 1)
    equip_artifact(session, player.id, hero.id, worn.id)
    new = add_artifact(session, player, 2)
    place_artifact(session, player.id, new.id, 3, 2)

    equip_artifact(session, player.id, hero.id, new.id)

    session.expire_all()
    assert session.get(Character, hero.id).artifact_id == new.id
    old = session.get(Artifact, worn.id)
    assert (old.x, old.y) == (3, 2)
    fresh = session.get(Artifact, new.id)
    assert (fresh.x, fresh.y) == (None, None)
    assert audit_player(session, player.id).ok


def test_equip_swap_from_outside_grid(session: Session, player: Player) -> None:
    """Nowy artefakt spoza siatki: stary też ląduje poza siatką."""
    hero = add_character(session, player)
    worn = add_artifact(session, player, 1)
    equip_artifact(session, player.id, hero.id, worn.id)
    new = add_artifact(session, player, 2)

    equip_artifact(session, player.id, hero.id, new.id)

    session.expire_all()
    assert session.get(Character, hero.id).artifact_id == new.id
    old = session.get(Artifact, worn.id)
    assert (old.x, old.y) == (None, None)


def test_swap_back_and_forth(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    a = add_artifact(session, player, 1)
    b = add_artifact(session, player, 2)
    place_artifact(session, player.id, a.id, 0, 0)
    place_artifact(session, player.id, b.id, 1, 0)
    equip_artifact(session, player.id, hero.id, a.id)  # (0, 0) wolne
    equip_artifact(session, player.id, hero.id, b.id)  # a -> (1, 0)
    equip_artifact(session, player.id, hero.id, a.id)  # b -> (1, 0)
    session.expire_all()
    assert session.get(Character, hero.id).artifact_id == a.id
    moved = session.get(Artifact, b.id)
    assert (moved.x, moved.y) == (1, 0)
