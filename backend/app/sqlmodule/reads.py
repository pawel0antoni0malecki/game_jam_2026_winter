"""Odczyty (3.14). Bez zapisu; każda funkcja sprawdza własność."""

from typing import Any

from sqlmodel import Session, col, select

from app.sqlmodule import config, static_data
from app.sqlmodule import helpers as h
from app.sqlmodule.models import (
    Artifact,
    CemeteryEntry,
    Character,
    InventoryItem,
    Player,
)
from app.sqlmodule.results import ArtifactInfo, CharacterDetails
from app.sqlmodule.rules import character_combat_stats


def get_player(session: Session, player_id: int) -> Player:
    """Profil gracza (NotFoundError, gdy go nie ma)."""
    return h.get_player(session, player_id)


def get_characters(session: Session, player_id: int, list_type: str) -> list[Character]:
    """Postacie z listy, posortowane według miejsca."""
    h.validate_list_type(list_type)
    h.get_player(session, player_id)
    return h.characters_on_list(session, player_id, list_type)


def character_details(session: Session, character: Character) -> CharacterDetails:
    entry = h.get_entry(session, character)
    artifact = None
    if character.artifact_id is not None:
        owned = session.get(Artifact, character.artifact_id)
        if owned is not None:
            artifact = static_data.get_artifact_definition(owned.definition_id)
    return CharacterDetails(
        character=character,
        character_class=static_data.get_class(character.class_id),
        list_type=entry.list_type,
        position=entry.position,
        skills=[
            static_data.get_skill(cs.skill_id)
            for cs in h.character_skills(session, character.id or 0)
        ],
        artifact=artifact,
    )


def get_character(
    session: Session, player_id: int, character_id: int
) -> CharacterDetails:
    """Postać z klasą, listą, 4 umiejętnościami (z pliku danych stałych) i artefaktem."""
    return character_details(session, h.get_character(session, player_id, character_id))


def get_character_combat_stats(
    session: Session, player_id: int, character_id: int
) -> dict[str, Any]:
    """Statystyki bojowe: klasa, poziom, broń, pancerz, psychika, artefakt (2.15 B)."""
    character = h.get_character(session, player_id, character_id)
    return character_combat_stats(
        static_data.get_class(character.class_id),
        character.level,
        character.weapon_level,
        character.armor_level,
        character.psyche,
        h.artifact_effects(session, character),
    )


def get_cemetery(session: Session, player_id: int) -> list[str]:
    """Imiona zmarłych w kolejności śmierci."""
    h.get_player(session, player_id)
    statement = (
        select(CemeteryEntry.name)
        .where(CemeteryEntry.player_id == player_id)
        .order_by(col(CemeteryEntry.id))
    )
    return list(session.exec(statement).all())


def get_artifacts(session: Session, player_id: int) -> list[ArtifactInfo]:
    """Artefakty gracza z definicją i informacją, kto je nosi."""
    h.get_player(session, player_id)
    artifacts = session.exec(
        select(Artifact)
        .where(Artifact.player_id == player_id)
        .order_by(col(Artifact.id))
    ).all()
    wearers = dict(
        session.exec(
            select(Character.artifact_id, Character.id).where(
                Character.player_id == player_id,
                col(Character.artifact_id).is_not(None),
            )
        ).all()
    )
    return [
        ArtifactInfo(
            artifact=a,
            definition=static_data.get_artifact_definition(a.definition_id),
            character_id=wearers.get(a.id),
        )
        for a in artifacts
    ]


def get_inventory(session: Session, player_id: int) -> list[InventoryItem]:
    """Przedmioty z położeniem i obrotem."""
    h.get_player(session, player_id)
    return list(
        session.exec(
            select(InventoryItem)
            .where(InventoryItem.player_id == player_id)
            .order_by(col(InventoryItem.id))
        ).all()
    )


def get_all_lists(session: Session, player_id: int) -> dict[str, Any]:
    """Wszystkie listy naraz, cmentarz, artefakty i znacznik aktywnej wyprawy."""
    h.get_player(session, player_id)
    lists: dict[str, Any] = {
        list_type: h.characters_on_list(session, player_id, list_type)
        for list_type in config.LIST_TYPES
    }
    lists["cemetery"] = get_cemetery(session, player_id)
    lists["artifacts"] = get_artifacts(session, player_id)
    lists["expedition_active"] = h.get_expedition(session, player_id) is not None
    return lists
