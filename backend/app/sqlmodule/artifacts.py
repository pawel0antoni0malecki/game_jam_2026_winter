"""Artefakty: zakładanie, zdejmowanie, usuwanie (3.9 i NOWE)."""

from sqlmodel import Session, select

from app.sqlmodule.exceptions import (
    ArtifactAlreadyEquippedError,
    ArtifactSlotTakenError,
    InvalidMoveError,
)
from app.sqlmodule.helpers import (
    forbid_active_expedition,
    get_artifact,
    get_character,
    get_player,
    transactional,
)
from app.sqlmodule.models import Character


def wearer_id(session: Session, artifact_id: int) -> int | None:
    """Id postaci, która nosi artefakt, albo None."""
    return session.exec(
        select(Character.id).where(Character.artifact_id == artifact_id)
    ).first()


@transactional
def equip_artifact(
    session: Session, player_id: int, character_id: int, artifact_id: int
) -> Character:
    """Zakłada artefakt postaci tego samego gracza (3.9)."""
    get_player(session, player_id)
    forbid_active_expedition(session, player_id)
    character = get_character(session, player_id, character_id)
    artifact = get_artifact(session, player_id, artifact_id)
    if wearer_id(session, artifact_id) is not None:
        raise ArtifactAlreadyEquippedError("Artefakt jest już założony")
    if character.artifact_id is not None:
        raise ArtifactSlotTakenError("Postać ma już artefakt; najpierw go zdejmij")
    character.artifact_id = artifact.id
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
