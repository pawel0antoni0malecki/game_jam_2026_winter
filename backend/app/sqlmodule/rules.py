"""Czyste funkcje reguł gry, bez dostępu do bazy (2.2).

Używa ich serwer, a część także klient. Wszystkie stałe pochodzą z config.py.
"""

import math
from collections.abc import Callable, Iterable, Sequence
from fractions import Fraction
from typing import Any, Protocol

from app.sqlmodule import config
from app.sqlmodule.exceptions import GameValidationError
from app.sqlmodule.static_data import CharacterClassData

Cell = tuple[int, int]


# --- efekty ---------------------------------------------------------------------


def parse_effects(text: str) -> dict[str, float | str]:
    """Wczytuje tekst efektów "klucz=wartość; ..." do słownika.

    Wartości liczbowe (także ze znakiem, np. "+8" lub "-5") zwraca jako float.
    Wartości tekstowe (np. target=character w przedmiotach, 4.7) zostają
    tekstem. Pusty tekst ("", w dokumentacji "-") daje pusty słownik.
    Błędny wpis (bez "=", pusty klucz, powtórzony klucz): ValueError.
    """
    effects: dict[str, float | str] = {}
    if text.strip() in ("", "-"):
        return effects
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        key, sep, raw_value = part.partition("=")
        key, raw_value = key.strip(), raw_value.strip()
        if not sep or not key or not raw_value:
            raise GameValidationError(f"Błędny efekt {part!r} w {text!r}")
        if key in effects:
            raise GameValidationError(f"Powtórzony klucz efektu {key!r} w {text!r}")
        try:
            effects[key] = float(raw_value)
        except ValueError:
            effects[key] = raw_value
    return effects


def effect_number(effects: dict[str, float | str], key: str, default: float) -> float:
    """Liczbowa wartość efektu albo default, gdy klucza nie ma."""
    value = effects.get(key, default)
    return float(value) if not isinstance(value, str) else default


# --- liczby ---------------------------------------------------------------------


def ceil_mul(value: int, multiplier: float) -> int:
    """value * multiplier zaokrąglone w górę (dokładnie, bez błędów float)."""
    exact = Fraction(value) * Fraction(str(multiplier))
    return math.ceil(exact)


def _required(base: int, level: int) -> int:
    if level < 2:
        raise GameValidationError("Wymagane xp liczy się od poziomu 2")
    mult = Fraction(str(config.LEVEL_XP_MULTIPLIER))
    return math.ceil(base * mult ** (level - 2))


def xp_required(level: int) -> int:
    """Xp potrzebne postaci do wejścia na poziom level (od 2): 1000, 1500, 2250..."""
    return _required(config.BASE_LEVEL_XP, level)


def player_xp_required(level: int) -> int:
    """Xp potrzebne graczowi do wejścia na poziom level (od 2): 10000, 15000..."""
    return _required(config.PLAYER_BASE_LEVEL_XP, level)


def apply_level_ups(
    level: int, xp: int, required: Callable[[int], int] = xp_required
) -> tuple[int, int, int]:
    """Awans wg 2.10: zwraca (nowy poziom, pozostałe xp, zdobyte poziomy)."""
    gained = 0
    while xp >= required(level + 1):
        xp -= required(level + 1)
        level += 1
        gained += 1
    return level, xp, gained


def player_level_reward(level: int) -> tuple[int, int]:
    """Nagroda za wejście na poziom gracza: (złoto, liczba artefaktów)."""
    gold = config.PLAYER_LEVEL_GOLD_REWARD * level
    artifacts = 1 if level % config.PLAYER_LEVEL_ARTIFACT_EVERY == 0 else 0
    return gold, artifacts


# --- psychika, zdrowie, leczenie -------------------------------------------------


def psyche_modifiers(psyche: int) -> tuple[float, float]:
    """(mnożnik obrażeń, modyfikator szansy trafienia) z psychiki (2.3)."""
    steps = max(0, (config.MAX_PSYCHE - psyche) // config.PSYCHE_STEP)
    damage = 1 + config.DAMAGE_BONUS_PER_STEP * steps
    hit = -config.HIT_PENALTY_PER_STEP * steps
    return round(damage, 10), round(hit, 10)


def is_near_death(health: int, psyche: int) -> bool:
    """Zdrowie lub psychika <= NEAR_DEATH_THRESHOLD maksimum (2.11)."""
    return (
        health <= config.NEAR_DEATH_THRESHOLD * config.MAX_HEALTH
        or psyche <= config.NEAR_DEATH_THRESHOLD * config.MAX_PSYCHE
    )


def heal_cost(missing_health: int, missing_psyche: int) -> int:
    """Koszt leczenia za złoto: stała cena za całe leczenie zdrowia
    (lecznica) i za całe leczenie psychiki (psychiatryk), niezależnie od
    tego, ile brakuje; 0 za to, czego nie brakuje."""
    health = config.HEAL_HEALTH_COST if missing_health > 0 else 0
    psyche = config.HEAL_PSYCHE_COST if missing_psyche > 0 else 0
    return health + psyche


# --- ekwipunek ------------------------------------------------------------------


def rotated_shape(shape: Iterable[Cell], rotation: int) -> list[Cell]:
    """Obrót o rotation * 90 stopni zgodnie z ruchem wskazówek zegara (2.7).

    Każdy obrót zamienia (dx, dy) na (-dy, dx), potem kształt jest przesuwany
    tak, by najmniejsze dx i dy wynosiły 0. Wynik posortowany.
    """
    if rotation not in (0, 1, 2, 3):
        raise GameValidationError("rotation musi być 0, 1, 2 lub 3")
    cells = [(int(dx), int(dy)) for dx, dy in shape]
    for _ in range(rotation):
        cells = [(-dy, dx) for dx, dy in cells]
    min_x = min(dx for dx, _ in cells)
    min_y = min(dy for _, dy in cells)
    return sorted((dx - min_x, dy - min_y) for dx, dy in cells)


def placement_cells(shape: Iterable[Cell], x: int, y: int, rotation: int) -> list[Cell]:
    """Komórki siatki zajęte przez przedmiot z lewym górnym rogiem w (x, y)."""
    return [(x + dx, y + dy) for dx, dy in rotated_shape(shape, rotation)]


def placement_fits(cells: Iterable[Cell], occupied: set[Cell]) -> bool:
    """Wszystkie komórki w siatce 12 x 8 i żadna nie jest zajęta."""
    for cx, cy in cells:
        if not (0 <= cx < config.INVENTORY_WIDTH and 0 <= cy < config.INVENTORY_HEIGHT):
            return False
        if (cx, cy) in occupied:
            return False
    return True


# --- listy i wyprawa --------------------------------------------------------------


class _PlayerLimits(Protocol):
    infirmary_capacity: int
    psychiatric_capacity: int
    tavern_level: int


class _PartyMember(Protocol):
    level: int
    weapon_level: int
    armor_level: int


def list_limit(list_type: str, player: _PlayerLimits) -> int:
    """Limit liczby postaci na liście (2.4)."""
    if list_type == "active":
        return config.MAX_OWNED_CHARACTERS
    if list_type == "expedition":
        return config.MAX_EXPEDITION_SIZE
    if list_type == "infirmary":
        return player.infirmary_capacity
    if list_type == "psychiatric":
        return player.psychiatric_capacity
    if list_type == "recruitment":
        levels = config.TAVERN_LIMITS
        return levels.get(player.tavern_level, levels[max(levels)])
    raise GameValidationError(f"Nieznana lista {list_type!r}")


def expedition_level(party: Sequence[_PartyMember]) -> int:
    """ceil(średnia(level + weapon_level + armor_level) * 4), co najmniej 1 (2.11)."""
    if not party:
        raise GameValidationError("Drużyna nie może być pusta")
    total = sum(m.level + m.weapon_level + m.armor_level for m in party)
    level = -(-total * config.EXPEDITION_LEVEL_MULTIPLIER // len(party))
    return max(config.MIN_EXPEDITION_LEVEL, level)


# --- statystyki bojowe ------------------------------------------------------------


def character_combat_stats(
    character_class: CharacterClassData,
    level: int,
    weapon_level: int,
    armor_level: int,
    psyche: int,
    artifact_effects: dict[str, float | str] | None = None,
) -> dict[str, Any]:
    """Statystyki bojowe postaci (2.13, 2.15 B).

    attack: atak klasy z bonusem za poziom postaci; damage_dealt_mult zbiera
    bonus broni, psychiki i artefaktu (moc umiejętności i obronę celu dolicza
    klient). defense do MAX_CHARACTER_DEFENSE, accuracy 0-100.
    """
    fx = artifact_effects or {}
    psyche_damage, psyche_hit = psyche_modifiers(psyche)
    attack = character_class.attack * (
        1 + config.CHARACTER_LEVEL_ATTACK_BONUS * (level - 1)
    )
    damage_dealt = (
        (1 + config.WEAPON_DAMAGE_BONUS_PER_LEVEL * (weapon_level - 1))
        * psyche_damage
        * effect_number(fx, "damage_dealt_mult", 1.0)
    )
    defense = (
        character_class.defense
        + config.ARMOR_DEFENSE_BONUS_PER_LEVEL * (armor_level - 1)
        + effect_number(fx, "defense_bonus", 0.0)
    )
    accuracy = (
        character_class.accuracy
        + 100 * psyche_hit
        + effect_number(fx, "accuracy_bonus", 0.0)
    )
    return {
        "attack": round(attack, 4),
        "accuracy": round(min(100.0, max(0.0, accuracy)), 4),
        "defense": round(min(float(config.MAX_CHARACTER_DEFENSE), defense), 4),
        "speed": round(
            character_class.speed + effect_number(fx, "speed_bonus", 0.0), 4
        ),
        "damage_dealt_mult": round(damage_dealt, 4),
        "damage_taken_mult": round(effect_number(fx, "damage_taken_mult", 1.0), 4),
        "reflect_damage": round(effect_number(fx, "reflect_damage", 0.0), 4),
    }
