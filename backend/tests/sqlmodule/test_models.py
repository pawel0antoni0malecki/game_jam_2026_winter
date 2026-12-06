"""Testy schematu bazy gry (app/sqlmodule/models.py) na bazie testowej szablonu.

Sprawdzają zgodność z sekcją 6 dokumentacji: tabele, wartości domyślne,
ograniczenia CHECK i UNIQUE, reguły ON DELETE (CASCADE, SET NULL, RESTRICT)
oraz relacje ORM.

Każdy test działa w jednej transakcji, wycofywanej na końcu (fixture session),
więc nie zostawia danych w bazie. Dane stałe mają id od 9001 i nazwy "Test ...",
żeby nie kolidować z danymi z seed_static_data.
"""

import uuid
from collections.abc import Generator
from dataclasses import dataclass

import pytest
from sqlalchemy import delete, func, inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, select

from app.core.db import engine
from app.models import User
from app.sqlmodule.models import (
    Artifact,
    ArtifactDefinition,
    CemeteryEntry,
    Character,
    CharacterClass,
    CharacterListEntry,
    CharacterSkill,
    InventoryItem,
    ItemDefinition,
    ListType,
    Player,
    Skill,
    SkillTarget,
)
from tests.utils.utils import random_email

GAME_TABLES = {
    "player",
    "character_class",
    "skill",
    "character",
    "character_skill",
    "character_list_entry",
    "cemetery_entry",
    "item_definition",
    "inventory_item",
    "artifact_definition",
    "artifact",
    "expedition_state",
    "player_stats",
}

CLASS_ID = 9001
SKILL_IDS = (9001, 9002, 9003)
ITEM_DEF_ID = 9001
ARTIFACT_DEF_ID = 9001


# --- fixtures i pomocnicze ------------------------------------------------------


@pytest.fixture
def session() -> Generator[Session]:
    """Sesja w transakcji wycofywanej po teście."""
    with Session(engine) as s:
        yield s
        s.rollback()


@pytest.fixture
def static(session: Session) -> None:
    """Minimalne dane stałe potrzebne kluczom obcym."""
    session.add(
        CharacterClass(
            id=CLASS_ID, name="Test Klasa", attack=10, accuracy=80, defense=10, speed=5
        )
    )
    session.flush()
    for i, skill_id in enumerate(SKILL_IDS, start=1):
        session.add(
            Skill(
                id=skill_id,
                class_id=CLASS_ID,
                name=f"Test Umiejętność {i}",
                description="Opis testowy.",
                target=SkillTarget.ENEMY,
            )
        )
    session.add(
        ItemDefinition(
            id=ITEM_DEF_ID,
            name="Test Przedmiot",
            shape="[[0,0],[1,0]]",
            effect="heal_health=20; target=character",
        )
    )
    session.add(
        ArtifactDefinition(
            id=ARTIFACT_DEF_ID, name="Test Artefakt", effects="defense_bonus=8"
        )
    )
    session.flush()


@dataclass
class Ids:
    user_id: uuid.UUID
    player_id: int


def make_player(session: Session, nick: str = "gracz") -> Ids:
    user = User(email=random_email(), hashed_password="nie-hasło")
    session.add(user)
    session.flush()
    player = Player(user_id=user.id, nick=nick, avatar=1)
    session.add(player)
    session.flush()
    assert player.id is not None
    return Ids(user_id=user.id, player_id=player.id)


@pytest.fixture
def player(session: Session, static: None) -> Ids:  # noqa: ARG001
    return make_player(session)


def make_character(
    session: Session, player_id: int, name: str = "James", **fields: object
) -> Character:
    character = Character(player_id=player_id, name=name, class_id=CLASS_ID, **fields)
    session.add(character)
    session.flush()
    return character


def assert_rejected(session: Session, *objects: SQLModel) -> None:
    """Baza musi odrzucić zapis; reszta transakcji testu zostaje (savepoint)."""
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.add_all(objects)


def assert_accepted(session: Session, *objects: SQLModel) -> None:
    session.add_all(objects)
    session.flush()


def assert_statement_rejected(session: Session, statement: object) -> None:
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.execute(statement)  # type: ignore[call-overload]


def count(session: Session, model: type[SQLModel], **where: object) -> int:
    statement = select(func.count()).select_from(model)
    for column, value in where.items():
        statement = statement.where(getattr(model, column) == value)
    return session.exec(statement).one()


# --- 6.1 tabele ---------------------------------------------------------------


def test_all_game_tables_exist() -> None:
    tables = set(inspect(engine).get_table_names())
    assert GAME_TABLES <= tables
    assert "enemy" not in tables
    assert "enemy_skill" not in tables


def test_character_has_no_forbidden_columns() -> None:
    columns = {c["name"] for c in inspect(engine).get_columns("character")}
    assert not columns & {"status", "stress", "quirks", "diseases"}


def test_text_columns_are_text() -> None:
    columns = {c["name"]: c for c in inspect(engine).get_columns("skill")}
    for name in ("name", "description", "target", "effects"):
        assert columns[name]["type"].__class__.__name__ == "TEXT"


# --- 6.4.1 player -------------------------------------------------------------


def test_player_defaults(session: Session, player: Ids) -> None:
    p = session.get(Player, player.player_id)
    assert p is not None
    assert (p.level, p.xp, p.gold) == (1, 0, 1000)
    assert (p.infirmary_capacity, p.psychiatric_capacity, p.tavern_level) == (1, 1, 1)


@pytest.mark.parametrize("avatar", [1, 10])
def test_player_avatar_bounds_accepted(session: Session, avatar: int) -> None:
    user = User(email=random_email(), hashed_password="x")
    session.add(user)
    session.flush()
    assert_accepted(session, Player(user_id=user.id, nick="ok", avatar=avatar))


@pytest.mark.parametrize(
    "fields",
    [
        {"avatar": 0},
        {"avatar": 11},
        {"nick": "   "},
        {"nick": ""},
        {"level": 0},
        {"xp": -1},
        {"gold": -1},
        {"infirmary_capacity": 0},
        {"psychiatric_capacity": 0},
        {"tavern_level": 0},
    ],
)
def test_player_invalid_values_rejected(
    session: Session, fields: dict[str, object]
) -> None:
    user = User(email=random_email(), hashed_password="x")
    session.add(user)
    session.flush()
    data: dict[str, object] = {"nick": "gracz", "avatar": 1} | fields
    assert_rejected(session, Player(user_id=user.id, **data))


def test_player_upper_limits_are_guarded_by_code_not_db(
    session: Session, player: Ids
) -> None:
    """6.1: maksima z config.py (np. 3) nie są w CHECK."""
    p = session.get(Player, player.player_id)
    assert p is not None
    p.tavern_level = 4
    p.infirmary_capacity = 4
    p.psychiatric_capacity = 4
    session.flush()


def test_player_user_id_unique(session: Session, player: Ids) -> None:
    assert_rejected(session, Player(user_id=player.user_id, nick="drugi", avatar=2))


def test_player_requires_existing_user(session: Session) -> None:
    assert_rejected(session, Player(user_id=uuid.uuid4(), nick="sierota", avatar=1))


def test_nick_does_not_need_to_be_unique(session: Session) -> None:
    make_player(session, nick="Ten Sam")
    make_player(session, nick="Ten Sam")


# --- 6.4.2 character_class i 6.4.3 skill ----------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"attack": -1},
        {"accuracy": -1},
        {"accuracy": 101},
        {"defense": -1},
        {"defense": 76},
        {"speed": -1},
    ],
)
def test_character_class_invalid_values_rejected(
    session: Session, fields: dict[str, object]
) -> None:
    data: dict[str, object] = {
        "id": 9100,
        "name": "Test Zła Klasa",
        "attack": 1,
        "accuracy": 50,
        "defense": 10,
        "speed": 1,
    } | fields
    assert_rejected(session, CharacterClass(**data))


def test_character_class_defense_75_accepted(session: Session) -> None:
    assert_accepted(
        session,
        CharacterClass(
            id=9101, name="Test Pancerz", attack=0, accuracy=100, defense=75, speed=0
        ),
    )


def test_character_class_name_unique(session: Session, static: None) -> None:  # noqa: ARG001
    assert_rejected(
        session,
        CharacterClass(
            id=9102, name="Test Klasa", attack=1, accuracy=1, defense=1, speed=1
        ),
    )


def test_skill_defaults(session: Session, static: None) -> None:  # noqa: ARG001
    skill = session.get(Skill, SKILL_IDS[0])
    assert skill is not None
    assert (skill.power, skill.duration, skill.cooldown, skill.effects) == (
        0.0,
        0,
        0,
        "",
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"target": "everyone"},
        {"target": "enemies_allies"},  # tylko u bossów, w pliku, nie w bazie
        {"power": -0.1},
        {"duration": -1},
        {"cooldown": -1},
        {"description": "  "},
        {"class_id": 999999},
    ],
)
def test_skill_invalid_values_rejected(
    session: Session,
    static: None,  # noqa: ARG001
    fields: dict[str, object],
) -> None:
    data: dict[str, object] = {
        "id": 9100,
        "class_id": CLASS_ID,
        "name": "Test Zła",
        "description": "Opis.",
        "target": "enemy",
    } | fields
    assert_rejected(session, Skill(**data))


@pytest.mark.parametrize("target", list(SkillTarget))
def test_skill_all_targets_accepted(
    session: Session,
    static: None,  # noqa: ARG001
    target: SkillTarget,
) -> None:
    assert_accepted(
        session,
        Skill(
            id=9200, class_id=CLASS_ID, name="Test Cel", description="x", target=target
        ),
    )


def test_skill_name_unique_within_class(session: Session, static: None) -> None:  # noqa: ARG001
    assert_rejected(
        session,
        Skill(
            id=9100,
            class_id=CLASS_ID,
            name="Test Umiejętność 1",
            description="Duplikat.",
            target="self",
        ),
    )


def test_skill_same_name_in_other_class_accepted(
    session: Session,
    static: None,  # noqa: ARG001
) -> None:
    session.add(
        CharacterClass(
            id=9103, name="Test Inna Klasa", attack=1, accuracy=1, defense=1, speed=1
        )
    )
    session.flush()
    assert_accepted(
        session,
        Skill(
            id=9100,
            class_id=9103,
            name="Test Umiejętność 1",
            description="Inna klasa.",
            target="self",
        ),
    )


# --- 6.4.4 character ----------------------------------------------------------


def test_character_defaults(session: Session, player: Ids) -> None:
    c = make_character(session, player.player_id)
    assert (c.level, c.xp, c.health, c.psyche) == (1, 0, 100, 100)
    assert (c.weapon_level, c.armor_level) == (1, 1)
    assert c.mana is None
    assert c.artifact_id is None


@pytest.mark.parametrize(
    "fields",
    [
        {"level": 0},
        {"xp": -1},
        {"health": -1},
        {"psyche": -1},
        {"mana": -1},
        {"weapon_level": 0},
        {"armor_level": 0},
        {"class_id": 999999},
    ],
)
def test_character_invalid_values_rejected(
    session: Session, player: Ids, fields: dict[str, object]
) -> None:
    data: dict[str, object] = {
        "player_id": player.player_id,
        "name": "Zły",
        "class_id": CLASS_ID,
    } | fields
    assert_rejected(session, Character(**data))


def test_character_zero_and_mana_accepted(session: Session, player: Ids) -> None:
    """health i psyche 0 są dozwolone w bazie (śmierć wykonuje kod), mana 0 też."""
    make_character(session, player.player_id, health=0, psyche=0, mana=0)


def test_character_upper_limits_are_guarded_by_code_not_db(
    session: Session, player: Ids
) -> None:
    """6.1: MAX_HEALTH, MAX_PSYCHE, MAX_MANA i maksimum ulepszeń są w config.py."""
    make_character(
        session,
        player.player_id,
        health=150,
        psyche=150,
        mana=150,
        weapon_level=4,
        armor_level=4,
    )


def test_character_name_unique_per_player(session: Session, player: Ids) -> None:
    make_character(session, player.player_id, name="James")
    assert_rejected(
        session, Character(player_id=player.player_id, name="James", class_id=CLASS_ID)
    )


def test_character_same_name_for_other_player_accepted(
    session: Session, player: Ids
) -> None:
    other = make_player(session)
    make_character(session, player.player_id, name="James")
    make_character(session, other.player_id, name="James")


# --- 6.4.5 character_skill ----------------------------------------------------


def test_character_skills_four_slots(session: Session, player: Ids) -> None:
    c = make_character(session, player.player_id)
    assert c.id is not None
    session.add_all(
        [
            CharacterSkill(character_id=c.id, slot=slot, skill_id=skill_id)
            for slot, skill_id in zip((1, 2, 3), SKILL_IDS, strict=True)
        ]
    )
    session.add(
        Skill(id=9004, class_id=CLASS_ID, name="Test 4", description="x", target="self")
    )
    session.flush()
    session.add(CharacterSkill(character_id=c.id, slot=4, skill_id=9004))
    session.flush()
    session.refresh(c)
    assert sorted(s.slot for s in c.skills) == [1, 2, 3, 4]


@pytest.mark.parametrize("slot", [0, 5])
def test_character_skill_slot_out_of_range_rejected(
    session: Session, player: Ids, slot: int
) -> None:
    c = make_character(session, player.player_id)
    assert c.id is not None
    assert_rejected(
        session, CharacterSkill(character_id=c.id, slot=slot, skill_id=SKILL_IDS[0])
    )


def test_character_skill_slot_unique(session: Session, player: Ids) -> None:
    c = make_character(session, player.player_id)
    assert c.id is not None
    assert_accepted(
        session, CharacterSkill(character_id=c.id, slot=1, skill_id=SKILL_IDS[0])
    )
    assert_rejected(
        session, CharacterSkill(character_id=c.id, slot=1, skill_id=SKILL_IDS[1])
    )


def test_character_skill_no_duplicate_skill(session: Session, player: Ids) -> None:
    c = make_character(session, player.player_id)
    assert c.id is not None
    assert_accepted(
        session, CharacterSkill(character_id=c.id, slot=1, skill_id=SKILL_IDS[0])
    )
    assert_rejected(
        session, CharacterSkill(character_id=c.id, slot=2, skill_id=SKILL_IDS[0])
    )


# --- 6.4.6 character_list_entry -------------------------------------------------


def entry(
    character: Character, player_id: int, list_type: str, position: int
) -> CharacterListEntry:
    assert character.id is not None
    return CharacterListEntry(
        character_id=character.id,
        player_id=player_id,
        list_type=list_type,
        position=position,
    )


@pytest.mark.parametrize("list_type", list(ListType))
def test_list_entry_all_list_types_accepted(
    session: Session, player: Ids, list_type: ListType
) -> None:
    c = make_character(session, player.player_id)
    assert_accepted(session, entry(c, player.player_id, list_type, 1))


@pytest.mark.parametrize(
    ("list_type", "position"),
    [("cemetery", 1), ("tavern", 1), ("active", 0), ("expedition", -1)],
)
def test_list_entry_invalid_rejected(
    session: Session, player: Ids, list_type: str, position: int
) -> None:
    c = make_character(session, player.player_id)
    assert_rejected(session, entry(c, player.player_id, list_type, position))


def test_list_entry_position_unique_within_list(session: Session, player: Ids) -> None:
    a = make_character(session, player.player_id, name="A")
    b = make_character(session, player.player_id, name="B")
    assert_accepted(session, entry(a, player.player_id, "expedition", 1))
    assert_rejected(session, entry(b, player.player_id, "expedition", 1))


def test_list_entry_same_position_on_other_list_accepted(
    session: Session, player: Ids
) -> None:
    a = make_character(session, player.player_id, name="A")
    b = make_character(session, player.player_id, name="B")
    assert_accepted(
        session,
        entry(a, player.player_id, "expedition", 1),
        entry(b, player.player_id, "active", 1),
    )


def test_list_entry_position_above_four_allowed_for_swap(
    session: Session, player: Ids
) -> None:
    """6.4.6: brak CHECK 1-4 dla expedition (pozycja tymczasowa max + 1)."""
    c = make_character(session, player.player_id)
    assert_accepted(session, entry(c, player.player_id, "expedition", 5))


def test_character_is_on_only_one_list(session: Session, player: Ids) -> None:
    c = make_character(session, player.player_id)
    assert_accepted(session, entry(c, player.player_id, "active", 1))
    assert_rejected(session, entry(c, player.player_id, "infirmary", 1))


def test_move_between_lists_is_update_of_list_type(
    session: Session, player: Ids
) -> None:
    c = make_character(session, player.player_id)
    e = entry(c, player.player_id, "recruitment", 1)
    assert_accepted(session, e)
    e.list_type = ListType.ACTIVE
    session.flush()
    session.refresh(c)
    assert c.list_entry is not None
    assert c.list_entry.list_type == "active"


# --- 6.4.7 cemetery_entry -------------------------------------------------------


def test_cemetery_same_name_twice_and_order(session: Session, player: Ids) -> None:
    first = CemeteryEntry(player_id=player.player_id, name="James")
    second = CemeteryEntry(player_id=player.player_id, name="James")
    assert_accepted(session, first)
    assert_accepted(session, second)
    assert first.id is not None and second.id is not None
    assert first.id < second.id


def test_cemetery_blank_name_rejected(session: Session, player: Ids) -> None:
    assert_rejected(session, CemeteryEntry(player_id=player.player_id, name="  "))


# --- 6.4.8 / 6.4.9 ekwipunek ----------------------------------------------------


@pytest.mark.parametrize(("x", "y"), [(0, 0), (11, 7)])
def test_inventory_grid_corners_accepted(
    session: Session, player: Ids, x: int, y: int
) -> None:
    item = InventoryItem(
        player_id=player.player_id, definition_id=ITEM_DEF_ID, x=x, y=y
    )
    assert_accepted(session, item)
    assert item.rotation == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"x": -1},
        {"x": 12},
        {"y": -1},
        {"y": 8},
        {"rotation": -1},
        {"rotation": 4},
        {"definition_id": 999999},
    ],
)
def test_inventory_invalid_rejected(
    session: Session, player: Ids, fields: dict[str, object]
) -> None:
    data: dict[str, object] = {
        "player_id": player.player_id,
        "definition_id": ITEM_DEF_ID,
        "x": 0,
        "y": 0,
    } | fields
    assert_rejected(session, InventoryItem(**data))


def test_item_definition_defaults(session: Session, static: None) -> None:  # noqa: ARG001
    item = session.get(ItemDefinition, ITEM_DEF_ID)
    assert item is not None
    assert item.description == ""


# --- 6.4.10 / 6.4.11 artefakty --------------------------------------------------


def test_artifact_equip_and_relationships(session: Session, player: Ids) -> None:
    artifact = Artifact(player_id=player.player_id, definition_id=ARTIFACT_DEF_ID)
    session.add(artifact)
    session.flush()
    c = make_character(session, player.player_id, artifact_id=artifact.id)
    session.refresh(artifact)
    assert c.artifact is not None
    assert c.artifact.definition is not None
    assert c.artifact.definition.name == "Test Artefakt"
    assert artifact.character is not None
    assert artifact.character.id == c.id


def test_artifact_equipped_by_one_character_only(session: Session, player: Ids) -> None:
    artifact = Artifact(player_id=player.player_id, definition_id=ARTIFACT_DEF_ID)
    session.add(artifact)
    session.flush()
    make_character(session, player.player_id, name="A", artifact_id=artifact.id)
    assert_rejected(
        session,
        Character(
            player_id=player.player_id,
            name="B",
            class_id=CLASS_ID,
            artifact_id=artifact.id,
        ),
    )


def test_many_characters_without_artifact_accepted(
    session: Session, player: Ids
) -> None:
    """UNIQUE(artifact_id) dopuszcza wiele NULL."""
    for name in ("A", "B", "C"):
        make_character(session, player.player_id, name=name)


def test_deleting_artifact_frees_slot(session: Session, player: Ids) -> None:
    """character.artifact_id: ON DELETE SET NULL."""
    artifact = Artifact(player_id=player.player_id, definition_id=ARTIFACT_DEF_ID)
    session.add(artifact)
    session.flush()
    c = make_character(session, player.player_id, artifact_id=artifact.id)
    session.execute(delete(Artifact).where(Artifact.id == artifact.id))  # type: ignore[arg-type]
    session.refresh(c)
    assert c.artifact_id is None


def test_artifact_invalid_definition_rejected(session: Session, player: Ids) -> None:
    assert_rejected(session, Artifact(player_id=player.player_id, definition_id=999999))


# --- 6.3 RESTRICT na danych stałych --------------------------------------------


def test_cannot_delete_class_in_use(session: Session, player: Ids) -> None:
    make_character(session, player.player_id)
    assert_statement_rejected(
        session,
        delete(CharacterClass).where(CharacterClass.id == CLASS_ID),  # type: ignore[arg-type]
    )


def test_cannot_delete_skill_in_use(session: Session, player: Ids) -> None:
    c = make_character(session, player.player_id)
    assert c.id is not None
    assert_accepted(
        session, CharacterSkill(character_id=c.id, slot=1, skill_id=SKILL_IDS[0])
    )
    assert_statement_rejected(
        session,
        delete(Skill).where(Skill.id == SKILL_IDS[0]),  # type: ignore[arg-type]
    )


def test_cannot_delete_item_definition_in_use(session: Session, player: Ids) -> None:
    assert_accepted(
        session,
        InventoryItem(player_id=player.player_id, definition_id=ITEM_DEF_ID, x=0, y=0),
    )
    assert_statement_rejected(
        session,
        delete(ItemDefinition).where(ItemDefinition.id == ITEM_DEF_ID),  # type: ignore[arg-type]
    )


def test_cannot_delete_artifact_definition_in_use(
    session: Session, player: Ids
) -> None:
    assert_accepted(
        session, Artifact(player_id=player.player_id, definition_id=ARTIFACT_DEF_ID)
    )
    assert_statement_rejected(
        session,
        delete(ArtifactDefinition).where(ArtifactDefinition.id == ARTIFACT_DEF_ID),  # type: ignore[arg-type]
    )


# --- 6.3 / 6.6 kaskady ----------------------------------------------------------


def _full_player(session: Session, player: Ids) -> Character:
    """Gracz z postacią, umiejętnością, wpisem, artefaktem, ekwipunkiem i cmentarzem."""
    pid = player.player_id
    artifact = Artifact(player_id=pid, definition_id=ARTIFACT_DEF_ID)
    session.add(artifact)
    session.flush()
    c = make_character(session, pid, artifact_id=artifact.id)
    assert c.id is not None
    session.add_all(
        [
            CharacterSkill(character_id=c.id, slot=1, skill_id=SKILL_IDS[0]),
            entry(c, pid, "expedition", 1),
            CemeteryEntry(player_id=pid, name="John"),
            InventoryItem(player_id=pid, definition_id=ITEM_DEF_ID, x=0, y=0),
        ]
    )
    session.flush()
    return c


def test_deleting_user_removes_all_game_data(session: Session, player: Ids) -> None:
    """Jak DELETE /users/me w szablonie (session.delete(user), 2.19)."""
    _full_player(session, player)
    pid = player.player_id
    user = session.get(User, player.user_id)
    session.delete(user)
    session.flush()
    session.expire_all()
    assert session.get(Player, pid) is None
    for model in (
        Character,
        CharacterListEntry,
        CemeteryEntry,
        InventoryItem,
        Artifact,
    ):
        assert count(session, model, player_id=pid) == 0, model.__name__
    # dane stałe zostają
    assert session.get(CharacterClass, CLASS_ID) is not None
    assert session.get(Skill, SKILL_IDS[0]) is not None


def test_deleting_character_in_db_removes_skills_and_list_entry(
    session: Session, player: Ids
) -> None:
    """ON DELETE CASCADE z character (6.3), bez udziału ORM."""
    c = _full_player(session, player)
    cid = c.id
    session.execute(delete(Character).where(Character.id == cid))  # type: ignore[arg-type]
    session.expire_all()
    assert count(session, CharacterSkill, character_id=cid) == 0
    assert count(session, CharacterListEntry, character_id=cid) == 0
    # cmentarz i artefakt nie są kasowane kaskadą (śmierć robi to jawnie, 6.6)
    assert count(session, CemeteryEntry, player_id=player.player_id) == 1
    assert count(session, Artifact, player_id=player.player_id) == 1


def test_death_procedure_order_works(session: Session, player: Ids) -> None:
    """Kolejność z 6.6: cmentarz, usunięcie postaci, potem jej artefakt."""
    c = _full_player(session, player)
    artifact_id = c.artifact_id
    session.add(CemeteryEntry(player_id=player.player_id, name=c.name))
    session.delete(c)
    session.flush()
    session.execute(delete(Artifact).where(Artifact.id == artifact_id))  # type: ignore[arg-type]
    session.expire_all()
    assert count(session, Character, player_id=player.player_id) == 0
    assert count(session, Artifact, player_id=player.player_id) == 0
    names = session.exec(
        select(CemeteryEntry.name)
        .where(CemeteryEntry.player_id == player.player_id)
        .order_by(CemeteryEntry.id)  # type: ignore[arg-type]
    ).all()
    assert names == ["John", "James"]


# --- relacje ORM ----------------------------------------------------------------


def test_player_relationships(session: Session, player: Ids) -> None:
    _full_player(session, player)
    p = session.get(Player, player.player_id)
    assert p is not None
    session.refresh(p)
    assert [c.name for c in p.characters] == ["James"]
    assert len(p.list_entries) == 1
    assert [e.name for e in p.cemetery] == ["John"]
    assert len(p.inventory) == 1
    assert p.inventory[0].definition is not None
    assert len(p.artifacts) == 1
    c = p.characters[0]
    assert c.character_class is not None
    assert c.character_class.name == "Test Klasa"
    assert c.skills[0].skill is not None
    assert c.skills[0].skill.name == "Test Umiejętność 1"
