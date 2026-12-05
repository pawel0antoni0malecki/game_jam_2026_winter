"""Odczyty (3.14), kontrola poprawności i ranking (NOWE)."""

import pytest
from sqlalchemy import update
from sqlmodel import Session

from app.sqlmodule import (
    audit_all_players,
    audit_player,
    get_all_lists,
    get_artifacts,
    get_cemetery,
    get_character,
    get_character_combat_stats,
    get_characters,
    get_inventory,
    get_leaderboard,
    get_player,
    get_player_stats,
    start_expedition,
    static_data,
)
from app.sqlmodule.exceptions import NotFoundError
from app.sqlmodule.helpers import kill_character, record_stats
from app.sqlmodule.models import InventoryItem, Player
from tests.sqlmodule.conftest import add_artifact, add_character, equip, make_player


def codes(session: Session, player: Player) -> set[str]:
    session.expire_all()
    return {i.code for i in audit_player(session, player.id).issues}


def test_reads(session: Session, player: Player) -> None:
    a = add_character(session, player)
    b = add_character(session, player)
    artifact = add_artifact(session, player, 1)
    equip(session, b, artifact)
    spare = add_artifact(session, player, 2)

    assert get_player(session, player.id) == player
    assert [c.id for c in get_characters(session, player.id, "active")] == [a.id, b.id]
    details = get_character(session, player.id, b.id)
    assert (details.list_type, details.position) == ("active", 2)
    assert details.character_class.id == b.class_id
    assert len(details.skills) == 4
    assert {s.class_id for s in details.skills} == {b.class_id}
    assert details.artifact == static_data.get_artifact_definition(1)

    stats = get_character_combat_stats(session, player.id, b.id)
    plain = get_character_combat_stats(session, player.id, a.id)
    assert stats["defense"] == plain["defense"] + 8

    infos = {i.artifact.id: i.character_id for i in get_artifacts(session, player.id)}
    assert infos == {artifact.id: b.id, spare.id: None}
    assert get_inventory(session, player.id) == []


def test_reads_check_ownership(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    other = make_player(session, "Obcy")
    with pytest.raises(NotFoundError):
        get_character(session, other.id, hero.id)
    with pytest.raises(NotFoundError):
        get_character_combat_stats(session, other.id, hero.id)
    with pytest.raises(NotFoundError):
        get_player(session, 10**9)
    with pytest.raises(ValueError):
        get_characters(session, player.id, "cemetery")


def test_cemetery_order_and_all_lists(session: Session, player: Player) -> None:
    first = add_character(session, player)
    second = add_character(session, player, "expedition")
    names = [first.name, second.name]
    kill_character(session, first)
    session.commit()
    lists = get_all_lists(session, player.id)
    assert set(lists) == {
        "active", "recruitment", "infirmary", "psychiatric", "expedition",
        "cemetery", "artifacts", "expedition_active",
    }  # fmt: skip
    assert lists["cemetery"] == names[:1]
    assert lists["expedition_active"] is False
    start_expedition(session, player.id)
    assert get_all_lists(session, player.id)["expedition_active"] is True
    assert get_cemetery(session, player.id) == names[:1]


def test_audit_clean_player(session: Session, player: Player) -> None:
    add_character(session, player)
    assert audit_player(session, player.id).ok
    assert player.id in audit_all_players(session)


def test_audit_finds_problems(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    hero.health = 150
    hero.mana = 5
    hero.xp = 5000
    session.add(InventoryItem(player_id=player.id, definition_id=1, x=0, y=0))
    session.add(InventoryItem(player_id=player.id, definition_id=1, x=0, y=0))
    session.execute(
        update(Player).where(Player.id == player.id).values(infirmary_capacity=9)
    )
    session.commit()
    assert {"HEALTH", "MANA", "XP_PENDING", "INVENTORY", "BUILDING_LIMIT"} <= codes(
        session, player
    )


def test_audit_foreign_artifact(session: Session, player: Player) -> None:
    hero = add_character(session, player)
    other = make_player(session, "Obcy")
    equip(session, hero, add_artifact(session, other, 1))
    assert "ARTIFACT_OWNER" in codes(session, player)


def test_player_stats_and_leaderboard(session: Session) -> None:
    low = make_player(session, "Słaby")
    high = make_player(session, "Mocny")
    tie = make_player(session, "Remis")
    record_stats(session, low.id, best_expedition_level=5, expeditions_won=1)
    record_stats(session, high.id, best_expedition_level=20, characters_lost=3)
    record_stats(session, tie.id, best_expedition_level=5, expeditions_won=4)
    tie.level = 2
    session.commit()

    ours = {low.id, high.id, tie.id}
    board = [
        e.player_id for e in get_leaderboard(session, limit=200) if e.player_id in ours
    ]
    assert board == [high.id, tie.id, low.id]  # remis 5: wyższy poziom gracza
    by_wins = [
        e.player_id
        for e in get_leaderboard(session, limit=200, order_by="expeditions_won")
        if e.player_id in ours
    ]
    assert by_wins == [tie.id, low.id, high.id]
    assert get_player_stats(session, high.id).characters_lost == 3
    with pytest.raises(ValueError):
        get_leaderboard(session, order_by="gold")
    with pytest.raises(ValueError):
        get_leaderboard(session, limit=0)
