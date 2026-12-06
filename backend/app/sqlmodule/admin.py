"""Funkcje administratora (Część 3): wywoływane tylko przez Swaggera.

Gracza wskazuje się wprost przez id. Działają także podczas aktywnej wyprawy.
Używają tych samych funkcji wewnętrznych co gra. Po zmianie stanu gracza
uruchamiają audit_player i zwracają problemy w AdminResult.audit_issues.
Każde wywołanie trafia do logu (kto wywołał, zapisuje endpoint).
"""

import logging
import random
from collections.abc import Callable
from functools import wraps
from typing import Any

from sqlalchemy import delete, func, or_
from sqlmodel import Session, SQLModel, col, select

from app.sqlmodule import config, static_data
from app.sqlmodule import helpers as h
from app.sqlmodule.audit import audit_all_players, audit_player
from app.sqlmodule.characters import (
    give_start_characters,
    new_character,
    refill_recruitment,
)
from app.sqlmodule.exceptions import (
    GameValidationError,
    InvalidPlacementError,
    NotFoundError,
)
from app.sqlmodule.expedition import close_expedition, state_data
from app.sqlmodule.inventory import fits
from app.sqlmodule.leaderboard import get_player_stats
from app.sqlmodule.lists import move_entry
from app.sqlmodule.models import (
    Artifact,
    CemeteryEntry,
    Character,
    CharacterListEntry,
    CharacterSkill,
    ExpeditionState,
    InventoryItem,
    Player,
    PlayerStats,
)
from app.sqlmodule.players import give_birth_month_artifact, user_birth_date
from app.sqlmodule.queries import seed_static_data
from app.sqlmodule.reads import (
    character_details,
    get_artifacts,
    get_cemetery,
    get_inventory,
)
from app.sqlmodule.results import (
    ActiveExpeditionEntry,
    AdminResult,
    AuditReport,
    PlayerDump,
    PlayerListEntry,
    ServerOverview,
)
from app.sqlmodule.upgrades import building_field

logger = logging.getLogger("app.sqlmodule.admin")


def logged[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Zapisuje do logu nazwę funkcji, argumenty i wynik albo błąd."""

    name = getattr(fn, "__name__", "admin")

    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        shown = {k: v for k, v in kwargs.items() if k != "rng"}
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            logger.warning("admin %s %s %s -> błąd %r", name, args[1:], shown, exc)
            raise
        logger.info("admin %s %s %s -> %r", name, args[1:], shown, result)
        return result

    return wrapper


def _result(
    session: Session, player_id: int, message: str, value: Any = None
) -> AdminResult:
    """Wynik zmiany: audyt gracza i znacznik aktywnej wyprawy."""
    return AdminResult(
        message=message,
        value=value,
        audit_issues=audit_player(session, player_id).issues,
        expedition_active=h.get_expedition(session, player_id) is not None,
    )


def _character(session: Session, character_id: int) -> Character:
    character = session.get(Character, character_id)
    if character is None:
        raise NotFoundError(f"Nie ma postaci o id {character_id}")
    return character


def _check_count(count: int) -> None:
    if not 1 <= count <= config.ADMIN_MAX_GRANT_COUNT:
        raise GameValidationError(
            f"count musi być od 1 do {config.ADMIN_MAX_GRANT_COUNT}"
        )


# --- wgląd (tylko odczyt) ---------------------------------------------------------


@logged
def admin_list_players(
    session: Session, search: str | None = None, limit: int = 50, offset: int = 0
) -> list[PlayerListEntry]:
    """Lista graczy; szuka po fragmencie nicku lub e-maila (bez wielkości liter)."""
    if not 1 <= limit <= config.ADMIN_LIST_MAX_LIMIT:
        raise GameValidationError(
            f"limit musi być od 1 do {config.ADMIN_LIST_MAX_LIMIT}"
        )
    if offset < 0:
        raise GameValidationError("offset nie może być ujemny")
    users = h.USER_TABLE
    statement = (
        select(Player, users.c.email, ExpeditionState.player_id)
        .join(users, users.c.id == Player.user_id)
        .outerjoin(ExpeditionState, col(ExpeditionState.player_id) == Player.id)
    )
    if search:
        pattern = f"%{search}%"
        statement = statement.where(
            or_(col(Player.nick).ilike(pattern), users.c.email.ilike(pattern))
        )
    statement = (
        statement.order_by(col(Player.level).desc(), col(Player.id))
        .offset(offset)
        .limit(limit)
    )
    return [
        PlayerListEntry(
            player_id=player.id or 0,
            user_id=player.user_id,
            email=email,
            nick=player.nick,
            level=player.level,
            gold=player.gold,
            expedition_active=expedition_player is not None,
        )
        for player, email, expedition_player in session.exec(statement).all()
    ]


@logged
def admin_get_player_dump(session: Session, player_id: int) -> PlayerDump:
    """Pełny zrzut stanu gracza z raportem kontroli."""
    player = h.get_player(session, player_id)
    expedition = h.get_expedition(session, player_id)
    return PlayerDump(
        player=player,
        stats=get_player_stats(session, player_id),
        lists={
            list_type: [
                character_details(session, c)
                for c in h.characters_on_list(session, player_id, list_type)
            ]
            for list_type in config.LIST_TYPES
        },
        artifacts=get_artifacts(session, player_id),
        inventory=get_inventory(session, player_id),
        cemetery=get_cemetery(session, player_id),
        expedition=state_data(expedition) if expedition is not None else None,
        audit=audit_player(session, player_id),
    )


@logged
def admin_get_overview(session: Session) -> ServerOverview:
    """Zbiorcze liczby dla całej gry."""

    def count(model: type) -> int:
        return session.exec(select(func.count()).select_from(model)).one()

    by_list = dict(
        session.exec(
            select(CharacterListEntry.list_type, func.count()).group_by(
                col(CharacterListEntry.list_type)
            )
        ).all()
    )
    return ServerOverview(
        players=count(Player),
        characters_total=count(Character),
        characters_by_list={lt: by_list.get(lt, 0) for lt in config.LIST_TYPES},
        artifacts=count(Artifact),
        items=count(InventoryItem),
        active_expeditions=count(ExpeditionState),
        gold_in_circulation=session.exec(
            select(func.coalesce(func.sum(Player.gold), 0))
        ).one(),
        max_player_level=session.exec(
            select(func.coalesce(func.max(Player.level), 0))
        ).one(),
        server_time=h.utc_now(),
    )


@logged
def admin_list_active_expeditions(session: Session) -> list[ActiveExpeditionEntry]:
    """Aktywne wyprawy, od najdawniej zapisanej (zawieszone na górze)."""
    now = h.utc_now()
    rows = session.exec(
        select(ExpeditionState, Player)
        .join(Player, col(Player.id) == ExpeditionState.player_id)
        .order_by(col(ExpeditionState.updated_at))
    ).all()
    return [
        ActiveExpeditionEntry(
            player_id=e.player_id,
            nick=p.nick,
            level=e.level,
            started_at=e.started_at,
            updated_at=e.updated_at,
            minutes_since_update=int((now - e.updated_at).total_seconds() // 60),
        )
        for e, p in rows
    ]


@logged
def admin_audit_player(session: Session, player_id: int) -> AuditReport:
    return audit_player(session, player_id)


@logged
def admin_audit_all(session: Session) -> dict[int, AuditReport]:
    return audit_all_players(session)


# --- zasoby gracza ----------------------------------------------------------------


@logged
@h.transactional
def admin_grant_gold(session: Session, player_id: int, amount: int) -> AdminResult:
    """Dodaje (dodatnie) lub odejmuje (ujemne) złoto; wynik nie może być ujemny."""
    if abs(amount) > config.ADMIN_MAX_GOLD_CHANGE:
        raise GameValidationError(
            f"Zmiana złota najwyżej {config.ADMIN_MAX_GOLD_CHANGE}"
        )
    player = h.get_player(session, player_id, lock=True)
    if player.gold + amount < 0:
        raise GameValidationError(f"Gracz ma {player.gold} złota; wynik byłby ujemny")
    if player.gold + amount > config.MAX_DB_INT:
        raise GameValidationError(
            f"Złoto gracza nie może przekroczyć {config.MAX_DB_INT}"
        )
    player.gold += amount
    session.flush()
    return _result(session, player_id, "Zmieniono złoto", player.gold)


@logged
@h.transactional
def admin_set_player_progress(
    session: Session, player_id: int, level: int, xp: int = 0
) -> AdminResult:
    """Ustawia poziom i xp gracza bez nagród za poziomy."""
    if level < 1 or xp < 0:
        raise GameValidationError("level musi być >= 1, xp >= 0")
    player = h.get_player(session, player_id, lock=True)
    player.level, player.xp = level, xp
    session.flush()
    return _result(
        session, player_id, "Ustawiono poziom gracza", {"level": level, "xp": xp}
    )


@logged
@h.transactional
def admin_set_building_level(
    session: Session, player_id: int, building: str, level: int
) -> AdminResult:
    """Ustawia poziom karczmy albo pojemność lecznicy lub psychiatryka (1-3)."""
    field, maximum, _ = building_field(building)
    if not 1 <= level <= maximum:
        raise GameValidationError(f"Poziom musi być od 1 do {maximum}")
    player = h.get_player(session, player_id, lock=True)
    if building in ("infirmary", "psychiatric"):
        on_list = h.count_on_list(session, player_id, building)
        if level < on_list:
            raise GameValidationError(f"Na liście {building} jest {on_list} postaci")
    setattr(player, field, level)
    session.flush()
    return _result(session, player_id, f"Ustawiono {building}", level)


@logged
@h.transactional
def admin_grant_artifact(
    session: Session, player_id: int, definition_id: int, count: int = 1
) -> AdminResult:
    """Dopisuje graczowi count (1-20) artefaktów z katalogu."""
    _check_count(count)
    static_data.get_artifact_definition(definition_id)
    h.get_player(session, player_id, lock=True)
    artifacts = [
        Artifact(player_id=player_id, definition_id=definition_id) for _ in range(count)
    ]
    session.add_all(artifacts)
    session.flush()
    return _result(session, player_id, "Dodano artefakty", [a.id for a in artifacts])


def first_free_spot(
    session: Session, player_id: int, definition_id: int
) -> tuple[int, int] | None:
    """Pierwsze wolne miejsce w siatce (wiersz po wierszu, bez obrotu)."""
    for y in range(config.INVENTORY_HEIGHT):
        for x in range(config.INVENTORY_WIDTH):
            if fits(session, player_id, definition_id, x, y, 0):
                return x, y
    return None


@logged
@h.transactional
def admin_grant_item(
    session: Session, player_id: int, definition_id: int, count: int = 1
) -> AdminResult:
    """Dodaje count (1-20) przedmiotów, każdy w pierwszym wolnym miejscu siatki."""
    _check_count(count)
    static_data.get_item_definition(definition_id)
    h.get_player(session, player_id, lock=True)
    created: list[int] = []
    for _ in range(count):
        spot = first_free_spot(session, player_id, definition_id)
        if spot is None:
            raise InvalidPlacementError("Brak miejsca w ekwipunku")
        item = InventoryItem(
            player_id=player_id, definition_id=definition_id, x=spot[0], y=spot[1]
        )
        session.add(item)
        session.flush()
        created.append(item.id or 0)
    return _result(session, player_id, "Dodano przedmioty", created)


@logged
@h.transactional
def admin_delete_artifact(session: Session, artifact_id: int) -> AdminResult:
    """Usuwa artefakt niezależnie od właściciela (założony zostaje zdjęty)."""
    artifact = session.get(Artifact, artifact_id)
    if artifact is None:
        raise NotFoundError(f"Nie ma artefaktu o id {artifact_id}")
    player_id = artifact.player_id
    h.get_player(session, player_id, lock=True)
    wearer = session.exec(
        select(Character).where(Character.artifact_id == artifact_id)
    ).first()
    if wearer is not None:
        wearer.artifact_id = None
        session.flush()
    session.delete(artifact)
    session.flush()
    return _result(session, player_id, "Usunięto artefakt", artifact_id)


@logged
@h.transactional
def admin_clear_inventory(session: Session, player_id: int) -> AdminResult:
    """Usuwa wszystkie przedmioty z ekwipunku gracza."""
    h.get_player(session, player_id, lock=True)
    deleted = session.exec(
        delete(InventoryItem).where(col(InventoryItem.player_id) == player_id)
    ).rowcount
    session.expire_all()
    return _result(session, player_id, "Wyczyszczono ekwipunek", deleted)


# --- postacie -----------------------------------------------------------------------


@logged
@h.transactional
def admin_create_character(
    session: Session,
    player_id: int,
    list_type: str,
    class_id: int | None = None,
    name: str | None = None,
    rng: random.Random | None = None,
) -> AdminResult:
    """Tworzy postać jak create_character, opcjonalnie z klasą i własnym imieniem."""
    player = h.get_player(session, player_id, lock=True)
    character = new_character(session, player, list_type, class_id, rng, name=name)
    return _result(session, player_id, "Utworzono postać", character.id)


@logged
@h.transactional
def admin_set_character(
    session: Session,
    character_id: int,
    level: int | None = None,
    xp: int | None = None,
    health: int | None = None,
    psyche: int | None = None,
    mana: int | None = None,
    weapon_level: int | None = None,
    armor_level: int | None = None,
) -> AdminResult:
    """Ustawia tylko podane pola; bez nagród i bez śmierci."""
    character = _character(session, character_id)
    ranges: dict[str, tuple[int | None, int, float]] = {
        "level": (level, 1, float("inf")),
        "xp": (xp, 0, float("inf")),
        "health": (health, 1, config.MAX_HEALTH),
        "psyche": (psyche, 1, config.MAX_PSYCHE),
        "mana": (mana, 0, config.MAX_MANA),
        "weapon_level": (weapon_level, 1, config.MAX_GEAR_LEVEL),
        "armor_level": (armor_level, 1, config.MAX_GEAR_LEVEL),
    }
    for field, (value, low, high) in ranges.items():
        if value is not None and not low <= value <= high:
            raise GameValidationError(f"{field} musi być w zakresie {low}-{high}")
    if mana is not None and not h.is_mage(character.class_id):
        raise GameValidationError("Manę można ustawić tylko magowi")
    for field, (value, _, _) in ranges.items():
        if value is not None:
            setattr(character, field, value)
    session.flush()
    return _result(session, character.player_id, "Zmieniono postać", character.id)


@logged
@h.transactional
def admin_heal_character(session: Session, character_id: int) -> AdminResult:
    """Darmowe pełne leczenie: zdrowie, psychika i (mag) mana."""
    character = _character(session, character_id)
    character.health = config.MAX_HEALTH
    character.psyche = config.MAX_PSYCHE
    if character.mana is not None:
        character.mana = config.MAX_MANA
    session.flush()
    return _result(session, character.player_id, "Wyleczono postać", character.id)


@logged
@h.transactional
def admin_move_character(
    session: Session, character_id: int, target_list: str, position: int | None = None
) -> AdminResult:
    """Przenosi postać na dowolną listę z pominięciem reguł przejść (limity obowiązują)."""
    h.validate_list_type(target_list)
    character = _character(session, character_id)
    h.get_player(session, character.player_id, lock=True)
    entry = h.get_entry(session, character)
    move_entry(session, entry, target_list, position, check_transition=False)
    return _result(session, character.player_id, "Przeniesiono postać", target_list)


@logged
@h.transactional
def admin_kill_character(session: Session, character_id: int) -> AdminResult:
    """Pełna procedura śmierci: cmentarz, utrata artefaktu, licznik zgonów."""
    character = _character(session, character_id)
    player_id = character.player_id
    h.kill_character(session, character)
    return _result(session, player_id, "Postać zmarła", character_id)


@logged
@h.transactional
def admin_delete_character(session: Session, character_id: int) -> AdminResult:
    """Usuwa postać bez cmentarza i statystyk; artefakt zostaje u gracza."""
    character = _character(session, character_id)
    player_id = character.player_id
    h.delete_character_silently(session, character)
    return _result(session, player_id, "Usunięto postać", character_id)


@logged
@h.transactional
def admin_refresh_recruitment(
    session: Session, player_id: int, rng: random.Random | None = None
) -> AdminResult:
    """Darmowe losowanie listy rekrutacji od nowa."""
    player = h.get_player(session, player_id, lock=True)
    candidates = refill_recruitment(session, player, rng)
    return _result(
        session, player_id, "Nowa lista rekrutacji", [c.id for c in candidates]
    )


# --- wyprawa -------------------------------------------------------------------------


@logged
@h.transactional
def admin_close_expedition(
    session: Session, player_id: int, mode: str, rng: random.Random | None = None
) -> AdminResult:
    """Zamyka wyprawę: "failure" (normalna porażka) albo "discard" (tylko usuń stan)."""
    if mode not in ("failure", "discard"):
        raise GameValidationError("mode musi być 'failure' albo 'discard'")
    h.get_player(session, player_id, lock=True)
    expedition = h.require_active_expedition(session, player_id)
    if mode == "failure":
        close_expedition(session, player_id, expedition, success=False, rng=rng)
    else:
        session.delete(expedition)
        session.flush()
    return _result(session, player_id, f"Zamknięto wyprawę ({mode})", mode)


# --- reset i dane stałe ----------------------------------------------------------------


def _require_confirm(confirm: bool) -> None:
    if confirm is not True:
        raise GameValidationError("Operacja niszcząca wymaga confirm = true")


@logged
@h.transactional
def admin_reset_player(
    session: Session, player_id: int, confirm: bool, rng: random.Random | None = None
) -> AdminResult:
    """Przywraca profil do stanu początkowego (konto, nick i awatar zostają),
    razem z bohaterami startowymi i artefaktem miesiąca urodzenia."""
    _require_confirm(confirm)
    player = h.get_player(session, player_id, lock=True)
    for model in (Character, Artifact, InventoryItem, CemeteryEntry, ExpeditionState):
        session.exec(delete(model).where(col(model.player_id) == player_id))
    session.expire_all()
    player = h.get_player(session, player_id)
    player.level, player.xp, player.gold = 1, 0, config.START_GOLD
    player.infirmary_capacity = player.psychiatric_capacity = player.tavern_level = 1
    stats = session.get(PlayerStats, player_id)
    if stats is not None:
        session.delete(stats)
        session.flush()
    session.add(PlayerStats(player_id=player_id))
    session.flush()
    give_start_characters(session, player, rng)
    refill_recruitment(session, player, rng)
    give_birth_month_artifact(
        session, player_id, user_birth_date(session, player.user_id)
    )
    return _result(session, player_id, "Zresetowano gracza", player_id)


@logged
@h.transactional
def admin_delete_player_profile(
    session: Session, player_id: int, confirm: bool
) -> AdminResult:
    """Usuwa profil gry i wszystkie dane gracza (konto użytkownika zostaje)."""
    _require_confirm(confirm)
    h.get_player(session, player_id, lock=True)
    session.exec(delete(Player).where(col(Player.id) == player_id))
    session.expire_all()
    return AdminResult(message="Usunięto profil gracza", value=player_id)


GAME_TABLES_FOR_RESET: tuple[type[SQLModel], ...] = (
    Player,
    PlayerStats,
    ExpeditionState,
    Character,
    CharacterSkill,
    CharacterListEntry,
    CemeteryEntry,
    InventoryItem,
    Artifact,
)


@logged
@h.transactional
def admin_reset_all_game_data(session: Session, confirm_phrase: str) -> AdminResult:
    """Usuwa wszystkie profile i dane gry (konta i dane stałe zostają)."""
    if confirm_phrase != config.ADMIN_RESET_ALL_PHRASE:
        raise GameValidationError(
            f"Wpisz dokładnie frazę {config.ADMIN_RESET_ALL_PHRASE!r}"
        )
    counts = {
        str(model.__tablename__): session.exec(
            select(func.count()).select_from(model)
        ).one()
        for model in GAME_TABLES_FOR_RESET
    }
    session.exec(delete(Player))
    session.expire_all()
    return AdminResult(message="Usunięto dane gry wszystkich graczy", value=counts)


@logged
def admin_reseed_static_data(session: Session) -> AdminResult:
    """Wczytuje seed_data.py od nowa i aktualizuje dane stałe w bazie (po id)."""
    static_data.reload_static_data()
    counts = seed_static_data(session)
    return AdminResult(message="Przeładowano dane stałe", value=counts)
