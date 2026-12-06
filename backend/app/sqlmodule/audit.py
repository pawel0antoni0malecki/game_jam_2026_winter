"""Kontrola poprawności danych gracza (NOWE). Niczego nie naprawia."""

import json
from collections import Counter

from sqlmodel import Session, col, select

from app.sqlmodule import config, static_data
from app.sqlmodule import helpers as h
from app.sqlmodule.models import (
    Artifact,
    Character,
    CharacterListEntry,
    CharacterSkill,
    InventoryItem,
    Player,
)
from app.sqlmodule.results import AuditIssue, AuditReport
from app.sqlmodule.rules import (
    list_limit,
    placement_cells,
    placement_fits,
    player_xp_required,
    xp_required,
)


def audit_player(session: Session, player_id: int) -> AuditReport:
    """Sprawdza niezmienniki danych gracza i zwraca raport (pusta lista = OK)."""
    player = h.get_player(session, player_id)
    report = AuditReport(player_id=player_id)

    def issue(code: str, message: str, object_id: int | None = None) -> None:
        report.issues.append(
            AuditIssue(code=code, message=message, object_id=object_id)
        )

    expedition = h.get_expedition(session, player_id)

    # limity budynków
    for field, maximum in (
        ("infirmary_capacity", config.MAX_BUILDING_CAPACITY),
        ("psychiatric_capacity", config.MAX_BUILDING_CAPACITY),
        ("tavern_level", config.MAX_TAVERN_LEVEL),
    ):
        if getattr(player, field) > maximum:
            issue(
                "BUILDING_LIMIT",
                f"{field} = {getattr(player, field)} > {maximum}",
                player_id,
            )

    # limity list i miejsca na wyprawie
    entries = session.exec(
        select(CharacterListEntry).where(CharacterListEntry.player_id == player_id)
    ).all()
    per_list = Counter(str(e.list_type) for e in entries)
    for list_type in config.LIST_TYPES:
        if per_list[list_type] > list_limit(list_type, player):
            issue(
                "LIST_LIMIT",
                f"Lista {list_type}: {per_list[list_type]} > {list_limit(list_type, player)}",
            )
    for e in entries:
        if (
            e.list_type == "expedition"
            and not 1 <= e.position <= config.MAX_EXPEDITION_SIZE
        ):
            issue(
                "EXPEDITION_POSITION",
                f"Miejsce na wyprawie {e.position}",
                e.character_id,
            )

    # postacie
    characters = session.exec(
        select(Character).where(Character.player_id == player_id)
    ).all()
    entry_by_character = {e.character_id: e for e in entries}
    for c in characters:
        cid = c.id
        entry = session.get(CharacterListEntry, cid)
        if entry is None:
            issue("NO_LIST_ENTRY", f"Postać {c.name} nie jest na żadnej liście", cid)
        elif entry.player_id != c.player_id:
            issue("ENTRY_OWNER", f"Wpis listy postaci {c.name} ma innego gracza", cid)
        skills = session.exec(
            select(CharacterSkill).where(CharacterSkill.character_id == cid)
        ).all()
        slots = sorted(s.slot for s in skills)
        if slots != list(range(1, config.CHARACTER_SKILL_SLOTS + 1)):
            issue("SKILLS", f"Postać {c.name} ma sloty {slots}", cid)
        for s in skills:
            if static_data.get_skill(s.skill_id).class_id != c.class_id:
                issue(
                    "SKILL_CLASS", f"Umiejętność {s.skill_id} spoza klasy postaci", cid
                )
        mage = h.is_mage(c.class_id)
        if mage and (c.mana is None or not 0 <= c.mana <= config.MAX_MANA):
            issue("MANA", f"Mag {c.name} ma manę {c.mana}", cid)
        if not mage and c.mana is not None:
            issue("MANA", f"Postać {c.name} nie jest magiem, a ma manę", cid)
        if not 1 <= c.health <= config.MAX_HEALTH:
            issue("HEALTH", f"Postać {c.name} ma zdrowie {c.health}", cid)
        if not 1 <= c.psyche <= config.MAX_PSYCHE:
            issue("PSYCHE", f"Postać {c.name} ma psychikę {c.psyche}", cid)
        for field in ("weapon_level", "armor_level"):
            if getattr(c, field) > config.MAX_GEAR_LEVEL:
                issue("GEAR", f"Postać {c.name}: {field} = {getattr(c, field)}", cid)
        if c.artifact_id is not None:
            artifact = session.get(Artifact, c.artifact_id)
            if artifact is None or artifact.player_id != player_id:
                issue("ARTIFACT_OWNER", f"Postać {c.name} nosi cudzy artefakt", cid)
        if expedition is None and c.xp >= xp_required(c.level + 1):
            issue("XP_PENDING", f"Postać {c.name} ma nierozliczony awans", cid)
    orphan_entries = set(entry_by_character) - {c.id for c in characters}
    for character_id in orphan_entries:
        issue("ENTRY_OWNER", "Wpis listy wskazuje postać innego gracza", character_id)
    names = Counter(c.name for c in characters)
    for name, count in names.items():
        if count > 1:
            issue("NAME_DUPLICATE", f"Imię {name} występuje {count} razy")

    # ekwipunek
    items = session.exec(
        select(InventoryItem)
        .where(InventoryItem.player_id == player_id)
        .order_by(col(InventoryItem.id))
    ).all()
    occupied: set[tuple[int, int]] = set()
    for item in items:
        shape = static_data.get_item_definition(item.definition_id).shape
        cells = placement_cells(shape, item.x, item.y, item.rotation)
        if not placement_fits(cells, occupied):
            issue("INVENTORY", "Przedmiot poza siatką albo w kolizji", item.id)
        occupied.update(cells)
    grid_artifacts = session.exec(
        select(Artifact)
        .where(Artifact.player_id == player_id, col(Artifact.x).is_not(None))
        .order_by(col(Artifact.id))
    ).all()
    for artifact in grid_artifacts:
        assert artifact.x is not None and artifact.y is not None
        cell = [(artifact.x, artifact.y)]
        if not placement_fits(cell, occupied):
            issue("INVENTORY", "Artefakt poza siatką albo w kolizji", artifact.id)
        occupied.update(cell)

    # gracz i wyprawa
    if expedition is None:
        if player.xp >= player_xp_required(player.level + 1):
            issue("XP_PENDING", "Gracz ma nierozliczony awans", player_id)
    else:
        if expedition.level < config.MIN_EXPEDITION_LEVEL:
            issue("EXPEDITION_STATE", f"Poziom wyprawy {expedition.level}", player_id)
        try:
            if not isinstance(json.loads(expedition.state), dict):
                raise ValueError
            if not isinstance(json.loads(expedition.rewarded_fights), list):
                raise ValueError
        except ValueError:
            issue("EXPEDITION_STATE", "Niepoprawny JSON stanu wyprawy", player_id)
    return report


def audit_all_players(session: Session) -> dict[int, AuditReport]:
    """Raporty wszystkich graczy (id gracza -> raport)."""
    ids = session.exec(select(Player.id).order_by(col(Player.id))).all()
    return {pid: audit_player(session, pid) for pid in ids if pid is not None}
