"""Przypadki graniczne endpointów areny (/game/arena)."""

import json
import random
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import sqlmodule as game
from app.sqlmodule import config
from app.sqlmodule.models import ArenaMatch
from tests.api.routes.edge_support import TANK, Case, Ctx, make_ctx, ok, run_case

BAD_MOVE = "InvalidMoveError"
NOT_FOUND = "NotFoundError"
GVE = "GameValidationError"

CASES: list[Case] = []


def cases(endpoint: str, *rows: Case) -> None:
    for row in rows:
        row.endpoint = endpoint
        CASES.append(row)


def C(name: str, **kw: object) -> Case:  # noqa: N802
    return Case(endpoint="", name=name, **kw)  # type: ignore[arg-type]


BERSERK = 5


def team(c: Ctx) -> dict[str, Any]:
    """Jeden bohater gracza na arenie."""
    c.char("expedition", TANK)
    return {}


def waiting_other(c: Ctx, heroes: int = 1) -> dict[str, Any]:
    """Drugi gracz z drużyną czeka w kolejce areny."""
    other = c.other()
    for _ in range(heroes):
        c.char("expedition", TANK, player_id=other)
    game.join_arena(c.session, other)
    return {"o": other}


def fight(c: Ctx, mine: int = 1, theirs: int = 1, cls: int = TANK) -> dict[str, Any]:
    """Walka: przeciwnik czekał pierwszy (jego ruch), potem dołączył gracz."""
    params = waiting_other(c, theirs)
    for _ in range(mine):
        c.char("expedition", cls)
    status = game.join_arena(c.session, c.player_id)
    assert status.match_id is not None
    match = c.session.get(ArenaMatch, status.match_id)
    assert match is not None
    state = json.loads(match.state)
    me = [u["uid"] for u in state["units"] if u["owner"] == c.player_id]
    them = [u["uid"] for u in state["units"] if u["owner"] == params["o"]]
    return {**params, "match_id": status.match_id, "me": me[0], "them": them[0],
            "me2": me[-1], "them2": them[-1]}  # fmt: skip


def my_turn(c: Ctx, mine: int = 1, theirs: int = 1, cls: int = TANK) -> dict[str, Any]:
    """Walka, w której przeciwnik już się ruszył: teraz tura gracza."""
    p = fight(c, mine, theirs, cls)
    game.arena_action(c.session, p["o"], p["match_id"], p["them"], 0, p["me"])
    return p


def match_of(c: Ctx) -> ArenaMatch:
    c.session.expire_all()
    match = c.session.get(ArenaMatch, c.vars["match_id"])
    assert match is not None
    return match


def late(c: Ctx, p: dict[str, Any]) -> dict[str, Any]:
    """Tura trwa już dłużej niż limit czasu."""
    match = c.session.get(ArenaMatch, p["match_id"])
    assert match is not None
    match.turn_started_at -= timedelta(seconds=config.ARENA_TURN_SECONDS + 1)
    c.session.commit()
    return p


def act(
    p: dict[str, Any], unit: str = "me", target: str | None = "them", skill: int = 0
) -> dict[str, Any]:
    """Parametry walki z treścią żądania ruchu."""
    body = {"unit": p[unit], "skill_id": skill, "target": p[target] if target else None}
    return {**p, "json": body}


def knock(c: Ctx, p: dict[str, Any]) -> dict[str, Any]:
    """Bohater przeciwnika ma 1 punkt zdrowia."""
    match = c.session.get(ArenaMatch, p["match_id"])
    assert match is not None
    state = json.loads(match.state)
    for u in state["units"]:
        if u["uid"] == p["them"]:
            u["health"] = 1
    match.state = json.dumps(state)
    c.session.commit()
    return p


def finished(c: Ctx) -> dict[str, Any]:
    """Walka wygrana przez gracza (nokaut)."""
    p = knock(c, my_turn(c, cls=BERSERK))
    game.arena_action(
        c.session, c.player_id, p["match_id"], p["me"], 0, p["them"], rng=AlwaysHit()
    )
    return p


def foreign(c: Ctx) -> dict[str, Any]:
    """Walka gracza; pyta inny użytkownik z własnym profilem."""
    c.fresh_profile()
    return fight(c)


class AlwaysHit(random.Random):
    def random(self) -> float:
        return 0.0


cases(
    "GET /game/arena",
    C("nic", check=lambda c, r: ok(r.json() == {"status": "idle", "match_id": None})),
    C("w kolejce", setup=lambda c: {**team(c), **c.do(game.join_arena, c.player_id)},
      check=lambda c, r: ok(r.json()["status"] == "waiting")),
    C("walka", setup=fight, check=lambda c, r: ok(r.json() == {"status": "matched", "match_id": c.vars["match_id"]})),
    C("po wyjściu z kolejki", setup=lambda c: {**team(c),
                                                **c.do(game.join_arena, c.player_id),
                                                **c.do(game.leave_arena_queue, c.player_id)},
      check=lambda c, r: ok(r.json()["status"] == "idle")),
    C("po zakończonej walce", setup=finished, check=lambda c, r: ok(r.json()["status"] == "idle")),
    C("przeciwnik czeka, gracz nie", setup=waiting_other, check=lambda c, r: ok(r.json()["status"] == "idle")),
    C("czas minął: wciąż widać walkę z wynikiem", setup=lambda c: late(c, fight(c)),
      check=lambda c, r: ok(r.json()["match_id"] == c.vars["match_id"] and match_of(c).status == "finished")),
)  # fmt: skip

cases(
    "POST /game/arena/join",
    C("pusta kolejka: czeka", setup=lambda c: team(c),
      check=lambda c, r: ok(r.json() == {"status": "waiting", "match_id": None})),
    C("ktoś czeka: walka", setup=lambda c: {**waiting_other(c), **team(c)},
      check=lambda c, r: ok(r.json()["status"] == "matched" and r.json()["match_id"] is not None)),
    C("bez drużyny", status=400, code=BAD_MOVE),
    C("bez drużyny, choć ktoś czeka", setup=waiting_other, status=400, code=BAD_MOVE),
    C("podczas wyprawy", setup=lambda c: c.started(), status=409, code="ExpeditionActiveError"),
    C("już walczy: ta sama walka", setup=fight,
      check=lambda c, r: ok(r.json() == {"status": "matched", "match_id": c.vars["match_id"]})),
    C("siła drużyn bez znaczenia (1 na 4)",
      setup=lambda c: {**waiting_other(c, 4), **team(c)},
      check=lambda c, r: ok(r.json()["status"] == "matched")),
    C("drugie kliknięcie: dalej czeka",
      setup=lambda c: {**team(c), **c.do(game.join_arena, c.player_id)},
      check=lambda c, r: ok(r.json()["status"] == "waiting")),
)  # fmt: skip

cases(
    "POST /game/arena/leave",
    C("nie czekał", check=lambda c, r: ok(r.json()["status"] == "idle")),
    C("czekał", setup=lambda c: {**team(c), **c.do(game.join_arena, c.player_id)},
      check=lambda c, r: ok(r.json()["status"] == "idle" and game.arena_status(c.session, c.player_id).status == "idle")),
    C("w walce: walka trwa", setup=fight,
      check=lambda c, r: ok(r.json() == {"status": "matched", "match_id": c.vars["match_id"]})),
    C("cudza kolejka nietknięta", setup=waiting_other,
      check=lambda c, r: ok(game.arena_status(c.session, c.vars["o"]).status == "waiting")),
    C("po wyjściu można wyruszyć na wyprawę",
      setup=lambda c: {**team(c), **c.do(game.join_arena, c.player_id)},
      check=lambda c, r: ok(game.start_expedition(c.session, c.player_id) is not None)),
    C("dwa razy", setup=lambda c: {**team(c), **c.do(game.join_arena, c.player_id),
                                   **c.do(game.leave_arena_queue, c.player_id)},
      check=lambda c, r: ok(r.json()["status"] == "idle")),
    C("treść ignorowana", json={"x": 1}, check=lambda c, r: ok(r.json()["status"] == "idle")),
)  # fmt: skip

V = "GET /game/arena/matches/{match_id}/version"
cases(
    V,
    C("start: wersja 1, ruch przeciwnika", setup=fight,
      check=lambda c, r: ok((r.json()["version"], r.json()["turn"], r.json()["status"]) == (1, c.vars["o"], "active"))),
    C("po ruchu: wersja 2", setup=my_turn,
      check=lambda c, r: ok((r.json()["version"], r.json()["turn"]) == (2, c.player_id))),
    C("zegar odlicza od 30", setup=fight,
      check=lambda c, r: ok(25 <= r.json()["seconds_left"] <= config.ARENA_TURN_SECONDS)),
    C("czas minął: koniec, zegar 0", setup=lambda c: late(c, fight(c)),
      check=lambda c, r: ok((r.json()["status"], r.json()["seconds_left"], r.json()["version"]) == ("finished", 0, 2))),
    C("cudza walka", setup=foreign, user="fresh", status=404, code=NOT_FOUND),
    C("nieistniejąca walka", params={"match_id": 999_999_999}, status=404, code=NOT_FOUND),
    C("id 0", params={"match_id": 0}, status=422),
)  # fmt: skip

M = "GET /game/arena/matches/{match_id}"
cases(
    M,
    C("stan początkowy", setup=fight,
      check=lambda c, r: ok((r.json()["round"], len(r.json()["units"]), r.json()["log"], r.json()["turn_seconds"])
                            == (1, 2, [], config.ARENA_TURN_SECONDS))),
    C("ja i przeciwnik", setup=fight,
      check=lambda c, r: ok((r.json()["you"]["player_id"], r.json()["opponent"]["player_id"],
                             r.json()["opponent"]["nick"]) == (c.player_id, c.vars["o"], "Obcy"))),
    C("pełne zdrowie i pancerz Tanka 85%", setup=fight,
      check=lambda c, r: ok(all(u["health"] == 100 and u["armor"] == 85 for u in r.json()["units"]))),
    C("dziennik: kto komu ile", setup=my_turn,
      check=lambda c, r: ok((r.json()["log"][0]["actor"], r.json()["log"][0]["targets"][0]["uid"])
                            == (c.vars["them"], c.vars["me"]))),
    C("umiejętności z atakiem podstawowym", setup=fight,
      check=lambda c, r: ok(r.json()["units"][0]["skills"][0]["id"] == 0)),
    C("po czasie: wynik i nagrody", setup=lambda c: late(c, fight(c)),
      check=lambda c, r: ok((r.json()["winner_id"], r.json()["end_reason"], r.json()["rewards"])
                            == (c.player_id, "timeout", {str(c.player_id): 4000, str(c.vars["o"]): 0}))),
    C("nieistniejąca walka", params={"match_id": 999_999_999}, status=404, code=NOT_FOUND),
)  # fmt: skip

A = "POST /game/arena/matches/{match_id}/action"
cases(
    A,
    C("ruch przeciwnika", setup=lambda c: act(fight(c)), status=400, code=BAD_MOVE),
    C("mój ruch: serwer liczy obrażenia", setup=lambda c: act(my_turn(c, cls=BERSERK)),
      check=lambda c, r: ok(r.json()["version"] == 3 and r.json()["log"][-1]["actor"] == c.vars["me"])),
    C("cudzy bohater", setup=lambda c: act(my_turn(c), "them", "them"), status=404, code=NOT_FOUND),
    C("cel: własny bohater", setup=lambda c: act(my_turn(c, 2), "me", "me2"), status=422, code=GVE),
    C("bez celu", setup=lambda c: act(my_turn(c), "me", None), status=422, code=GVE),
    C("nieznana umiejętność", setup=lambda c: act(my_turn(c), skill=99_999), status=404, code=NOT_FOUND),
    C("po czasie: walka skończona", setup=lambda c: act(late(c, my_turn(c))), status=400, code=BAD_MOVE),
    C("ostatni cios (gdy trafi): wygrana i 1000 złota",
      setup=lambda c: {**act(knock(c, my_turn(c, cls=BERSERK))), "gold": c.player.gold},
      check=lambda c, r: ok(r.json()["log"][-1]["targets"][0].get("missed") or (
          (r.json()["status"], r.json()["winner_id"], c.player.gold - c.vars["gold"])
          == ("finished", c.player_id, 1000)))),
    C("cudza walka", setup=lambda c: act(foreign(c)), user="fresh", status=404, code=NOT_FOUND),
    C("brak pola unit", setup=my_turn, json={"skill_id": 0}, status=422),
)  # fmt: skip


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_edge(case: Case, api: TestClient, session: Session) -> None:
    run_case(case, make_ctx(api, session))
