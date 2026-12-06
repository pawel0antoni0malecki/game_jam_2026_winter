"""Funkcje wewnętrzne sqlmodule (2.2). Nie robią commita.

Funkcje publiczne (w pozostałych plikach) są owinięte w @transactional:
jedna transakcja, commit na końcu, rollback przy każdym błędzie (2.0 pkt 4).
"""

import json
import random
from collections.abc import Callable
from datetime import UTC, datetime
from functools import update_wrapper
from typing import Concatenate

import sqlalchemy as sa
from sqlmodel import Session, col, func, select

from app.sqlmodule import config, static_data
from app.sqlmodule.exceptions import (
    ExpeditionActiveError,
    GameValidationError,
    InsufficientGoldError,
    InsufficientManaError,
    InvalidMoveError,
    ListFullError,
    NoActiveExpeditionError,
    NoNamesAvailableError,
    NotFoundError,
)
from app.sqlmodule.models import (
    Artifact,
    CemeteryEntry,
    Character,
    CharacterListEntry,
    CharacterSkill,
    ExpeditionState,
    Player,
    PlayerStats,
)
from app.sqlmodule.names import available_names
from app.sqlmodule.results import StatsResult
from app.sqlmodule.rules import ceil_mul, effect_number, list_limit, parse_effects

# Tabela "user" z szablonu jako sama tabela SQL (bez importu app.models, żeby
# nie tworzyć cyklu importów: app.models importuje modele sqlmodule).
USER_TABLE = sa.table(
    "user",
    sa.column("id", sa.Uuid),
    sa.column("email", sa.String),
    sa.column("birth_date", sa.Date),
)


def transactional[**P, R](
    fn: Callable[Concatenate[Session, P], R],
) -> Callable[Concatenate[Session, P], R]:
    """Funkcja publiczna = jedna transakcja: commit albo rollback (2.0 pkt 4)."""

    def wrapper(session: Session, /, *args: P.args, **kwargs: P.kwargs) -> R:
        try:
            result = fn(session, *args, **kwargs)
            session.commit()
            return result
        except Exception:
            session.rollback()
            raise

    update_wrapper(wrapper, fn)
    return wrapper


def utc_now() -> datetime:
    return datetime.now(UTC)


def get_rng(rng: random.Random | None) -> random.Random:
    return rng if rng is not None else random.Random()


# --- walidacja argumentów ------------------------------------------------------


def validate_list_type(list_type: str) -> str:
    if list_type not in config.LIST_TYPES:
        raise GameValidationError(f"Nieznana lista {list_type!r}")
    return list_type


def validate_nick(nick: str) -> str:
    """Nick po obcięciu spacji: niepusty i najwyżej NICK_MAX_LENGTH znaków."""
    if not isinstance(nick, str):
        raise GameValidationError("Nick musi być tekstem")
    nick = nick.strip()
    if not nick:
        raise GameValidationError("Nick nie może być pusty")
    if len(nick) > config.NICK_MAX_LENGTH:
        raise GameValidationError(
            f"Nick może mieć najwyżej {config.NICK_MAX_LENGTH} znaków"
        )
    return nick


def validate_rotation(rotation: int) -> int:
    if rotation not in (0, 1, 2, 3) or isinstance(rotation, bool):
        raise GameValidationError("rotation musi być 0, 1, 2 lub 3")
    return rotation


def validate_state_json(state: str) -> str:
    """Stan wyprawy: obiekt JSON do EXPEDITION_STATE_MAX_BYTES bajtów."""
    if not isinstance(state, str):
        raise GameValidationError("Stan wyprawy musi być tekstem JSON")
    if len(state.encode()) > config.EXPEDITION_STATE_MAX_BYTES:
        raise GameValidationError(
            f"Stan wyprawy przekracza {config.EXPEDITION_STATE_MAX_BYTES} bajtów"
        )
    try:
        parsed = json.loads(state)
    except json.JSONDecodeError as exc:
        raise GameValidationError(
            f"Stan wyprawy nie jest poprawnym JSON: {exc}"
        ) from None
    if not isinstance(parsed, dict):
        raise GameValidationError("Stan wyprawy musi być obiektem JSON")
    return state


# --- pobieranie z kontrolą własności ---------------------------------------------


def get_player(session: Session, player_id: int, lock: bool = False) -> Player:
    """Gracz albo NotFoundError; lock=True: SELECT ... FOR UPDATE (2.0 pkt 9)."""
    statement = select(Player).where(Player.id == player_id)
    if lock:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )
    player = session.exec(statement).first()
    if player is None:
        raise NotFoundError(f"Nie ma gracza o id {player_id}")
    return player


def get_character(session: Session, player_id: int, character_id: int) -> Character:
    """Postać gracza albo NotFoundError (bez zdradzania cudzych postaci)."""
    character = session.get(Character, character_id)
    if character is None or character.player_id != player_id:
        raise NotFoundError(f"Nie ma postaci o id {character_id}")
    return character


def get_entry(session: Session, character: Character) -> CharacterListEntry:
    entry = session.get(CharacterListEntry, character.id)
    if entry is None:
        raise InvalidMoveError(f"Postać {character.id} nie jest na żadnej liście")
    return entry


def get_artifact(session: Session, player_id: int, artifact_id: int) -> Artifact:
    artifact = session.get(Artifact, artifact_id)
    if artifact is None or artifact.player_id != player_id:
        raise NotFoundError(f"Nie ma artefaktu o id {artifact_id}")
    return artifact


def is_mage(class_id: int) -> bool:
    return static_data.get_class(class_id).name == config.MAGE_CLASS_NAME


def spend_gold(player: Player, amount: int) -> None:
    if player.gold < amount:
        raise InsufficientGoldError(f"Potrzeba {amount} złota, gracz ma {player.gold}")
    player.gold -= amount


# --- listy ----------------------------------------------------------------------


def characters_on_list(
    session: Session, player_id: int, list_type: str
) -> list[Character]:
    """Postacie z listy, posortowane według miejsca."""
    statement = (
        select(Character)
        .join(CharacterListEntry, col(CharacterListEntry.character_id) == Character.id)
        .where(
            CharacterListEntry.player_id == player_id,
            CharacterListEntry.list_type == list_type,
        )
        .order_by(col(CharacterListEntry.position))
    )
    return list(session.exec(statement).all())


def count_on_list(session: Session, player_id: int, list_type: str) -> int:
    statement = (
        select(func.count())
        .select_from(CharacterListEntry)
        .where(
            CharacterListEntry.player_id == player_id,
            CharacterListEntry.list_type == list_type,
        )
    )
    return session.exec(statement).one()


def positions_on_list(session: Session, player_id: int, list_type: str) -> set[int]:
    statement = select(CharacterListEntry.position).where(
        CharacterListEntry.player_id == player_id,
        CharacterListEntry.list_type == list_type,
    )
    return set(session.exec(statement).all())


def first_free_position(session: Session, player_id: int, list_type: str) -> int:
    """Expedition: pierwsze wolne miejsce 1-4; inne listy: koniec (max + 1)."""
    used = positions_on_list(session, player_id, list_type)
    if list_type == "expedition":
        for position in range(1, config.MAX_EXPEDITION_SIZE + 1):
            if position not in used:
                return position
        raise ListFullError("Lista expedition jest pełna")
    return max(used, default=0) + 1


def ensure_list_capacity(session: Session, player: Player, list_type: str) -> None:
    """ListFullError, gdy na liście nie ma wolnego miejsca (2.4)."""
    assert player.id is not None
    if count_on_list(session, player.id, list_type) >= list_limit(list_type, player):
        raise ListFullError(f"Lista {list_type} jest pełna")


# --- postacie -------------------------------------------------------------------


def pick_name(session: Session, player_id: int, rng: random.Random) -> str:
    """Losowe imię z puli pomniejszonej o imiona żywych postaci gracza (2.9)."""
    used = session.exec(select(Character.name).where(Character.player_id == player_id))
    pool = available_names(used.all())
    if not pool:
        raise NoNamesAvailableError("Pula imion gracza jest pusta")
    return rng.choice(pool)


def pick_skills(class_id: int, rng: random.Random) -> list[static_data.SkillData]:
    """4 różne umiejętności spośród 6 umiejętności klasy."""
    skills = static_data.get_skills(class_id)
    return rng.sample(list(skills), config.CHARACTER_SKILL_SLOTS)


def artifact_effects(session: Session, character: Character) -> dict[str, float | str]:
    """Efekty założonego artefaktu (pusty słownik, gdy brak)."""
    if character.artifact_id is None:
        return {}
    artifact = session.get(Artifact, character.artifact_id)
    if artifact is None:
        return {}
    definition = static_data.get_artifact_definition(artifact.definition_id)
    return parse_effects(definition.effects)


def record_stats(
    session: Session,
    player_id: int,
    best_expedition_level: int | None = None,
    **increments: int,
) -> PlayerStats:
    """Zwiększa liczniki player_stats (tworzy wiersz, gdy go nie ma)."""
    stats = session.get(PlayerStats, player_id)
    if stats is None:
        stats = PlayerStats(player_id=player_id)
        session.add(stats)
    for name, value in increments.items():
        setattr(stats, name, getattr(stats, name) + value)
    if best_expedition_level is not None:
        stats.best_expedition_level = max(
            stats.best_expedition_level, best_expedition_level
        )
    session.flush()
    return stats


def kill_character(session: Session, character: Character) -> None:
    """Śmierć postaci (2.5, 6.6): cmentarz, umiejętności i wpis, postać, artefakt."""
    artifact_id = character.artifact_id
    session.add(CemeteryEntry(player_id=character.player_id, name=character.name))
    record_stats(session, character.player_id, characters_lost=1)
    session.delete(character)
    session.flush()
    if artifact_id is not None:
        artifact = session.get(Artifact, artifact_id)
        if artifact is not None:
            session.delete(artifact)
            session.flush()
    # nikt nie został: dwóch nowych bohaterów (import tutaj: characters
    # korzysta z helpers)
    from app.sqlmodule.characters import replace_fallen_party

    replace_fallen_party(session, character.player_id)


def delete_character_silently(session: Session, character: Character) -> None:
    """Usunięcie bez cmentarza i statystyk (kandydaci karczmy, sprzątanie)."""
    session.delete(character)
    session.flush()


def change_stats(
    session: Session,
    character: Character,
    health_delta: int = 0,
    psyche_delta: int = 0,
    mana_delta: int = 0,
    artifact_guard_available: bool = True,
) -> StatsResult:
    """Zmiana zdrowia, psychiki i many z automatyczną śmiercią (3.8), bez commita."""
    for value in (health_delta, psyche_delta, mana_delta):
        if not isinstance(value, int) or isinstance(value, bool):
            raise GameValidationError("Zmiany statystyk muszą być liczbami całkowitymi")
    effects = artifact_effects(session, character)

    # 3. mana: sprawdzana przed jakąkolwiek zmianą (bez zapisu przy błędzie)
    new_mana = character.mana
    if mana_delta != 0:
        if character.mana is None:
            raise InvalidMoveError("Ta postać nie ma many")
        new_mana = min(config.MAX_MANA, character.mana + mana_delta)
        if new_mana < 0:
            raise InsufficientManaError(
                f"Za mało many: {character.mana}, potrzeba {-mana_delta}"
            )

    # 2. artefakt: mnożnik utraty psychiki (w górę)
    if psyche_delta < 0:
        mult = effect_number(effects, "psyche_loss_mult", 1.0)
        if mult != 1.0:
            psyche_delta = -ceil_mul(-psyche_delta, mult)

    health = min(config.MAX_HEALTH, character.health + health_delta)
    psyche = min(config.MAX_PSYCHE, character.psyche + psyche_delta)

    # 4. osłona artefaktu (min_health) zamiast śmierci od zdrowia
    guard_triggered = False
    if health <= 0 and artifact_guard_available and "min_health" in effects:
        health = int(effect_number(effects, "min_health", 1.0))
        guard_triggered = True

    name = character.name
    if health <= 0 or psyche <= 0:
        kill_character(session, character)
        return StatsResult(
            character=None, died=True, guard_triggered=guard_triggered, name=name
        )

    character.health = health
    character.psyche = psyche
    character.mana = new_mana
    session.flush()
    return StatsResult(character=character, guard_triggered=guard_triggered, name=name)


# --- wyprawa ----------------------------------------------------------------------


def expedition_party(session: Session, player_id: int) -> list[Character]:
    return characters_on_list(session, player_id, "expedition")


def get_expedition(session: Session, player_id: int) -> ExpeditionState | None:
    return session.get(ExpeditionState, player_id)


def require_active_expedition(session: Session, player_id: int) -> ExpeditionState:
    expedition = get_expedition(session, player_id)
    if expedition is None:
        raise NoActiveExpeditionError("Gracz nie ma aktywnej wyprawy")
    return expedition


def forbid_active_expedition(session: Session, player_id: int) -> None:
    if get_expedition(session, player_id) is not None:
        raise ExpeditionActiveError("Akcja niedostępna podczas aktywnej wyprawy")


def character_skills(session: Session, character_id: int) -> list[CharacterSkill]:
    statement = (
        select(CharacterSkill)
        .where(CharacterSkill.character_id == character_id)
        .order_by(col(CharacterSkill.slot))
    )
    return list(session.exec(statement).all())
