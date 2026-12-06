"""Przypadki graniczne endpointów administratora (/admin/game)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app import sqlmodule as game
from app.models import User
from app.sqlmodule import config
from app.sqlmodule.models import Player
from tests.api.routes.edge_support import (
    MAGE,
    MISSING,
    Case,
    Ctx,
    make_ctx,
    ok,
    run_case,
)

GVE = "GameValidationError"
NOT_FOUND = "NotFoundError"
FULL = "ListFullError"

CASES: list[Case] = []


def cases(endpoint: str, *rows: Case) -> None:
    for row in rows:
        row.endpoint = endpoint
        CASES.append(row)


def C(name: str, **kw: object) -> Case:  # noqa: N802
    return Case(endpoint="", name=name, **kw)  # type: ignore[arg-type]


def me(c: Ctx, **extra: object) -> dict[str, object]:
    """Parametr player_id = gracz z kontekstu (+ dodatkowe wartości)."""
    return {"player_id": c.player_id, **extra}


def codes(r: object) -> set[str]:
    return {i["code"] for i in r.json()["audit_issues"]}  # type: ignore[attr-defined]


def players_count(c: Ctx) -> int:
    return c.session.exec(select(func.count()).select_from(Player)).one()


# --- wgląd ---------------------------------------------------------------------------------------

cases(
    "GET /admin/game/players",
    C("szukanie po nicku", setup=lambda c: {"query": {"search": "Gracz", "limit": 200}},
      check=lambda c, r: ok(c.player_id in [p["player_id"] for p in r.json()])),
    C("szukanie po fragmencie e-maila", setup=lambda c: {"query": {"search": c.email[:10]}},
      check=lambda c, r: ok([p["player_id"] for p in r.json()] == [c.player_id])),
    C("bez rozróżniania wielkości liter", setup=lambda c: {"query": {"search": c.email[:10].upper()}},
      check=lambda c, r: ok([p["player_id"] for p in r.json()] == [c.player_id])),
    C("limit 1", setup=lambda c: {"o": c.other()}, query={"limit": 1}, check=lambda c, r: ok(len(r.json()) == 1)),
    C("limit 0", query={"limit": 0}, status=422),
    C("limit 201", query={"limit": 201}, status=422),
    C("limit 200 (maksimum)", query={"limit": 200}),
    C("offset za końcem listy", query={"offset": 1_000_000}, check=lambda c, r: ok(r.json() == [])),
    C("brak wyników", query={"search": "nie-ma-takiego-nicku-xyz"}, check=lambda c, r: ok(r.json() == [])),
    C("znacznik aktywnej wyprawy",
      setup=lambda c: {**c.started(), "query": {"search": c.email[:10]}},
      check=lambda c, r: ok(r.json()[0]["expedition_active"] is True)),
)  # fmt: skip

cases(
    "GET /admin/game/players/{player_id}",
    C("pełny zrzut", setup=me,
      check=lambda c, r: ok(set(r.json()["lists"]) == set(config.LIST_TYPES) and r.json()["audit"]["ok"])),
    C("zawiera user_id", setup=me, check=lambda c, r: ok(r.json()["player"]["user_id"])),
    C("nieistniejący gracz", params={"player_id": MISSING}, status=404, code=NOT_FOUND),
    C("z aktywną wyprawą", setup=lambda c: me(c, **c.started()),
      check=lambda c, r: ok(r.json()["expedition"]["level"] == 12)),
    C("bez wyprawy: expedition = null", setup=me, check=lambda c, r: ok(r.json()["expedition"] is None)),
    C("raport pokazuje problem", setup=lambda c: me(c, x=c.char(health=150)),
      check=lambda c, r: ok(not r.json()["audit"]["ok"])),
    C("cmentarz i artefakty", setup=lambda c: me(c, **c.kill(c.char()), a=c.artifact()),
      check=lambda c, r: ok(len(r.json()["cemetery"]) == 1 and len(r.json()["artifacts"]) == 1)),
)  # fmt: skip

cases(
    "DELETE /admin/game/players/{player_id}",
    C("bez confirm", setup=me, status=422, code=GVE, check=lambda c, r: ok(players_count(c) >= 1)),
    C("confirm=false", setup=lambda c: me(c, query={"confirm": False}), status=422, code=GVE),
    C("usuwa profil, konto zostaje", setup=lambda c: me(c, query={"confirm": True}),
      check=lambda c, r: ok(c.session.get(Player, c.player_id) is None
                            and c.session.exec(select(User).where(User.email == c.email)).first() is not None)),
    C("nieistniejący gracz", params={"player_id": MISSING}, query={"confirm": True}, status=404, code=NOT_FOUND),
    C("drugie usunięcie", setup=lambda c: me(c, query={"confirm": True},
                                             **c.do(game.admin_delete_player_profile, c.player_id, confirm=True)),
      status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: me(c, query={"confirm": True}, **c.started()),
      check=lambda c, r: ok(c.session.get(Player, c.player_id) is None)),
    C("gracz może utworzyć nowy profil",
      setup=lambda c: me(c, query={"confirm": True}),
      check=lambda c, r: ok(c.api.post("/api/v1/game/player", headers=c.headers,
                                       json={"nick": "Znowu", "avatar": 1}).status_code == 201)),
)  # fmt: skip

cases(
    "GET /admin/game/overview",
    C("liczby graczy i postaci",
      check=lambda c, r: ok(r.json()["players"] >= 1 and r.json()["characters_total"] >= 2)),
    C("wszystkie listy w podziale", check=lambda c, r: ok(set(r.json()["characters_by_list"]) == set(config.LIST_TYPES))),
    C("aktywna wyprawa się liczy", setup=lambda c: c.started(),
      check=lambda c, r: ok(r.json()["active_expeditions"] >= 1)),
    C("złoto w obiegu", setup=lambda c: c.gold(config.MAX_DB_INT),
      check=lambda c, r: ok(r.json()["gold_in_circulation"] >= config.MAX_DB_INT)),
    C("najwyższy poziom gracza", setup=lambda c: c.set(level=77),
      check=lambda c, r: ok(r.json()["max_player_level"] >= 77)),
    C("czas serwera w UTC", check=lambda c, r: ok(r.json()["server_time"].endswith(("Z", "+00:00")))),
    C("przedmioty i artefakty", setup=lambda c: {"i": c.item(), "a": c.artifact()},
      check=lambda c, r: ok(r.json()["items"] >= 1 and r.json()["artifacts"] >= 1)),
)  # fmt: skip


def ours(r: Any) -> list[dict[str, Any]]:
    """Wyprawy graczy z testu (Gracz i Obcy): w bazie mogą być też wyprawy
    prawdziwych graczy z gry lokalnej."""
    return [e for e in r.json() if e["nick"] in ("Gracz", "Obcy")]


cases(
    "GET /admin/game/expeditions",
    C("brak wypraw", check=lambda c, r: ok(c.player_id not in [e["player_id"] for e in ours(r)])),
    C("aktywna wyprawa z nickiem", setup=lambda c: c.started(),
      check=lambda c, r: ok([(e["player_id"], e["nick"]) for e in ours(r)] == [(c.player_id, "Gracz")])),
    C("świeży zapis: 0 minut", setup=lambda c: c.started(),
      check=lambda c, r: ok(ours(r)[0]["minutes_since_update"] == 0)),
    C("po zakończeniu znika", setup=lambda c: {**c.started(), **c.do(game.finish_expedition, c.player_id, False)},
      check=lambda c, r: ok(ours(r) == [])),
    C("poziom wyprawy", setup=lambda c: {"x": c.start(1, level=3, weapon_level=3, armor_level=3)},
      check=lambda c, r: ok(ours(r)[0]["level"] == 36)),
    C("kilku graczy", setup=lambda c: {**c.started(), "o": (o := c.other()),
                                       "x": c.char("expedition", player_id=o),
                                       **c.do(game.start_expedition, o)},
      check=lambda c, r: ok(len(ours(r)) == 2)),
    C("najdawniej zapisana na górze",
      setup=lambda c: {**c.started(), "o": (o := c.other()), "x": c.char("expedition", player_id=o),
                       **c.do(game.start_expedition, o), **c.do(game.save_expedition_state, o, "{}")},
      check=lambda c, r: ok(ours(r)[0]["player_id"] == c.player_id)),
)  # fmt: skip

cases(
    "GET /admin/game/players/{player_id}/audit",
    C("poprawne dane", setup=me, check=lambda c, r: ok(r.json()["ok"] and r.json()["issues"] == [])),
    C("zdrowie ponad 100", setup=lambda c: me(c, x=c.char(health=150)),
      check=lambda c, r: ok("HEALTH" in {i["code"] for i in r.json()["issues"]})),
    C("mana u nie-maga", setup=lambda c: me(c, x=c.char(mana=5)),
      check=lambda c, r: ok("MANA" in {i["code"] for i in r.json()["issues"]})),
    C("nieistniejący gracz", params={"player_id": MISSING}, status=404, code=NOT_FOUND),
    C("nierozliczony awans poza wyprawą", setup=lambda c: me(c, x=c.char(xp=1000)),
      check=lambda c, r: ok("XP_PENDING" in {i["code"] for i in r.json()["issues"]})),
    C("xp na wyprawie to nie błąd", setup=lambda c: me(c, x=c.start(1, xp=5000)),
      check=lambda c, r: ok(r.json()["ok"])),
    C("pojemność ponad limit", setup=lambda c: me(c, **c.set(infirmary_capacity=4)),
      check=lambda c, r: ok("BUILDING_LIMIT" in {i["code"] for i in r.json()["issues"]})),
)  # fmt: skip

cases(
    "GET /admin/game/audit",
    C("domyślnie bez poprawnych graczy", check=lambda c, r: ok(c.player_id not in [a["player_id"] for a in r.json()])),
    C("only_problems=false pokazuje wszystkich", query={"only_problems": False},
      check=lambda c, r: ok(c.player_id in [a["player_id"] for a in r.json()])),
    C("gracz z problemem", setup=lambda c: {"x": c.char(health=150)},
      check=lambda c, r: ok(c.player_id in [a["player_id"] for a in r.json()])),
    C("only_problems jako tekst", query={"only_problems": "może"}, status=422),
    C("raport ma kody problemów", setup=lambda c: {"x": c.char(psyche=0)},
      check=lambda c, r: ok("PSYCHE" in {i["code"] for a in r.json() for i in a["issues"]})),
    C("kilku graczy z problemami",
      setup=lambda c: {"x": c.char(health=150), "y": c.char(health=150, player_id=c.other())},
      check=lambda c, r: ok(len(r.json()) >= 2)),
    C("pusta lista, gdy wszystko poprawne", check=lambda c, r: ok(r.json() == [])),
)  # fmt: skip

# --- zasoby gracza --------------------------------------------------------------------------

cases(
    "POST /admin/game/players/{player_id}/gold",
    C("zmiana o 0", setup=me, json={"amount": 0}, check=lambda c, r: ok(r.json()["value"] == 1000)),
    C("dokładnie do 0", setup=me, json={"amount": -1000}, check=lambda c, r: ok(c.player.gold == 0)),
    C("poniżej 0", setup=me, json={"amount": -1001}, status=422, code=GVE,
      check=lambda c, r: ok(c.player.gold == 1000)),
    C("maksymalna zmiana", setup=me, json={"amount": 1_000_000}),
    C("ponad maksymalną zmianę", setup=me, json={"amount": 1_000_001}, status=422),
    C("nieistniejący gracz", params={"player_id": MISSING}, json={"amount": 1}, status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: me(c, **c.started()), json={"amount": 5},
      check=lambda c, r: ok(r.json()["expedition_active"] is True and c.player.gold == 1005)),
    C("dokładnie do granicy INTEGER", setup=lambda c: me(c, **c.gold(config.MAX_DB_INT - 5)),
      json={"amount": 5}, check=lambda c, r: ok(c.player.gold == config.MAX_DB_INT)),
    C("ponad granicę INTEGER", setup=lambda c: me(c, **c.gold(config.MAX_DB_INT - 5)),
      json={"amount": 6}, status=422, code=GVE),
)  # fmt: skip

cases(
    "PUT /admin/game/players/{player_id}/progress",
    C("poziom 1", setup=me, json={"level": 1}),
    C("poziom 0", setup=me, json={"level": 0}, status=422),
    C("xp ujemne", setup=me, json={"level": 2, "xp": -1}, status=422),
    C("poziom ponad INTEGER", setup=me, json={"level": config.MAX_DB_INT + 1}, status=422),
    C("bez nagród za poziomy", setup=me, json={"level": 9},
      check=lambda c, r: ok(c.player.gold == 1000 and c.artifacts() == [])),
    C("nieistniejący gracz", params={"player_id": MISSING}, json={"level": 2}, status=404, code=NOT_FOUND),
    C("nierozliczony awans w raporcie", setup=me, json={"level": 1, "xp": 10_000},
      check=lambda c, r: ok("XP_PENDING" in codes(r))),
    C("xp tuż przed awansem", setup=me, json={"level": 1, "xp": 9_999},
      check=lambda c, r: ok(r.json()["audit_issues"] == [])),
)  # fmt: skip

cases(
    "PUT /admin/game/players/{player_id}/buildings/{building}",
    C("karczma 3", setup=lambda c: me(c, building="tavern"), json={"level": 3},
      check=lambda c, r: ok(c.player.tavern_level == 3)),
    C("karczma 4", setup=lambda c: me(c, building="tavern"), json={"level": 4}, status=422, code=GVE),
    C("poziom 0", setup=lambda c: me(c, building="tavern"), json={"level": 0}, status=422),
    C("lecznica poniżej liczby pacjentów",
      setup=lambda c: me(c, building="infirmary", **c.set(infirmary_capacity=2), x=c.chars(2, "infirmary")),
      json={"level": 1}, status=422, code=GVE),
    C("lecznica równa liczbie pacjentów",
      setup=lambda c: me(c, building="infirmary", **c.set(infirmary_capacity=3), x=c.chars(2, "infirmary")),
      json={"level": 2}),
    C("psychiatryk 3", setup=lambda c: me(c, building="psychiatric"), json={"level": 3},
      check=lambda c, r: ok(c.player.psychiatric_capacity == 3)),
    C("nieistniejący gracz", params={"player_id": MISSING, "building": "tavern"}, json={"level": 1},
      status=404, code=NOT_FOUND),
    C("obniżenie karczmy nie usuwa kandydatów",
      setup=lambda c: me(c, building="tavern", **c.set(tavern_level=3)), json={"level": 1},
      check=lambda c, r: ok(len(c.candidates()) == 2 and "LIST_LIMIT" not in codes(r))),
)  # fmt: skip

cases(
    "POST /admin/game/players/{player_id}/artifacts",
    C("jeden", setup=me, json={"definition_id": 1}, check=lambda c, r: ok(len(c.artifacts()) == 1)),
    C("20 (maksimum)", setup=me, json={"definition_id": 1, "count": 20},
      check=lambda c, r: ok(len(c.artifacts()) == 20)),
    C("0 sztuk", setup=me, json={"definition_id": 1, "count": 0}, status=422),
    C("21 sztuk", setup=me, json={"definition_id": 1, "count": 21}, status=422),
    C("nieznany artefakt", setup=me, json={"definition_id": 99}, status=404, code=NOT_FOUND),
    C("definition_id 0", setup=me, json={"definition_id": 0}, status=422),
    C("nieistniejący gracz", params={"player_id": MISSING}, json={"definition_id": 1}, status=404, code=NOT_FOUND),
    C("ostatni artefakt katalogu (12)", setup=me, json={"definition_id": 12},
      check=lambda c, r: ok(c.artifacts()[0].definition_id == 12)),
)  # fmt: skip


CELLS = config.INVENTORY_WIDTH * config.INVENTORY_HEIGHT
# ile kwadratów 2x2 (przedmiot 9) mieści się w siatce
SQUARES = (config.INVENTORY_WIDTH // 2) * (config.INVENTORY_HEIGHT // 2)


def full_grid(c: Ctx) -> dict[str, object]:
    for y in range(config.INVENTORY_HEIGHT):
        for x in range(config.INVENTORY_WIDTH):
            c.item(1, x, y)
    return me(c)


cases(
    "POST /admin/game/players/{player_id}/items",
    C("pierwsze wolne miejsce (0, 0)", setup=me, json={"definition_id": 1},
      check=lambda c, r: ok([(i.x, i.y) for i in c.items()] == [(0, 0)])),
    C("kolejne obok", setup=lambda c: me(c, i=c.item(1, 0, 0)), json={"definition_id": 1},
      check=lambda c, r: ok((1, 0) in [(i.x, i.y) for i in c.items()])),
    C("20 sztuk", setup=me, json={"definition_id": 1, "count": 20}, check=lambda c, r: ok(len(c.items()) == 20)),
    C("pełna siatka: nic nie dodaje", setup=full_grid, json={"definition_id": 1}, status=400,
      code="InvalidPlacementError", check=lambda c, r: ok(len(c.items()) == CELLS)),
    C("mieści się tylko 1 z 2: wszystko albo nic",
      setup=lambda c: {**c.do(game.admin_grant_item, c.player_id, 9, SQUARES - 1), **me(c)},
      json={"definition_id": 9, "count": 2}, status=400, code="InvalidPlacementError",
      check=lambda c, r: ok(len(c.items()) == SQUARES - 1)),
    C("nieznany przedmiot", setup=me, json={"definition_id": 99}, status=404, code=NOT_FOUND),
    C("0 sztuk", setup=me, json={"definition_id": 1, "count": 0}, status=422),
    C("nieistniejący gracz", params={"player_id": MISSING}, json={"definition_id": 1}, status=404, code=NOT_FOUND),
)  # fmt: skip

cases(
    "DELETE /admin/game/artifacts/{artifact_id}",
    C("niezałożony", setup=lambda c: {"artifact_id": c.artifact()}, check=lambda c, r: ok(c.artifacts() == [])),
    C("założony: nosiciel go traci", setup=lambda c: {"artifact_id": c.artifact(wearer=(w := c.char())), "w": w},
      check=lambda c, r: ok(c.character(c.vars["w"]).artifact_id is None and c.artifacts() == [])),
    C("nieistniejący", params={"artifact_id": MISSING}, status=404, code=NOT_FOUND),
    C("drugie usunięcie", setup=lambda c: {"artifact_id": (a := c.artifact()), **c.do(game.admin_delete_artifact, a)},
      status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "artifact_id": c.artifact()},
      check=lambda c, r: ok(r.json()["expedition_active"] is True)),
    C("artefakt innego gracza też", setup=lambda c: {"artifact_id": c.artifact(player_id=c.other())}),
    C("pozostałe zostają", setup=lambda c: {"artifact_id": c.artifact(), "b": c.artifact()},
      check=lambda c, r: ok([a.id for a in c.artifacts()] == [c.vars["b"]])),
)  # fmt: skip

cases(
    "DELETE /admin/game/players/{player_id}/inventory",
    C("pusty ekwipunek", setup=me, check=lambda c, r: ok(r.json()["value"] == 0)),
    C("trzy przedmioty", setup=lambda c: me(c, a=c.item(1, 0, 0), b=c.item(1, 1, 0), d=c.item(1, 2, 0)),
      check=lambda c, r: ok(r.json()["value"] == 3 and c.items() == [])),
    C("nieistniejący gracz", params={"player_id": MISSING}, status=404, code=NOT_FOUND),
    C("przedmioty innego gracza zostają", setup=lambda c: me(c, o=(o := c.other()), i=c.item(player_id=o)),
      check=lambda c, r: ok(len(c.items(c.vars["o"])) == 1)),
    C("pełna siatka", setup=full_grid, check=lambda c, r: ok(r.json()["value"] == CELLS)),
    C("podczas wyprawy", setup=lambda c: me(c, **c.started(), i=c.item())),
    C("po wyczyszczeniu można dodać", setup=lambda c: me(c, i=c.item(9, 0, 0)),
      check=lambda c, r: ok(c.item(9, 0, 0) > 0)),
)  # fmt: skip

# --- postacie --------------------------------------------------------------------------------

cases(
    "POST /admin/game/players/{player_id}/characters",
    C("z imieniem", setup=me, json={"list_type": "active", "name": "Merlin"},
      check=lambda c, r: ok(c.character(r.json()["value"]).name == "Merlin")),
    C("imię zajęte", setup=lambda c: me(c, x=c.named("Merlin")), json={"list_type": "active", "name": "Merlin"},
      status=409, code="AlreadyExistsError"),
    C("nieznana klasa", setup=me, json={"list_type": "active", "class_id": 99}, status=404, code=NOT_FOUND),
    C("mag ma manę", setup=me, json={"list_type": "active", "class_id": MAGE},
      check=lambda c, r: ok(c.character(r.json()["value"]).mana == 100)),
    C("na wyprawę: pierwsze wolne miejsce", setup=lambda c: me(c, x=c.char("expedition")),
      json={"list_type": "expedition"}, check=lambda c, r: ok(c.entry(r.json()["value"]) == ("expedition", 2))),
    C("karczma pełna", setup=me, json={"list_type": "recruitment"}, status=400, code=FULL),
    C("imię 33 znaki", setup=me, json={"list_type": "active", "name": "x" * 33}, status=422, code=GVE),
    C("imię zmarłej postaci wolno", setup=lambda c: me(c, **c.kill(c.named("Bob"))),
      json={"list_type": "active", "name": "Bob"}),
    C("imię obcięte ze spacji", setup=me, json={"list_type": "active", "name": "  Ala  "},
      check=lambda c, r: ok(c.character(r.json()["value"]).name == "Ala")),
)  # fmt: skip

cases(
    "PATCH /admin/game/characters/{character_id}",
    C("pusta treść: bez zmian", setup=lambda c: {"character_id": c.char(health=40)}, json={},
      check=lambda c, r: ok(c.character(c.vars["character_id"]).health == 40)),
    C("zdrowie 100", setup=lambda c: {"character_id": c.char(health=40)}, json={"health": 100}),
    C("zdrowie 101", setup=lambda c: {"character_id": c.char()}, json={"health": 101}, status=422),
    C("zdrowie 1: bez śmierci", setup=lambda c: {"character_id": c.char()}, json={"health": 1},
      check=lambda c, r: ok(c.character(c.vars["character_id"]).health == 1)),
    C("zdrowie 0", setup=lambda c: {"character_id": c.char()}, json={"health": 0}, status=422),
    C("mana u nie-maga", setup=lambda c: {"character_id": c.char()}, json={"mana": 5}, status=422, code=GVE),
    C("poziom ponad INTEGER", setup=lambda c: {"character_id": c.char()},
      json={"level": config.MAX_DB_INT + 1}, status=422),
    C("broń 4", setup=lambda c: {"character_id": c.char()}, json={"weapon_level": 4}, status=422),
    C("nieistniejąca postać", params={"character_id": MISSING}, json={"health": 5}, status=404, code=NOT_FOUND),
    C("kilka pól naraz", setup=lambda c: {"character_id": c.char(class_id=MAGE)},
      json={"level": 5, "mana": 0, "armor_level": 3},
      check=lambda c, r: ok((lambda x: (x.level, x.mana, x.armor_level))(c.character(c.vars["character_id"]))
                            == (5, 0, 3))),
)  # fmt: skip

cases(
    "POST /admin/game/characters/{character_id}/heal",
    C("pełne leczenie", setup=lambda c: {"character_id": c.char(health=1, psyche=1)},
      check=lambda c, r: ok((lambda x: (x.health, x.psyche))(c.character(c.vars["character_id"])) == (100, 100))),
    C("mag odzyskuje manę", setup=lambda c: {"character_id": c.char(class_id=MAGE, mana=0)},
      check=lambda c, r: ok(c.character(c.vars["character_id"]).mana == 100)),
    C("nie-mag dalej bez many", setup=lambda c: {"character_id": c.char(health=1)},
      check=lambda c, r: ok(c.character(c.vars["character_id"]).mana is None)),
    C("nieistniejąca postać", params={"character_id": MISSING}, status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: {"character_id": c.start(1, health=5)[0]},
      check=lambda c, r: ok(c.character(c.vars["character_id"]).health == 100)),
    C("darmowe", setup=lambda c: {"character_id": c.char(health=1)}, check=lambda c, r: ok(c.player.gold == 1000)),
    C("zdrowa postać: bez błędu", setup=lambda c: {"character_id": c.char()}),
)  # fmt: skip

cases(
    "POST /admin/game/characters/{character_id}/move",
    C("z karczmy na wyprawę", setup=lambda c: {"character_id": c.candidates()[0]},
      json={"target_list": "expedition"}, check=lambda c, r: ok(c.entry(c.vars["character_id"]) == ("expedition", 1))),
    C("miejsce 4", setup=lambda c: {"character_id": c.char()}, json={"target_list": "expedition", "position": 4},
      check=lambda c, r: ok(c.entry(c.vars["character_id"]) == ("expedition", 4))),
    C("miejsce 5 na wyprawie", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "expedition", "position": 5}, status=422, code=GVE),
    C("pełna lecznica", setup=lambda c: {"x": c.char("infirmary"), "character_id": c.char()},
      json={"target_list": "infirmary"}, status=400, code=FULL),
    C("z active do karczmy", setup=lambda c: {**c.set(tavern_level=2), "character_id": c.char()},
      json={"target_list": "recruitment"}, check=lambda c, r: ok(c.entry(c.vars["character_id"]) == ("recruitment", 3))),
    C("nieistniejąca postać", params={"character_id": MISSING}, json={"target_list": "active"},
      status=404, code=NOT_FOUND),
    C("podczas wyprawy wolno", setup=lambda c: {"character_id": c.start()[0]}, json={"target_list": "active"},
      check=lambda c, r: ok(r.json()["expedition_active"] is True)),
)  # fmt: skip

cases(
    "POST /admin/game/characters/{character_id}/kill",
    C("grób i licznik", setup=lambda c: {"character_id": (x := c.char()), "name": c.name_of(x)},
      check=lambda c, r: ok(game.get_cemetery(c.session, c.player_id) == [c.vars["name"]]
                            and c.stats().characters_lost == 1)),
    C("artefakt przepada", setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(wearer=x)},
      check=lambda c, r: ok(c.artifacts() == [])),
    C("nieistniejąca postać", params={"character_id": MISSING}, status=404, code=NOT_FOUND),
    C("druga śmierć", setup=lambda c: {"character_id": (x := c.char()), **c.do(game.admin_kill_character, x)},
      status=404, code=NOT_FOUND),
    C("kandydat z karczmy też trafia na cmentarz", setup=lambda c: {"character_id": c.candidates()[0]},
      check=lambda c, r: ok(len(game.get_cemetery(c.session, c.player_id)) == 1)),
    C("członek drużyny podczas wyprawy", setup=lambda c: {"character_id": c.start()[0]},
      check=lambda c, r: ok(c.character(c.vars["character_id"]) is None)),
    C("miejsce na liście się zwalnia", setup=lambda c: {"character_id": c.char("infirmary")},
      check=lambda c, r: ok(c.entry(c.char("infirmary")) == ("infirmary", 1))),
)  # fmt: skip

cases(
    "DELETE /admin/game/characters/{character_id}",
    C("bez grobu", setup=lambda c: {"character_id": c.char()},
      check=lambda c, r: ok(game.get_cemetery(c.session, c.player_id) == [] and c.stats().characters_lost == 0)),
    C("artefakt zostaje zdjęty", setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(wearer=x)},
      check=lambda c, r: ok(len(c.artifacts()) == 1)),
    C("nieistniejąca postać", params={"character_id": MISSING}, status=404, code=NOT_FOUND),
    C("drugie usunięcie", setup=lambda c: {"character_id": (x := c.char()), **c.do(game.admin_delete_character, x)},
      status=404, code=NOT_FOUND),
    C("kandydat z karczmy", setup=lambda c: {"character_id": c.candidates()[0]},
      check=lambda c, r: ok(len(c.candidates()) == 1)),
    C("podczas wyprawy", setup=lambda c: {"character_id": c.start()[0]}),
    C("imię znów wolne", setup=lambda c: {"character_id": c.named("Zoe")},
      check=lambda c, r: ok(c.named("Zoe") > 0)),
)  # fmt: skip

cases(
    "POST /admin/game/players/{player_id}/recruitment/refresh",
    C("darmowe", setup=me, check=lambda c, r: ok(c.player.gold == 1000 and len(r.json()["value"]) == 2)),
    C("liczba według karczmy", setup=lambda c: me(c, **c.set(tavern_level=3)),
      check=lambda c, r: ok(len(r.json()["value"]) == 8)),
    C("nieistniejący gracz", params={"player_id": MISSING}, status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: me(c, **c.started()), check=lambda c, r: ok(len(c.candidates()) == 2)),
    C("starzy kandydaci znikają", setup=lambda c: me(c, old=c.candidates()),
      check=lambda c, r: ok(not set(c.vars["old"]) & set(r.json()["value"]))),
    C("bez grobów", setup=me, check=lambda c, r: ok(game.get_cemetery(c.session, c.player_id) == [])),
    C("pusta karczma też działa", setup=lambda c: me(c, **c.do(game.admin_delete_character, c.candidates()[0]),
                                                      **c.do(game.admin_delete_character, c.candidates()[0])),
      check=lambda c, r: ok(len(c.candidates()) == 2)),
)  # fmt: skip

# --- wyprawa, reset, dane stałe ---------------------------------------------------------------

cases(
    "POST /admin/game/players/{player_id}/expedition/close",
    C("discard: bez statystyk", setup=lambda c: me(c, **c.started()), json={"mode": "discard"},
      check=lambda c, r: ok(c.stats().expeditions_lost == 0 and not r.json()["expedition_active"])),
    C("failure: normalna porażka", setup=lambda c: me(c, **c.started()), json={"mode": "failure"},
      check=lambda c, r: ok(c.stats().expeditions_lost == 1)),
    C("bez wyprawy", setup=me, json={"mode": "failure"}, status=409, code="NoActiveExpeditionError"),
    C("tryb success niedozwolony", setup=lambda c: me(c, **c.started()), json={"mode": "success"}, status=422),
    C("failure daje nagrody za poziom gracza", setup=lambda c: me(c, **c.started(), **c.set(xp=10_000)),
      json={"mode": "failure"}, check=lambda c, r: ok(c.player.level == 2 and c.player.gold == 2000)),
    C("discard nie awansuje", setup=lambda c: me(c, x=c.start(1, xp=5000)[0]), json={"mode": "discard"},
      check=lambda c, r: ok(c.character(c.vars["x"]).level == 1)),
    C("nieistniejący gracz", params={"player_id": MISSING}, json={"mode": "discard"}, status=404, code=NOT_FOUND),
)  # fmt: skip

cases(
    "POST /admin/game/players/{player_id}/reset",
    C("confirm false", setup=me, json={"confirm": False}, status=422, code=GVE),
    C("przywraca stan początkowy",
      setup=lambda c: me(c, x=c.char(), a=c.artifact(), i=c.item(), **c.set(level=9, gold=5, tavern_level=3)),
      json={"confirm": True},
      check=lambda c, r: ok((c.player.level, c.player.gold, c.player.tavern_level) == (1, 1000, 1)
                            and c.artifacts() == [] and c.items() == [] and len(c.candidates()) == 2)),
    C("kasuje wyprawę", setup=lambda c: me(c, **c.started()), json={"confirm": True},
      check=lambda c, r: ok(r.json()["expedition_active"] is False)),
    C("nieistniejący gracz", params={"player_id": MISSING}, json={"confirm": True}, status=404, code=NOT_FOUND),
    C("nick i awatar zostają", setup=lambda c: me(c, **c.set(nick="Stały", avatar=7)), json={"confirm": True},
      check=lambda c, r: ok((c.player.nick, c.player.avatar) == ("Stały", 7))),
    C("statystyki od zera", setup=lambda c: me(c, **c.kill(c.char())), json={"confirm": True},
      check=lambda c, r: ok(c.stats().characters_lost == 0
                            and game.get_cemetery(c.session, c.player_id) == [])),
    C("confirm jako tekst", setup=me, json={"confirm": "tak"}, status=422),
)  # fmt: skip

cases(
    "POST /admin/game/reset-all",
    C("zła fraza", json={"confirm_phrase": "tak"}, status=422, code=GVE,
      check=lambda c, r: ok(players_count(c) >= 1)),
    C("małe litery", json={"confirm_phrase": "reset all"}, status=422, code=GVE),
    C("spacja na końcu", json={"confirm_phrase": "RESET ALL "}, status=422, code=GVE),
    C("pusta fraza", json={"confirm_phrase": ""}, status=422, code=GVE),
    C("poprawna fraza", json={"confirm_phrase": "RESET ALL"},
      check=lambda c, r: ok(players_count(c) == 0 and r.json()["value"]["player"] >= 1)),
    C("konta zostają", json={"confirm_phrase": "RESET ALL"},
      check=lambda c, r: ok(c.session.exec(select(User).where(User.email == c.email)).first() is not None)),
    C("dane stałe zostają", json={"confirm_phrase": "RESET ALL"},
      check=lambda c, r: ok(len(c.api.get("/api/v1/game/catalog/classes", headers=c.admin()).json()) == 6)),
)  # fmt: skip

cases(
    "POST /admin/game/static-data/reseed",
    C("liczby wierszy", check=lambda c, r: ok(r.json()["value"] == {
        "character_class": 6, "skill": 36, "artifact_definition": 12, "item_definition": 11})),
    C("drugi raz to samo", setup=lambda c: c.do(game.admin_reseed_static_data),
      check=lambda c, r: ok(r.json()["value"]["skill"] == 36)),
    C("dane graczy nietknięte", setup=lambda c: {"x": c.char(), "a": c.artifact()},
      check=lambda c, r: ok(c.character(c.vars["x"]) is not None and len(c.artifacts()) == 1)),
    C("podczas wyprawy gracza", setup=lambda c: c.started()),
    C("bez treści żądania", json=None),
    C("audit bez problemów", check=lambda c, r: ok(r.json()["audit_issues"] == [])),
    C("komunikat", check=lambda c, r: ok(r.json()["message"])),
)  # fmt: skip


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_edge(case: Case, api: TestClient, session: Session) -> None:
    run_case(case, make_ctx(api, session))
