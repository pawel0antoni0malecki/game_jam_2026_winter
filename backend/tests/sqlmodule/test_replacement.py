"""Śmierć całej drużyny: dwóch nowych, losowych bohaterów i powiadomienie."""

from sqlmodel import Session

from app import sqlmodule as game
from app.sqlmodule import config
from app.sqlmodule import helpers as h
from tests.sqlmodule.conftest import add_character, make_player


def heroes(session: Session, player_id: int) -> dict[str, int]:
    session.expire_all()
    return {
        lt: len(h.characters_on_list(session, player_id, lt))
        for lt in config.HERO_LISTS
    }


def test_last_death_on_expedition_gives_two_heroes(session: Session) -> None:
    player = make_player(session)
    pid = player.id or 0
    hero = add_character(session, player, "expedition")
    game.start_expedition(session, pid)
    result = game.change_character_stats(session, pid, hero.id or 0, health_delta=-1000)
    assert result.died
    assert heroes(session, pid)["active"] == config.REPLACEMENT_HEROES == 2
    notices = game.get_notices(session, pid)
    assert [n.kind for n in notices] == ["new_heroes"]
    for new in h.characters_on_list(session, pid, "active"):
        assert new.name in notices[0].text
        assert (new.health, new.psyche, new.level) == (100, 100, 1)
    # wyprawa kończy się normalnie (przegrana), nowi bohaterowie zostają
    game.finish_expedition(session, pid, False)
    assert heroes(session, pid)["active"] == 2
    assert game.get_cemetery(session, pid) == [hero.name]


def test_whole_party_dies_once_replacement_once(session: Session) -> None:
    """Drużyna 3 bohaterów ginie po kolei: nowi dopiero po ostatnim."""
    player = make_player(session)
    pid = player.id or 0
    party = [add_character(session, player, "expedition") for _ in range(3)]
    game.start_expedition(session, pid)
    for i, hero in enumerate(party):
        game.change_character_stats(session, pid, hero.id or 0, psyche_delta=-1000)
        expected = 2 if i == len(party) - 1 else 0
        assert heroes(session, pid)["active"] == expected
    assert len(game.get_notices(session, pid)) == 1


def test_heroes_in_ward_count(session: Session) -> None:
    player = make_player(session)
    pid = player.id or 0
    add_character(session, player, "psychiatric")
    hero = add_character(session, player, "active")
    game.change_character_stats(session, pid, hero.id or 0, health_delta=-1000)
    assert heroes(session, pid) == {
        "active": 0,
        "infirmary": 0,
        "psychiatric": 1,
        "expedition": 0,
    }
    assert game.get_notices(session, pid) == []


def test_recruitment_candidates_do_not_count(session: Session) -> None:
    """Kandydaci w karczmie to nie bohaterowie gracza."""
    player = make_player(session)
    pid = player.id or 0
    assert h.characters_on_list(session, pid, "recruitment")
    hero = add_character(session, player, "active")
    game.change_character_stats(session, pid, hero.id or 0, health_delta=-1000)
    assert heroes(session, pid)["active"] == 2


def test_dismiss(session: Session) -> None:
    player = make_player(session)
    pid = player.id or 0
    hero = add_character(session, player, "active")
    game.change_character_stats(session, pid, hero.id or 0, health_delta=-1000)
    notice = game.get_notices(session, pid)[0]
    game.dismiss_notice(session, pid, notice.id or 0)
    assert game.get_notices(session, pid) == []
