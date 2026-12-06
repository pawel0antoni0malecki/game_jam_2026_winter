"""Artefakty: zakładanie, zdejmowanie, usuwanie (3.9 i NOWE)."""

from sqlmodel import Session, select

from app.sqlmodule.exceptions import (
    ArtifactAlreadyEquippedError,
    InvalidMoveError,
    InvalidPlacementError,
)
from app.sqlmodule.helpers import (
    forbid_active_expedition,
    get_artifact,
    get_character,
    get_player,
    transactional,
)
from app.sqlmodule.inventory import occupied_cells
from app.sqlmodule.models import Artifact, Character
from app.sqlmodule.rules import placement_fits


def wearer_id(session: Session, artifact_id: int) -> int | None:
    """Id postaci, która nosi artefakt, albo None."""
    return session.exec(
        select(Character.id).where(Character.artifact_id == artifact_id)
    ).first()


@transactional
def equip_artifact(
    session: Session, player_id: int, character_id: int, artifact_id: int
) -> Character:
    """Zakłada artefakt postaci tego samego gracza (3.9).

    Gdy postać ma już artefakt, zamieniają się: dotychczasowy trafia na pole
    ekwipunku, z którego wzięto nowy (albo poza siatkę, gdy nowy w niej nie
    leżał)."""
    get_player(session, player_id)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    artifact = get_artifact(session, player_id, artifact_id)
    if wearer_id(session, artifact_id) is not None:
        raise ArtifactAlreadyEquippedError("Artefakt jest już założony")
    origin = (artifact.x, artifact.y)
    artifact.x = artifact.y = None  # założony artefakt zwalnia pole ekwipunku
    if character.artifact_id is not None:
        old = get_artifact(session, player_id, character.artifact_id)
        character.artifact_id = None
        session.flush()  # UNIQUE(artifact_id): najpierw zdjęcie starego
        old.x, old.y = origin
    character.artifact_id = artifact.id
    session.flush()
    return character


@transactional
def unequip_artifact(session: Session, player_id: int, character_id: int) -> Character:
    """Zdejmuje artefakt; zostaje na liście artefaktów gracza (3.9)."""
    get_player(session, player_id)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    character.artifact_id = None
    return character


@transactional
def delete_artifact(session: Session, player_id: int, artifact_id: int) -> None:
    """Trwale usuwa niezałożony artefakt gracza, bez zwrotu złota."""
    get_player(session, player_id)
    forbid_active_expedition(session, player_id)
    artifact = get_artifact(session, player_id, artifact_id)
    if wearer_id(session, artifact_id) is not None:
        raise InvalidMoveError("Artefakt jest założony; najpierw go zdejmij")
    session.delete(artifact)


@transactional
def place_artifact(
    session: Session, player_id: int, artifact_id: int, x: int, y: int
) -> Artifact:
    """Kładzie albo przesuwa artefakt na pole (x, y) ekwipunku (1 komórka).

    Pole musi być w siatce i wolne (własne pole artefaktu się nie liczy).
    Gdy leży tam inny artefakt, a przesuwany już jest w siatce, zamieniają
    się miejscami (w jednej transakcji). Przedmiotu z ekwipunku zamiana nie
    dotyczy: zajęte przez niego pole to InvalidPlacementError.
    Założonego artefaktu nie da się położyć: najpierw trzeba go zdjąć.
    """
    get_player(session, player_id)
    artifact = get_artifact(session, player_id, artifact_id)
    if wearer_id(session, artifact_id) is not None:
        raise InvalidMoveError("Artefakt jest założony; najpierw go zdejmij")
    origin = (
        (artifact.x, artifact.y)
        if artifact.x is not None and artifact.y is not None
        else None
    )
    other = artifact_on_cell(session, player_id, x, y)
    if other is not None and other.id != artifact.id and origin is not None:
        other.x, other.y = origin
        artifact.x, artifact.y = x, y
        return artifact
    occupied = occupied_cells(session, player_id)
    if origin is not None:
        occupied.discard(origin)
    if not placement_fits([(x, y)], occupied):
        raise InvalidPlacementError("Artefakt nie mieści się w tym miejscu")
    artifact.x, artifact.y = x, y
    return artifact


def artifact_on_cell(
    session: Session, player_id: int, x: int, y: int
) -> Artifact | None:
    """Artefakt gracza leżący na polu (x, y) ekwipunku albo None."""
    return session.exec(
        select(Artifact).where(
            Artifact.player_id == player_id, Artifact.x == x, Artifact.y == y
        )
    ).first()
