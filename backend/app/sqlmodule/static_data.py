"""Odczyt danych stałych z pliku seed_data.py (2.18).

Plik jest wczytywany raz (przy pierwszym użyciu), a dane są trzymane w pamięci
jako niemodyfikowalne frozen dataclass i krotki. Baza NIE jest źródłem do
odczytu danych stałych: seed_static_data tylko kopiuje część z nich do bazy
dla kluczy obcych.
"""

import importlib
from dataclasses import dataclass
from functools import cache

from app.sqlmodule import seed_data
from app.sqlmodule.exceptions import NotFoundError

Cell = tuple[int, int]


@dataclass(frozen=True)
class CharacterClassData:
    id: int
    name: str
    attack: int
    accuracy: int
    defense: int
    speed: int


@dataclass(frozen=True)
class SkillData:
    id: int
    class_id: int
    name: str
    description: str
    target: str
    power: float
    duration: int
    cooldown: int
    effects: str


@dataclass(frozen=True)
class EnemyData:
    id: int
    name: str
    level: int
    enemy_class: str
    is_boss: bool
    slots: int
    description: str
    health: int
    attack: int
    accuracy: int
    defense: int
    speed: int
    base_xp: int
    gold_min: int
    gold_max: int


@dataclass(frozen=True)
class EnemySkillData:
    id: int
    enemy_id: int
    name: str
    description: str
    target: str
    power: float
    duration: int
    cooldown: int
    effects: str


@dataclass(frozen=True)
class ArtifactDefinitionData:
    id: int
    name: str
    description: str
    effects: str


@dataclass(frozen=True)
class ItemDefinitionData:
    id: int
    name: str
    description: str
    shape: tuple[Cell, ...]
    effect: str


@dataclass(frozen=True)
class _StaticData:
    classes: tuple[CharacterClassData, ...]
    skills: tuple[SkillData, ...]
    enemies: tuple[EnemyData, ...]
    enemy_skills: tuple[EnemySkillData, ...]
    artifact_definitions: tuple[ArtifactDefinitionData, ...]
    item_definitions: tuple[ItemDefinitionData, ...]


@cache
def _load() -> _StaticData:
    """Wczytuje plik danych stałych raz i zamienia rekordy na obiekty."""
    return _StaticData(
        classes=tuple(CharacterClassData(**r) for r in seed_data.CHARACTER_CLASSES),
        skills=tuple(SkillData(**r) for r in seed_data.SKILLS),
        enemies=tuple(EnemyData(**r) for r in seed_data.ENEMIES),
        enemy_skills=tuple(EnemySkillData(**r) for r in seed_data.ENEMY_SKILLS),
        artifact_definitions=tuple(
            ArtifactDefinitionData(**r) for r in seed_data.ARTIFACT_DEFINITIONS
        ),
        item_definitions=tuple(
            ItemDefinitionData(
                id=r["id"],
                name=r["name"],
                description=r["description"],
                shape=tuple((dx, dy) for dx, dy in r["shape"]),
                effect=r["effect"],
            )
            for r in seed_data.ITEM_DEFINITIONS
        ),
    )


def get_classes() -> tuple[CharacterClassData, ...]:
    """Zwraca wszystkie klasy postaci w kolejności id."""
    return _load().classes


def get_class(class_id: int) -> CharacterClassData:
    """Zwraca klasę o danym id albo rzuca NotFoundError."""
    for character_class in _load().classes:
        if character_class.id == class_id:
            return character_class
    raise NotFoundError(f"Nie ma klasy o id {class_id}")


def get_skills(class_id: int) -> tuple[SkillData, ...]:
    """Zwraca 6 umiejętności klasy (NotFoundError, gdy klasa nie istnieje)."""
    get_class(class_id)
    return tuple(s for s in _load().skills if s.class_id == class_id)


def get_enemies(level: int, is_boss: bool | None = None) -> tuple[EnemyData, ...]:
    """Zwraca przeciwników o danym poziomie katalogowym (1-5).

    is_boss=None: wszyscy, True: tylko boss, False: tylko zwykli. Dla poziomu
    spoza katalogu zwraca pustą krotkę (dobór poziomu min(L, 5) robi gra, 2.18).
    """
    return tuple(
        e
        for e in _load().enemies
        if e.level == level and (is_boss is None or e.is_boss == is_boss)
    )


def get_enemy(enemy_id: int) -> EnemyData:
    """Zwraca przeciwnika o danym id albo rzuca NotFoundError."""
    for enemy in _load().enemies:
        if enemy.id == enemy_id:
            return enemy
    raise NotFoundError(f"Nie ma przeciwnika o id {enemy_id}")


def get_enemy_skills(enemy_id: int) -> tuple[EnemySkillData, ...]:
    """Zwraca umiejętności przeciwnika (bez ataku podstawowego, 2.12)."""
    get_enemy(enemy_id)
    return tuple(s for s in _load().enemy_skills if s.enemy_id == enemy_id)


def get_artifact_definitions() -> tuple[ArtifactDefinitionData, ...]:
    """Zwraca katalog artefaktów (4.6) w kolejności id."""
    return _load().artifact_definitions


def get_item_definitions() -> tuple[ItemDefinitionData, ...]:
    """Zwraca katalog przedmiotów (4.7) w kolejności id."""
    return _load().item_definitions


def get_skill(skill_id: int) -> SkillData:
    """Zwraca umiejętność o danym id albo rzuca NotFoundError."""
    for skill in _load().skills:
        if skill.id == skill_id:
            return skill
    raise NotFoundError(f"Nie ma umiejętności o id {skill_id}")


def get_artifact_definition(definition_id: int) -> ArtifactDefinitionData:
    """Zwraca definicję artefaktu albo rzuca NotFoundError."""
    for definition in _load().artifact_definitions:
        if definition.id == definition_id:
            return definition
    raise NotFoundError(f"Nie ma artefaktu o id {definition_id}")


def get_item_definition(definition_id: int) -> ItemDefinitionData:
    """Zwraca definicję przedmiotu albo rzuca NotFoundError."""
    for definition in _load().item_definitions:
        if definition.id == definition_id:
            return definition
    raise NotFoundError(f"Nie ma przedmiotu o id {definition_id}")


def reload_static_data() -> None:
    """Czyści pamięć podręczną; kolejny odczyt wczyta seed_data.py od nowa.

    Przeładowuje też sam moduł seed_data (zmiany w pliku bez restartu serwera).
    Używa jej tylko admin_reseed_static_data.
    """
    importlib.reload(seed_data)
    _load.cache_clear()
