"""Narzędzia tabelarycznych testów przypadków granicznych API.

Każdy przypadek (Case) to: endpoint, nazwa, przygotowanie stanu, treść
żądania i oczekiwany wynik. Jeden test parametryzowany (run_case) wykonuje
wszystkie przypadki z tabeli. Przygotowanie dostaje Ctx: świeżego gracza
z tokenem JWT i metody tworzące postacie, artefakty, przedmioty i wyprawę.

Metody Ctx zmieniające stan zwracają pusty słownik, więc w przygotowaniu
można je łączyć: lambda c: {**c.gold(999), "id": c.candidate()}.
"""

import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from sqlmodel import Session, select

from app import sqlmodule as game
from app.core.config import settings
from app.core.security import create_access_token
from app.models import User
from app.sqlmodule import helpers as h
from app.sqlmodule.models import (
    Artifact,
    Character,
    CharacterListEntry,
    InventoryItem,
    Player,
)
from tests.sqlmodule.conftest import add_character
from tests.utils.game import without_start_characters
from tests.utils.utils import random_email

TANK = 1
MAGE = 4
MISSING = 999_999  # id, którego na pewno nie ma
Setup = Callable[["Ctx"], dict[str, Any] | None]
Check = Callable[["Ctx", Response], None]


def ok(condition: bool, message: str = "") -> None:
    """assert do użycia w lambdach."""
    assert condition, message


def make_user(
    session: Session, *, superuser: bool = False, active: bool = True
) -> User:
    user = User(
        email=random_email(),
        hashed_password="nie-hasło",
        is_superuser=superuser,
        is_active=active,
    )
    session.add(user)
    session.commit()
    return user


def bearer(user_id: uuid.UUID | str, minutes: int = 10) -> dict[str, str]:
    token = create_access_token(str(user_id), timedelta(minutes=minutes))
    return {"Authorization": f"Bearer {token}"}


@dataclass
class Ctx:
    api: TestClient
    session: Session
    player_id: int
    email: str
    headers: dict[str, str]
    _admin: dict[str, str] | None = None
    _fresh: dict[str, str] | None = None
    vars: dict[str, Any] = field(default_factory=dict)  # wartości z przygotowania

    def do(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
        """Wywołuje funkcję logiki (session dokładana jako pierwszy argument)."""
        fn(self.session, *args, **kwargs)
        self.session.commit()
        return {}

    # --- gracz i użytkownicy ---------------------------------------------------

    @property
    def player(self) -> Player:
        self.session.expire_all()
        player = self.session.get(Player, self.player_id)
        assert player is not None
        return player

    def set(self, **fields: Any) -> dict[str, Any]:
        """Ustawia pola gracza wprost (z pominięciem logiki)."""
        player = self.player
        for name, value in fields.items():
            setattr(player, name, value)
        self.session.commit()
        return {}

    def gold(self, amount: int) -> dict[str, Any]:
        return self.set(gold=amount)

    def admin(self) -> dict[str, str]:
        if self._admin is None:
            self._admin = bearer(make_user(self.session, superuser=True).id)
        return self._admin

    def fresh(self) -> dict[str, str]:
        """Zalogowany użytkownik bez profilu gry."""
        if self._fresh is None:
            self._fresh = bearer(make_user(self.session).id)
        return self._fresh

    def fresh_profile(self) -> dict[str, Any]:
        r = self.api.post(
            f"{settings.API_V1_STR}/game/player",
            headers=self.fresh(),
            json={"nick": "Pierwszy", "avatar": 1},
        )
        assert r.status_code == 201, r.text
        return {}

    def other(self) -> int:
        """Drugi gracz; zwraca jego id."""
        user = make_user(self.session)
        player = game.create_player_profile(
            self.session, user.id, "Obcy", 1, rng=random.Random(3)
        )
        assert player.id is not None
        return player.id

    # --- postacie ----------------------------------------------------------------

    def char(
        self,
        list_type: str = "active",
        class_id: int = TANK,
        player_id: int | None = None,
        **fields: Any,
    ) -> int:
        owner = self.session.get(Player, player_id or self.player_id)
        assert owner is not None
        character = add_character(self.session, owner, list_type, class_id, **fields)
        assert character.id is not None
        return character.id

    def chars(self, count: int, list_type: str = "active", **fields: Any) -> list[int]:
        return [self.char(list_type, **fields) for _ in range(count)]

    def character(self, character_id: int) -> Character | None:
        self.session.expire_all()
        return self.session.get(Character, character_id)

    def entry(self, character_id: int) -> tuple[str, int] | None:
        self.session.expire_all()
        entry = self.session.get(CharacterListEntry, character_id)
        return (str(entry.list_type), entry.position) if entry else None

    def candidates(self, player_id: int | None = None) -> list[int]:
        self.session.expire_all()
        return [
            c.id or 0
            for c in h.characters_on_list(
                self.session, player_id or self.player_id, "recruitment"
            )
        ]

    def named(self, name: str, list_type: str = "active") -> int:
        """Postać o podanym imieniu (przez funkcję administratora)."""
        result = game.admin_create_character(
            self.session, self.player_id, list_type, name=name
        )
        return int(result.value)

    def name_of(self, character_id: int) -> str:
        character = self.character(character_id)
        assert character is not None
        return character.name

    def kill(self, character_id: int) -> dict[str, Any]:
        game.change_character_stats(
            self.session, self.player_id, character_id, health_delta=-1000
        )
        return {}

    # --- artefakty i przedmioty ---------------------------------------------------

    def artifact(
        self,
        definition_id: int = 1,
        player_id: int | None = None,
        wearer: int | None = None,
        at: tuple[int, int] | None = None,
    ) -> int:
        artifact = Artifact(
            player_id=player_id or self.player_id, definition_id=definition_id
        )
        if at is not None:  # pole ekwipunku (x, y)
            artifact.x, artifact.y = at
        self.session.add(artifact)
        self.session.commit()
        if wearer is not None:
            character = self.session.get(Character, wearer)
            assert character is not None
            character.artifact_id = artifact.id
            self.session.commit()
        assert artifact.id is not None
        return artifact.id

    def item(
        self,
        definition_id: int = 1,
        x: int = 0,
        y: int = 0,
        rotation: int = 0,
        player_id: int | None = None,
    ) -> int:
        item = game.add_inventory_item(
            self.session, player_id or self.player_id, definition_id, x, y, rotation
        )
        assert item.id is not None
        return item.id

    def items(self, player_id: int | None = None) -> list[InventoryItem]:
        self.session.expire_all()
        return list(
            self.session.exec(
                select(InventoryItem).where(
                    InventoryItem.player_id == (player_id or self.player_id)
                )
            ).all()
        )

    def artifacts(self) -> list[Artifact]:
        self.session.expire_all()
        return list(
            self.session.exec(
                select(Artifact).where(Artifact.player_id == self.player_id)
            ).all()
        )

    # --- wyprawa -------------------------------------------------------------------

    def start(self, count: int = 1, **fields: Any) -> list[int]:
        """Drużyna count postaci na liście expedition i start wyprawy."""
        party = self.chars(count, "expedition", **fields)
        game.start_expedition(self.session, self.player_id)
        return party

    def started(self, count: int = 1, **fields: Any) -> dict[str, Any]:
        self.start(count, **fields)
        return {}

    def stats(self) -> Any:
        return game.get_player_stats(self.session, self.player_id)


def make_ctx(api: TestClient, session: Session) -> Ctx:
    user = make_user(session)
    player = game.create_player_profile(
        session, user.id, "Gracz", 1, rng=random.Random(7)
    )
    assert player.id is not None
    without_start_characters(session, player.id)  # testy liczą od pustej drużyny
    return Ctx(
        api=api,
        session=session,
        player_id=player.id,
        email=user.email,
        headers=bearer(user.id),
    )


@dataclass
class Case:
    endpoint: str  # np. "POST /game/characters/{id}/recruit" (bez /api/v1)
    name: str
    setup: Setup | None = None  # zwraca parametry ścieżki; "json"/"query" nadpisują
    json: Any = None
    query: dict[str, Any] | None = None
    status: int = 200
    code: str | None = None  # oczekiwane pole "code" błędu gry
    check: Check | None = None
    user: str = "auto"  # auto | player | fresh | admin
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.endpoint} | {self.name}"


def run_case(case: Case, ctx: Ctx) -> None:
    params = dict(case.params)
    if case.setup is not None:
        params.update(case.setup(ctx) or {})
    ctx.vars = params
    body = params.get("json", case.json)
    query = params.get("query", case.query)
    method, path = case.endpoint.split(" ", 1)
    user = case.user
    if user == "auto":
        user = "admin" if path.startswith("/admin/") else "player"
    headers = {"player": ctx.headers, "fresh": ctx.fresh, "admin": ctx.admin}[user]
    if callable(headers):
        headers = headers()
    r = ctx.api.request(
        method,
        settings.API_V1_STR + path.format(**params),
        headers=headers,
        json=body,
        params=query,
    )
    assert r.status_code == case.status, f"{r.status_code}: {r.text}"
    if case.code is not None:
        assert r.json().get("code") == case.code, r.text
    if case.check is not None:
        ctx.session.expire_all()
        case.check(ctx, r)
