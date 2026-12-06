"""Funkcje zapytań do bazy gry (sekcja 3).

Każda funkcja dostaje session (sqlmodel.Session) jako pierwszy argument
i nie tworzy własnej sesji (3.16). Na razie tylko seed_static_data (3.15);
pozostałe zapytania zostaną dopisane później.
"""

import json
import logging
from collections import Counter
from typing import Any

from sqlmodel import Session, SQLModel, select

from app.sqlmodule import config, static_data
from app.sqlmodule.exceptions import GameValidationError
from app.sqlmodule.models import (
    ArtifactDefinition,
    CharacterClass,
    ItemDefinition,
    Skill,
    SkillTarget,
)
from app.sqlmodule.rules import parse_effects

logger = logging.getLogger(__name__)

# 2.2: dokładnie te klasy, w tej kolejności id (6.4.2)
CLASS_NAMES = ("Tank", "Uzdrowiciel", "Łowca", "Mag", "Berserk", "Kleryk")
SKILLS_PER_CLASS = config.SKILLS_PER_CLASS
ARTIFACT_COUNT = 12  # 4.6, id 1-12
ITEM_COUNT = 11  # 4.7, id 1-11


def _check_ids(label: str, ids: list[int], expected_count: int) -> None:
    """Id w pliku muszą być kolejnymi liczbami 1..N (2.18)."""
    if ids != list(range(1, expected_count + 1)):
        raise GameValidationError(
            f"{label}: oczekiwano id 1-{expected_count} po kolei, jest {ids}"
        )


def _check_shape(name: str, shape: tuple[static_data.Cell, ...]) -> None:
    """Kształt przedmiotu: niepusty, bez powtórzeń, najmniejsze dx i dy = 0 (2.7)."""
    if not shape or len(set(shape)) != len(shape):
        raise GameValidationError(
            f"Przedmiot {name!r}: pusty kształt albo powtórzone komórki"
        )
    if min(dx for dx, _ in shape) != 0 or min(dy for _, dy in shape) != 0:
        raise GameValidationError(
            f"Przedmiot {name!r}: najmniejsze dx i dy muszą wynosić 0"
        )


def validate_static_data() -> None:
    """Sprawdza dane stałe z pliku (3.15, 2.18); przy rozbieżności ValueError."""
    classes = static_data.get_classes()
    _check_ids("Klasy", [c.id for c in classes], len(CLASS_NAMES))
    if tuple(c.name for c in classes) != CLASS_NAMES:
        raise GameValidationError(f"Klasy: oczekiwano {CLASS_NAMES}")

    skills = [s for c in classes for s in static_data.get_skills(c.id)]
    _check_ids("Umiejętności", [s.id for s in skills], len(classes) * SKILLS_PER_CLASS)
    per_class = Counter(s.class_id for s in skills)
    for c in classes:
        if per_class[c.id] != SKILLS_PER_CLASS:
            raise GameValidationError(
                f"Klasa {c.name!r} ma {per_class[c.id]} umiejętności, "
                f"oczekiwano {SKILLS_PER_CLASS}"
            )
    targets = {t.value for t in SkillTarget}
    for s in skills:
        if s.target not in targets:
            raise GameValidationError(
                f"Umiejętność {s.name!r}: nieznany target {s.target!r}"
            )
        parse_effects(s.effects)

    artifacts = static_data.get_artifact_definitions()
    _check_ids("Artefakty", [a.id for a in artifacts], ARTIFACT_COUNT)
    for a in artifacts:
        parse_effects(a.effects)

    items = static_data.get_item_definitions()
    _check_ids("Przedmioty", [i.id for i in items], ITEM_COUNT)
    for i in items:
        _check_shape(i.name, i.shape)
        parse_effects(i.effect)


def _shape_to_json(shape: tuple[static_data.Cell, ...]) -> str:
    """Kształt jako tekst JSON [[dx,dy],...] (6.4.8)."""
    return json.dumps([[dx, dy] for dx, dy in shape], separators=(",", ":"))


def _upsert(session: Session, model: type[SQLModel], rows: list[dict[str, Any]]) -> int:
    """Wstawia brakujące wiersze i aktualizuje istniejące (dopasowanie po id).

    Wierszy spoza pliku NIE usuwa (mogą być używane przez dane graczy, RESTRICT):
    rozbieżność jest zgłaszana w logu. Zwraca liczbę wierszy w tabeli.
    """
    file_ids = {row["id"] for row in rows}
    id_column = getattr(model, "id")  # noqa: B009 (model to dowolna tabela)
    db_ids = set(session.exec(select(id_column)).all())
    extra = db_ids - file_ids
    if extra:
        logger.warning(
            "Tabela %s: w bazie są id spoza pliku seed_data.py: %s",
            model.__tablename__,
            sorted(extra),
        )
    for row in rows:
        obj = session.get(model, row["id"])
        if obj is None:
            session.add(model(**row))
        else:
            for field, value in row.items():
                setattr(obj, field, value)
    session.flush()
    return len(db_ids | file_ids)


def seed_static_data(session: Session) -> dict[str, int]:
    """Kopiuje z pliku do bazy dane stałe potrzebne kluczom obcym (3.15).

    6 klas, 36 umiejętności, katalog artefaktów i katalog przedmiotów.
    Przeciwników nie ładuje (2.18). Idempotentna: powtórne wywołanie niczego
    nie duplikuje, a zmienione w pliku wartości aktualizuje (po id).
    Wierszy spoza pliku nie usuwa (tylko ostrzeżenie w logu).
    Jedna transakcja: commit, a przy błędzie rollback.
    Zwraca liczbę wierszy w każdej tabeli.
    """
    validate_static_data()
    counts: dict[str, int] = {}
    try:
        # kolejność z 6.6: character_class, skill, artifact_definition, item_definition
        counts["character_class"] = _upsert(
            session,
            CharacterClass,
            [vars(c) for c in static_data.get_classes()],
        )
        counts["skill"] = _upsert(
            session,
            Skill,
            [
                vars(s)
                for c in static_data.get_classes()
                for s in static_data.get_skills(c.id)
            ],
        )
        counts["artifact_definition"] = _upsert(
            session,
            ArtifactDefinition,
            [vars(a) for a in static_data.get_artifact_definitions()],
        )
        counts["item_definition"] = _upsert(
            session,
            ItemDefinition,
            [
                {**vars(i), "shape": _shape_to_json(i.shape)}
                for i in static_data.get_item_definitions()
            ],
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return counts
