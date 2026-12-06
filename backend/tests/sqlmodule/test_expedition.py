"""Wyprawa: start, stan, nagrody, mana, ewakuacja i koniec (3.12-3.19)."""

import json
import random

import pytest
from sqlmodel import Session, func, select

from app.sqlmodule import (
    apply_fight_rewards,
    change_character_stats,
    evacuate_character,
    finish_expedition,
    get_expedition_state,
    get_player_stats,
    regenerate_mana,
    save_expedition_state,
    start_expedition,
)
from app.sqlmodule.exceptions import (
    DuplicateRequestError,
    ExpeditionActiveError,
    InvalidMoveError,
    NoActiveExpeditionError,
)
from app.sqlmodule.models import Artifact, Player
from tests.sqlmodule.conftest import (
    MAGE,
    add_artifact,
    add_character,
    equip,
    expedition_row,
    list_of,
    recruitment_ids,
)

GOLD_MULT = 10  # party_gold_mult=1.10
XP_MULT = 11  # xp_mult=1.10
DARK_BOOK = 8  # psyche_per_fight=-5


def artifact_count(session: Session, player: Player) -> int:
    return session.exec(
        select(func.count())
        .select_from(Artifact)
        .where(Artifact.player_id == player.id)
    ).one()


def test_start_expedition(session: Session, player: Player) -> None:
    with pytest.raises(InvalidMoveError):
        start_expedition(session, player.id)
    a = add_character(session, player, "expedition")
    mage = add_character(session, player, "expedition", class_id=MAGE, mana=10, level=2)
    start = start_expedition(session, player.id, '{"room": 1}')
    assert start.expedition_level == 14  # (3 + 4) * 4 / 2
    assert [m.id for m in start.party] == [a.id, mage.id]
    assert mage.mana == 100
    state = get_expedition_state(session, player.id)
    assert (
        state is not None and state.state == {"room": 1} and state.rewarded_fights == []
    )
    with pytest.raises(ExpeditionActiveError):
        start_expedition(session, player.id)


@pytest.mark.parametrize(
    "bad", ["nie json", "[1, 2]", '"tekst"', '{"x": "' + "a" * 100_000 + '"}']
)
def test_invalid_state_rejected(session: Session, player: Player, bad: str) -> None:
    add_character(session, player, "expedition")
    with pytest.raises(ValueError):
        start_expedition(session, player.id, bad)
    assert expedition_row(session, player) is None


def test_save_state(session: Session, player: Player) -> None:
    with pytest.raises(NoActiveExpeditionError):
        save_expedition_state(session, player.id, "{}")
    assert get_expedition_state(session, player.id) is None
    add_character(session, player, "expedition")
    start_expedition(session, player.id)
    before = get_expedition_state(session, player.id)
    saved = save_expedition_state(session, player.id, '{"room": 7}')
    assert saved.state == {"room": 7}
    assert saved.updated_at >= before.updated_at
    with pytest.raises(ValueError):
        save_expedition_state(session, player.id, "[]")
    assert get_expedition_state(session, player.id).state == {"room": 7}


def test_fight_rewards(session: Session, player: Player) -> None:
    a = add_character(session, player, "expedition")
    b = add_character(session, player, "expedition")
    home = add_character(session, player, "active")
    start_expedition(session, player.id)
    result = apply_fight_rewards(session, player.id, "room-1", gold=100, xp=500)
    # złoto razy config.FIGHT_GOLD_MULT (3)
    assert (result.gold, result.xp, result.died) == (300, 500, [])
    assert (player.gold, player.xp) == (1300, 500)
    assert (a.xp, b.xp, home.xp) == (500, 500, 0)
    with pytest.raises(DuplicateRequestError):
        apply_fight_rewards(session, player.id, "room-1", gold=100, xp=500)
    assert player.gold == 1300
    stats = get_player_stats(session, player.id)
    assert (stats.fights_won, stats.total_gold_earned) == (1, 300)
    assert get_expedition_state(session, player.id).rewarded_fights == ["room-1"]


@pytest.mark.parametrize(
    ("fight_id", "gold", "xp"),
    [("", 1, 1), ("x" * 101, 1, 1), ("f", -1, 0), ("f", 0, -1)],
)
def test_fight_rewards_validation(
    session: Session, player: Player, fight_id: str, gold: int, xp: int
) -> None:
    add_character(session, player, "expedition")
    start_expedition(session, player.id)
    with pytest.raises(ValueError):
        apply_fight_rewards(session, player.id, fight_id, gold=gold, xp=xp)


def test_fight_rewards_need_expedition(session: Session, player: Player) -> None:
    with pytest.raises(NoActiveExpeditionError):
        apply_fight_rewards(session, player.id, "f", gold=1, xp=1)


def test_fight_reward_artifacts(session: Session, player: Player) -> None:
    lucky = add_character(session, player, "expedition")
    scholar = add_character(session, player, "expedition")
    reader = add_character(session, player, "expedition", psyche=5)
    equip(session, lucky, add_artifact(session, player, GOLD_MULT))
    equip(session, scholar, add_artifact(session, player, XP_MULT))
    equip(session, reader, add_artifact(session, player, DARK_BOOK))
    reader_name = reader.name
    start_expedition(session, player.id)
    result = apply_fight_rewards(session, player.id, "f1", gold=100, xp=101)
    assert result.gold == 330  # 100 * 3 * 1,1
    assert lucky.xp == 101
    assert scholar.xp == 112  # 111.1 w górę
    assert result.died == [reader_name]  # psychika 5 - 5 = 0
    assert get_player_stats(session, player.id).characters_lost == 1


def test_regenerate_mana(session: Session, player: Player) -> None:
    mage = add_character(session, player, "expedition", class_id=MAGE)
    tank = add_character(session, player, "expedition")
    with pytest.raises(NoActiveExpeditionError):
        regenerate_mana(session, player.id)
    start_expedition(session, player.id)
    change_character_stats(session, player.id, mage.id, mana_delta=-80)
    assert regenerate_mana(session, player.id) == [(mage.id, 50)]
    regenerate_mana(session, player.id)
    regenerate_mana(session, player.id)
    assert mage.mana == 100
    assert tank.mana is None


def test_evacuate_character(session: Session, player: Player) -> None:
    weak = add_character(session, player, "expedition", health=20)
    strong = add_character(session, player, "expedition")
    with pytest.raises(NoActiveExpeditionError):
        evacuate_character(session, player.id, weak.id)
    start_expedition(session, player.id)
    with pytest.raises(InvalidMoveError):
        evacuate_character(session, player.id, strong.id)
    evacuate_character(session, player.id, weak.id)
    assert list_of(session, weak.id) == ("active", 1)
    with pytest.raises(InvalidMoveError):
        evacuate_character(session, player.id, weak.id)


def test_finish_success(session: Session, player: Player) -> None:
    hero = add_character(session, player, "expedition", health=40)
    rookie = add_character(session, player, "expedition", health=40)
    patient = add_character(session, player, "infirmary", health=10, psyche=10)
    madman = add_character(session, player, "psychiatric", health=10, psyche=10)
    old_candidates = set(recruitment_ids(session, player))
    level = start_expedition(session, player.id).expedition_level
    apply_fight_rewards(session, player.id, "f1", gold=0, xp=1200)
    end = finish_expedition(session, player.id, success=True, rng=random.Random(2))
    assert (hero.level, hero.xp, hero.health) == (2, 200, 100)
    assert end.character_level_ups == {hero.id: 2, rookie.id: 2}
    assert (patient.health, patient.psyche) == (100, 10)
    assert (madman.health, madman.psyche) == (10, 100)
    assert len(end.artifacts) == 3 and artifact_count(session, player) == 3
    assert len(end.chest_items) == 3
    assert old_candidates.isdisjoint({c.id for c in end.recruitment})
    stats = get_player_stats(session, player.id)
    assert (stats.expeditions_won, stats.best_expedition_level) == (1, level)
    assert expedition_row(session, player) is None
    with pytest.raises(NoActiveExpeditionError):
        finish_expedition(session, player.id, success=True)


def test_finish_without_level_up_keeps_health(session: Session, player: Player) -> None:
    hero = add_character(session, player, "expedition", health=40)
    start_expedition(session, player.id)
    finish_expedition(session, player.id, success=False)
    assert (hero.level, hero.health) == (1, 40)
    stats = get_player_stats(session, player.id)
    assert (
        stats.expeditions_lost,
        stats.expeditions_won,
        stats.best_expedition_level,
    ) == (1, 0, 0)
    assert artifact_count(session, player) == 0


def test_player_level_rewards_also_on_failure(session: Session, player: Player) -> None:
    add_character(session, player, "expedition")
    start_expedition(session, player.id)
    apply_fight_rewards(session, player.id, "f1", gold=0, xp=25_000)
    end = finish_expedition(session, player.id, success=False, rng=random.Random(1))
    assert (player.level, player.xp) == (3, 0)
    assert end.player_level_ups == 2
    assert [(r.level, r.gold, r.artifacts) for r in end.level_rewards] == [
        (2, 1000, 0),
        (3, 1500, 1),
    ]
    assert player.gold == 1000 + 2500
    assert artifact_count(session, player) == 1


def test_state_json_is_stored_as_text(session: Session, player: Player) -> None:
    add_character(session, player, "expedition")
    start_expedition(session, player.id, '{"a": [1, 2]}')
    row = expedition_row(session, player)
    assert json.loads(row.state) == {"a": [1, 2]}
    assert row.level >= 1
