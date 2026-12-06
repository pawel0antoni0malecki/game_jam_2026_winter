"""Testy seed_static_data (3.15) na bazie testowej szablonu.

conftest.py wywołuje init_db, które już wywołało seed_static_data, więc baza
zawiera dane stałe z pliku. Sesja z tests/sqlmodule/conftest.py: commit
w seed_static_data zamyka tylko savepoint, a test na końcu jest wycofywany.
"""

import json

import pytest
from sqlalchemy import inspect
from sqlmodel import Session, func, select

from app.core.db import engine
from app.sqlmodule import seed_data, static_data
from app.sqlmodule.models import (
    ArtifactDefinition,
    CharacterClass,
    ItemDefinition,
    Skill,
)
from app.sqlmodule.queries import seed_static_data


def counts(session: Session) -> tuple[int, ...]:
    return tuple(
        session.exec(select(func.count()).select_from(model)).one()
        for model in (CharacterClass, Skill, ArtifactDefinition, ItemDefinition)
    )


def test_init_db_seeded_static_data(session: Session) -> None:
    assert counts(session) == (6, 36, 12, 11)


def test_db_rows_match_file(session: Session) -> None:
    for c in static_data.get_classes():
        row = session.get(CharacterClass, c.id)
        assert row is not None
        assert row.model_dump() == vars(c)
        for s in static_data.get_skills(c.id):
            skill_row = session.get(Skill, s.id)
            assert skill_row is not None
            assert skill_row.model_dump() == vars(s)
    for a in static_data.get_artifact_definitions():
        artifact_row = session.get(ArtifactDefinition, a.id)
        assert artifact_row is not None
        assert artifact_row.model_dump() == vars(a)
    for i in static_data.get_item_definitions():
        item_row = session.get(ItemDefinition, i.id)
        assert item_row is not None
        assert item_row.name == i.name
        assert item_row.effect == i.effect
        assert [tuple(cell) for cell in json.loads(item_row.shape)] == list(i.shape)


def test_item_shape_stored_as_json(session: Session) -> None:
    item = session.get(ItemDefinition, 8)
    assert item is not None
    assert item.shape == "[[0,0],[1,0],[0,1]]"


def test_enemies_not_in_db() -> None:
    tables = set(inspect(engine).get_table_names())
    assert not {"enemy", "enemy_skill"} & tables


def test_seed_is_idempotent(session: Session) -> None:
    seed_static_data(session)
    seed_static_data(session)
    assert counts(session) == (6, 36, 12, 11)


def test_seed_updates_changed_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """Zmieniona wartość w pliku aktualizuje istniejący wiersz (dopasowanie po id)."""
    classes = list(seed_data.CHARACTER_CLASSES)
    classes[0] = {**classes[0], "attack": 99}
    monkeypatch.setattr(seed_data, "CHARACTER_CLASSES", tuple(classes))
    static_data._load.cache_clear()
    try:
        with Session(engine) as s:
            seed_static_data(s)
        with Session(engine) as s:
            tank = s.get(CharacterClass, 1)
            assert tank is not None
            assert tank.attack == 99
    finally:
        monkeypatch.undo()
        static_data._load.cache_clear()
        with Session(engine) as s:
            seed_static_data(s)
    with Session(engine) as s:
        tank = s.get(CharacterClass, 1)
        assert tank is not None
        assert tank.attack == 12


def test_seed_keeps_rows_not_in_file_and_warns(
    session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """Rozbieżność plik/baza: ostrzeżenie w logu, wiersz zostaje (RESTRICT, reseed)."""
    session.add(
        CharacterClass(
            id=9500, name="Test Obca", attack=1, accuracy=1, defense=1, speed=1
        )
    )
    session.flush()
    with caplog.at_level("WARNING", logger="app.sqlmodule.queries"):
        result = seed_static_data(session)
    assert "9500" in caplog.text
    assert result["character_class"] == 7
    assert session.get(CharacterClass, 9500) is not None
    assert counts(session) == (7, 36, 12, 11)


def test_seed_with_invalid_file_writes_nothing(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seed_data, "SKILLS", seed_data.SKILLS[:-1])
    static_data._load.cache_clear()
    try:
        with pytest.raises(ValueError):
            seed_static_data(session)
    finally:
        monkeypatch.undo()
        static_data._load.cache_clear()
    assert counts(session) == (6, 36, 12, 11)
