"""Przypadki graniczne endpointów wyprawy (/game/expedition)."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import sqlmodule as game
from app.sqlmodule import config
from tests.api.routes.edge_support import MAGE, Case, make_ctx, ok, run_case

GVE = "GameValidationError"
NO_EXPEDITION = "NoActiveExpeditionError"
BAD_MOVE = "InvalidMoveError"
LIMIT = config.EXPEDITION_STATE_MAX_BYTES


def state_of(size: int, char: str = "a") -> dict[str, str]:
    """Stan, którego zwarty JSON ma dokładnie size bajtów ({"x":"..."} = 8 + treść)."""
    width = len(char.encode())
    body = {"x": char * ((size - 8) // width)}
    assert (
        len(json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode())
        == size
    )
    return body


CASES: list[Case] = []


def cases(endpoint: str, *rows: Case) -> None:
    for row in rows:
        row.endpoint = endpoint
        CASES.append(row)


def C(name: str, **kw: object) -> Case:  # noqa: N802
    return Case(endpoint="", name=name, **kw)  # type: ignore[arg-type]


cases(
    "GET /game/expedition",
    C("brak wyprawy: null", check=lambda c, r: ok(r.json() is None)),
    C("po starcie", setup=lambda c: c.started(),
      check=lambda c, r: ok((r.json()["level"], r.json()["state"], r.json()["rewarded_fights"]) == (12, {}, []))),
    C("po zapisie stanu", setup=lambda c: {**c.started(), **c.do(
        game.save_expedition_state, c.player_id, '{"pokój": 3}')},
      check=lambda c, r: ok(r.json()["state"] == {"pokój": 3})),
    C("po walce", setup=lambda c: {**c.started(), **c.do(game.apply_fight_rewards, c.player_id, "f1", 1, 1)},
      check=lambda c, r: ok(r.json()["rewarded_fights"] == ["f1"])),
    C("po zakończeniu: null", setup=lambda c: {**c.started(), **c.do(game.finish_expedition, c.player_id, True)},
      check=lambda c, r: ok(r.json() is None)),
    C("po odrzuceniu przez administratora: null",
      setup=lambda c: {**c.started(), **c.do(game.admin_close_expedition, c.player_id, "discard")},
      check=lambda c, r: ok(r.json() is None)),
    C("started_at nie później niż updated_at", setup=lambda c: c.started(),
      check=lambda c, r: ok(r.json()["started_at"] <= r.json()["updated_at"])),
)  # fmt: skip

cases(
    "POST /game/expedition/start",
    C("jedna postać: poziom 12", setup=lambda c: {"x": c.char("expedition")}, json={},
      check=lambda c, r: ok(r.json()["expedition_level"] == 12 and len(r.json()["party"]) == 1)),
    C("pełna drużyna (4)", setup=lambda c: {"x": c.chars(4, "expedition")}, json={},
      check=lambda c, r: ok(len(r.json()["party"]) == 4)),
    C("pusta drużyna", json={}, status=400, code=BAD_MOVE),
    C("druga wyprawa", setup=lambda c: c.started(), json={}, status=409, code="ExpeditionActiveError"),
    C("stan dokładnie 100000 bajtów", setup=lambda c: {"x": c.char("expedition")},
      json={"state": state_of(LIMIT)}),
    C("stan 100001 bajtów", setup=lambda c: {"x": c.char("expedition")},
      json={"state": state_of(LIMIT + 1)}, status=422, code=GVE,
      check=lambda c, r: ok(game.get_expedition_state(c.session, c.player_id) is None)),
    C("stan jako lista", setup=lambda c: {"x": c.char("expedition")}, json={"state": [1]}, status=422),
    C("mana maga wraca do 100", setup=lambda c: {"x": c.char("expedition", class_id=MAGE, mana=10)}, json={},
      check=lambda c, r: ok(c.character(c.vars["x"]).mana == 100)),
    C("ulepszona drużyna: poziom 36",
      setup=lambda c: {"x": c.char("expedition", level=3, weapon_level=3, armor_level=3)}, json={},
      check=lambda c, r: ok(r.json()["expedition_level"] == 36)),
    C("średnia w górę: 13,33 -> 14",
      setup=lambda c: {"x": c.chars(2, "expedition"), "y": c.char("expedition", armor_level=2)}, json={},
      check=lambda c, r: ok(r.json()["expedition_level"] == 14)),
    C("postacie z active nie idą na wyprawę", setup=lambda c: {"x": c.char("expedition"), "y": c.char()},
      json={}, check=lambda c, r: ok([m["id"] for m in r.json()["party"]] == [c.vars["x"]])),
)  # fmt: skip

cases(
    "PUT /game/expedition/state",
    C("bez wyprawy", json={"state": {}}, status=409, code=NO_EXPEDITION),
    C("nadpisuje stan", setup=lambda c: {**c.started(), **c.do(
        game.save_expedition_state, c.player_id, '{"a": 1}')},
      json={"state": {"b": 2}}, check=lambda c, r: ok(r.json()["state"] == {"b": 2})),
    C("dokładnie 100000 bajtów", setup=lambda c: c.started(), json={"state": state_of(LIMIT)}),
    C("100001 bajtów", setup=lambda c: c.started(), json={"state": state_of(LIMIT + 1)}, status=422, code=GVE),
    C("polskie znaki liczą się po 2 bajty: na granicy", setup=lambda c: c.started(),
      json={"state": state_of(LIMIT, "ż")}),
    C("polskie znaki: 2 bajty za dużo", setup=lambda c: c.started(),
      json={"state": state_of(LIMIT + 2, "ż")}, status=422, code=GVE),
    C("pusty obiekt", setup=lambda c: c.started(), json={"state": {}},
      check=lambda c, r: ok(r.json()["state"] == {})),
    C("głęboko zagnieżdżony stan", setup=lambda c: c.started(),
      json={"state": {"a": {"b": {"c": {"d": [1, [2, [3]]]}}}}},
      check=lambda c, r: ok(r.json()["state"]["a"]["b"]["c"]["d"] == [1, [2, [3]]])),
    C("stan jako lista", setup=lambda c: c.started(), json={"state": []}, status=422),
)  # fmt: skip

cases(
    "POST /game/expedition/fights",
    C("0 złota i 0 xp", setup=lambda c: c.started(), json={"fight_id": "f", "gold": 0, "xp": 0},
      check=lambda c, r: ok(r.json() == {"gold": 0, "xp": 0, "died": []})),
    C("powtórzona walka", setup=lambda c: {**c.started(), **c.do(game.apply_fight_rewards, c.player_id, "f", 5, 5)},
      json={"fight_id": "f", "gold": 5, "xp": 5}, status=409, code="DuplicateRequestError",
      check=lambda c, r: ok(c.player.gold == 1015)),
    C("fight_id 100 znaków", setup=lambda c: c.started(), json={"fight_id": "f" * 100, "gold": 1, "xp": 1}),
    C("fight_id 101 znaków", setup=lambda c: c.started(), json={"fight_id": "f" * 101, "gold": 1, "xp": 1},
      status=422),
    C("fight_id z samych spacji", setup=lambda c: c.started(), json={"fight_id": "   ", "gold": 1, "xp": 1},
      status=422, code=GVE),
    C("ujemne złoto", setup=lambda c: c.started(), json={"fight_id": "f", "gold": -1, "xp": 0}, status=422),
    C("bez wyprawy", json={"fight_id": "f", "gold": 1, "xp": 1}, status=409, code=NO_EXPEDITION),
    C("xp tylko dla drużyny", setup=lambda c: {"p": c.start()[0], "h": c.char()},
      json={"fight_id": "f", "gold": 0, "xp": 300},
      check=lambda c, r: ok((c.character(c.vars["p"]).xp, c.character(c.vars["h"]).xp) == (300, 0))),
    C("złoto na górnej granicy", setup=lambda c: c.started(), json={"fight_id": "f", "gold": 1_000_000, "xp": 0},
      check=lambda c, r: ok(c.player.gold == 3_001_000)),
    C("złoto ponad granicę", setup=lambda c: c.started(), json={"fight_id": "f", "gold": 1_000_001, "xp": 0},
      status=422),
    C("złoto razy 3, mnożnik 1,1 zaokrągla w górę",
      setup=lambda c: {"x": (p := c.start()[0]), "a": c.artifact(10, wearer=p)},
      json={"fight_id": "f", "gold": 1, "xp": 0}, check=lambda c, r: ok(r.json()["gold"] == 4)),
    C("złoto razy 3", setup=lambda c: c.started(), json={"fight_id": "f", "gold": 7, "xp": 0},
      check=lambda c, r: ok((r.json()["gold"], c.player.gold) == (21, 1021))),
    C("dwie różne walki", setup=lambda c: {**c.started(), **c.do(game.apply_fight_rewards, c.player_id, "a", 1, 1)},
      json={"fight_id": "b", "gold": 1, "xp": 1}, check=lambda c, r: ok(c.stats().fights_won == 2)),
)  # fmt: skip

cases(
    "POST /game/expedition/mana-regen",
    C("drużyna bez magów", setup=lambda c: c.started(), check=lambda c, r: ok(r.json() == [])),
    C("70 -> 100", setup=lambda c: {"m": (m := c.start(1, class_id=MAGE)[0]),
                                     **c.do(game.change_character_stats, c.player_id, m, mana_delta=-30)},
      check=lambda c, r: ok(r.json() == [{"character_id": c.vars["m"], "mana": 100}])),
    C("71 -> 100 (limit)", setup=lambda c: {"m": (m := c.start(1, class_id=MAGE)[0]),
                                             **c.do(game.change_character_stats, c.player_id, m, mana_delta=-29)},
      check=lambda c, r: ok(r.json()[0]["mana"] == 100)),
    C("0 -> 30", setup=lambda c: {"m": (m := c.start(1, class_id=MAGE)[0]),
                                   **c.do(game.change_character_stats, c.player_id, m, mana_delta=-100)},
      check=lambda c, r: ok(r.json()[0]["mana"] == 30)),
    C("bez wyprawy", status=409, code=NO_EXPEDITION),
    C("mag poza drużyną bez regeneracji", setup=lambda c: {**c.started(), "m": c.char(class_id=MAGE, mana=10)},
      check=lambda c, r: ok(c.character(c.vars["m"]).mana == 10)),
    C("dwa pokoje: 0 -> 60",
      setup=lambda c: {"m": (m := c.start(1, class_id=MAGE)[0]),
                       **c.do(game.change_character_stats, c.player_id, m, mana_delta=-100),
                       **c.do(game.regenerate_mana, c.player_id)},
      check=lambda c, r: ok(r.json()[0]["mana"] == 60)),
)  # fmt: skip

cases(
    "POST /game/expedition/evacuate/{character_id}",
    C("zdrowie dokładnie 20", setup=lambda c: {"character_id": c.start(1, health=20)[0]},
      check=lambda c, r: ok(r.json()["list_type"] == "active")),
    C("zdrowie 21", setup=lambda c: {"character_id": c.start(1, health=21)[0]}, status=400, code=BAD_MOVE),
    C("psychika dokładnie 20", setup=lambda c: {"character_id": c.start(1, psyche=20)[0]}),
    C("postać spoza drużyny", setup=lambda c: {**c.started(), "character_id": c.char(health=5)},
      status=400, code=BAD_MOVE),
    C("pełna lista active", setup=lambda c: {"x": c.chars(16), "character_id": c.start(1, health=5)[0]},
      status=400, code="ListFullError"),
    C("bez wyprawy", setup=lambda c: {"character_id": c.char("expedition", health=5)},
      status=409, code=NO_EXPEDITION),
    C("postać innego gracza", setup=lambda c: {**c.started(), "character_id": c.char(player_id=c.other())},
      status=404, code="NotFoundError"),
    C("druga ewakuacja", setup=lambda c: {"character_id": (x := c.start(1, health=5)[0]),
                                         **c.do(game.evacuate_character, c.player_id, x)},
      status=400, code=BAD_MOVE),
    C("trafia na koniec active", setup=lambda c: {"x": c.chars(2), "character_id": c.start(1, health=5)[0]},
      check=lambda c, r: ok(r.json()["position"] == 3)),
)  # fmt: skip

cases(
    "POST /game/expedition/finish",
    C("porażka: bez artefaktów", setup=lambda c: c.started(), json={"success": False},
      check=lambda c, r: ok(r.json()["artifacts"] == [] and c.stats().expeditions_lost == 1)),
    C("sukces: 3 artefakty i 3 przedmioty", setup=lambda c: c.started(), json={"success": True},
      check=lambda c, r: ok(len(r.json()["artifacts"]) == 3 and len(r.json()["chest_items"]) == 3)),
    C("xp dokładnie 1000: awans i pełne zdrowie", setup=lambda c: {"x": c.start(1, xp=1000, health=30)[0]},
      json={"success": True},
      check=lambda c, r: ok((c.character(c.vars["x"]).level, c.character(c.vars["x"]).health) == (2, 100))),
    C("xp 999: bez awansu i bez leczenia", setup=lambda c: {"x": c.start(1, xp=999, health=30)[0]},
      json={"success": True},
      check=lambda c, r: ok((c.character(c.vars["x"]).level, c.character(c.vars["x"]).health) == (1, 30))),
    C("xp 2500: dwa awanse naraz", setup=lambda c: {"x": c.start(1, xp=2500)[0]}, json={"success": True},
      check=lambda c, r: ok((c.character(c.vars["x"]).level, c.character(c.vars["x"]).xp) == (3, 0))),
    C("drugie zakończenie", setup=lambda c: {**c.started(), **c.do(game.finish_expedition, c.player_id, True)},
      json={"success": True}, status=409, code=NO_EXPEDITION),
    C("awans gracza do 3 przy porażce", setup=lambda c: {**c.started(), **c.set(xp=25_000)},
      json={"success": False},
      check=lambda c, r: ok(c.player.level == 3 and len(r.json()["artifacts"]) == 1
                            and c.player.gold == 1000 + 1000 + 1500)),
    C("lecznica i psychiatryk",
      setup=lambda c: {**c.started(), "i": c.char("infirmary", health=1, psyche=1),
                       "p": c.char("psychiatric", health=1, psyche=1)},
      json={"success": False},
      check=lambda c, r: ok((c.character(c.vars["i"]).health, c.character(c.vars["i"]).psyche,
                             c.character(c.vars["p"]).health, c.character(c.vars["p"]).psyche)
                            == (100, 1, 1, 100))),
    C("karczma poziom 2: 5 nowych kandydatów", setup=lambda c: {**c.started(), **c.set(tavern_level=2)},
      json={"success": False}, check=lambda c, r: ok(len(r.json()["recruitment"]) == 5)),
    C("brak pola success", setup=lambda c: c.started(), json={}, status=422),
)  # fmt: skip


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_edge(case: Case, api: TestClient, session: Session) -> None:
    run_case(case, make_ctx(api, session))
