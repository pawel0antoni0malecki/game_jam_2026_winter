"""Testy danych stałych z pliku (seed_data.py, static_data.py) i parse_effects.

Bez zapisu do bazy: sprawdzają zgodność danych z sekcją 4 dokumentacji.
"""

from collections.abc import Generator
from dataclasses import FrozenInstanceError

import pytest

from app.sqlmodule import seed_data, static_data
from app.sqlmodule.exceptions import NotFoundError
from app.sqlmodule.queries import validate_static_data
from app.sqlmodule.rules import parse_effects


@pytest.fixture
def fresh_cache() -> Generator[None]:
    """Czyści pamięć podręczną static_data przed testem i po nim."""
    static_data._load.cache_clear()
    yield
    static_data._load.cache_clear()


# --- parse_effects (2.15) -------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", {}),
        ("-", {}),
        ("taunt=1", {"taunt": 1.0}),
        ("slow=30; aggro_chance=0.70", {"slow": 30.0, "aggro_chance": 0.7}),
        ("psyche_per_fight=+8", {"psyche_per_fight": 8.0}),
        (
            "damage_dealt_mult=1.25; psyche_per_fight=-5",
            {"damage_dealt_mult": 1.25, "psyche_per_fight": -5.0},
        ),
        (
            "heal_health=30; target=character",
            {"heal_health": 30.0, "target": "character"},
        ),
        ("a=1;b=2;", {"a": 1.0, "b": 2.0}),
    ],
)
def test_parse_effects(text: str, expected: dict[str, float | str]) -> None:
    assert parse_effects(text) == expected


@pytest.mark.parametrize("text", ["taunt", "=1", "taunt=", "a=1; a=2"])
def test_parse_effects_invalid(text: str) -> None:
    with pytest.raises(ValueError):
        parse_effects(text)


# --- klasy i umiejętności (4.1, 4.2, 6.8) ----------------------------------------


@pytest.mark.parametrize(
    ("class_id", "name", "attack", "accuracy", "defense", "speed"),
    [
        (1, "Tank", 12, 80, 30, 3),
        (2, "Uzdrowiciel", 6, 75, 10, 6),
        (3, "Łowca", 18, 90, 10, 8),
        (4, "Mag", 22, 85, 5, 5),
        (5, "Berserk", 20, 75, 15, 7),
        (6, "Kleryk", 10, 80, 15, 4),
    ],
)
def test_class_stats(
    class_id: int, name: str, attack: int, accuracy: int, defense: int, speed: int
) -> None:
    c = static_data.get_class(class_id)
    assert (c.name, c.attack, c.accuracy, c.defense, c.speed) == (
        name,
        attack,
        accuracy,
        defense,
        speed,
    )


def test_six_classes_with_six_skills_each() -> None:
    classes = static_data.get_classes()
    assert len(classes) == 6
    all_skills = [s for c in classes for s in static_data.get_skills(c.id)]
    assert len(all_skills) == 36
    assert [s.id for s in all_skills] == list(range(1, 37))
    for c in classes:
        assert len(static_data.get_skills(c.id)) == 6


def test_skill_names_keep_original_spelling() -> None:
    names = {
        s.name for c in static_data.get_classes() for s in static_data.get_skills(c.id)
    }
    assert {"Żelazna Bastion", "Kojaca Fala", "Przeniesienie"} <= names


def test_example_skill_row_matches_doc() -> None:
    """Przykład wiersza z końca sekcji 6."""
    s = static_data.get_skills(1)[0]
    assert s.id == 1
    assert s.name == "Prowokacja"
    assert s.description == (
        "Wydajesz bojowy okrzyk, zmuszając wszystkich pobliskich wrogów "
        "do skupienia ataków wyłącznie na tobie przez 2 tury."
    )
    assert (s.target, s.power, s.duration, s.cooldown, s.effects) == (
        "enemies",
        0.0,
        2,
        4,
        "taunt=1",
    )


def test_skill_without_effects_is_empty_text() -> None:
    """6.1: "-" w effects zapisujemy jako "" (Wir Ostrzy)."""
    wir = next(s for s in static_data.get_skills(5) if s.name == "Wir Ostrzy")
    assert wir.effects == ""


def test_mage_mana_costs() -> None:
    """4.8: koszty many umiejętności maga."""
    costs = {
        s.name: parse_effects(s.effects)["mana_cost"] for s in static_data.get_skills(4)
    }
    assert costs == {
        "Kula Ognia": 20,
        "Łańcuch Błyskawic": 25,
        "Lodowa Nova": 30,
        "Teleportacja": 20,
        "Tarcza Many": 15,
        "Burza Meteorów": 50,
    }


def test_all_effects_parse() -> None:
    texts = [
        s.effects
        for c in static_data.get_classes()
        for s in static_data.get_skills(c.id)
    ]
    texts += [s["effects"] for s in seed_data.ENEMY_SKILLS]
    texts += [a.effects for a in static_data.get_artifact_definitions()]
    texts += [i.effect for i in static_data.get_item_definitions()]
    for text in texts:
        parse_effects(text)


# --- przeciwnicy (2.12, 4.3-4.5) --------------------------------------------------


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_each_level_has_two_regular_enemies_and_one_boss(level: int) -> None:
    regular = static_data.get_enemies(level, is_boss=False)
    bosses = static_data.get_enemies(level, is_boss=True)
    assert len(regular) == 2
    assert len(bosses) == 1
    assert len(static_data.get_enemies(level)) == 3
    # boss liczy się za 2 miejsca: razem 4 miejsca na poziom
    assert sum(e.slots for e in regular) + bosses[0].slots == 4


def test_enemies_outside_catalog_level() -> None:
    assert static_data.get_enemies(6) == ()
    assert static_data.get_enemies(0) == ()


def test_regular_enemy_stats_follow_level_formula() -> None:
    """4.4: statystyki policzone ze wzoru z 4.3 i szablonu klasy."""
    for enemy in static_data.get_enemies(1) + tuple(
        e for level in range(2, 6) for e in static_data.get_enemies(level, False)
    ):
        if enemy.is_boss:
            continue
        t = seed_data.ENEMY_CLASS_TEMPLATES[enemy.enemy_class]
        lvl = enemy.level
        mult = 1 + 0.15 * (lvl - 1)
        assert enemy.health == round(t["health"] * mult), enemy.name
        assert enemy.attack == round(t["attack"] * mult), enemy.name
        assert enemy.accuracy == min(95, t["accuracy"] + 2 * (lvl - 1)), enemy.name
        assert enemy.defense == min(60, t["defense"] + 2 * (lvl - 1)), enemy.name
        assert enemy.speed == t["speed"], enemy.name
        assert (enemy.base_xp, enemy.gold_min, enemy.gold_max) == (
            t["base_xp"],
            t["gold_min"],
            t["gold_max"],
        )
        assert enemy.slots == 1


@pytest.mark.parametrize(
    ("level", "name", "stats"),
    [
        (1, "Grizlak, Król Szczurów", (300, 18, 85, 20, 5)),
        (2, "Wódz Krwawy Kieł", (375, 21, 87, 23, 5)),
        (3, "Ilvara, Nekromantka", (450, 24, 89, 26, 6)),
        (4, "Garrok, Strażnik Bramy", (525, 27, 91, 29, 4)),
        (5, "Morvath, Pan Otchłani", (600, 30, 93, 32, 7)),
    ],
)
def test_bosses(level: int, name: str, stats: tuple[int, ...]) -> None:
    (boss,) = static_data.get_enemies(level, is_boss=True)
    assert boss.name == name
    assert (boss.health, boss.attack, boss.accuracy, boss.defense, boss.speed) == stats
    assert (boss.enemy_class, boss.slots, boss.base_xp) == ("Boss", 2, 300)
    assert (boss.gold_min, boss.gold_max) == (500, 900)
    for section in ("Wygląd:", "Historia:", "Miejsce walki:", "Zachowanie:", "Faza 2:"):
        assert section in boss.description
    assert len(static_data.get_enemy_skills(boss.id)) == 3


def test_regular_enemies_have_one_skill() -> None:
    for level in range(1, 6):
        for enemy in static_data.get_enemies(level, is_boss=False):
            assert len(static_data.get_enemy_skills(enemy.id)) == 1


def test_enemy_ids_and_names_unique() -> None:
    enemies = seed_data.ENEMIES
    assert [e["id"] for e in enemies] == list(range(1, 16))
    assert len({e["name"] for e in enemies}) == 15
    assert [s["id"] for s in seed_data.ENEMY_SKILLS] == list(range(1, 26))


def test_enemy_skill_targets() -> None:
    allowed = {"self", "ally", "allies", "enemy", "enemies", "enemies_allies"}
    assert {s["target"] for s in seed_data.ENEMY_SKILLS} <= allowed


def test_psyche_damage_skills() -> None:
    """2.13: spadek psychiki pochodzi z umiejętności z psyche_damage."""
    szept = static_data.get_enemy_skills(4)[0]
    assert szept.name == "Szept Szaleństwa"
    assert parse_effects(szept.effects) == {"psyche_damage": 12.0}


def test_get_enemy() -> None:
    assert static_data.get_enemy(1).name == "Szkielet Wartownik"
    with pytest.raises(NotFoundError):
        static_data.get_enemy(999)
    with pytest.raises(NotFoundError):
        static_data.get_enemy_skills(999)


# --- artefakty i przedmioty (4.6, 4.7) ------------------------------------------


def test_artifacts() -> None:
    artifacts = static_data.get_artifact_definitions()
    assert [a.id for a in artifacts] == list(range(1, 13))
    assert artifacts[0].name == "Amulet Strażnika Krypt"
    assert parse_effects(artifacts[3].effects) == {"psyche_per_fight": 8.0}
    assert parse_effects(artifacts[11].effects) == {
        "min_health": 1.0,
        "once_per_fight": 1.0,
    }


def test_items() -> None:
    items = static_data.get_item_definitions()
    assert [i.id for i in items] == list(range(1, 12))
    for item in items:
        assert min(dx for dx, _ in item.shape) == 0
        assert min(dy for _, dy in item.shape) == 0
    assert items[10].name == "Kryształowa Fiolka"
    assert items[10].shape == ((1, 0), (2, 0), (0, 1), (1, 1))
    assert parse_effects(items[7].effect) == {
        "damage_all_enemies": 40.0,
        "in_combat": 1.0,
    }


# --- static_data: odczyt ----------------------------------------------------------


def test_get_class_unknown() -> None:
    with pytest.raises(NotFoundError):
        static_data.get_class(7)
    with pytest.raises(NotFoundError):
        static_data.get_skills(0)


def test_static_data_is_immutable() -> None:
    c = static_data.get_class(1)
    with pytest.raises(FrozenInstanceError):
        c.attack = 999  # type: ignore[misc]
    assert isinstance(static_data.get_classes(), tuple)


def test_file_is_loaded_once() -> None:
    assert static_data.get_classes() is static_data.get_classes()


# --- validate_static_data (3.15) --------------------------------------------------


def test_validate_static_data_passes() -> None:
    validate_static_data()


def test_validate_detects_missing_skill(
    monkeypatch: pytest.MonkeyPatch,
    fresh_cache: None,  # noqa: ARG001
) -> None:
    monkeypatch.setattr(seed_data, "SKILLS", seed_data.SKILLS[:-1])
    with pytest.raises(ValueError):
        validate_static_data()


def test_validate_detects_wrong_class_name(
    monkeypatch: pytest.MonkeyPatch,
    fresh_cache: None,  # noqa: ARG001
) -> None:
    classes = list(seed_data.CHARACTER_CLASSES)
    classes[0] = {**classes[0], "name": "Czołg"}
    monkeypatch.setattr(seed_data, "CHARACTER_CLASSES", tuple(classes))
    with pytest.raises(ValueError):
        validate_static_data()


def test_validate_detects_bad_item_shape(
    monkeypatch: pytest.MonkeyPatch,
    fresh_cache: None,  # noqa: ARG001
) -> None:
    items = list(seed_data.ITEM_DEFINITIONS)
    items[0] = {**items[0], "shape": ((1, 1),)}
    monkeypatch.setattr(seed_data, "ITEM_DEFINITIONS", tuple(items))
    with pytest.raises(ValueError):
        validate_static_data()
