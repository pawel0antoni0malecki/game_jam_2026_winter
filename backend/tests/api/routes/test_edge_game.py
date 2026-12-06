"""Przypadki graniczne endpointów gracza (/game): profil, katalog, ranking,
listy, postacie, miasto, artefakty i ekwipunek.

Każdy wiersz tabeli to jeden test (patrz edge_support.py). Wspólne przypadki
(token, brak profilu, złe id, zła treść) są w test_edge_auth.py.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import sqlmodule as game
from app.sqlmodule import config, static_data
from app.sqlmodule import helpers as h
from app.sqlmodule.rules import parse_effects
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
NO_GOLD = "InsufficientGoldError"
FULL = "ListFullError"
BAD_MOVE = "InvalidMoveError"
IN_EXPEDITION = "ExpeditionActiveError"
BAD_PLACE = "InvalidPlacementError"
TANK_CLASS = static_data.get_class(1)

CASES: list[Case] = []


def cases(endpoint: str, *rows: Case) -> None:
    for row in rows:
        row.endpoint = endpoint
        CASES.append(row)


def C(name: str, **kw: object) -> Case:  # noqa: N802 (krótki konstruktor wiersza)
    return Case(endpoint="", name=name, **kw)  # type: ignore[arg-type]


def js(r: object) -> object:
    return r.json()  # type: ignore[attr-defined]


# --- profil -------------------------------------------------------------------------------


def active_heroes(c: Ctx) -> list[Any]:
    c.session.expire_all()
    return h.characters_on_list(c.session, c.player_id, "active")


def lost_party(c: Ctx) -> dict[str, Any]:
    """Ostatni bohater gracza ginie: nowi bohaterowie i powiadomienie."""
    c.kill(c.char())
    notices = game.get_notices(c.session, c.player_id)
    assert notices and notices[-1].id is not None
    return {"notice_id": notices[-1].id}


def lost_twice(c: Ctx) -> dict[str, Any]:
    lost_party(c)
    for hero in active_heroes(c):
        c.kill(hero.id or 0)
    return {}


def one_of_two_dies(c: Ctx) -> dict[str, Any]:
    keep = c.char()
    c.kill(c.char())
    return {"keep": keep}


def dismissed_one_of_two(c: Ctx) -> dict[str, Any]:
    lost_twice(c)
    first = game.get_notices(c.session, c.player_id)[0].id or 0
    game.dismiss_notice(c.session, c.player_id, first)
    return {}


def dismissed(c: Ctx) -> dict[str, Any]:
    p = lost_party(c)
    game.dismiss_notice(c.session, c.player_id, p["notice_id"])
    return p


def other_notice(c: Ctx) -> dict[str, Any]:
    """Powiadomienie innego gracza (jego ostatni bohater ginie)."""
    other = c.other()
    for list_type in config.HERO_LISTS:  # bohaterowie startowi też giną
        for hero in h.characters_on_list(c.session, other, list_type):
            h.kill_character(c.session, hero)
    c.session.commit()
    notice = game.get_notices(c.session, other)[0]
    return {"notice_id": notice.id, "o": other}


cases(
    "POST /game/player",
    C("nick dokładnie 32 znaki", user="fresh", json={"nick": "a" * 32, "avatar": 1}, status=201,
      check=lambda c, r: ok(r.json()["nick"] == "a" * 32)),
    C("nick 33 znaki", user="fresh", json={"nick": "a" * 33, "avatar": 1}, status=422, code=GVE),
    C("nick 32 znaki otoczony spacjami", user="fresh",
      json={"nick": "  " + "b" * 32 + "  ", "avatar": 1}, status=201,
      check=lambda c, r: ok(r.json()["nick"] == "b" * 32)),
    C("nick z samych spacji", user="fresh", json={"nick": "   ", "avatar": 1}, status=422, code=GVE),
    C("pusty nick", user="fresh", json={"nick": "", "avatar": 1}, status=422, code=GVE),
    C("avatar 1 (minimum)", user="fresh", json={"nick": "X", "avatar": 1}, status=201),
    C("avatar 10 (maksimum)", user="fresh", json={"nick": "X", "avatar": 10}, status=201),
    C("avatar 0", user="fresh", json={"nick": "X", "avatar": 0}, status=422),
    C("avatar 11", user="fresh", json={"nick": "X", "avatar": 11}, status=422),
    C("polskie znaki w nicku", user="fresh", json={"nick": "Zażółć Gęślą", "avatar": 2}, status=201,
      check=lambda c, r: ok(r.json()["nick"] == "Zażółć Gęślą")),
    C("drugi profil tego samego konta", user="fresh", setup=lambda c: c.fresh_profile(),
      json={"nick": "Drugi", "avatar": 1}, status=409, code="AlreadyExistsError"),
    C("nowy profil: 1000 złota i 2 kandydatów", user="fresh", json={"nick": "X", "avatar": 1},
      status=201,
      check=lambda c, r: ok(r.json()["gold"] == 1000 and len(c.candidates(r.json()["id"])) == 2)),
)  # fmt: skip

cases(
    "GET /game/player",
    C("wartości startowe", check=lambda c, r: ok(
        {k: r.json()[k] for k in ("level", "xp", "gold", "tavern_level", "infirmary_capacity",
                                  "psychiatric_capacity")}
        == {"level": 1, "xp": 0, "gold": 1000, "tavern_level": 1, "infirmary_capacity": 1,
            "psychiatric_capacity": 1})),
    C("odpowiedź bez user_id", check=lambda c, r: ok("user_id" not in r.json())),
    C("złoto 0", setup=lambda c: c.gold(0), check=lambda c, r: ok(r.json()["gold"] == 0)),
    C("złoto na granicy INTEGER", setup=lambda c: c.gold(config.MAX_DB_INT),
      check=lambda c, r: ok(r.json()["gold"] == config.MAX_DB_INT)),
    C("profil usunięty przez administratora", status=404,
      setup=lambda c: c.do(game.admin_delete_player_profile, c.player_id, confirm=True)),
    C("budynki po rozbudowie", setup=lambda c: c.set(infirmary_capacity=3, tavern_level=3),
      check=lambda c, r: ok((r.json()["infirmary_capacity"], r.json()["tavern_level"]) == (3, 3))),
    C("id gracza z tokena", check=lambda c, r: ok(r.json()["id"] == c.player_id)),
)  # fmt: skip

cases(
    "PATCH /game/player/nick",
    C("nick 32 znaki", json={"nick": "n" * 32}, check=lambda c, r: ok(c.player.nick == "n" * 32)),
    C("nick 33 znaki", json={"nick": "n" * 33}, status=422, code=GVE,
      check=lambda c, r: ok(c.player.nick == "Gracz")),
    C("spacje są obcinane", json={"nick": "  Nowy  "}, check=lambda c, r: ok(r.json()["nick"] == "Nowy")),
    C("same spacje", json={"nick": "    "}, status=422, code=GVE),
    C("pusty nick", json={"nick": ""}, status=422, code=GVE),
    C("nick taki jak innego gracza", setup=lambda c: {"o": c.other()}, json={"nick": "Obcy"}),
    C("brak pola nick", json={"name": "X"}, status=422),
    C("bardzo długi tekst odrzuca schemat", json={"nick": "x" * 1000}, status=422),
    C("polskie znaki", json={"nick": "Łucja"}, check=lambda c, r: ok(r.json()["nick"] == "Łucja")),
)  # fmt: skip

cases(
    "GET /game/player/stats",
    C("nowy gracz: same zera", check=lambda c, r: ok(set(r.json().values()) == {0})),
    C("śmierć postaci", setup=lambda c: c.kill(c.char()),
      check=lambda c, r: ok(r.json()["characters_lost"] == 1)),
    C("wygrana walka", setup=lambda c: {**c.started(), **c.do(
        game.apply_fight_rewards, c.player_id, "f1", 30, 10)},
      check=lambda c, r: ok((r.json()["fights_won"], r.json()["total_gold_earned"]) == (1, 90))),
    C("wygrana wyprawa", setup=lambda c: {**c.started(), **c.do(
        game.finish_expedition, c.player_id, True)},
      check=lambda c, r: ok((r.json()["expeditions_won"], r.json()["best_expedition_level"]) == (1, 12))),
    C("przegrana wyprawa", setup=lambda c: {**c.started(), **c.do(
        game.finish_expedition, c.player_id, False)},
      check=lambda c, r: ok((r.json()["expeditions_lost"], r.json()["best_expedition_level"]) == (1, 0))),
    C("śmierć postaci innego gracza się nie liczy",
      setup=lambda c: c.do(game.change_character_stats, (o := c.other()), c.char(player_id=o),
                           health_delta=-1000),
      check=lambda c, r: ok(r.json()["characters_lost"] == 0)),
    C("nagroda 0 złota liczy walkę", setup=lambda c: {**c.started(), **c.do(
        game.apply_fight_rewards, c.player_id, "f1", 0, 0)},
      check=lambda c, r: ok((r.json()["fights_won"], r.json()["total_gold_earned"]) == (1, 0))),
)  # fmt: skip

cases(
    "GET /game/leaderboard",
    C("limit 1", query={"limit": 1}, setup=lambda c: {"o": c.other()},
      check=lambda c, r: ok(len(r.json()) == 1)),
    C("limit 100 (maksimum)", query={"limit": 100}),
    C("limit 101", query={"limit": 101}, status=422),
    C("limit 0", query={"limit": 0}, status=422),
    C("nieznane sortowanie", query={"order_by": "gold"}, status=422),
    # gracz testowy z najlepszymi wynikami, żeby trafił do pierwszej setki
    # niezależnie od tego, ilu graczy jest już w bazie
    *[C(f"sortowanie {o}", query={"order_by": o, "limit": 100},
        setup=lambda c: {**c.do(h.record_stats, c.player_id, best_expedition_level=10**6,
                                expeditions_won=10**6, total_gold_earned=10**9, characters_lost=10**6),
                         **c.set(level=10**4)},
        check=lambda c, r: ok(any(e["player_id"] == c.player_id for e in r.json())))
      for o in ("best_expedition_level", "expeditions_won", "total_gold_earned",
                "characters_lost", "level")],
    C("najlepszy wynik pierwszy", query={"limit": 100},
      setup=lambda c: {"o": c.other(), **c.do(h.record_stats, c.player_id, best_expedition_level=99)},
      check=lambda c, r: ok(r.json()[0]["player_id"] == c.player_id)),
    C("remis: wyższy poziom gracza wyżej", query={"limit": 100},
      # obaj z najlepszym wynikiem wypraw (ponad prawdziwych graczy w bazie)
      setup=lambda c: {"o": (o := c.other()), **c.set(level=50),
                       **c.do(h.record_stats, c.player_id, best_expedition_level=999),
                       **c.do(h.record_stats, o, best_expedition_level=999)},
      check=lambda c, r: ok(r.json()[0]["player_id"] == c.player_id)),
    C("wpis zawiera statystyki i nie zawiera user_id", query={"limit": 100},
      check=lambda c, r: ok("stats" in r.json()[0] and "user_id" not in r.json()[0])),
)  # fmt: skip

# --- katalog ---------------------------------------------------------------------------------

cases(
    "GET /game/catalog/classes",
    C("6 klas o id 1-6", check=lambda c, r: ok([k["id"] for k in r.json()] == [1, 2, 3, 4, 5, 6])),
    C("Mag ma id 4", check=lambda c, r: ok(r.json()[3]["name"] == config.MAGE_CLASS_NAME)),
    C("obrona do 75, celność do 100",
      check=lambda c, r: ok(all(k["defense"] <= 75 and k["accuracy"] <= 100 for k in r.json()))),
    C("nazwy unikalne", check=lambda c, r: ok(len({k["name"] for k in r.json()}) == 6)),
    C("statystyki dodatnie",
      check=lambda c, r: ok(all(k[s] > 0 for k in r.json() for s in ("attack", "speed")))),
    C("zgodne z plikiem danych",
      check=lambda c, r: ok(r.json() == [vars(k) for k in static_data.get_classes()])),
    C("administrator bez profilu gry", user="admin", check=lambda c, r: ok(len(r.json()) == 6)),
)  # fmt: skip

cases(
    "GET /game/catalog/skills",
    C("bez filtra: 36", check=lambda c, r: ok(len(r.json()) == 36)),
    C("klasa 1: 6 umiejętności tej klasy", query={"class_id": 1},
      check=lambda c, r: ok(len(r.json()) == 6 and {s["class_id"] for s in r.json()} == {1})),
    C("klasa 6 (ostatnia)", query={"class_id": 6}, check=lambda c, r: ok(len(r.json()) == 6)),
    C("klasa 0", query={"class_id": 0}, status=404, code=NOT_FOUND),
    C("klasa 7", query={"class_id": 7}, status=404, code=NOT_FOUND),
    C("klasa jako tekst", query={"class_id": "Mag"}, status=422),
    C("id umiejętności unikalne", check=lambda c, r: ok(len({s["id"] for s in r.json()}) == 36)),
    C("cele z dozwolonej listy",
      check=lambda c, r: ok({s["target"] for s in r.json()} <= set(config.SKILL_TARGETS))),
)  # fmt: skip

cases(
    "GET /game/catalog/artifacts",
    C("12 artefaktów", check=lambda c, r: ok(len(r.json()) == 12)),
    C("id 1-12", check=lambda c, r: ok([a["id"] for a in r.json()] == list(range(1, 13)))),
    C("efekty da się odczytać",
      check=lambda c, r: ok(all(parse_effects(a["effects"]) for a in r.json()))),
    C("nazwy unikalne", check=lambda c, r: ok(len({a["name"] for a in r.json()}) == 12)),
    C("opisy niepuste", check=lambda c, r: ok(all(a["description"].strip() for a in r.json()))),
    C("zgodne z plikiem danych",
      check=lambda c, r: ok(r.json() == [vars(a) for a in static_data.get_artifact_definitions()])),
    C("jest artefakt osłony (min_health)",
      check=lambda c, r: ok(any("min_health" in parse_effects(a["effects"]) for a in r.json()))),
)  # fmt: skip

cases(
    "GET /game/catalog/enemies",
    C("10 zwykłych i 5 bossów", check=lambda c, r: ok(
        (sum(not e["is_boss"] for e in r.json()), sum(e["is_boss"] for e in r.json())) == (10, 5))),
    C("każdy poziom 1-5 ma 2 zwykłych i bossa", check=lambda c, r: ok(all(
        sorted(e["is_boss"] for e in r.json() if e["level"] == lvl) == [False, False, True]
        for lvl in range(1, 6)))),
    C("umiejętności: zwykły 1, boss 3", check=lambda c, r: ok(all(
        len(e["skills"]) == (3 if e["is_boss"] else 1) for e in r.json()))),
    C("boss zajmuje 2 pola", check=lambda c, r: ok(all(
        e["slots"] == (2 if e["is_boss"] else 1) for e in r.json()))),
    C("poziomy katalogowe 1-5 po kolei", check=lambda c, r: ok(
        [e["level"] for e in r.json()] == sorted(e["level"] for e in r.json()))),
    C("cele umiejętności z dozwolonych", check=lambda c, r: ok(all(
        s["target"] in ("enemy", "enemies", "self", "enemies_allies")
        for e in r.json() for s in e["skills"]))),
    C("złoto: min nie większe niż max", check=lambda c, r: ok(all(
        0 < e["gold_min"] <= e["gold_max"] for e in r.json()))),
    C("pierwszy: Szkielet Wartownik z Ciosem", check=lambda c, r: ok(
        (r.json()[0]["name"], r.json()[0]["skills"][0]["name"])
        == ("Szkielet Wartownik", "Cios Zardzewiałym Mieczem"))),
)  # fmt: skip

cases(
    "GET /game/catalog/items",
    C("11 przedmiotów", check=lambda c, r: ok(len(r.json()) == 11)),
    C("przedmiot 1 zajmuje 1 komórkę", check=lambda c, r: ok(r.json()[0]["shape"] == [[0, 0]])),
    C("kształty mieszczą się w siatce", check=lambda c, r: ok(all(
        0 <= x < config.INVENTORY_WIDTH and 0 <= y < config.INVENTORY_HEIGHT
        for i in r.json() for x, y in i["shape"]))),
    C("kształt jako lista par", check=lambda c, r: ok(all(
        len(cell) == 2 for i in r.json() for cell in i["shape"]))),
    C("id 1-11", check=lambda c, r: ok([i["id"] for i in r.json()] == list(range(1, 12)))),
    C("nazwy zgodne z plikiem danych",
      check=lambda c, r: ok([i["name"] for i in r.json()]
                            == [i.name for i in static_data.get_item_definitions()])),
    C("przedmioty bojowe 6, 7, 8", check=lambda c, r: ok(
        [i["id"] for i in r.json() if parse_effects(i["effect"]).get("in_combat") == 1.0] == [6, 7, 8])),
)  # fmt: skip

cases(
    "GET /game/catalog/prices",
    C("leczenie zdrowia: 500 za całość", check=lambda c, r: ok(r.json()["heal_health_cost"] == 500)),
    C("leczenie psychiki: 800 za całość", check=lambda c, r: ok(r.json()["heal_psyche_cost"] == 800)),
    C("werbunek: 1000 złota", check=lambda c, r: ok(r.json()["recruitment_cost"] == 1000)),
    C("miejsca w karczmie: 2, 5, 8", check=lambda c, r: ok(r.json()["tavern_limits"] == [2, 5, 8])),
    C("kuźnia: koszty i premie", check=lambda c, r: ok(
        (r.json()["gear_upgrade_costs"], r.json()["max_gear_level"],
         r.json()["weapon_damage_bonus_per_level"], r.json()["armor_defense_bonus_per_level"])
        == ([2500, 4000], 3, 0.15, 5))),
    C("miejsca w lecznicy: 7500, potem 15000",
      check=lambda c, r: ok(r.json()["building_capacity_upgrade_costs"] == [7500, 15000])),
    C("karczma: 10000, potem 25000", check=lambda c, r: ok(r.json()["tavern_upgrade_costs"] == [10000, 25000])),
    C("maksimum miejsc 3", check=lambda c, r: ok(r.json()["max_building_capacity"] == 3)),
    C("kosztów tyle, ile poziomów do maksimum",
      check=lambda c, r: ok(len(r.json()["building_capacity_upgrade_costs"]) == r.json()["max_building_capacity"] - 1)),
    C("zgodne z config", check=lambda c, r: ok(
        r.json()["building_capacity_upgrade_costs"]
        == [config.BUILDING_CAPACITY_UPGRADE_COSTS[k] for k in sorted(config.BUILDING_CAPACITY_UPGRADE_COSTS)])),
    C("dostępne bez profilu gry", setup=lambda c: {}, check=lambda c, r: ok(r.status_code == 200)),
)  # fmt: skip

# --- listy ----------------------------------------------------------------------------------

cases(
    "GET /game/lists",
    C("nowy gracz", check=lambda c, r: ok(
        len(r.json()["recruitment"]) == 2
        and all(r.json()[k] == [] for k in ("active", "infirmary", "psychiatric", "expedition",
                                            "cemetery", "artifacts"))
        and r.json()["expedition_active"] is False)),
    C("podczas wyprawy", setup=lambda c: c.started(),
      check=lambda c, r: ok(r.json()["expedition_active"] is True)),
    C("po śmierci ostatniej postaci: dwóch nowych", setup=lambda c: c.kill(c.char()),
      check=lambda c, r: ok(len(r.json()["cemetery"]) == 1 and len(r.json()["active"]) == 2)),
    C("po śmierci jednej z dwóch", setup=one_of_two_dies,
      check=lambda c, r: ok([h["id"] for h in r.json()["active"]] == [c.vars["keep"]])),
    C("artefakt z nosicielem",
      setup=lambda c: {"a": c.artifact(1, wearer=(w := c.char())), "w": w},
      check=lambda c, r: ok(r.json()["artifacts"][0]["character_id"] == c.vars["w"])),
    C("drużyna w kolejności miejsc",
      setup=lambda c: {"ids": (ids := c.chars(3, "expedition")),
                       **c.do(game.swap_characters, c.player_id, ids[0], ids[2])},
      check=lambda c, r: ok([x["id"] for x in r.json()["expedition"]] == c.vars["ids"][::-1])),
    C("postacie innego gracza niewidoczne", setup=lambda c: {"o": c.other()},
      check=lambda c, r: ok(len(r.json()["recruitment"]) == 2)),
    C("pełna lista active (16)", setup=lambda c: {"ids": c.chars(16)},
      check=lambda c, r: ok(len(r.json()["active"]) == 16)),
)  # fmt: skip

cases(
    "GET /game/lists/{list_type}",
    C("active pusta", params={"list_type": "active"}, check=lambda c, r: ok(r.json() == [])),
    C("recruitment: 2 kandydatów", params={"list_type": "recruitment"},
      check=lambda c, r: ok(len(r.json()) == 2)),
    C("infirmary", params={"list_type": "infirmary"}, setup=lambda c: {"x": c.char("infirmary")},
      check=lambda c, r: ok([x["id"] for x in r.json()] == [c.vars["x"]])),
    C("psychiatric", params={"list_type": "psychiatric"}, setup=lambda c: {"x": c.char("psychiatric")},
      check=lambda c, r: ok([x["id"] for x in r.json()] == [c.vars["x"]])),
    C("expedition w kolejności miejsc", params={"list_type": "expedition"},
      setup=lambda c: {"ids": (ids := c.chars(2, "expedition")),
                       **c.do(game.swap_characters, c.player_id, ids[0], ids[1])},
      check=lambda c, r: ok([x["id"] for x in r.json()] == c.vars["ids"][::-1])),
    C("cemetery to nie lista postaci", params={"list_type": "cemetery"}, status=422),
    C("wielkie litery", params={"list_type": "ACTIVE"}, status=422),
)  # fmt: skip

cases(
    "GET /game/cemetery",
    C("pusty", check=lambda c, r: ok(r.json() == [])),
    C("kolejność śmierci",
      setup=lambda c: {"names": [c.name_of(a := c.char()), c.name_of(b := c.char())],
                       **c.kill(a), **c.kill(b)},
      check=lambda c, r: ok(r.json() == c.vars["names"])),
    C("to samo imię dwa razy",
      setup=lambda c: {**c.kill(c.named("Bob")), **c.kill(c.named("Bob"))},
      check=lambda c, r: ok(r.json() == ["Bob", "Bob"])),
    C("losowanie karczmy nie dodaje grobów",
      setup=lambda c: {**c.gold(5000), **c.do(game.reroll_recruitment, c.player_id)},
      check=lambda c, r: ok(r.json() == [])),
    C("usunięcie przez administratora nie dodaje grobów",
      setup=lambda c: c.do(game.admin_delete_character, c.char()),
      check=lambda c, r: ok(r.json() == [])),
    C("groby innego gracza niewidoczne",
      setup=lambda c: c.do(game.change_character_stats, (o := c.other()), c.char(player_id=o),
                           health_delta=-1000),
      check=lambda c, r: ok(r.json() == [])),
    C("śmierć od psychiki", setup=lambda c: c.do(
        game.change_character_stats, c.player_id, c.char(), psyche_delta=-100),
      check=lambda c, r: ok(len(r.json()) == 1)),
)  # fmt: skip

# --- postacie ---------------------------------------------------------------------------------

cases(
    "GET /game/characters/{character_id}",
    C("postać z listy active", setup=lambda c: {"character_id": c.char()},
      check=lambda c, r: ok((r.json()["list_type"], r.json()["position"]) == ("active", 1))),
    C("4 różne umiejętności swojej klasy", setup=lambda c: {"character_id": c.char()},
      check=lambda c, r: ok(len({s["id"] for s in r.json()["skills"]}) == 4
                            and {s["class_id"] for s in r.json()["skills"]} == {1})),
    C("kandydat z karczmy", setup=lambda c: {"character_id": c.candidates()[0]},
      check=lambda c, r: ok(r.json()["list_type"] == "recruitment")),
    C("postać innego gracza", setup=lambda c: {"character_id": c.char(player_id=c.other())},
      status=404, code=NOT_FOUND),
    C("nieistniejąca postać", params={"character_id": MISSING}, status=404, code=NOT_FOUND),
    C("zmarła postać", setup=lambda c: {"character_id": (x := c.char()), **c.kill(x)},
      status=404, code=NOT_FOUND),
    C("mag ma manę 100", setup=lambda c: {"character_id": c.char(class_id=MAGE)},
      check=lambda c, r: ok(r.json()["character"]["mana"] == 100)),
    C("nie-mag nie ma many", setup=lambda c: {"character_id": c.char()},
      check=lambda c, r: ok(r.json()["character"]["mana"] is None)),
    C("założony artefakt", setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(3, wearer=x)},
      check=lambda c, r: ok(r.json()["artifact"]["id"] == 3)),
)  # fmt: skip

cases(
    "GET /game/characters/{character_id}/combat-stats",
    C("statystyki bazowe klasy", setup=lambda c: {"character_id": c.char()},
      check=lambda c, r: ok((r.json()["attack"], r.json()["defense"], r.json()["damage_dealt_mult"])
                            == (TANK_CLASS.attack, TANK_CLASS.defense, 1.0))),
    C("broń poziom 3", setup=lambda c: {"character_id": c.char(weapon_level=3)},
      check=lambda c, r: ok(r.json()["damage_dealt_mult"] == pytest.approx(1.3))),
    C("psychika 90: pierwszy próg", setup=lambda c: {"character_id": c.char(psyche=90)},
      check=lambda c, r: ok(r.json()["damage_dealt_mult"] == pytest.approx(1.4))),
    C("psychika 91: jeszcze bez kary", setup=lambda c: {"character_id": c.char(psyche=91)},
      check=lambda c, r: ok(r.json()["damage_dealt_mult"] == 1.0)),
    C("psychika 1: celność nie spada poniżej 0", setup=lambda c: {"character_id": c.char(psyche=1)},
      check=lambda c, r: ok(0 <= r.json()["accuracy"] <= 100)),
    C("artefakt +8 obrony",
      setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(1, wearer=x)},
      check=lambda c, r: ok(r.json()["defense"] == min(75, TANK_CLASS.defense + 8))),
    C("postać innego gracza", setup=lambda c: {"character_id": c.char(player_id=c.other())},
      status=404, code=NOT_FOUND),
    C("kandydat z karczmy", setup=lambda c: {"character_id": c.candidates()[0]}),
)  # fmt: skip

E = "POST /game/characters/{character_id}/recruit"
cases(
    E,
    C("dokładnie 1000 złota", setup=lambda c: {"character_id": c.candidates()[0]},
      check=lambda c, r: ok(c.player.gold == 0 and c.entry(c.vars["character_id"]) == ("active", 1))),
    C("999 złota", setup=lambda c: {"character_id": c.candidates()[0], **c.gold(999)},
      status=400, code=NO_GOLD,
      check=lambda c, r: ok(c.entry(c.vars["character_id"]) == ("recruitment", 1))),
    C("16. postać na active", setup=lambda c: {"ids": c.chars(15), **c.gold(10_000),
                                                "character_id": c.candidates()[0]}),
    C("17. postać na active", setup=lambda c: {"ids": c.chars(16), **c.gold(10_000),
                                                "character_id": c.candidates()[0]},
      status=400, code=FULL, check=lambda c, r: ok(c.player.gold == 10_000)),
    C("postać już na active", setup=lambda c: {"character_id": c.char()}, status=400, code=BAD_MOVE),
    C("kandydat innego gracza", setup=lambda c: {"character_id": c.candidates(c.other())[0]},
      status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "character_id": c.candidates()[0]},
      status=409, code=IN_EXPEDITION),
    C("trafia na koniec listy", setup=lambda c: {"ids": c.chars(2), "character_id": c.candidates()[0]},
      check=lambda c, r: ok(c.entry(c.vars["character_id"]) == ("active", 3))),
    C("ten sam kandydat drugi raz",
      setup=lambda c: {**c.gold(5000), "character_id": (x := c.candidates()[0]),
                       **c.do(game.recruit_character, c.player_id, x)},
      status=400, code=BAD_MOVE),
)  # fmt: skip

E = "POST /game/characters/{character_id}/move"
cases(
    E,
    C("wyprawa: miejsce 1", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "expedition", "position": 1},
      check=lambda c, r: ok(r.json()["position"] == 1)),
    C("wyprawa: miejsce 4", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "expedition", "position": 4},
      check=lambda c, r: ok(r.json()["position"] == 4)),
    C("wyprawa: miejsce 5", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "expedition", "position": 5}, status=422, code=GVE),
    C("miejsce 0", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "expedition", "position": 0}, status=422),
    C("miejsce 101", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "expedition", "position": 101}, status=422),
    C("zajęte miejsce", setup=lambda c: {"x": c.char("expedition"), "character_id": c.char()},
      json={"target_list": "expedition", "position": 1}, status=400, code=FULL),
    C("piąta postać na wyprawie", setup=lambda c: {"x": c.chars(4, "expedition"), "character_id": c.char()},
      json={"target_list": "expedition"}, status=400, code=FULL),
    C("lecznica pełna (pojemność 1)", setup=lambda c: {"x": c.char("infirmary"), "character_id": c.char()},
      json={"target_list": "infirmary"}, status=400, code=FULL),
    C("lecznica pojemność 3: trzecia postać",
      setup=lambda c: {**c.set(infirmary_capacity=3), "x": c.chars(2, "infirmary"), "character_id": c.char()},
      json={"target_list": "infirmary"}, check=lambda c, r: ok(r.json()["position"] == 3)),
    C("do karczmy", setup=lambda c: {"character_id": c.char()}, json={"target_list": "recruitment"},
      status=422),
    C("z karczmy", setup=lambda c: {"character_id": c.candidates()[0]}, json={"target_list": "active"},
      status=400, code=BAD_MOVE),
    C("z lecznicy prosto na wyprawę", setup=lambda c: {"character_id": c.char("infirmary")},
      json={"target_list": "expedition"}, status=400, code=BAD_MOVE),
    C("ta sama lista bez miejsca", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "active"}, check=lambda c, r: ok(r.json()["position"] == 1)),
    C("miejsce ignorowane poza wyprawą", setup=lambda c: {"character_id": c.char()},
      json={"target_list": "infirmary", "position": 9}, check=lambda c, r: ok(r.json()["position"] == 1)),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "character_id": c.char()},
      json={"target_list": "infirmary"}, status=409, code=IN_EXPEDITION),
)  # fmt: skip

E = "POST /game/characters/swap"
cases(
    E,
    C("miejsca 1 i 4 na wyprawie",
      setup=lambda c: {"ids": (ids := c.chars(4, "expedition")),
                       "json": {"character_a_id": ids[0], "character_b_id": ids[3]}},
      check=lambda c, r: ok(c.entry(c.vars["ids"][0]) == ("expedition", 4)
                            and c.entry(c.vars["ids"][3]) == ("expedition", 1))),
    C("ta sama postać", setup=lambda c: {"json": {"character_a_id": (x := c.char()), "character_b_id": x}},
      status=400, code=BAD_MOVE),
    C("różne listy", setup=lambda c: {"json": {"character_a_id": c.char(), "character_b_id": c.char("infirmary")}},
      status=400, code=BAD_MOVE),
    C("postać innego gracza",
      setup=lambda c: {"json": {"character_a_id": c.char(), "character_b_id": c.char(player_id=c.other())}},
      status=404, code=NOT_FOUND),
    C("nieistniejąca postać", setup=lambda c: {"json": {"character_a_id": c.char(), "character_b_id": MISSING}},
      status=404, code=NOT_FOUND),
    C("brak drugiego id", setup=lambda c: {"json": {"character_a_id": c.char()}}, status=422),
    C("kandydaci w karczmie",
      setup=lambda c: {"ids": (ids := c.candidates()), "json": {"character_a_id": ids[0], "character_b_id": ids[1]}},
      check=lambda c, r: ok(c.entry(c.vars["ids"][0]) == ("recruitment", 2))),
    C("dziura w numeracji",
      setup=lambda c: {"ids": (ids := c.chars(3)),
                       **c.do(game.move_character, c.player_id, ids[1], "infirmary"),
                       "json": {"character_a_id": ids[0], "character_b_id": ids[2]}},
      check=lambda c, r: ok(c.entry(c.vars["ids"][0]) == ("active", 3)
                            and c.entry(c.vars["ids"][2]) == ("active", 1))),
    C("podczas wyprawy wolno",
      setup=lambda c: {"ids": (ids := c.start(2)), "json": {"character_a_id": ids[0], "character_b_id": ids[1]}}),
)  # fmt: skip

E = "POST /game/characters/{character_id}/upgrade"
cases(
    E,
    C("broń 1 -> 2 za dokładnie 2500", setup=lambda c: {"character_id": c.char(), **c.gold(2500)},
      json={"part": "weapon"},
      check=lambda c, r: ok(r.json()["weapon_level"] == 2 and c.player.gold == 0)),
    C("2499 złota", setup=lambda c: {"character_id": c.char(), **c.gold(2499)}, json={"part": "weapon"},
      status=400, code=NO_GOLD, check=lambda c, r: ok(c.character(c.vars["character_id"]).weapon_level == 1)),
    C("pancerz 2 -> 3 za dokładnie 4000", setup=lambda c: {"character_id": c.char(armor_level=2), **c.gold(4000)},
      json={"part": "armor"}, check=lambda c, r: ok(r.json()["armor_level"] == 3 and c.player.gold == 0)),
    C("poziom maksymalny", setup=lambda c: {"character_id": c.char(weapon_level=3), **c.gold(10**6)},
      json={"part": "weapon"}, status=400, code="MaxUpgradeLevelError",
      check=lambda c, r: ok(c.player.gold == 10**6)),
    C("nieznana część", setup=lambda c: {"character_id": c.char()}, json={"part": "helmet"}, status=422),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "character_id": c.char(), **c.gold(10**6)},
      json={"part": "weapon"}, status=409, code=IN_EXPEDITION),
    C("postać innego gracza", setup=lambda c: {"character_id": c.char(player_id=c.other()), **c.gold(10**6)},
      json={"part": "weapon"}, status=404, code=NOT_FOUND),
    C("kandydat z karczmy", setup=lambda c: {"character_id": c.candidates()[0], **c.gold(10**6)},
      json={"part": "armor"}),
)  # fmt: skip

E = "POST /game/characters/{character_id}/heal"
cases(
    E,
    C("zdrowa postać", setup=lambda c: {"character_id": c.char()}, json={}, status=400, code=BAD_MOVE),
    C("zdrowie 1, psychika 1: dokładnie 1300", setup=lambda c: {"character_id": c.char(health=1, psyche=1),
                                                                **c.gold(1300)},
      json={}, check=lambda c, r: ok(r.json()["cost"] == 1300 and c.player.gold == 0)),
    C("1299 złota", setup=lambda c: {"character_id": c.char(health=1, psyche=1), **c.gold(1299)},
      json={}, status=400, code=NO_GOLD,
      check=lambda c, r: ok(c.character(c.vars["character_id"]).health == 1)),
    C("tylko psychika", setup=lambda c: {"character_id": c.char(health=50, psyche=90)},
      json={"part": "psyche"},
      check=lambda c, r: ok(r.json()["cost"] == 800 and r.json()["character"]["health"] == 50)),
    C("tylko psychika, brakuje 99 punktów: ta sama cena",
      setup=lambda c: {"character_id": c.char(psyche=1), **c.gold(800)}, json={"part": "psyche"},
      check=lambda c, r: ok(r.json()["cost"] == 800 and r.json()["character"]["psyche"] == 100)),
    C("799 złota na leczenie psychiki", setup=lambda c: {"character_id": c.char(psyche=50), **c.gold(799)},
      json={"part": "psyche"}, status=400, code=NO_GOLD),
    C("tylko zdrowie, brakuje 1 punktu", setup=lambda c: {"character_id": c.char(health=99, psyche=50)},
      json={"part": "health"}, check=lambda c, r: ok(r.json()["cost"] == 500)),
    C("tylko zdrowie, brakuje 99 punktów: ta sama cena", setup=lambda c: {"character_id": c.char(health=1)},
      json={"part": "health"}, check=lambda c, r: ok(r.json()["cost"] == 500 and r.json()["character"]["health"] == 100)),
    C("499 złota na leczenie zdrowia", setup=lambda c: {"character_id": c.char(health=50), **c.gold(499)},
      json={"part": "health"}, status=400, code=NO_GOLD),
    C("zdrowie pełne, a leczymy zdrowie", setup=lambda c: {"character_id": c.char(psyche=50)},
      json={"part": "health"}, status=400, code=BAD_MOVE),
    C("nieznana część", setup=lambda c: {"character_id": c.char(health=5)}, json={"part": "mana"}, status=422),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "character_id": c.char(health=5)},
      json={}, status=409, code=IN_EXPEDITION),
)  # fmt: skip

E = "POST /game/characters/{character_id}/stats"
cases(
    E,
    C("zdrowie dokładnie do 0: śmierć", setup=lambda c: {"character_id": c.char()},
      json={"health_delta": -100}, check=lambda c, r: ok(r.json()["died"] is True)),
    C("zdrowie do 1: żyje", setup=lambda c: {"character_id": c.char()}, json={"health_delta": -99},
      check=lambda c, r: ok(r.json()["character"]["health"] == 1)),
    C("leczenie ponad 100", setup=lambda c: {"character_id": c.char(health=50)},
      json={"health_delta": 500, "psyche_delta": 500},
      check=lambda c, r: ok((r.json()["character"]["health"], r.json()["character"]["psyche"]) == (100, 100))),
    C("mana u nie-maga", setup=lambda c: {"character_id": c.char()}, json={"mana_delta": -1},
      status=400, code=BAD_MOVE),
    C("mana dokładnie do 0", setup=lambda c: {"character_id": c.char(class_id=MAGE)},
      json={"mana_delta": -100}, check=lambda c, r: ok(r.json()["character"]["mana"] == 0)),
    C("mana o 1 za mało", setup=lambda c: {"character_id": c.char(class_id=MAGE)},
      json={"mana_delta": -101, "health_delta": -10}, status=400, code="InsufficientManaError",
      check=lambda c, r: ok(c.character(c.vars["character_id"]).health == 100)),
    C("zerowe zmiany", setup=lambda c: {"character_id": c.char()}, json={},
      check=lambda c, r: ok(r.json()["character"]["health"] == 100 and r.json()["died"] is False)),
    C("ułamek", setup=lambda c: {"character_id": c.char()}, json={"health_delta": 1.5}, status=422),
    C("osłona artefaktu", setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(12, wearer=x)},
      json={"health_delta": -500},
      check=lambda c, r: ok(r.json()["guard_triggered"] and r.json()["character"]["health"] == 1)),
    C("osłona już zużyta", setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(12, wearer=x)},
      json={"health_delta": -500, "artifact_guard_available": False},
      check=lambda c, r: ok(r.json()["died"] is True)),
    C("psychika do 0: śmierć", setup=lambda c: {"character_id": c.char()}, json={"psyche_delta": -100},
      check=lambda c, r: ok(r.json()["died"] is True)),
    C("postać innego gracza", setup=lambda c: {"character_id": c.char(player_id=c.other())},
      json={"health_delta": -1}, status=404, code=NOT_FOUND),
    C("podczas wyprawy wolno", setup=lambda c: {"character_id": c.start()[0]}, json={"health_delta": -10},
      check=lambda c, r: ok(r.json()["character"]["health"] == 90)),
)  # fmt: skip

E = "PUT /game/characters/{character_id}/artifact"
cases(
    E,
    C("zakłada artefakt", setup=lambda c: {"character_id": c.char(), "json": {"artifact_id": c.artifact()}},
      check=lambda c, r: ok(r.json()["artifact_id"] == c.vars["json"]["artifact_id"])),
    C("artefakt nosi inna postać",
      setup=lambda c: {"character_id": c.char(), "json": {"artifact_id": c.artifact(wearer=c.char())}},
      status=400, code="ArtifactAlreadyEquippedError"),
    C("postać ma już artefakt: zamiana",
      setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(wearer=x),
                       "json": {"artifact_id": c.artifact(2)}},
      status=200),
    C("artefakt innego gracza",
      setup=lambda c: {"character_id": c.char(), "json": {"artifact_id": c.artifact(player_id=c.other())}},
      status=404, code=NOT_FOUND),
    C("nieistniejący artefakt", setup=lambda c: {"character_id": c.char(), "json": {"artifact_id": MISSING}},
      status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "character_id": c.char(),
                                         "json": {"artifact_id": c.artifact()}},
      status=409, code=IN_EXPEDITION),
    C("brak artifact_id", setup=lambda c: {"character_id": c.char()}, json={}, status=422),
    C("ten sam artefakt drugi raz",
      setup=lambda c: {"character_id": (x := c.char()), "json": {"artifact_id": c.artifact(wearer=x)}},
      status=400, code="ArtifactAlreadyEquippedError"),
)  # fmt: skip

E = "DELETE /game/characters/{character_id}/artifact"
cases(
    E,
    C("zdejmuje, artefakt zostaje", setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(wearer=x)},
      check=lambda c, r: ok(r.json()["artifact_id"] is None and len(c.artifacts()) == 1)),
    C("postać bez artefaktu", setup=lambda c: {"character_id": c.char()},
      check=lambda c, r: ok(r.json()["artifact_id"] is None)),
    C("postać innego gracza", setup=lambda c: {"character_id": c.char(player_id=c.other())},
      status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: {"character_id": (x := c.start()[0]), "a": c.artifact(wearer=x)},
      status=409, code=IN_EXPEDITION),
    C("nieistniejąca postać", params={"character_id": MISSING}, status=404, code=NOT_FOUND),
    C("po zdjęciu można założyć innej postaci",
      setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(wearer=x), "y": c.char()},
      check=lambda c, r: ok(c.do(game.equip_artifact, c.player_id, c.vars["y"], c.vars["a"]) == {})),
    C("dwa razy pod rząd",
      setup=lambda c: {"character_id": (x := c.char()), "a": c.artifact(wearer=x),
                       **c.do(game.unequip_artifact, c.player_id, x)},
      check=lambda c, r: ok(r.json()["artifact_id"] is None)),
)  # fmt: skip

# --- miasto ----------------------------------------------------------------------------------

E = "POST /game/recruitment/reroll"
cases(
    E,
    C("dokładnie 500 złota", setup=lambda c: c.gold(500),
      check=lambda c, r: ok(c.player.gold == 0 and len(r.json()) == 2)),
    C("499 złota", setup=lambda c: c.gold(499), status=400, code=NO_GOLD),
    C("karczma poziom 2: 5 kandydatów", setup=lambda c: c.set(tavern_level=2),
      check=lambda c, r: ok(len(r.json()) == 5)),
    C("karczma poziom 3: 8 kandydatów", setup=lambda c: c.set(tavern_level=3),
      check=lambda c, r: ok(len(r.json()) == 8)),
    C("starzy kandydaci znikają", setup=lambda c: {"old": c.candidates()},
      check=lambda c, r: ok(not set(c.vars["old"]) & {x["id"] for x in r.json()}
                            and all(c.character(i) is None for i in c.vars["old"]))),
    C("bez grobów na cmentarzu", check=lambda c, r: ok(game.get_cemetery(c.session, c.player_id) == [])),
    C("podczas wyprawy", setup=lambda c: c.started(), status=409, code=IN_EXPEDITION),
    C("zrekrutowani zostają", setup=lambda c: {"x": c.char()},
      check=lambda c, r: ok(c.entry(c.vars["x"]) == ("active", 1))),
)  # fmt: skip

E = "POST /game/buildings/{building}/upgrade"
cases(
    E,
    C("karczma 1 -> 2 za dokładnie 10000", params={"building": "tavern"}, setup=lambda c: c.gold(10_000),
      check=lambda c, r: ok(r.json()["tavern_level"] == 2 and r.json()["gold"] == 0)),
    C("9999 złota", params={"building": "tavern"}, setup=lambda c: c.gold(9_999), status=400, code=NO_GOLD),
    C("karczma na maksimum", params={"building": "tavern"},
      setup=lambda c: {**c.set(tavern_level=3), **c.gold(10**6)}, status=400, code="MaxUpgradeLevelError"),
    C("lecznica 2 -> 3 za dokładnie 15000", params={"building": "infirmary"},
      setup=lambda c: {**c.set(infirmary_capacity=2), **c.gold(15_000)},
      check=lambda c, r: ok(r.json()["infirmary_capacity"] == 3 and r.json()["gold"] == 0)),
    C("psychiatryk 1 -> 2 za 7500", params={"building": "psychiatric"}, setup=lambda c: c.gold(7_500),
      check=lambda c, r: ok(r.json()["psychiatric_capacity"] == 2)),
    C("lecznica na maksimum", params={"building": "infirmary"},
      setup=lambda c: {**c.set(infirmary_capacity=3), **c.gold(10**6)}, status=400, code="MaxUpgradeLevelError"),
    C("wielka litera w nazwie", params={"building": "Tavern"}, status=422),
    C("podczas wyprawy", params={"building": "tavern"}, setup=lambda c: {**c.started(), **c.gold(10**6)},
      status=409, code=IN_EXPEDITION),
)  # fmt: skip

# --- artefakty i ekwipunek: siatka ---
# Współrzędne liczone od rozmiaru siatki z config, więc testy działają dla każdego rozmiaru.
W, H = config.INVENTORY_WIDTH, config.INVENTORY_HEIGHT
CELLS = W * H
RX, BY = W - 1, H - 1  # prawa kolumna, dolny wiersz

# --- artefakty -------------------------------------------------------------------------------

cases(
    "GET /game/artifacts",
    C("brak artefaktów", check=lambda c, r: ok(r.json() == [])),
    C("z nosicielem", setup=lambda c: {"a": c.artifact(wearer=(w := c.char())), "w": w},
      check=lambda c, r: ok(r.json()[0]["character_id"] == c.vars["w"])),
    C("niezałożony", setup=lambda c: {"a": c.artifact()}, check=lambda c, r: ok(r.json()[0]["character_id"] is None)),
    C("artefakty innego gracza niewidoczne", setup=lambda c: {"a": c.artifact(player_id=c.other())},
      check=lambda c, r: ok(r.json() == [])),
    C("definicja w odpowiedzi", setup=lambda c: {"a": c.artifact(5)},
      check=lambda c, r: ok(r.json()[0]["definition"]["effects"] == "psyche_loss_mult=0.70")),
    C("dwa takie same artefakty", setup=lambda c: {"a": c.artifact(2), "b": c.artifact(2)},
      check=lambda c, r: ok(len(r.json()) == 2)),
    C("artefakt zmarłej postaci znika",
      setup=lambda c: {"a": c.artifact(wearer=(w := c.char())), **c.kill(w)},
      check=lambda c, r: ok(r.json() == [])),
)  # fmt: skip

E = "DELETE /game/artifacts/{artifact_id}"
cases(
    E,
    C("usuwa niezałożony", setup=lambda c: {"artifact_id": c.artifact()}, status=204,
      check=lambda c, r: ok(c.artifacts() == [])),
    C("założony", setup=lambda c: {"artifact_id": c.artifact(wearer=c.char())}, status=400, code=BAD_MOVE),
    C("artefakt innego gracza", setup=lambda c: {"artifact_id": c.artifact(player_id=c.other())},
      status=404, code=NOT_FOUND),
    C("nieistniejący", params={"artifact_id": MISSING}, status=404, code=NOT_FOUND),
    C("drugie usunięcie", setup=lambda c: {"artifact_id": (a := c.artifact()),
                                          **c.do(game.delete_artifact, c.player_id, a)},
      status=404, code=NOT_FOUND),
    C("podczas wyprawy", setup=lambda c: {**c.started(), "artifact_id": c.artifact()},
      status=409, code=IN_EXPEDITION),
    C("bez zwrotu złota", setup=lambda c: {"artifact_id": c.artifact()}, status=204,
      check=lambda c, r: ok(c.player.gold == 1000)),
)  # fmt: skip

E = "PUT /game/artifacts/{artifact_id}/position"
cases(
    E,
    C("z pola 1/1 do innej szuflady", setup=lambda c: {"artifact_id": c.artifact(at=(0, 0))},
      json={"x": RX, "y": BY}, check=lambda c, r: ok((r.json()["x"], r.json()["y"]) == (RX, BY)
                                                    and (c.artifacts()[0].x, c.artifacts()[0].y) == (RX, BY))),
    C("na to samo pole", setup=lambda c: {"artifact_id": c.artifact(at=(1, 1))},
      json={"x": 1, "y": 1}, check=lambda c, r: ok(r.json()["x"] == 1)),
    C("artefakt spoza siatki trafia do niej", setup=lambda c: {"artifact_id": c.artifact()},
      json={"x": 2, "y": 1}, check=lambda c, r: ok((r.json()["x"], r.json()["y"]) == (2, 1))),
    C("pole zajęte przez przedmiot", setup=lambda c: {"artifact_id": c.artifact(at=(0, 0)), "i": c.item(1, 1, 0)},
      json={"x": 1, "y": 0}, status=400, code=BAD_PLACE, check=lambda c, r: ok(c.artifacts()[0].x == 0)),
    C("na pole innego artefaktu: zamiana miejsc",
      setup=lambda c: {"artifact_id": c.artifact(at=(0, 0)), "b": c.artifact(2, at=(RX, 0))},
      json={"x": RX, "y": 0},
      check=lambda c, r: ok({a.definition_id: (a.x, a.y) for a in c.artifacts()} == {1: (RX, 0), 2: (0, 0)})),
    C("zamiana: pola nadal różne, bez kolizji",
      setup=lambda c: {"artifact_id": c.artifact(at=(1, 1)), "b": c.artifact(2, at=(2, 2))},
      json={"x": 2, "y": 2},
      check=lambda c, r: ok(len({(a.x, a.y) for a in c.artifacts()}) == 2)),
    C("artefakt spoza siatki na pole innego: odmowa",
      setup=lambda c: {"artifact_id": c.artifact(), "b": c.artifact(2, at=(0, 0))},
      json={"x": 0, "y": 0}, status=400, code=BAD_PLACE,
      check=lambda c, r: ok(sorted((a.x is None, a.definition_id) for a in c.artifacts()) == [(False, 2), (True, 1)])),
    C("założony artefakt", setup=lambda c: {"artifact_id": c.artifact(wearer=c.char())},
      json={"x": 0, "y": 0}, status=400, code=BAD_MOVE),
    C("artefakt innego gracza", setup=lambda c: {"artifact_id": c.artifact(player_id=c.other())},
      json={"x": 0, "y": 0}, status=404, code=NOT_FOUND),
    C("nieistniejący", params={"artifact_id": MISSING}, json={"x": 0, "y": 0}, status=404, code=NOT_FOUND),
    C(f"x = {W} (poza siatką)", setup=lambda c: {"artifact_id": c.artifact(at=(0, 0))},
      json={"x": W, "y": 0}, status=422),
    C(f"y = {H} (poza siatką)", setup=lambda c: {"artifact_id": c.artifact(at=(0, 0))},
      json={"x": 0, "y": H}, status=422),
    C("ujemne x", setup=lambda c: {"artifact_id": c.artifact(at=(0, 0))}, json={"x": -1, "y": 0}, status=422),
    C("zwolnione pole przyjmuje przedmiot", setup=lambda c: {"artifact_id": c.artifact(at=(0, 0))},
      json={"x": 1, "y": 0}, check=lambda c, r: ok(c.item(1, 0, 0) > 0)),
)  # fmt: skip

# --- ekwipunek ---------------------------------------------------------------------------------

cases(
    "GET /game/inventory",
    C("pusty", check=lambda c, r: ok(r.json() == [])),
    C("w kolejności dodania", setup=lambda c: {"ids": [c.item(1, RX, BY), c.item(1, 0, 0)]},
      check=lambda c, r: ok([i["id"] for i in r.json()] == c.vars["ids"])),
    C("przedmioty innego gracza niewidoczne", setup=lambda c: {"x": c.item(player_id=c.other())},
      check=lambda c, r: ok(r.json() == [])),
    C("obrót w odpowiedzi", setup=lambda c: {"x": c.item(3, 0, 0, rotation=1)},
      check=lambda c, r: ok(r.json()[0]["rotation"] == 1)),
    C("róg siatki", setup=lambda c: {"x": c.item(1, RX, BY)},
      check=lambda c, r: ok((r.json()[0]["x"], r.json()[0]["y"]) == (RX, BY))),
    C("po użyciu przedmiot znika",
      setup=lambda c: {"i": (i := c.item(1)), **c.do(game.use_inventory_item, c.player_id, i, c.char())},
      check=lambda c, r: ok(r.json() == [])),
    C(f"pełna siatka: {CELLS} przedmiotów", setup=lambda c: fill_grid(c),
      check=lambda c, r: ok(len(r.json()) == CELLS)),
)  # fmt: skip


def fill_grid(c: Ctx) -> dict[str, object]:
    for y in range(config.INVENTORY_HEIGHT):
        for x in range(config.INVENTORY_WIDTH):
            c.item(1, x, y)
    return {}


E = "POST /game/inventory"
cases(
    E,
    C("lewy górny róg", json={"definition_id": 1, "x": 0, "y": 0}, status=201),
    C("prawy dolny róg", json={"definition_id": 1, "x": RX, "y": BY}, status=201),
    C(f"x = {W}", json={"definition_id": 1, "x": W, "y": 0}, status=422),
    C(f"y = {H}", json={"definition_id": 1, "x": 0, "y": H}, status=422),
    C("x = -1", json={"definition_id": 1, "x": -1, "y": 0}, status=422),
    C("bandaż wystaje za prawą krawędź", json={"definition_id": 3, "x": RX, "y": 0}, status=400, code=BAD_PLACE),
    C("bandaż obrócony mieści się przy krawędzi", json={"definition_id": 3, "x": RX, "y": 0, "rotation": 1},
      status=201),
    C("obrócony bandaż wystaje za dolną krawędź", json={"definition_id": 3, "x": 0, "y": BY, "rotation": 1},
      status=400, code=BAD_PLACE),
    C("obrót 4", json={"definition_id": 1, "x": 0, "y": 0, "rotation": 4}, status=422),
    C("nieznany przedmiot", json={"definition_id": 99, "x": 0, "y": 0}, status=404, code=NOT_FOUND),
    C("kolizja", setup=lambda c: {"x": c.item(1, 2, 3)}, json={"definition_id": 1, "x": 2, "y": 3},
      status=400, code=BAD_PLACE),
    C(f"pełna siatka ({CELLS} komórek)", setup=fill_grid, json={"definition_id": 1, "x": 0, "y": 0},
      status=400, code=BAD_PLACE),
    # kryształ (id 11) ma 3 komórki szerokości i 2 wysokości
    C("kryształ dokładnie w rogu", json={"definition_id": 11, "x": W - 3, "y": H - 2}, status=201),
    C("kryształ o 1 za daleko", json={"definition_id": 11, "x": W - 2, "y": H - 2}, status=400, code=BAD_PLACE),
)  # fmt: skip

E = "PUT /game/inventory/{item_id}/position"
cases(
    E,
    C("przesunięcie na częściowo własne komórki", setup=lambda c: {"item_id": c.item(3, 0, 0)},
      json={"x": 1, "y": 0}, check=lambda c, r: ok(r.json()["x"] == 1)),
    C("kolizja", setup=lambda c: {"item_id": c.item(1, 0, 0), "o": c.item(1, RX, BY)}, json={"x": RX, "y": BY},
      status=400, code=BAD_PLACE, check=lambda c, r: ok(c.items()[0].x == 0)),
    C("kształt wystaje poza siatkę", setup=lambda c: {"item_id": c.item(3, 0, 0)}, json={"x": RX, "y": 0},
      status=400, code=BAD_PLACE),
    C("bez rotation zostaje obrót", setup=lambda c: {"item_id": c.item(3, 0, 0, rotation=1)},
      json={"x": 2, "y": 2}, check=lambda c, r: ok(r.json()["rotation"] == 1)),
    C("obrót 3", setup=lambda c: {"item_id": c.item(3, 0, 0)}, json={"x": 2, "y": 2, "rotation": 3},
      check=lambda c, r: ok(r.json()["rotation"] == 3)),
    C("przedmiot innego gracza", setup=lambda c: {"item_id": c.item(player_id=c.other())},
      json={"x": 2, "y": 2}, status=404, code=NOT_FOUND),
    C(f"x = {W}", setup=lambda c: {"item_id": c.item()}, json={"x": W, "y": 0}, status=422),
    C("nieistniejący przedmiot", params={"item_id": MISSING}, json={"x": 1, "y": 1}, status=404, code=NOT_FOUND),
    C("obrót zmienia, czy się mieści", setup=lambda c: {"item_id": c.item(3, 0, 0)},
      json={"x": RX, "y": 0, "rotation": 1}, check=lambda c, r: ok(r.json()["x"] == RX)),
)  # fmt: skip

E = "POST /game/inventory/{item_id}/check"
cases(
    E,
    C("wolne miejsce", setup=lambda c: {"item_id": c.item()}, json={"x": RX, "y": BY},
      check=lambda c, r: ok(r.json() == {"fits": True})),
    C("kolizja", setup=lambda c: {"item_id": c.item(), "o": c.item(1, RX, BY)}, json={"x": RX, "y": BY},
      check=lambda c, r: ok(r.json() == {"fits": False})),
    C("kształt poza siatką", setup=lambda c: {"item_id": c.item(3)}, json={"x": RX, "y": 0},
      check=lambda c, r: ok(r.json() == {"fits": False})),
    C("nic nie zapisuje", setup=lambda c: {"item_id": c.item()}, json={"x": RX, "y": BY},
      check=lambda c, r: ok((c.items()[0].x, c.items()[0].y) == (0, 0))),
    C("przedmiot innego gracza", setup=lambda c: {"item_id": c.item(player_id=c.other())},
      json={"x": 1, "y": 1}, status=404, code=NOT_FOUND),
    C("obrót pozwala się zmieścić", setup=lambda c: {"item_id": c.item(3)}, json={"x": RX, "y": 0, "rotation": 1},
      check=lambda c, r: ok(r.json() == {"fits": True})),
    C("x = -1", setup=lambda c: {"item_id": c.item()}, json={"x": -1, "y": 0}, status=422),
    C("własne miejsce się mieści", setup=lambda c: {"item_id": c.item(3, 2, 2)}, json={"x": 2, "y": 2},
      check=lambda c, r: ok(r.json() == {"fits": True})),
)  # fmt: skip

E = "POST /game/inventory/{item_id}/use"
cases(
    E,
    C("leczenie do maksimum 100",
      setup=lambda c: {"item_id": c.item(1), "json": {"character_id": c.char(health=90)}},
      check=lambda c, r: ok(r.json()["characters"][0]["health"] == 100 and c.items() == [])),
    C("brak wskazanej postaci", setup=lambda c: {"item_id": c.item(1)}, json={}, status=422, code=GVE,
      check=lambda c, r: ok(len(c.items()) == 1)),
    C("przedmiot bojowy poza walką", setup=lambda c: {"item_id": c.item(6), "json": {"character_id": c.char()}},
      status=400, code=BAD_MOVE, check=lambda c, r: ok(len(c.items()) == 1)),
    C("przedmiot bojowy w walce",
      setup=lambda c: {"item_id": c.item(6), "json": {"character_id": c.char(), "in_combat": True}},
      check=lambda c, r: ok(r.json()["effect"]["cleanse"] == 1.0 and c.items() == [])),
    C("apteczka bez drużyny", setup=lambda c: {"item_id": c.item(9)}, json={},
      check=lambda c, r: ok(r.json()["characters"] == [] and c.items() == [])),
    C("apteczka leczy tylko drużynę",
      setup=lambda c: {"item_id": c.item(9), "p": c.char("expedition", health=50), "h": c.char(health=50)},
      json={}, check=lambda c, r: ok([x["id"] for x in r.json()["characters"]] == [c.vars["p"]]
                                     and c.character(c.vars["h"]).health == 50)),
    C("postać innego gracza", setup=lambda c: {"item_id": c.item(1),
                                              "json": {"character_id": c.char(player_id=c.other())}},
      status=404, code=NOT_FOUND, check=lambda c, r: ok(len(c.items()) == 1)),
    C("nieistniejący przedmiot", params={"item_id": MISSING}, json={}, status=404, code=NOT_FOUND),
    C("kryształ: zdrowie i psychika",
      setup=lambda c: {"item_id": c.item(11), "json": {"character_id": c.char(health=10, psyche=10)}},
      check=lambda c, r: ok((r.json()["characters"][0]["health"], r.json()["characters"][0]["psyche"]) == (70, 30))),
)  # fmt: skip

E = "DELETE /game/inventory/{item_id}"
cases(
    E,
    C("usuwa", setup=lambda c: {"item_id": c.item()}, status=204, check=lambda c, r: ok(c.items() == [])),
    C("drugie usunięcie", setup=lambda c: {"item_id": (i := c.item()),
                                          **c.do(game.discard_inventory_item, c.player_id, i)},
      status=404, code=NOT_FOUND),
    C("przedmiot innego gracza", setup=lambda c: {"item_id": c.item(player_id=c.other())},
      status=404, code=NOT_FOUND),
    C("zwalnia komórki", setup=lambda c: {"item_id": c.item(9, 0, 0)}, status=204,
      check=lambda c, r: ok(c.item(9, 0, 0) > 0)),
    C("nieistniejący", params={"item_id": MISSING}, status=404, code=NOT_FOUND),
    C("bez efektu leczenia", setup=lambda c: {"item_id": c.item(1), "x": c.char("expedition", health=10)},
      status=204, check=lambda c, r: ok(c.character(c.vars["x"]).health == 10)),
    C("inne przedmioty zostają", setup=lambda c: {"item_id": c.item(1, 0, 0), "o": c.item(1, 1, 0)},
      status=204, check=lambda c, r: ok([i.id for i in c.items()] == [c.vars["o"]])),
)  # fmt: skip


cases(
    "GET /game/notices",
    C("brak powiadomień", check=lambda c, r: ok(r.json() == [])),
    C("po śmierci całej drużyny", setup=lost_party,
      check=lambda c, r: ok([n["kind"] for n in r.json()] == ["new_heroes"])),
    C("tekst z imionami nowych bohaterów", setup=lost_party,
      check=lambda c, r: ok(all(x.name in r.json()[0]["text"] for x in active_heroes(c)))),
    C("śmierć jednego z dwóch: bez powiadomienia", setup=one_of_two_dies,
      check=lambda c, r: ok(r.json() == [])),
    C("bohater w lecznicy się liczy", setup=lambda c: {"i": c.char("infirmary"), **c.kill(c.char())},
      check=lambda c, r: ok(r.json() == [] and active_heroes(c) == [])),
    C("dwa razy cała drużyna: dwa powiadomienia", setup=lost_twice,
      check=lambda c, r: ok(len(r.json()) == 2 and r.json()[0]["id"] < r.json()[1]["id"])),
    C("zamknięte znika", setup=dismissed_one_of_two, check=lambda c, r: ok(len(r.json()) == 1)),
    C("cudze powiadomienia niewidoczne", setup=other_notice, check=lambda c, r: ok(r.json() == [])),
)  # fmt: skip

cases(
    "DELETE /game/notices/{notice_id}",
    C("zamyka", setup=lost_party, status=204,
      check=lambda c, r: ok(game.get_notices(c.session, c.player_id) == [])),
    C("nowi bohaterowie zostają", setup=lost_party, status=204,
      check=lambda c, r: ok(len(active_heroes(c)) == 2)),
    C("drugi raz: 404", setup=dismissed, status=404, code="NotFoundError"),
    C("nieistniejące", params={"notice_id": 999_999_999}, status=404, code="NotFoundError"),
    C("cudze: 404 i zostaje", setup=other_notice, status=404, code="NotFoundError",
      check=lambda c, r: ok(len(game.get_notices(c.session, c.vars["o"])) == 1)),
    C("id 0", params={"notice_id": 0}, status=422),
    C("id tekstowe", params={"notice_id": "abc"}, status=422),
)  # fmt: skip


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_edge(case: Case, api: TestClient, session: Session) -> None:
    run_case(case, make_ctx(api, session))
