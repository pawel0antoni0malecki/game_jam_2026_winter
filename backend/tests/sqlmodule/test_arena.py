"""Arena: kolejka, tury na zmianę, liczenie akcji na serwerze, nagrody, czas."""

import json
import random
from datetime import timedelta

import pytest
from sqlmodel import Session

from app import sqlmodule as game
from app.sqlmodule import config
from app.sqlmodule.exceptions import (
    ExpeditionActiveError,
    GameValidationError,
    InvalidMoveError,
    NotFoundError,
)
from app.sqlmodule.models import ArenaMatch, ArenaQueueEntry, Character, Player
from tests.sqlmodule.conftest import TANK, add_character, make_player

BERSERK = 5


def team(session: Session, player: Player, *classes: int) -> list[Character]:
    return [add_character(session, player, "expedition", c, health=40) for c in classes]


def matched(
    session: Session, a: tuple[int, ...] = (TANK,), b: tuple[int, ...] = (TANK,)
) -> tuple[Player, Player, ArenaMatch]:
    """Dwóch graczy z drużynami, pierwszy czeka, drugi dołącza: walka."""
    p1, p2 = make_player(session, "Pierwszy"), make_player(session, "Drugi")
    team(session, p1, *a)
    team(session, p2, *b)
    assert game.join_arena(session, p1.id or 0).status == "waiting"
    status = game.join_arena(session, p2.id or 0)
    assert status.status == "matched" and status.match_id is not None
    match = session.get(ArenaMatch, status.match_id)
    assert match is not None
    return p1, p2, match


def state(match: ArenaMatch) -> dict:
    return json.loads(match.state)


def units(match: ArenaMatch, owner: int) -> list[dict]:
    return [u for u in state(match)["units"] if u["owner"] == owner]


def hit(session: Session, player: Player, match: ArenaMatch, target: str) -> ArenaMatch:
    """Zwykły atak pierwszym bohaterem, który może działać (zawsze trafia)."""
    me = next(
        u
        for u in units(match, player.id or 0)
        if u["health"] > 0 and not u["acted"] and u["stunned"] <= 0
    )
    return game.arena_action(
        session,
        player.id or 0,
        match.id or 0,
        me["uid"],
        0,
        target,
        rng=AlwaysHit(),
    )


class AlwaysHit(random.Random):
    def random(self) -> float:
        return 0.0


class AlwaysMiss(random.Random):
    def random(self) -> float:
        return 0.999


# --- kolejka -------------------------------------------------------------------------


def test_first_two_free_players_fight(session: Session) -> None:
    p1, p2, match = matched(session)
    assert (match.player1_id, match.player2_id) == (p1.id, p2.id)
    assert match.status == "active" and match.version == 1
    # kolejka pusta, obaj widzą walkę
    assert session.get(ArenaQueueEntry, p1.id) is None
    for p in (p1, p2):
        s = game.arena_status(session, p.id or 0)
        assert (s.status, s.match_id) == ("matched", match.id)


def test_no_strength_comparison(session: Session) -> None:
    """Jeden bohater kontra czterech: i tak walka (bez porównania siły)."""
    _, _, match = matched(session, (TANK,), (TANK, TANK, BERSERK, TANK))
    assert len(state(match)["units"]) == 5


def test_third_player_waits_for_next(session: Session) -> None:
    matched(session)
    p3 = make_player(session, "Trzeci")
    team(session, p3, TANK)
    assert game.join_arena(session, p3.id or 0).status == "waiting"
    assert game.arena_status(session, p3.id or 0).status == "waiting"


def test_join_twice_keeps_waiting(session: Session) -> None:
    p = make_player(session)
    team(session, p, TANK)
    assert game.join_arena(session, p.id or 0).status == "waiting"
    assert game.join_arena(session, p.id or 0).status == "waiting"


def test_join_needs_party(session: Session) -> None:
    p = make_player(session)
    with pytest.raises(InvalidMoveError):
        game.join_arena(session, p.id or 0)


def test_join_blocked_on_expedition(session: Session) -> None:
    p = make_player(session)
    team(session, p, TANK)
    game.start_expedition(session, p.id or 0)
    with pytest.raises(ExpeditionActiveError):
        game.join_arena(session, p.id or 0)


def test_expedition_blocked_in_arena(session: Session) -> None:
    p = make_player(session)
    team(session, p, TANK)
    game.join_arena(session, p.id or 0)
    with pytest.raises(InvalidMoveError):
        game.start_expedition(session, p.id or 0)


def test_leave_queue(session: Session) -> None:
    p = make_player(session)
    team(session, p, TANK)
    game.join_arena(session, p.id or 0)
    assert game.leave_arena_queue(session, p.id or 0).status == "idle"
    assert game.arena_status(session, p.id or 0).status == "idle"


def test_stale_queue_entry_skipped(session: Session) -> None:
    """Gracz, który od dawna nie odpytał kolejki, nie dostaje przeciwnika."""
    p1, p2 = make_player(session, "Stary"), make_player(session, "Nowy")
    team(session, p1, TANK)
    team(session, p2, TANK)
    game.join_arena(session, p1.id or 0)
    entry = session.get(ArenaQueueEntry, p1.id)
    assert entry is not None
    entry.seen_at -= timedelta(seconds=config.ARENA_QUEUE_STALE_SECONDS + 5)
    session.commit()
    assert game.join_arena(session, p2.id or 0).status == "waiting"


# --- walka ---------------------------------------------------------------------------


def test_units_are_full_health_copies(session: Session) -> None:
    p1, _, match = matched(session)
    u = units(match, p1.id or 0)[0]
    # bohater w bazie ma 40 zdrowia, na arenie walczy w pełni sił
    assert u["health"] == config.MAX_HEALTH
    assert u["armor"] == 85  # Tank: 85% redukcji


def test_turns_alternate(session: Session) -> None:
    p1, p2, match = matched(session, (TANK, TANK), (TANK, TANK))
    target2 = units(match, p2.id or 0)[0]["uid"]
    target1 = units(match, p1.id or 0)[0]["uid"]
    assert state(match)["turn"] == p1.id
    match = hit(session, p1, match, target2)
    assert state(match)["turn"] == p2.id
    with pytest.raises(InvalidMoveError):
        hit(session, p1, match, target2)  # teraz ruch przeciwnika
    match = hit(session, p2, match, target1)
    assert state(match)["turn"] == p1.id
    match = hit(session, p1, match, target2)
    match = hit(session, p2, match, target1)
    # wszyscy się ruszyli: nowa tura, znów wszyscy mogą działać
    s = state(match)
    assert s["round"] == 2
    assert not any(u["acted"] for u in s["units"])


def test_more_heroes_act_without_break(session: Session) -> None:
    """Gdy jednemu skończą się postacie, drugi rusza resztą bez przerwy."""
    p1, p2, match = matched(session, (TANK,), (TANK, TANK, TANK))
    t1 = units(match, p1.id or 0)[0]["uid"]
    t2 = units(match, p2.id or 0)[0]["uid"]
    match = hit(session, p1, match, t2)
    match = hit(session, p2, match, t1)
    assert state(match)["turn"] == p2.id
    match = hit(session, p2, match, t1)
    assert state(match)["turn"] == p2.id
    match = hit(session, p2, match, t1)
    assert state(match)["round"] == 2


def test_server_computes_damage_and_logs(session: Session) -> None:
    p1, p2, match = matched(session, (BERSERK,), (TANK,))
    target = units(match, p2.id or 0)[0]
    version = match.version
    match = hit(session, p1, match, target["uid"])
    after = units(match, p2.id or 0)[0]
    entry = state(match)["log"][-1]
    assert match.version == version + 1
    damage = entry["targets"][0]["damage"]
    assert damage > 0 and after["health"] == config.MAX_HEALTH - damage
    assert (entry["actor"], entry["player"]) == (
        units(match, p1.id or 0)[0]["uid"],
        p1.id,
    )
    assert entry["targets"][0]["uid"] == target["uid"]


def test_armor_reduces_damage(session: Session) -> None:
    """Ten sam cios: w Tanka (85%) mniej niż w Berserka (20%)."""
    p1, p2, match = matched(session, (BERSERK,), (TANK, BERSERK))
    tank, berserk = units(match, p2.id or 0)
    match = hit(session, p1, match, tank["uid"])
    to_tank = state(match)["log"][-1]["targets"][0]["damage"]
    match = hit(session, p2, match, units(match, p1.id or 0)[0]["uid"])
    match = hit(session, p2, match, units(match, p1.id or 0)[0]["uid"])
    match = hit(session, p1, match, berserk["uid"])
    to_berserk = state(match)["log"][-1]["targets"][0]["damage"]
    assert to_berserk > to_tank * 3


def test_miss(session: Session) -> None:
    p1, p2, match = matched(session)
    me = units(match, p1.id or 0)[0]["uid"]
    them = units(match, p2.id or 0)[0]["uid"]
    match = game.arena_action(
        session, p1.id or 0, match.id or 0, me, 0, them, rng=AlwaysMiss()
    )
    assert state(match)["log"][-1]["targets"][0]["missed"] is True
    assert units(match, p2.id or 0)[0]["health"] == config.MAX_HEALTH


def test_invalid_actions(session: Session) -> None:
    p1, p2, match = matched(session, (TANK, TANK), (TANK,))
    mine = units(match, p1.id or 0)
    theirs = units(match, p2.id or 0)[0]["uid"]
    with pytest.raises(NotFoundError):  # cudzy bohater
        game.arena_action(session, p1.id or 0, match.id or 0, theirs, 0, theirs)
    with pytest.raises(GameValidationError):  # cel: własny bohater
        game.arena_action(
            session, p1.id or 0, match.id or 0, mine[0]["uid"], 0, mine[1]["uid"]
        )
    with pytest.raises(NotFoundError):  # nieznana umiejętność
        game.arena_action(
            session, p1.id or 0, match.id or 0, mine[0]["uid"], 99999, theirs
        )
    stranger = make_player(session, "Obcy")
    with pytest.raises(NotFoundError):  # nie jego walka
        game.get_arena_match(session, stranger.id or 0, match.id or 0)


def test_hero_acts_once_per_round(session: Session) -> None:
    p1, p2, match = matched(session, (TANK, TANK), (TANK, TANK))
    first = units(match, p1.id or 0)[0]["uid"]
    them = units(match, p2.id or 0)[0]["uid"]
    match = game.arena_action(
        session, p1.id or 0, match.id or 0, first, 0, them, rng=AlwaysHit()
    )
    match = hit(session, p2, match, first)
    with pytest.raises(InvalidMoveError):
        game.arena_action(
            session, p1.id or 0, match.id or 0, first, 0, them, rng=AlwaysHit()
        )


# --- koniec walki ----------------------------------------------------------------------


def knock_out(session: Session, match: ArenaMatch, uid: str) -> None:
    s = state(match)
    for u in s["units"]:
        if u["uid"] == uid:
            u["health"] = 1
    match.state = json.dumps(s)
    session.commit()


def test_knockout_rewards_and_heroes_survive(session: Session) -> None:
    p1, p2, match = matched(session, (BERSERK,), (TANK,))
    gold1, gold2 = p1.gold, p2.gold
    target = units(match, p2.id or 0)[0]
    knock_out(session, match, target["uid"])
    match = hit(session, p1, match, target["uid"])
    assert (match.status, match.winner_id, match.end_reason) == (
        "finished",
        p1.id,
        "knockout",
    )
    assert state(match)["log"][-1]["targets"][0]["knocked_out"] is True
    session.expire_all()
    assert (p1.gold, p2.gold) == (gold1 + config.ARENA_KO_GOLD, gold2)
    assert state(match)["rewards"] == {str(p1.id): 1000, str(p2.id): 0}
    # pokonany bohater nie ginie i nie traci zdrowia w bazie
    hero = session.get(Character, target["character_id"])
    assert hero is not None and hero.health == 40
    assert game.arena_status(session, p1.id or 0).status == "idle"
    with pytest.raises(InvalidMoveError):  # walka skończona
        game.arena_action(
            session,
            p1.id or 0,
            match.id or 0,
            units(match, p1.id or 0)[0]["uid"],
            0,
            target["uid"],
        )


def test_each_knockout_pays_both_sides(session: Session) -> None:
    """Przegrany też dostaje 1000 za każdego bohatera, którego pokonał."""
    p1, p2, match = matched(session, (BERSERK, BERSERK), (BERSERK, BERSERK))
    gold1, gold2 = p1.gold, p2.gold
    a1, a2 = units(match, p1.id or 0)
    b1, b2 = units(match, p2.id or 0)
    knock_out(session, match, b1["uid"])
    match = hit(session, p1, match, b1["uid"])
    knock_out(session, match, a1["uid"])
    match = hit(session, p2, match, a1["uid"])
    knock_out(session, match, b2["uid"])
    match = hit(session, p1, match, b2["uid"])
    assert match.winner_id == p1.id
    session.expire_all()
    assert (p1.gold - gold1, p2.gold - gold2) == (2000, 1000)
    assert a2["health"] == config.MAX_HEALTH


def test_timeout_loses_and_opponent_gets_4000(session: Session) -> None:
    p1, p2, match = matched(session)
    gold1, gold2 = p1.gold, p2.gold
    match.turn_started_at -= timedelta(seconds=config.ARENA_TURN_SECONDS + 1)
    session.commit()
    version = match.version
    match = game.arena_match_version(session, p2.id or 0, match.id or 0)
    assert (match.status, match.winner_id, match.end_reason) == (
        "finished",
        p2.id,
        "timeout",
    )
    assert match.version == version + 1
    session.expire_all()
    assert (p1.gold, p2.gold) == (gold1, gold2 + config.ARENA_TIMEOUT_WIN_GOLD)
    assert state(match)["log"][-1] == {
        "seq": state(match)["log"][-1]["seq"],
        "round": 1,
        "type": "timeout",
        "player": p1.id,
    }


def test_no_timeout_before_30s(session: Session) -> None:
    p1, _, match = matched(session)
    match.turn_started_at -= timedelta(seconds=config.ARENA_TURN_SECONDS - 2)
    session.commit()
    match = game.arena_match_version(session, p1.id or 0, match.id or 0)
    assert match.status == "active"


def test_move_resets_turn_clock(session: Session) -> None:
    p1, p2, match = matched(session)
    match.turn_started_at -= timedelta(seconds=config.ARENA_TURN_SECONDS - 2)
    session.commit()
    match = hit(session, p1, match, units(match, p2.id or 0)[0]["uid"])
    match = game.arena_match_version(session, p2.id or 0, match.id or 0)
    assert match.status == "active"
    assert state(match)["turn"] == p2.id
