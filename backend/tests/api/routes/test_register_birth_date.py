"""Data urodzenia przy rejestracji (POST /users/signup).

Pole jest wymagane, w formacie RRRR-MM-DD, nie z przyszłości i nie sprzed
1900-01-01. Błędna data daje 422 i nie tworzy konta.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import MIN_BIRTH_DATE, User
from tests.utils.utils import random_email, random_lower_string

URL = f"{settings.API_V1_STR}/users/signup"


def body(**override: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "email": random_email(),
        "password": random_lower_string(),
        "full_name": "Gracz",
        "birth_date": "2000-01-31",
    }
    data.update(override)
    return {k: v for k, v in data.items() if v is not ...}


def user_exists(db: Session, email: str) -> bool:
    db.expire_all()
    return db.exec(select(User).where(User.email == email)).first() is not None


@pytest.mark.parametrize(
    "birth_date",
    [
        date.today().isoformat(),  # urodzony dziś
        MIN_BIRTH_DATE.isoformat(),  # dolna granica
        "2000-02-29",  # rok przestępny
    ],
)
def test_valid_birth_date_is_saved(
    client: TestClient, db: Session, birth_date: str
) -> None:
    data = body(birth_date=birth_date)
    r = client.post(URL, json=data)
    assert r.status_code == 200, r.text
    assert r.json()["birth_date"] == birth_date
    db.expire_all()
    user = db.exec(select(User).where(User.email == data["email"])).one()
    assert user.birth_date == date.fromisoformat(birth_date)


@pytest.mark.parametrize(
    ("label", "birth_date"),
    [
        ("brak pola", ...),
        ("null", None),
        ("pusty tekst", ""),
        ("jutro", (date.today() + timedelta(days=1)).isoformat()),
        ("dzień przed granicą", (MIN_BIRTH_DATE - timedelta(days=1)).isoformat()),
        ("nieistniejący dzień", "2001-02-29"),
        ("zły format", "31.01.2000"),
        ("tekst", "wczoraj"),
        ("data z godziną", "2000-01-31T12:30:00"),
    ],
)
def test_invalid_birth_date_is_rejected(
    client: TestClient, db: Session, label: str, birth_date: Any
) -> None:
    del label
    data = body(birth_date=birth_date)
    r = client.post(URL, json=data)
    assert r.status_code == 422, r.text
    assert not user_exists(db, data["email"])


def test_future_birth_date_message(client: TestClient) -> None:
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    r = client.post(URL, json=body(birth_date=tomorrow))
    assert r.status_code == 422
    assert "Data urodzenia nie może być z przyszłości" in r.text


def test_birth_date_visible_in_users_me(client: TestClient) -> None:
    data = body(birth_date="1985-12-24")
    assert client.post(URL, json=data).status_code == 200
    login = client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": data["email"], "password": data["password"]},
    )
    token = login.json()["access_token"]
    r = client.get(
        f"{settings.API_V1_STR}/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    assert r.json()["birth_date"] == "1985-12-24"


def test_superuser_without_birth_date(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    """Konta bez daty (np. administrator) dalej działają: pole jest puste."""
    r = client.get(f"{settings.API_V1_STR}/users/me", headers=superuser_token_headers)
    assert r.status_code == 200
    assert "birth_date" in r.json()
