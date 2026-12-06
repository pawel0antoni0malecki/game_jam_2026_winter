"""Fixtures testów API gry.

Żądania idą przez TestClient, ale get_db jest podmienione na sesję w
transakcji wycofywanej po teście (savepoint), więc testy nie zostawiają
danych w bazie.
"""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.api.deps import get_db
from app.core.db import engine
from app.main import app


@pytest.fixture
def session() -> Generator[Session]:
    connection = engine.connect()
    outer = connection.begin()
    s = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield s
    finally:
        s.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def api(session: Session) -> Generator[TestClient]:
    app.dependency_overrides[get_db] = lambda: session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
