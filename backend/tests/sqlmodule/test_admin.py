"""Funkcje administratora (Część 3)."""

import logging

import pytest
from sqlmodel import Session, func, select

from app.models import User
from app.sqlmodule import (
    admin_audit_all,
    admin_audit_player,
    admin_clear_inventory,
    admin_close_expedition,
    admin_create_character,
    admin_delete_artifact,
    admin_delete_character,
    admin_delete_player_profile,
    admin_get_overview,
    admin_get_player_dump,
    admin_grant_artifact,
    admin_grant_gold,
    admin_grant_item,
    admin_heal_character,
    admin_kill_character,
    admin_list_active_expeditions,
    admin_list_players,
    admin_move_character,
    admin_refresh_recruitment,
    admin_reseed_static_data,
    admin_reset_all_game_data,
    admin_reset_player,
    admin_set_building_level,
    admin_set_character,
    admin_set_player_progress,
    apply_fight_rewards,
    config,
    get_cemetery,
    get_inventory,
    get_player_stats,
    start_expedition,
)
from app.sqlmodule.exceptions import (
    AlreadyExistsError,
    InvalidPlacementError,
    ListFullError,
    NoActiveExpeditionError,
    NotFoundError,
)
from app.sqlmodule.models import Artifact, Character, CharacterListEntry, Player
from tests.sqlmodule.conftest import (
    MAGE,
    add_artifact,
    add_character,
    equip,
    expedition_row,
    list_of,
    make_player,
    recruitment_ids,
)


def test_list_players_and_dump(session: Session, player: Player) -> None:
    make_player(session, "ZupełnieInny")
    found = admin_list_players(session, search="zupełnieinn", limit=200)
    assert [p.nick for p in found] == ["ZupełnieInny"]
    assert "@" in found[0].email
    with pytest.raises(ValueError):
        admin_list_players(session, limit=0)
    dump = admin_get_player_dump(session, player.id)
    assert len(dump.lists["recruitment"]) == 2
    assert dump.audit.ok and dump.expedition is None


def test_overview_and_active_expeditions(session: Session, player: Player) -> None:
    add_character(session, player, "expedition")
    start_expedition(session, player.id)
    overview = admin_get_overview(session)
    assert overview.players >= 1 and overview.active_expeditions >= 1
    assert overview.characters_by_list["expedition"] >= 1
    active = admin_list_active_expeditions(session)
    assert player.id in [e.player_id for e in active]
    assert admin_audit_player(session, player.id).ok
    assert player.id in admin_audit_all(session)


def test_grant_gold(
    session: Session, player: Player, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.sqlmodule.admin"):
        result = admin_grant_gold(session, player.id, 500)
    assert result.value == 1500 and result.audit_issues == []
    assert "admin_grant_gold" in caplog.text
    admin_grant_gold(session, player.id, -1500)
    assert player.gold == 0
    with pytest.raises(ValueError):
        admin_grant_gold(session, player.id, -1)
    with pytest.raises(ValueError):
        admin_grant_gold(session, player.id, 1_000_001)


def test_progress_and_buildings(session: Session, player: Player) -> None:
    admin_set_player_progress(session, player.id, 5, 10)
    assert (player.level, player.xp, player.gold) == (5, 10, 1000)
    admin_set_building_level(session, player.id, "tavern", 3)
    assert player.tavern_level == 3
    add_character(session, player, "infirmary")
    admin_set_building_level(session, player.id, "infirmary", 3)
    add_character(session, player, "infirmary")
    with pytest.raises(ValueError):
        admin_set_building_level(session, player.id, "infirmary", 1)
    with pytest.raises(ValueError):
        admin_set_building_level(session, player.id, "tavern", 4)


def test_grant_artifacts_and_items(session: Session, player: Player) -> None:
    result = admin_grant_artifact(session, player.id, 3, count=3)
    assert len(result.value) == 3
    with pytest.raises(ValueError):
        admin_grant_artifact(session, player.id, 3, count=21)
    with pytest.raises(NotFoundError):
        admin_grant_artifact(session, player.id, 99)
    # przedmiot 9 to kwadrat 2 x 2; siatka mieści ich `squares`
    squares = (config.INVENTORY_WIDTH // 2) * (config.INVENTORY_HEIGHT // 2)
    admin_grant_item(session, player.id, 9, count=squares - 1)
    with pytest.raises(InvalidPlacementError):
        admin_grant_item(session, player.id, 9, count=2)  # mieści się tylko 1
    assert len(get_inventory(session, player.id)) == squares - 1
    assert admin_get_player_dump(session, player.id).audit.ok
    admin_clear_inventory(session, player.id)
    assert get_inventory(session, player.id) == []


def test_delete_equipped_artifact(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    artifact = add_artifact(session, player, 1)
    equip(session, hero, artifact)
    admin_delete_artifact(session, artifact.id)
    session.expire_all()
    assert hero.artifact_id is None
    assert session.get(Artifact, artifact.id) is None


def test_create_and_edit_character(session: Session, player: Player) -> None:
    result = admin_create_character(
        session, player.id, "active", class_id=MAGE, name="Merlin"
    )
    mage = session.get(Character, result.value)
    assert (mage.name, mage.mana) == ("Merlin", 100)
    with pytest.raises(AlreadyExistsError):
        admin_create_character(session, player.id, "active", name="Merlin")
    admin_set_character(session, mage.id, level=4, health=10, mana=3, weapon_level=3)
    assert (mage.level, mage.health, mage.mana, mage.weapon_level) == (4, 10, 3, 3)
    with pytest.raises(ValueError):
        admin_set_character(session, mage.id, health=0)
    tank = add_character(session, player)
    with pytest.raises(ValueError):
        admin_set_character(session, tank.id, mana=50)
    admin_heal_character(session, mage.id)
    assert (mage.health, mage.psyche, mage.mana) == (100, 100, 100)


def test_admin_move_skips_transitions_but_keeps_limits(
    session: Session, player: Player
) -> None:
    candidate = recruitment_ids(session, player)[0]
    admin_move_character(session, candidate, "expedition", position=2)
    assert list_of(session, candidate) == ("expedition", 2)
    add_character(session, player, "infirmary")
    with pytest.raises(ListFullError):
        admin_move_character(session, candidate, "infirmary")


def test_kill_and_delete_character(session: Session, player: Player) -> None:
    dead = add_character(session, player)
    gone = add_character(session, player)
    artifact = add_artifact(session, player, 1)
    equip(session, gone, artifact)
    name = dead.name
    admin_kill_character(session, dead.id)
    admin_delete_character(session, gone.id)
    session.expire_all()
    assert get_cemetery(session, player.id) == [name]
    assert get_player_stats(session, player.id).characters_lost == 1
    assert session.get(Artifact, artifact.id) is not None
    with pytest.raises(NotFoundError):
        admin_kill_character(session, dead.id)


def test_refresh_recruitment_is_free(session: Session, player: Player) -> None:
    old = set(recruitment_ids(session, player))
    admin_refresh_recruitment(session, player.id)
    assert old.isdisjoint(recruitment_ids(session, player))
    assert player.gold == 1000


def test_close_expedition_modes(session: Session, player: Player) -> None:
    add_character(session, player, "expedition")
    with pytest.raises(NoActiveExpeditionError):
        admin_close_expedition(session, player.id, "failure")
    start_expedition(session, player.id)
    with pytest.raises(ValueError):
        admin_close_expedition(session, player.id, "success")
    admin_close_expedition(session, player.id, "discard")
    assert expedition_row(session, player) is None
    assert get_player_stats(session, player.id).expeditions_lost == 0
    start_expedition(session, player.id)
    apply_fight_rewards(session, player.id, "f", gold=0, xp=10_000)
    result = admin_close_expedition(session, player.id, "failure")
    assert result.expedition_active is False
    assert get_player_stats(session, player.id).expeditions_lost == 1
    assert player.level == 2


def test_reset_player(session: Session, player: Player) -> None:
    add_character(session, player)
    add_artifact(session, player, 1)
    admin_grant_gold(session, player.id, 5000)
    admin_set_player_progress(session, player.id, 7)
    with pytest.raises(ValueError):
        admin_reset_player(session, player.id, confirm=False)
    admin_reset_player(session, player.id, confirm=True)
    session.expire_all()
    player = session.get(Player, player.id)
    assert (player.level, player.gold, player.nick) == (1, 1000, "Gracz")
    assert len(recruitment_ids(session, player)) == 2
    assert (
        session.exec(
            select(func.count())
            .select_from(Character)
            .where(Character.player_id == player.id)
        ).one()
        == 4  # 2 kandydatów w karczmie + Mag i Tank startowi w drużynie
    )
    active = session.exec(
        select(Character.class_id)
        .join(CharacterListEntry)
        .where(
            Character.player_id == player.id,
            CharacterListEntry.list_type == "active",
        )
    ).all()
    assert sorted(active) == [1, 4]  # Tank, Mag
    assert (
        session.exec(
            select(func.count())
            .select_from(Artifact)
            .where(Artifact.player_id == player.id)
        ).one()
        == 0
    )


def test_delete_profile_keeps_user(session: Session, player: Player) -> None:
    user_id = player.user_id
    with pytest.raises(ValueError):
        admin_delete_player_profile(session, player.id, confirm=False)
    admin_delete_player_profile(session, player.id, confirm=True)
    session.expire_all()
    assert session.get(Player, player.id) is None
    assert session.get(User, user_id) is not None


def test_reset_all_and_reseed(session: Session, player: Player) -> None:  # noqa: ARG001
    with pytest.raises(ValueError):
        admin_reset_all_game_data(session, "reset all")
    result = admin_reset_all_game_data(session, "RESET ALL")
    assert result.value["player"] >= 1
    assert session.exec(select(func.count()).select_from(Player)).one() == 0
    reseed = admin_reseed_static_data(session)
    assert reseed.value == {
        "character_class": 6,
        "skill": 36,
        "artifact_definition": 12,
        "item_definition": 11,
    }
