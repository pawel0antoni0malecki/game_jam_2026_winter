"""Modele tabel gry (SQLModel, table=True), schemat wg sekcji 6 dokumentacji.

Importowane w app/models.py, żeby widział je szablon (init_db, Alembic).
Ten plik NIE importuje app.models (unikamy cyklu importów); tabela "user"
z szablonu jest wskazywana tylko przez klucz obcy "user.id".

Zasady (6.1):
  - w CHECK są tylko wartości stałe (avatar 1-10, list_type, target,
    siatka ekwipunku, slot 1-4) i dolne granice; górne granice trzymane
    w config.py (pojemności, poziomy, MAX_HEALTH, MAX_PSYCHE, MAX_MANA)
    pilnuje kod,
  - kolumny tekstowe mają typ TEXT,
  - dane stałe (character_class, skill, artifact_definition,
    item_definition) kopiuje z pliku seed_static_data; przeciwników
    (enemy, enemy_skill) nie ma w bazie (2.18).
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, Index, Text, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

__all__ = [
    "PlayerNotice",
    "ArenaMatch",
    "ArenaQueueEntry",
    "Artifact",
    "ArtifactDefinition",
    "CemeteryEntry",
    "Character",
    "ExpeditionState",
    "CharacterClass",
    "CharacterListEntry",
    "CharacterSkill",
    "InventoryItem",
    "ItemDefinition",
    "ListType",
    "Player",
    "PlayerStats",
    "Skill",
    "SkillTarget",
]


class SkillTarget(StrEnum):
    """Dozwolone wartości skill.target (2.2)."""

    SELF = "self"
    ALLY = "ally"
    ALLIES = "allies"
    ENEMY = "enemy"
    ENEMIES = "enemies"


class ListType(StrEnum):
    """Pięć list żywych postaci (2.4)."""

    ACTIVE = "active"
    RECRUITMENT = "recruitment"
    INFIRMARY = "infirmary"
    PSYCHIATRIC = "psychiatric"
    EXPEDITION = "expedition"


def _in_check(column: str, enum: type[StrEnum]) -> str:
    """Treść CHECK column IN (...) dla stałego zbioru wartości enuma."""
    values = ", ".join(f"'{e.value}'" for e in enum)
    return f"{column} IN ({values})"


def _not_blank(column: str) -> str:
    """Treść CHECK: tekst niepusty po obcięciu spacji."""
    return f"length(trim({column})) > 0"


# --- 6.4.1 player ------------------------------------------------------------


class Player(SQLModel, table=True):
    """Profil gry powiązany 1:1 z użytkownikiem szablonu (2.1)."""

    __table_args__ = (
        CheckConstraint(_not_blank("nick"), name="ck_player_nick_not_empty"),
        CheckConstraint("avatar BETWEEN 1 AND 10", name="ck_player_avatar"),
        CheckConstraint("level >= 1", name="ck_player_level"),
        CheckConstraint("xp >= 0", name="ck_player_xp"),
        CheckConstraint("gold >= 0", name="ck_player_gold"),
        CheckConstraint("infirmary_capacity >= 1", name="ck_player_infirmary_capacity"),
        CheckConstraint(
            "psychiatric_capacity >= 1", name="ck_player_psychiatric_capacity"
        ),
        CheckConstraint("tavern_level >= 1", name="ck_player_tavern_level"),
    )

    id: int | None = Field(default=None, primary_key=True)
    nick: str = Field(sa_type=Text)
    user_id: uuid.UUID = Field(
        foreign_key="user.id", unique=True, nullable=False, ondelete="CASCADE"
    )
    avatar: int
    level: int = 1
    xp: int = 0
    gold: int = 1000  # START_GOLD (config.py) ustawia create_player_profile
    infirmary_capacity: int = 1
    psychiatric_capacity: int = 1
    tavern_level: int = 1

    characters: list[Character] = Relationship(
        back_populates="player", cascade_delete=True
    )
    list_entries: list[CharacterListEntry] = Relationship(
        back_populates="player", cascade_delete=True
    )
    cemetery: list[CemeteryEntry] = Relationship(
        back_populates="player", cascade_delete=True
    )
    inventory: list[InventoryItem] = Relationship(
        back_populates="player", cascade_delete=True
    )
    artifacts: list[Artifact] = Relationship(
        back_populates="player", cascade_delete=True
    )


# --- 6.4.2 character_class -----------------------------------------------------


class CharacterClass(SQLModel, table=True):
    """Klasa postaci, dane stałe (6 wierszy, 4.1)."""

    __tablename__ = "character_class"
    __table_args__ = (
        CheckConstraint("attack >= 0", name="ck_character_class_attack"),
        CheckConstraint(
            "accuracy BETWEEN 0 AND 100", name="ck_character_class_accuracy"
        ),
        CheckConstraint("defense BETWEEN 0 AND 75", name="ck_character_class_defense"),
        CheckConstraint("speed >= 0", name="ck_character_class_speed"),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(sa_type=Text, unique=True)
    attack: int
    accuracy: int  # %
    defense: int  # %, maksymalnie 75
    speed: int  # kolejność tur, wyższa = wcześniej

    skills: list[Skill] = Relationship(back_populates="character_class")
    characters: list[Character] = Relationship(back_populates="character_class")


# --- 6.4.3 skill ---------------------------------------------------------------


class Skill(SQLModel, table=True):
    """Umiejętność klasy, dane stałe (36 wierszy, 6.8)."""

    __table_args__ = (
        UniqueConstraint("class_id", "name", name="uq_skill_class_id_name"),
        CheckConstraint(_not_blank("description"), name="ck_skill_description"),
        CheckConstraint(_in_check("target", SkillTarget), name="ck_skill_target"),
        CheckConstraint("power >= 0", name="ck_skill_power"),
        CheckConstraint("duration >= 0", name="ck_skill_duration"),
        CheckConstraint("cooldown >= 0", name="ck_skill_cooldown"),
    )

    id: int | None = Field(default=None, primary_key=True)
    class_id: int = Field(
        foreign_key="character_class.id", nullable=False, ondelete="RESTRICT"
    )
    name: str = Field(sa_type=Text)
    description: str = Field(sa_type=Text)
    target: SkillTarget = Field(sa_type=Text)
    power: float = 0.0  # mnożnik obrażeń względem attack
    duration: int = 0  # tury, 0 = natychmiast
    cooldown: int = 0  # tury
    effects: str = Field(default="", sa_type=Text)  # "klucz=wartość; ..."

    character_class: CharacterClass | None = Relationship(back_populates="skills")


# --- 6.4.8 item_definition -----------------------------------------------------


class ItemDefinition(SQLModel, table=True):
    """Katalog przedmiotów, dane stałe (11 wierszy, 4.7)."""

    __tablename__ = "item_definition"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(sa_type=Text, unique=True)
    description: str = Field(default="", sa_type=Text)
    shape: str = Field(sa_type=Text)  # JSON: [[dx, dy], ...]
    effect: str = Field(sa_type=Text)  # "klucz=wartość; ..."


# --- 6.4.10 artifact_definition ------------------------------------------------


class ArtifactDefinition(SQLModel, table=True):
    """Katalog artefaktów, dane stałe (12 wierszy, 4.6)."""

    __tablename__ = "artifact_definition"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(sa_type=Text, unique=True)
    description: str = Field(default="", sa_type=Text)
    effects: str = Field(sa_type=Text)  # "klucz=wartość; ..."


# --- 6.4.4 character -----------------------------------------------------------


class Character(SQLModel, table=True):
    """Żywa postać gracza (2.3). Zmarła postać jest usuwana z bazy (2.5)."""

    __table_args__ = (
        UniqueConstraint("player_id", "name", name="uq_character_player_id_name"),
        CheckConstraint("level >= 1", name="ck_character_level"),
        CheckConstraint("xp >= 0", name="ck_character_xp"),
        CheckConstraint("health >= 0", name="ck_character_health"),
        CheckConstraint("psyche >= 0", name="ck_character_psyche"),
        CheckConstraint("mana IS NULL OR mana >= 0", name="ck_character_mana"),
        CheckConstraint("weapon_level >= 1", name="ck_character_weapon_level"),
        CheckConstraint("armor_level >= 1", name="ck_character_armor_level"),
        CheckConstraint("avatar >= 1", name="ck_character_avatar"),
    )

    id: int | None = Field(default=None, primary_key=True)
    player_id: int = Field(
        foreign_key="player.id", nullable=False, ondelete="CASCADE", index=True
    )
    name: str = Field(sa_type=Text)
    class_id: int = Field(
        foreign_key="character_class.id",
        nullable=False,
        ondelete="RESTRICT",
        index=True,
    )
    level: int = 1
    xp: int = 0
    health: int = 100  # MAX_HEALTH pilnuje kod
    psyche: int = 100  # MAX_PSYCHE pilnuje kod
    mana: int | None = None  # tylko Mag (MAX_MANA), inne klasy NULL
    artifact_id: int | None = Field(
        default=None,
        foreign_key="artifact.id",
        unique=True,
        nullable=True,
        ondelete="SET NULL",
    )  # NULL = wolne miejsce na artefakt
    weapon_level: int = 1  # maksimum w config.py
    armor_level: int = 1  # maksimum w config.py
    # numer awatara w klasie (1..AVATARS_PER_CLASS), różny od awatarów innych
    # żyjących postaci tej samej klasy u gracza (pick_avatar)
    avatar: int = 1

    player: Player | None = Relationship(back_populates="characters")
    character_class: CharacterClass | None = Relationship(back_populates="characters")
    artifact: Optional["Artifact"] = Relationship(back_populates="character")  # noqa: UP037, UP045 - forward ref
    skills: list[CharacterSkill] = Relationship(
        back_populates="character", cascade_delete=True
    )
    list_entry: Optional["CharacterListEntry"] = Relationship(  # noqa: UP037, UP045 - forward ref
        back_populates="character", cascade_delete=True
    )


# --- 6.4.5 character_skill -----------------------------------------------------


class CharacterSkill(SQLModel, table=True):
    """Jedna z 4 umiejętności postaci (slot 1-4)."""

    __tablename__ = "character_skill"
    __table_args__ = (
        UniqueConstraint(
            "character_id", "skill_id", name="uq_character_skill_character_id_skill_id"
        ),
        CheckConstraint("slot BETWEEN 1 AND 4", name="ck_character_skill_slot"),
    )

    character_id: int = Field(
        foreign_key="character.id", primary_key=True, ondelete="CASCADE"
    )
    slot: int = Field(primary_key=True)
    skill_id: int = Field(foreign_key="skill.id", nullable=False, ondelete="RESTRICT")

    character: Character | None = Relationship(back_populates="skills")
    skill: Skill | None = Relationship()


# --- 6.4.6 character_list_entry ------------------------------------------------


class CharacterListEntry(SQLModel, table=True):
    """Wpis postaci na jednej z 5 list (PK = character_id, 2.4)."""

    __tablename__ = "character_list_entry"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "list_type",
            "position",
            name="uq_character_list_entry_player_id_list_type_position",
        ),
        CheckConstraint(_in_check("list_type", ListType), name="ck_list_entry_type"),
        CheckConstraint("position >= 1", name="ck_list_entry_position"),
        CheckConstraint("deposit >= 0", name="ck_list_entry_deposit"),
    )

    character_id: int = Field(
        foreign_key="character.id", primary_key=True, ondelete="CASCADE"
    )
    # bez osobnego indeksu: pokrywa go UNIQUE (player_id, list_type, position)
    player_id: int = Field(foreign_key="player.id", nullable=False, ondelete="CASCADE")
    list_type: ListType = Field(sa_type=Text)
    position: int  # dla expedition 1-4 (pilnuje kod)
    # złoto zapłacone za pobyt w lecznicy / psychiatryku; wraca do gracza,
    # gdy postać opuszcza budynek (place_on_list)
    deposit: int = 0

    character: Character | None = Relationship(back_populates="list_entry")
    player: Player | None = Relationship(back_populates="list_entries")


# --- 6.4.7 cemetery_entry ------------------------------------------------------


class CemeteryEntry(SQLModel, table=True):
    """Imię zmarłej postaci; id rosnąco = kolejność śmierci (2.5)."""

    __tablename__ = "cemetery_entry"
    __table_args__ = (
        CheckConstraint(_not_blank("name"), name="ck_cemetery_name"),
        Index("ix_cemetery_entry_player_id_id", "player_id", "id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    player_id: int = Field(foreign_key="player.id", nullable=False, ondelete="CASCADE")
    name: str = Field(sa_type=Text)

    player: Player | None = Relationship(back_populates="cemetery")


# --- 6.4.9 inventory_item ------------------------------------------------------


class InventoryItem(SQLModel, table=True):
    """Przedmiot w ekwipunku gracza na siatce 8x12 (2.7)."""

    __tablename__ = "inventory_item"
    __table_args__ = (
        CheckConstraint("x BETWEEN 0 AND 11", name="ck_inventory_x"),
        CheckConstraint("y BETWEEN 0 AND 7", name="ck_inventory_y"),
        CheckConstraint("rotation IN (0, 1, 2, 3)", name="ck_inventory_rotation"),
    )

    id: int | None = Field(default=None, primary_key=True)
    player_id: int = Field(
        foreign_key="player.id", nullable=False, ondelete="CASCADE", index=True
    )
    definition_id: int = Field(
        foreign_key="item_definition.id", nullable=False, ondelete="RESTRICT"
    )
    x: int  # kolumna lewego górnego rogu
    y: int  # wiersz lewego górnego rogu
    rotation: int = 0  # x 90 stopni zgodnie z ruchem wskazówek zegara

    player: Player | None = Relationship(back_populates="inventory")
    definition: ItemDefinition | None = Relationship()


# --- 6.4.11 artifact -----------------------------------------------------------


class Artifact(SQLModel, table=True):
    """Artefakt posiadany przez gracza (2.8).

    x, y: pole w siatce ekwipunku, które artefakt zajmuje (1 komórka), albo
    oba None, gdy artefakt nie leży w ekwipunku (np. jest założony).
    """

    __table_args__ = (
        CheckConstraint("(x IS NULL) = (y IS NULL)", name="ck_artifact_xy_together"),
        CheckConstraint("x IS NULL OR x >= 0", name="ck_artifact_x"),
        CheckConstraint("y IS NULL OR y >= 0", name="ck_artifact_y"),
    )

    id: int | None = Field(default=None, primary_key=True)
    player_id: int = Field(
        foreign_key="player.id", nullable=False, ondelete="CASCADE", index=True
    )
    definition_id: int = Field(
        foreign_key="artifact_definition.id", nullable=False, ondelete="RESTRICT"
    )
    x: int | None = None
    y: int | None = None

    player: Player | None = Relationship(back_populates="artifacts")
    definition: ArtifactDefinition | None = Relationship()
    character: Character | None = Relationship(
        back_populates="artifact", sa_relationship_kwargs={"uselist": False}
    )


# --- expedition_state (NOWE) ---------------------------------------------------


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ExpeditionState(SQLModel, table=True):
    """Stan aktywnej wyprawy gracza. Istnienie wiersza = wyprawa aktywna."""

    __tablename__ = "expedition_state"
    __table_args__ = (CheckConstraint("level >= 1", name="ck_expedition_state_level"),)

    player_id: int = Field(
        foreign_key="player.id", primary_key=True, ondelete="CASCADE"
    )
    level: int  # poziom wyprawy policzony przy starcie
    state: str = Field(default="{}", sa_type=Text)  # JSON klienta, nieprzejrzysty
    rewarded_fights: str = Field(default="[]", sa_type=Text)  # JSON: lista fight_id
    started_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )


# --- player_stats (NOWE) ---------------------------------------------------------

STAT_COUNTERS = (
    "expeditions_won",
    "expeditions_lost",
    "characters_lost",
    "best_expedition_level",
    "fights_won",
    "total_gold_earned",
)


class PlayerStats(SQLModel, table=True):
    """Statystyki gracza do rankingu, 1:1 z player."""

    __tablename__ = "player_stats"
    __table_args__ = tuple(
        CheckConstraint(f"{c} >= 0", name=f"ck_player_stats_{c}") for c in STAT_COUNTERS
    )

    player_id: int = Field(
        foreign_key="player.id", primary_key=True, ondelete="CASCADE"
    )
    expeditions_won: int = 0
    expeditions_lost: int = 0
    characters_lost: int = 0
    best_expedition_level: int = 0
    fights_won: int = 0
    total_gold_earned: int = 0


# --- arena (NOWE): walki gracz kontra gracz ----------------------------------------


class ArenaQueueEntry(SQLModel, table=True):
    """Gracz czekający na przeciwnika na arenie (kolejka, kto pierwszy)."""

    __tablename__ = "arena_queue"

    player_id: int = Field(
        foreign_key="player.id", primary_key=True, ondelete="CASCADE"
    )
    joined_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )
    # ostatnie odpytanie kolejki: gracz, który zamknął stronę, wypada z niej
    seen_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )


class ArenaMatch(SQLModel, table=True):
    """Walka na arenie dwóch graczy. Stan liczy wyłącznie serwer; version
    rośnie przy każdej zmianie (klienci porównują ją ze swoją)."""

    __tablename__ = "arena_match"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_arena_match_version"),
        CheckConstraint(
            "status IN ('active', 'finished')", name="ck_arena_match_status"
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    player1_id: int = Field(foreign_key="player.id", ondelete="CASCADE")
    player2_id: int = Field(foreign_key="player.id", ondelete="CASCADE")
    status: str = "active"
    winner_id: int | None = None
    end_reason: str | None = None  # knockout | timeout
    version: int = 1
    state: str = Field(default="{}", sa_type=Text)  # JSON stanu walki
    turn_started_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )


class PlayerNotice(SQLModel, table=True):
    """Powiadomienie dla gracza do pokazania w grze (np. nowi bohaterowie
    po śmierci całej drużyny). Usuwane, gdy gracz je zamknie."""

    __tablename__ = "player_notice"

    id: int | None = Field(default=None, primary_key=True)
    player_id: int = Field(foreign_key="player.id", ondelete="CASCADE", index=True)
    kind: str  # np. "new_heroes"
    title: str = Field(sa_type=Text)
    text: str = Field(sa_type=Text)
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )
