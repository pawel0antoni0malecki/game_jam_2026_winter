"""Testy endpointów administratora (/admin/game)."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.api.routes.game_helpers import login
from tests.api.routes.test_game import error, new_player, player_of
from tests.sqlmodule.conftest import add_character

ADMIN = f"{settings.API_V1_STR}/admin/game"


def admin_headers(session: Session) -> dict[str, str]:
    headers, _ = login(session, superuser=True)
    return headers


def test_admin_requires_superuser(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    assert api.get(f"{ADMIN}/overview", headers=headers).status_code == 403
    assert api.get(f"{ADMIN}/overview").status_code == 401


def test_admin_read_endpoints(
    api: TestClient, session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    player = player_of(session, api, new_player(api, session, "Szukany"))
    admin = admin_headers(session)
    with caplog.at_level(logging.INFO, logger="app.api.game_admin"):
        found = api.get(
            f"{ADMIN}/players?search=szukan&limit=200", headers=admin
        ).json()
    assert "GET /api/v1/admin/game/players" in caplog.text
    assert [p["player_id"] for p in found] == [player.id]
    dump = api.get(f"{ADMIN}/players/{player.id}", headers=admin).json()
    assert dump["player"]["user_id"] and len(dump["lists"]["recruitment"]) == 2
    assert dump["audit"]["ok"] is True
    assert api.get(f"{ADMIN}/overview", headers=admin).json()["players"] >= 1
    assert api.get(f"{ADMIN}/expeditions", headers=admin).status_code == 200
    assert (
        api.get(f"{ADMIN}/players/{player.id}/audit", headers=admin).json()["issues"]
        == []
    )
    assert api.get(f"{ADMIN}/audit", headers=admin).status_code == 200
    error(api.get(f"{ADMIN}/players/999999999", headers=admin), 404, "NotFoundError")


def test_admin_changes(api: TestClient, session: Session) -> None:
    player = player_of(session, api, new_player(api, session))
    admin = admin_headers(session)
    r = api.post(
        f"{ADMIN}/players/{player.id}/gold", headers=admin, json={"amount": 500}
    )
    assert r.json()["value"] == 1500 and r.json()["audit_issues"] == []
    error(
        api.post(
            f"{ADMIN}/players/{player.id}/gold", headers=admin, json={"amount": -5000}
        ),
        422,
        "GameValidationError",
    )
    assert (
        api.post(
            f"{ADMIN}/players/{player.id}/gold", headers=admin, json={"amount": 10**7}
        ).status_code
        == 422
    )
    api.put(f"{ADMIN}/players/{player.id}/progress", headers=admin, json={"level": 3})
    api.put(
        f"{ADMIN}/players/{player.id}/buildings/infirmary",
        headers=admin,
        json={"level": 2},
    )
    r = api.post(
        f"{ADMIN}/players/{player.id}/artifacts",
        headers=admin,
        json={"definition_id": 1, "count": 2},
    )
    assert len(r.json()["value"]) == 2
    r = api.post(
        f"{ADMIN}/players/{player.id}/items", headers=admin, json={"definition_id": 9}
    )
    assert len(r.json()["value"]) == 1
    assert (
        api.delete(f"{ADMIN}/players/{player.id}/inventory", headers=admin).json()[
            "value"
        ]
        == 1
    )

    r = api.post(
        f"{ADMIN}/players/{player.id}/characters",
        headers=admin,
        json={"list_type": "active", "class_id": 4, "name": "Merlin"},
    )
    merlin = r.json()["value"]
    error(
        api.post(
            f"{ADMIN}/players/{player.id}/characters",
            headers=admin,
            json={"list_type": "active", "name": "Merlin"},
        ),
        409,
        "AlreadyExistsError",
    )
    r = api.patch(
        f"{ADMIN}/characters/{merlin}", headers=admin, json={"health": 5, "level": 4}
    )
    assert r.status_code == 200
    api.post(f"{ADMIN}/characters/{merlin}/heal", headers=admin)
    r = api.post(
        f"{ADMIN}/characters/{merlin}/move",
        headers=admin,
        json={"target_list": "expedition"},
    )
    assert r.json()["value"] == "expedition"
    assert (
        api.post(f"{ADMIN}/characters/{merlin}/kill", headers=admin).status_code == 200
    )
    other = add_character(session, player)
    assert (
        api.delete(f"{ADMIN}/characters/{other.id}", headers=admin).status_code == 200
    )
    assert (
        api.post(
            f"{ADMIN}/players/{player.id}/recruitment/refresh", headers=admin
        ).status_code
        == 200
    )


def test_admin_expedition_reset_and_delete(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    player = player_of(session, api, headers)
    admin = admin_headers(session)
    add_character(session, player, "expedition")
    api.post(f"{settings.API_V1_STR}/game/expedition/start", headers=headers, json={})
    r = api.post(
        f"{ADMIN}/players/{player.id}/expedition/close",
        headers=admin,
        json={"mode": "discard"},
    )
    assert r.json()["expedition_active"] is False
    error(
        api.post(
            f"{ADMIN}/players/{player.id}/reset", headers=admin, json={"confirm": False}
        ),
        422,
        "GameValidationError",
    )
    assert (
        api.post(
            f"{ADMIN}/players/{player.id}/reset", headers=admin, json={"confirm": True}
        ).status_code
        == 200
    )
    error(
        api.delete(f"{ADMIN}/players/{player.id}", headers=admin),
        422,
        "GameValidationError",
    )
    assert (
        api.delete(
            f"{ADMIN}/players/{player.id}?confirm=true", headers=admin
        ).status_code
        == 200
    )
    assert (
        api.get(f"{settings.API_V1_STR}/game/player", headers=headers).status_code
        == 404
    )


def test_admin_reset_all_and_reseed(api: TestClient, session: Session) -> None:
    new_player(api, session)
    admin = admin_headers(session)
    error(
        api.post(f"{ADMIN}/reset-all", headers=admin, json={"confirm_phrase": "tak"}),
        422,
        "GameValidationError",
    )
    r = api.post(
        f"{ADMIN}/reset-all", headers=admin, json={"confirm_phrase": "RESET ALL"}
    )
    assert r.json()["value"]["player"] >= 1
    r = api.post(f"{ADMIN}/static-data/reseed", headers=admin)
    assert r.json()["value"]["skill"] == 36
