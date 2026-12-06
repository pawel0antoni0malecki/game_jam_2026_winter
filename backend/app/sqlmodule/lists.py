"""Listy postaci: rekrutacja, przenoszenie, zamiana miejsc (3.5, 3.6, 3.20)."""

from sqlmodel import Session

from app.sqlmodule import config
from app.sqlmodule.exceptions import (
    GameValidationError,
    InsufficientGoldError,
    InvalidMoveError,
    ListFullError,
)
from app.sqlmodule.helpers import (
    ensure_list_capacity,
    first_free_position,
    forbid_active_expedition,
    get_character,
    get_entry,
    get_player,
    positions_on_list,
    spend_gold,
    transactional,
    validate_list_type,
)
from app.sqlmodule.models import Character, CharacterListEntry, ListType

# ZAŁOŻENIE (2.3 dokumentacji serwera): na "expedition" tylko z "active";
# do "recruitment" nie wolno, z "recruitment" tylko przez recruit_character.
ALLOWED_MOVES: frozenset[tuple[str, str]] = frozenset(
    {
        ("active", "expedition"),
        ("active", "infirmary"),
        ("active", "psychiatric"),
        ("expedition", "active"),
        ("expedition", "infirmary"),
        ("expedition", "psychiatric"),
        ("infirmary", "active"),
        ("infirmary", "psychiatric"),
        ("psychiatric", "active"),
        ("psychiatric", "infirmary"),
    }
)


def validate_position(list_type: str, position: int) -> int:
    if not isinstance(position, int) or isinstance(position, bool) or position < 1:
        raise GameValidationError("position musi być liczbą całkowitą od 1")
    if list_type == "expedition" and position > config.MAX_EXPEDITION_SIZE:
        raise GameValidationError(
            f"Miejsce na wyprawie to 1-{config.MAX_EXPEDITION_SIZE}"
        )
    return position


def place_on_list(
    session: Session,
    entry: CharacterListEntry,
    target_list: str,
    position: int | None,
) -> CharacterListEntry:
    """Ustawia wpis na liście (limit sprawdza wołający). Wspólne z adminem.

    Postać wychodząca z lecznicy / psychiatryka (na inną listę) oddaje
    graczowi złoto zapłacone za pobyt (deposit)."""
    if position is None:
        position = first_free_position(session, entry.player_id, target_list)
    else:
        validate_position(target_list, position)
        if position in positions_on_list(session, entry.player_id, target_list):
            raise ListFullError(
                f"Miejsce {position} na liście {target_list} jest zajęte"
            )
    if entry.list_type != target_list and entry.deposit > 0:
        get_player(session, entry.player_id, lock=True).gold += entry.deposit
        entry.deposit = 0
    entry.list_type = ListType(target_list)
    entry.position = position
    session.flush()
    return entry


def move_entry(
    session: Session,
    entry: CharacterListEntry,
    target_list: str,
    position: int | None,
    check_transition: bool = True,
) -> CharacterListEntry:
    """Przeniesienie wpisu na listę (bez commita). Wspólne dla gracza i admina."""
    player = get_player(session, entry.player_id)
    current = entry.list_type
    if target_list == current:
        # tylko zmiana miejsca na tej samej liście
        if position is None or position == entry.position:
            return entry
        return place_on_list(session, entry, target_list, position)
    if check_transition and (current, target_list) not in ALLOWED_MOVES:
        raise InvalidMoveError(
            f"Nie można przenieść postaci z {current} na {target_list}"
        )
    ensure_list_capacity(session, player, target_list)
    if target_list != "expedition":
        position = None  # na pozostałych listach postać trafia na koniec
    return place_on_list(session, entry, target_list, position)


@transactional
def recruit_character(session: Session, player_id: int, character_id: int) -> Character:
    """Rekrutacja z karczmy za RECRUITMENT_COST złota na koniec listy active (3.5)."""
    player = get_player(session, player_id, lock=True)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    entry = get_entry(session, character)
    if entry.list_type != "recruitment":
        raise InvalidMoveError("Postać nie jest na liście rekrutacji")
    ensure_list_capacity(session, player, "active")
    spend_gold(player, config.RECRUITMENT_COST)
    place_on_list(session, entry, "active", None)
    return character


@transactional
def move_character(
    session: Session,
    player_id: int,
    character_id: int,
    target_list: str,
    position: int | None = None,
) -> CharacterListEntry:
    """Ręczne przeniesienie postaci między listami (3.6).

    Do lecznicy / psychiatryka za opłatą (config.WARD_STAY_COSTS), pobieraną
    od razu; przy wyjściu z budynku opłata wraca. Za mało złota:
    InsufficientGoldError i postać zostaje na miejscu.

    Dla "expedition" position to miejsce 1-4 (domyślnie pierwsze wolne);
    na pozostałych listach postać trafia na koniec. Gdy target_list jest
    bieżącą listą, funkcja tylko zmienia miejsce (jeśli wolne).
    """
    validate_list_type(target_list)
    get_player(session, player_id)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    entry = get_entry(session, character)
    if (
        "recruitment" in (target_list, entry.list_type)
        and target_list != entry.list_type
    ):
        raise InvalidMoveError(
            "Do karczmy nie wolno przenosić, a z karczmy wychodzi się przez rekrutację"
        )
    cost = config.WARD_STAY_COSTS.get(target_list, 0)
    if target_list == entry.list_type or cost == 0:
        return move_entry(session, entry, target_list, position)
    # do lecznicy / psychiatryka: opłata od razu (zwrot przy wyjściu, w tym
    # z innego budynku: najpierw zwrot, potem nowa opłata)
    player = get_player(session, player_id, lock=True)
    refund = entry.deposit
    if player.gold + refund < cost:
        raise InsufficientGoldError(
            f"Za mało złota: pobyt kosztuje {cost}, masz {player.gold}"
        )
    moved = move_entry(session, entry, target_list, position)
    spend_gold(player, cost)
    moved.deposit = cost
    session.flush()
    return moved


def swap_entries(
    session: Session, entry_a: CharacterListEntry, entry_b: CharacterListEntry
) -> tuple[CharacterListEntry, CharacterListEntry]:
    """Zamiana miejsc przez pozycję tymczasową max + 1 (UNIQUE na miejscach)."""
    if entry_a.list_type != entry_b.list_type:
        raise InvalidMoveError("Postacie są na różnych listach")
    used = positions_on_list(session, entry_a.player_id, entry_a.list_type)
    position_a, position_b = entry_a.position, entry_b.position
    entry_a.position = max(used) + 1
    session.flush()
    entry_b.position = position_a
    session.flush()
    entry_a.position = position_b
    session.flush()
    return entry_a, entry_b


@transactional
def swap_characters(
    session: Session, player_id: int, character_a_id: int, character_b_id: int
) -> tuple[CharacterListEntry, CharacterListEntry]:
    """Zamienia miejscami dwie postacie na tej samej liście (3.20)."""
    get_player(session, player_id)
    character_a = get_character(session, player_id, character_a_id)
    character_b = get_character(session, player_id, character_b_id)
    if character_a.id == character_b.id:
        raise InvalidMoveError("Nie można zamienić postaci z samą sobą")
    return swap_entries(
        session, get_entry(session, character_a), get_entry(session, character_b)
    )
