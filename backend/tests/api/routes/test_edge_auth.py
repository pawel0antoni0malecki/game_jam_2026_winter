"""Przypadki graniczne wspólne dla wszystkich endpointów gry i administratora.

Lista endpointów pochodzi ze schematu OpenAPI, więc nowy endpoint dostaje te
testy automatycznie: token (brak, zepsuty, wygasły, zły klucz, nieistniejący
lub nieaktywny użytkownik), brak profilu albo uprawnień, błędne id w ścieżce
(tekst, 0, liczba większa niż kolumna INTEGER) i błędna treść żądania.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.main import app
from app.sqlmodule import config
from tests.api.routes.edge_support import bearer, make_ctx, make_user

PREFIX = settings.API_V1_STR
# Endpointy dostępne bez profilu gry (wystarczy zalogowany użytkownik).
NO_PROFILE = {
    "POST /game/player",
    "GET /game/leaderboard",
    "GET /game/catalog/classes",
    "GET /game/catalog/skills",
    "GET /game/catalog/enemies",
    "GET /game/catalog/artifacts",
    "GET /game/catalog/items",
    "GET /game/catalog/prices",
}
SAMPLE_BODY = {"POST /game/player": {"nick": "Gracz", "avatar": 1}}
TEXT_PARAMS = {"list_type": "active", "building": "tavern"}


@dataclass(frozen=True)
class Operation:
    method: str
    path: str  # bez prefiksu /api/v1, z nazwami parametrów z OpenAPI
    int_params: tuple[str, ...]
    text_params: tuple[str, ...]
    body_required: bool

    @property
    def endpoint(self) -> str:
        return f"{self.method} {self.path}"

    @property
    def admin(self) -> bool:
        return self.path.startswith("/admin/")

    def url(self, **override: Any) -> str:
        values: dict[str, Any] = dict.fromkeys(self.int_params, 1)
        values.update({p: TEXT_PARAMS[p] for p in self.text_params})
        values.update(override)
        return PREFIX + self.path.format(**values)


def operations() -> list[Operation]:
    result = []
    for path, methods in app.openapi()["paths"].items():
        short = path.removeprefix(PREFIX)
        if not short.startswith(("/game", "/admin/game")):
            continue
        for method, spec in methods.items():
            params = [p for p in spec.get("parameters", []) if p["in"] == "path"]
            int_params = tuple(
                p["name"] for p in params if p["schema"].get("type") == "integer"
            )
            text_params = tuple(
                p["name"] for p in params if p["name"] not in int_params
            )
            body = spec.get("requestBody", {}).get("required", False)
            result.append(
                Operation(method.upper(), short, int_params, text_params, body)
            )
    return result


OPERATIONS = operations()


def expired_token(user_id: Any) -> dict[str, str]:
    return bearer(user_id, minutes=-1)


def foreign_key_token(user_id: Any) -> dict[str, str]:
    payload = {"sub": str(user_id), "exp": datetime.now(UTC) + timedelta(minutes=5)}
    token = jwt.encode(
        payload, "to-nie-jest-klucz-serwera", algorithm=security.ALGORITHM
    )
    return {"Authorization": f"Bearer {token}"}


def send(
    api: TestClient, op: Operation, headers: dict[str, str] | None, **kw: Any
) -> Any:
    url = kw.pop("url", None) or op.url()
    return api.request(op.method, url, headers=headers, **kw)


def good_headers(op: Operation, session: Session, api: TestClient) -> dict[str, str]:
    """Nagłówki użytkownika, który ma prawo wywołać endpoint."""
    if op.admin:
        return bearer(make_user(session, superuser=True).id)
    if op.endpoint == "POST /game/player":
        return bearer(make_user(session).id)
    return make_ctx(api, session).headers


# --- autoryzacja: każdy endpoint ------------------------------------------------------

AUTH_CASES = [
    ("brak tokena", lambda s: None, 401),
    ("zepsuty token", lambda s: {"Authorization": "Bearer abc.def.ghi"}, 403),
    ("token bez Bearer", lambda s: {"Authorization": "abc"}, 401),
    ("wygasły token", lambda s: expired_token(make_user(s).id), 403),
    ("token podpisany innym kluczem", lambda s: foreign_key_token(make_user(s).id), 403),
    ("token nieistniejącego użytkownika", lambda s: bearer("00000000-0000-0000-0000-000000000000"), 404),
    ("token nieaktywnego użytkownika", lambda s: bearer(make_user(s, active=False).id), 400),
]  # fmt: skip


@pytest.mark.parametrize(
    ("op", "case"),
    [(op, case) for op in OPERATIONS for case in AUTH_CASES],
    ids=[f"{op.endpoint} | {case[0]}" for op in OPERATIONS for case in AUTH_CASES],
)
def test_auth(
    api: TestClient, session: Session, op: Operation, case: tuple[Any, ...]
) -> None:
    _, make_headers, status = case
    r = send(api, op, make_headers(session))
    assert r.status_code == status, r.text


# --- uprawnienia: profil gracza albo superuser ------------------------------------------


@pytest.mark.parametrize(
    "op", OPERATIONS, ids=[f"{o.endpoint} | uprawnienia" for o in OPERATIONS]
)
def test_permissions(api: TestClient, session: Session, op: Operation) -> None:
    if op.admin:
        # gracz z profilem, ale bez uprawnień administratora
        r = send(api, op, make_ctx(api, session).headers)
        assert r.status_code == 403, r.text
    elif op.endpoint in NO_PROFILE:
        # użytkownik bez profilu gry może wywołać endpoint
        r = send(
            api, op, bearer(make_user(session).id), json=SAMPLE_BODY.get(op.endpoint)
        )
        assert r.status_code in (200, 201), r.text
    else:
        # zalogowany, ale bez profilu gry
        r = send(api, op, bearer(make_user(session).id))
        assert r.status_code == 404, r.text
        assert r.json()["detail"] == "Player profile not found"


# --- błędne id w ścieżce --------------------------------------------------------------------

BAD_IDS = [
    ("tekst", "abc"),
    ("zero", 0),
    ("ujemne", -1),
    ("większe niż INTEGER", config.MAX_DB_INT + 1),
]
PATH_CASES = [(op, p, label, value) for op in OPERATIONS for p in op.int_params for label, value in BAD_IDS]  # fmt: skip


@pytest.mark.parametrize(
    ("op", "param", "label", "value"),
    PATH_CASES,
    ids=[f"{op.endpoint} | {p} {label}" for op, p, label, _ in PATH_CASES],
)
def test_bad_path_id(
    api: TestClient, session: Session, op: Operation, param: str, label: str, value: Any
) -> None:
    del label
    r = send(api, op, good_headers(op, session, api), url=op.url(**{param: value}))
    assert r.status_code == 422, r.text


@pytest.mark.parametrize(
    "op",
    [op for op in OPERATIONS if op.int_params],
    ids=[
        f"{op.endpoint} | id na granicy INTEGER" for op in OPERATIONS if op.int_params
    ],
)
def test_max_db_int_path_id_is_not_found(
    api: TestClient, session: Session, op: Operation
) -> None:
    """Największe poprawne id przechodzi walidację i daje błąd gry 4xx, nie 500.

    Zwykle 404; niektóre endpointy najpierw sprawdzają co innego (np. ewakuacja
    bez wyprawy daje 409), ale nigdy nie dochodzi do błędu bazy.
    """
    url = op.url(**dict.fromkeys(op.int_params, config.MAX_DB_INT))
    r = send(api, op, good_headers(op, session, api), url=url, json=valid_body(op))
    assert 400 <= r.status_code < 500, r.text
    assert "code" in r.json(), r.text


TEXT_CASES = [(op, p) for op in OPERATIONS for p in op.text_params]


@pytest.mark.parametrize(
    ("op", "param"),
    TEXT_CASES,
    ids=[f"{op.endpoint} | {p} spoza listy" for op, p in TEXT_CASES],
)
def test_bad_text_param(
    api: TestClient, session: Session, op: Operation, param: str
) -> None:
    r = send(api, op, good_headers(op, session, api), url=op.url(**{param: "nieznane"}))
    assert r.status_code == 422, r.text


# --- błędna treść żądania ------------------------------------------------------------------

BODY_OPS = [op for op in OPERATIONS if op.body_required]
BODY_CASES = [
    ("brak treści", {}),
    ("treść to lista", {"json": []}),
    ("treść to tekst", {"json": "tekst"}),
    (
        "niepoprawny JSON",
        {"content": b"{nie json", "headers": {"Content-Type": "application/json"}},
    ),
]


def valid_body(op: Operation) -> Any:
    """Najprostsza treść, która przechodzi walidację schematu (do testu id)."""
    bodies: dict[str, Any] = {
        "move": {"target_list": "active"},
        "artifact": {"artifact_id": 1},
        "upgrade": {"part": "weapon"},
        "heal": {},
        "stats": {},
        "position": {"x": 0, "y": 0},
        "check": {"x": 0, "y": 0},
        "use": {},
        "gold": {"amount": 1},
        "action": {"unit": "1-1", "skill_id": 0},
        "progress": {"level": 1},
        "artifacts": {"definition_id": 1},
        "items": {"definition_id": 1},
        "characters": {"list_type": "active"},
        "close": {"mode": "discard"},
        "reset": {"confirm": True},
    }
    if not op.body_required:
        return None
    last = op.path.rstrip("/").split("/")[-1]
    if "{" in last:
        last = op.path.split("/")[-2]
    if op.method == "PATCH":
        return {}
    if op.path.endswith("/buildings/{building}"):
        return {"level": 1}
    return bodies.get(last, {})


@pytest.mark.parametrize(
    ("op", "case"),
    [(op, c) for op in BODY_OPS for c in BODY_CASES],
    ids=[f"{op.endpoint} | {c[0]}" for op in BODY_OPS for c in BODY_CASES],
)
def test_bad_body(
    api: TestClient, session: Session, op: Operation, case: tuple[Any, ...]
) -> None:
    _, kwargs = case
    headers = good_headers(op, session, api)
    extra = dict(kwargs)
    if "headers" in extra:
        headers = {**headers, **extra.pop("headers")}
    r = send(api, op, headers, **extra)
    assert r.status_code == 422, r.text


def generic_counts() -> dict[str, int]:
    """Liczba testów z tego pliku dla każdego endpointu (do testu pokrycia)."""
    counts: dict[str, int] = {}
    for op in OPERATIONS:
        n = len(AUTH_CASES) + 1  # + uprawnienia
        n += len(op.int_params) * len(BAD_IDS) + (1 if op.int_params else 0)
        n += len(op.text_params)
        n += len(BODY_CASES) if op.body_required else 0
        counts[op.endpoint] = n
    return counts
