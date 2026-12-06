"""Testy endpointów wyprawy (/game/expedition)."""

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.api.routes.test_game import error, new_player, player_of
from tests.sqlmodule.conftest import MAGE, add_character

API = f"{settings.API_V1_STR}/game"
EXP = f"{API}/expedition"


def test_full_expedition_flow(api: TestClient, session: Session) -> None:
    headers = new_player(api, session)
    player = player_of(session, api, headers)
    error(api.post(f"{EXP}/start", headers=headers, json={}), 400, "InvalidMoveError")
    hero = add_character(session, player, "expedition", health=20)
    mage = add_character(session, player, "expedition", class_id=MAGE, mana=10)
    home = add_character(session, player)
    assert api.get(EXP, headers=headers).json() is None

    r = api.post(f"{EXP}/start", headers=headers, json={"state": {"room": 1}})
    assert r.status_code == 200, r.text
    assert r.json()["expedition_level"] == 12 and len(r.json()["party"]) == 2
    error(
        api.post(f"{EXP}/start", headers=headers, json={}), 409, "ExpeditionActiveError"
    )
    error(
        api.post(f"{API}/characters/{home.id}/heal", headers=headers, json={}),
        409,
        "ExpeditionActiveError",
    )

    r = api.put(
        f"{EXP}/state", headers=headers, json={"state": {"room": 2, "map": [1, 2]}}
    )
    assert r.json()["state"] == {"room": 2, "map": [1, 2]}
    big = {"state": {"x": "a" * 100_001}}
    error(
        api.put(f"{EXP}/state", headers=headers, json=big), 422, "GameValidationError"
    )

    fight = {"fight_id": "room-2", "gold": 50, "xp": 1000}
    assert api.post(f"{EXP}/fights", headers=headers, json=fight).json() == {
        "gold": 150,  # złoto za walkę razy 3
        "xp": 1000,
        "died": [],
    }
    error(
        api.post(f"{EXP}/fights", headers=headers, json=fight),
        409,
        "DuplicateRequestError",
    )
    bad = {"fight_id": "x", "gold": -1, "xp": 0}
    assert api.post(f"{EXP}/fights", headers=headers, json=bad).status_code == 422

    api.post(
        f"{API}/characters/{mage.id}/stats", headers=headers, json={"mana_delta": -5}
    )
    assert api.post(f"{EXP}/mana-regen", headers=headers).json() == [
        {"character_id": mage.id, "mana": 100}
    ]
    r = api.post(f"{EXP}/evacuate/{hero.id}", headers=headers)
    assert r.json()["list_type"] == "active"
    assert api.get(EXP, headers=headers).json()["rewarded_fights"] == ["room-2"]

    r = api.post(f"{EXP}/finish", headers=headers, json={"success": True})
    assert r.status_code == 200, r.text
    end = r.json()
    assert end["character_level_ups"] == {str(mage.id): 2}
    assert len(end["artifacts"]) == 3 and len(end["chest_items"]) == 3
    assert len(end["recruitment"]) == 2
    error(
        api.post(f"{EXP}/finish", headers=headers, json={"success": True}),
        409,
        "NoActiveExpeditionError",
    )
    stats = api.get(f"{API}/player/stats", headers=headers).json()
    assert (
        stats["expeditions_won"],
        stats["fights_won"],
        stats["best_expedition_level"],
    ) == (
        1,
        1,
        12,
    )
