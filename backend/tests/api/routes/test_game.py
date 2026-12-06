"""Testy endpointów gry (/game). Reguły gry sprawdzają testy sqlmodule;
tu: autoryzacja tokenem, kody HTTP, kształt odpowiedzi."""

from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.sqlmodule import config
from app.sqlmodule.models import Player
from tests.api.routes.game_helpers import login
from tests.sqlmodule.conftest import add_character

API = f"{settings.API_V1_STR}/game"


def new_player(
    api: TestClient, session: Session, nick: str = "Gracz"
) -> dict[str, str]:
    headers, _ = login(session)
    r = api.post(f"{API}/player", headers=headers, json={"nick": nick, "avatar": 2})
    assert r.status_code == 201, r.text
    return headers


def player_of(session: Session, api: TestClient, headers: dict[str, str]) -> Player:
    player_id = api.get(f"{API}/player", headers=headers).json()["id"]
    player = session.get(Player, player_id)
    assert player is not None
    return player


def error(r: Any, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code


def test_requires_token(api: TestClient) -> None:
    assert api.get(f"{API}/player").status_code == 401
    bad = {"Authorization": "Bearer nie-token"}
    assert api.get(f"{API}/player", headers=bad).status_code == 403


def test_profile(api: TestClient, session: Session) -> None:
    headers, _ = login(session)
    assert api.get(f"{API}/player", headers=headers).status_code == 404
    assert (
        api.post(
            f"{API}/player", headers=headers, json={"nick": "X", "avatar": 11}
        ).status_code
        == 422
    )
    r = api.post(
        f"{API}/player", headers=headers, json={"nick": " Gracz ", "avatar": 2}
    )
    assert r.status_code == 201
    body = r.json()
    assert body["nick"] == "Gracz" and body["gold"] == 1000
    assert "user_id" not in body
    error(
        api.post(f"{API}/player", headers=headers, json={"nick": "Drugi", "avatar": 1}),
        409,
        "AlreadyExistsError",
    )
    r = api.patch(f"{API}/player/nick", headers=headers, json={"nick": "Nowy"})
    assert r.json()["nick"] == "Nowy"
    error(
        api.patch(f"{API}/player/nick", headers=headers, json={"nick": "   "}),
        422,
        "GameValidationError",
    )
    assert api.get(f"{API}/player/stats", headers=headers).json()["fights_won"] == 0


def test_catalog_and_leaderboard(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    assert len(api.get(f"{API}/catalog/classes", headers=headers).json()) == 6
    assert len(api.get(f"{API}/catalog/skills", headers=headers).json()) == 36
    assert len(api.get(f"{API}/catalog/skills?class_id=4", headers=headers).json()) == 6
    assert len(api.get(f"{API}/catalog/artifacts", headers=headers).json()) == 12
    items = api.get(f"{API}/catalog/items", headers=headers).json()
    assert len(items) == 11 and items[1]["shape"] == [[0, 0], [0, 1]]
    board = api.get(f"{API}/leaderboard?order_by=level&limit=100", headers=headers)
    assert board.status_code == 200 and "stats" in board.json()[0]
    assert (
        api.get(f"{API}/leaderboard?order_by=gold", headers=headers).status_code == 422
    )


def test_lists_recruit_and_move(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    lists = api.get(f"{API}/lists", headers=headers).json()
    assert len(lists["recruitment"]) == 2 and lists["expedition_active"] is False
    candidate = lists["recruitment"][0]["id"]
    r = api.post(f"{API}/characters/{candidate}/recruit", headers=headers)
    assert r.status_code == 200
    assert api.get(f"{API}/player", headers=headers).json()["gold"] == 0
    error(
        api.post(
            f"{API}/characters/{lists['recruitment'][1]['id']}/recruit", headers=headers
        ),
        400,
        "InsufficientGoldError",
    )
    r = api.post(
        f"{API}/characters/{candidate}/move",
        headers=headers,
        json={"target_list": "expedition", "position": 2},
    )
    assert r.json() == {
        "character_id": candidate,
        "list_type": "expedition",
        "position": 2,
    }
    r = api.post(
        f"{API}/characters/{candidate}/move",
        headers=headers,
        json={"target_list": "recruitment"},
    )
    assert r.status_code == 422  # schemat nie przyjmuje recruitment
    assert [
        c["id"] for c in api.get(f"{API}/lists/expedition", headers=headers).json()
    ] == [candidate]


def test_character_details_and_ownership(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    hero = add_character(session, player_of(session, api, headers))
    details = api.get(f"{API}/characters/{hero.id}", headers=headers).json()
    assert details["list_type"] == "active" and len(details["skills"]) == 4
    stats = api.get(f"{API}/characters/{hero.id}/combat-stats", headers=headers).json()
    assert set(stats) >= {"attack", "defense", "accuracy", "speed"}
    stranger = new_player(api, session, "Obcy")
    error(
        api.get(f"{API}/characters/{hero.id}", headers=stranger), 404, "NotFoundError"
    )
    error(
        api.post(f"{API}/characters/{hero.id}/heal", headers=stranger, json={}),
        404,
        "NotFoundError",
    )


def test_stats_heal_and_death(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    hero = add_character(session, player_of(session, api, headers))
    r = api.post(
        f"{API}/characters/{hero.id}/stats", headers=headers, json={"health_delta": -40}
    )
    assert r.json()["character"]["health"] == 60
    r = api.post(
        f"{API}/characters/{hero.id}/heal", headers=headers, json={"part": "health"}
    )
    assert r.json()["cost"] == 500  # stała cena leczenia zdrowia
    r = api.post(
        f"{API}/characters/{hero.id}/stats",
        headers=headers,
        json={"psyche_delta": -100},
    )
    assert r.json()["died"] is True and r.json()["character"] is None
    assert api.get(f"{API}/cemetery", headers=headers).json() == [r.json()["name"]]


def test_inventory(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    hero = add_character(session, player_of(session, api, headers), health=50)
    r = api.post(
        f"{API}/inventory", headers=headers, json={"definition_id": 1, "x": 0, "y": 0}
    )
    assert r.status_code == 201
    item = r.json()["id"]
    error(
        api.post(
            f"{API}/inventory",
            headers=headers,
            json={"definition_id": 1, "x": 0, "y": 0},
        ),
        400,
        "InvalidPlacementError",
    )
    assert (
        api.post(
            f"{API}/inventory",
            headers=headers,
            json={"definition_id": 1, "x": config.INVENTORY_WIDTH, "y": 0},
        ).status_code
        == 422
    )
    r = api.post(
        f"{API}/inventory/{item}/check", headers=headers, json={"x": 3, "y": 3}
    )
    assert r.json() == {"fits": True}
    r = api.put(
        f"{API}/inventory/{item}/position", headers=headers, json={"x": 3, "y": 3}
    )
    assert (r.json()["x"], r.json()["y"]) == (3, 3)
    error(
        api.post(f"{API}/inventory/{item}/use", headers=headers, json={}),
        422,
        "GameValidationError",
    )
    r = api.post(
        f"{API}/inventory/{item}/use", headers=headers, json={"character_id": hero.id}
    )
    assert r.json()["characters"][0]["health"] == 80
    assert api.get(f"{API}/inventory", headers=headers).json() == []
    r = api.post(
        f"{API}/inventory", headers=headers, json={"definition_id": 3, "x": 0, "y": 0}
    )
    assert (
        api.delete(f"{API}/inventory/{r.json()['id']}", headers=headers).status_code
        == 204
    )


def test_artifacts(api: TestClient, session: Session) -> None:
    from tests.sqlmodule.conftest import add_artifact

    headers = new_player(api, session)
    player = player_of(session, api, headers)
    hero = add_character(session, player)
    artifact = add_artifact(session, player, 1)
    r = api.put(
        f"{API}/characters/{hero.id}/artifact",
        headers=headers,
        json={"artifact_id": artifact.id},
    )
    assert r.json()["artifact_id"] == artifact.id
    assert (
        api.get(f"{API}/artifacts", headers=headers).json()[0]["character_id"]
        == hero.id
    )
    error(
        api.delete(f"{API}/artifacts/{artifact.id}", headers=headers),
        400,
        "InvalidMoveError",
    )
    assert (
        api.delete(f"{API}/characters/{hero.id}/artifact", headers=headers).status_code
        == 200
    )
    assert (
        api.delete(f"{API}/artifacts/{artifact.id}", headers=headers).status_code == 204
    )


def test_town_upgrades(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    player = player_of(session, api, headers)
    hero = add_character(session, player)
    error(
        api.post(f"{API}/buildings/tavern/upgrade", headers=headers),
        400,
        "InsufficientGoldError",
    )
    player.gold = 100_000
    session.commit()
    assert (
        api.post(f"{API}/buildings/tavern/upgrade", headers=headers).json()[
            "tavern_level"
        ]
        == 2
    )
    r = api.post(
        f"{API}/characters/{hero.id}/upgrade", headers=headers, json={"part": "armor"}
    )
    assert r.json()["armor_level"] == 2
    assert len(api.post(f"{API}/recruitment/reroll", headers=headers).json()) == 5
    assert (
        api.post(f"{API}/buildings/forge/upgrade", headers=headers).status_code == 422
    )
