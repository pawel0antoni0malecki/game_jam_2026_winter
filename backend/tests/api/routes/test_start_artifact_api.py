"""Pełna ścieżka przez API: rejestracja z datą urodzenia, profil gry,
artefakt miesiąca urodzenia na polu 1/1 ekwipunku."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from tests.utils.utils import random_email, random_lower_string

API = settings.API_V1_STR


def player_born(api: TestClient, birth_date: str) -> dict[str, str]:
    """Rejestruje konto, loguje się i zakłada profil gry; zwraca nagłówki."""
    email, password = random_email(), random_lower_string()
    r = api.post(
        f"{API}/users/signup",
        json={"email": email, "password": password, "birth_date": birth_date},
    )
    assert r.status_code == 200, r.text
    token = api.post(
        f"{API}/login/access-token", data={"username": email, "password": password}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    r = api.post(
        f"{API}/game/player", headers=headers, json={"nick": "Gracz", "avatar": 1}
    )
    assert r.status_code == 201, r.text
    return headers


def artifacts(api: TestClient, headers: dict[str, str]) -> list[dict[str, Any]]:
    r = api.get(f"{API}/game/artifacts", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize(
    ("birth_date", "definition_id", "name"),
    [
        ("1990-01-20", 1, "Amulet Strażnika Krypt"),
        ("1995-07-04", 7, "Kamień Szybkości"),
        ("2003-12-31", 12, "Amulet Ostatniej Szansy"),
    ],
)
def test_new_player_gets_birth_month_artifact(
    api: TestClient, birth_date: str, definition_id: int, name: str
) -> None:
    [info] = artifacts(api, player_born(api, birth_date))
    assert info["definition"]["id"] == definition_id
    assert info["definition"]["name"] == name
    assert (info["artifact"]["x"], info["artifact"]["y"]) == (0, 0)
    assert info["character_id"] is None


def test_field_1_1_is_taken(api: TestClient) -> None:
    headers = player_born(api, "1990-05-05")
    r = api.post(
        f"{API}/game/inventory",
        headers=headers,
        json={"definition_id": 1, "x": 0, "y": 0},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "InvalidPlacementError"
    r = api.post(
        f"{API}/game/inventory",
        headers=headers,
        json={"definition_id": 1, "x": 1, "y": 0},
    )
    assert r.status_code == 201


def test_only_one_start_artifact(api: TestClient) -> None:
    headers = player_born(api, "1990-05-05")
    again = api.post(
        f"{API}/game/player", headers=headers, json={"nick": "Drugi", "avatar": 1}
    )
    assert again.status_code == 409
    assert len(artifacts(api, headers)) == 1
