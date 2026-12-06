"""Ekwipunek: siatka (rozmiar w config), układanie, używanie i niszczenie (3.10, 3.21)."""

from sqlmodel import Session, col, select

from app.sqlmodule import static_data
from app.sqlmodule.exceptions import (
    GameValidationError,
    InvalidMoveError,
    InvalidPlacementError,
    NotFoundError,
)
from app.sqlmodule.helpers import (
    change_stats,
    expedition_party,
    get_character,
    get_player,
    transactional,
    validate_rotation,
)
from app.sqlmodule.models import Artifact, Character, InventoryItem
from app.sqlmodule.results import ItemUseResult
from app.sqlmodule.rules import (
    Cell,
    effect_number,
    parse_effects,
    placement_cells,
    placement_fits,
)


def get_item(session: Session, player_id: int, item_id: int) -> InventoryItem:
    item = session.get(InventoryItem, item_id)
    if item is None or item.player_id != player_id:
        raise NotFoundError(f"Nie ma przedmiotu o id {item_id}")
    return item


def item_cells(item: InventoryItem) -> list[Cell]:
    shape = static_data.get_item_definition(item.definition_id).shape
    return placement_cells(shape, item.x, item.y, item.rotation)


def occupied_cells(
    session: Session, player_id: int, skip_item_id: int | None = None
) -> set[Cell]:
    """Komórki zajęte przez przedmioty (bez skip_item_id) i artefakty gracza."""
    items = session.exec(
        select(InventoryItem).where(InventoryItem.player_id == player_id)
    )
    occupied: set[Cell] = set()
    for item in items.all():
        if item.id != skip_item_id:
            occupied.update(item_cells(item))
    occupied.update(artifact_cells(session, player_id))
    return occupied


def artifact_cells(session: Session, player_id: int) -> set[Cell]:
    """Komórki ekwipunku zajęte przez artefakty gracza (po 1 komórce)."""
    rows = session.exec(
        select(Artifact.x, Artifact.y).where(
            Artifact.player_id == player_id, col(Artifact.x).is_not(None)
        )
    ).all()
    return {(x, y) for x, y in rows if x is not None and y is not None}


def fits(
    session: Session,
    player_id: int,
    definition_id: int,
    x: int,
    y: int,
    rotation: int,
    skip_item_id: int | None = None,
) -> bool:
    shape = static_data.get_item_definition(definition_id).shape
    cells = placement_cells(shape, x, y, rotation)
    return placement_fits(cells, occupied_cells(session, player_id, skip_item_id))


def new_item(
    session: Session, player_id: int, definition_id: int, x: int, y: int, rotation: int
) -> InventoryItem:
    """Dodaje przedmiot z walidacją ułożenia (bez commita). Wspólne z adminem."""
    static_data.get_item_definition(definition_id)  # NotFoundError
    validate_rotation(rotation)
    if not fits(session, player_id, definition_id, x, y, rotation):
        raise InvalidPlacementError("Przedmiot nie mieści się w tym miejscu")
    item = InventoryItem(
        player_id=player_id, definition_id=definition_id, x=x, y=y, rotation=rotation
    )
    session.add(item)
    session.flush()
    return item


def check_inventory_placement(
    session: Session,
    player_id: int,
    item_id: int,
    x: int,
    y: int,
    rotation: int | None = None,
) -> bool:
    """Sprawdza ułożenie bez zapisu (podgląd w grze)."""
    item = get_item(session, player_id, item_id)
    rotation = item.rotation if rotation is None else validate_rotation(rotation)
    return fits(session, player_id, item.definition_id, x, y, rotation, item.id)


@transactional
def place_inventory_item(
    session: Session,
    player_id: int,
    item_id: int,
    x: int,
    y: int,
    rotation: int | None = None,
) -> InventoryItem:
    """Umieszcza, przesuwa lub obraca przedmiot; złe ułożenie: InvalidPlacementError."""
    item = get_item(session, player_id, item_id)
    rotation = item.rotation if rotation is None else validate_rotation(rotation)
    if not fits(session, player_id, item.definition_id, x, y, rotation, item.id):
        raise InvalidPlacementError("Przedmiot nie mieści się w tym miejscu")
    item.x, item.y, item.rotation = x, y, rotation
    return item


@transactional
def add_inventory_item(
    session: Session,
    player_id: int,
    definition_id: int,
    x: int,
    y: int,
    rotation: int = 0,
) -> InventoryItem:
    """Dodaje przedmiot z katalogu do ekwipunku (np. ze skrzyni po wyprawie)."""
    get_player(session, player_id)
    return new_item(session, player_id, definition_id, x, y, rotation)


@transactional
def remove_inventory_item(session: Session, player_id: int, item_id: int) -> None:
    """Usuwa (zużywa) przedmiot."""
    session.delete(get_item(session, player_id, item_id))


@transactional
def discard_inventory_item(session: Session, player_id: int, item_id: int) -> None:
    """Niszczy przedmiot przeniesiony poza ekwipunek: znika bez efektu."""
    session.delete(get_item(session, player_id, item_id))


@transactional
def use_inventory_item(
    session: Session,
    player_id: int,
    item_id: int,
    character_id: int | None = None,
    in_combat: bool = False,
) -> ItemUseResult:
    """Stosuje trwałe efekty przedmiotu i zużywa go w jednej transakcji (3.21).

    Efekty chwilowe (cleanse, shield, duration, damage_all_enemies) zwraca
    w wyniku, bo stosuje je klient.
    """
    item = get_item(session, player_id, item_id)
    effect = parse_effects(static_data.get_item_definition(item.definition_id).effect)
    if effect_number(effect, "in_combat", 0) == 1 and not in_combat:
        raise InvalidMoveError("Tego przedmiotu można użyć tylko w walce")

    changed: dict[int, Character] = {}
    if effect.get("target") == "character":
        if character_id is None:
            raise GameValidationError("Ten przedmiot wymaga wskazania postaci")
        target = get_character(session, player_id, character_id)
        health = int(effect_number(effect, "heal_health", 0))
        psyche = int(effect_number(effect, "heal_psyche", 0))
        if health or psyche:
            result = change_stats(
                session, target, health_delta=health, psyche_delta=psyche
            )
            if result.character is not None:
                changed[target.id or 0] = result.character

    party_health = int(effect_number(effect, "heal_health_party", 0))
    party_psyche = int(effect_number(effect, "heal_psyche_party", 0))
    if party_health or party_psyche:
        # ZAŁOŻENIE: drużyna to lista "expedition"
        for member in expedition_party(session, player_id):
            result = change_stats(
                session, member, health_delta=party_health, psyche_delta=party_psyche
            )
            if result.character is not None:
                changed[member.id or 0] = result.character

    session.delete(item)
    return ItemUseResult(effect=effect, characters=list(changed.values()))
