"""Schematy żądań i odpowiedzi API gry (Pydantic).

Odpowiedzi czytają pola z obiektów tabel i dataclass z sqlmodule
(from_attributes), więc nie wystawiają niczego poza wymienionymi polami
(np. user_id gracza zostaje na serwerze).
"""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

from app.sqlmodule import config

ListType = Literal["active", "recruitment", "infirmary", "psychiatric", "expedition"]
MoveTarget = Literal["active", "infirmary", "psychiatric", "expedition"]
Building = Literal["tavern", "infirmary", "psychiatric"]
GearPart = Literal["weapon", "armor"]
HealPart = Literal["health", "psyche", "both"]
LeaderboardOrder = Literal[
    "best_expedition_level",
    "expeditions_won",
    "total_gold_earned",
    "characters_lost",
    "level",
]


# Id w ścieżce i w treści żądania: kolumny INTEGER, więc 1..MAX_DB_INT
# (większa liczba dałaby błąd bazy, czyli 500, zamiast 422).
IdPath = Annotated[int, Path(ge=1, le=config.MAX_DB_INT)]
Id = Annotated[int, Field(ge=1, le=config.MAX_DB_INT)]
DbInt = Annotated[int, Field(ge=0, le=config.MAX_DB_INT)]
Position = Annotated[int, Field(ge=1, le=config.MAX_LIST_POSITION)]
# Nick i imię: długość po obcięciu spacji sprawdza logika (GameValidationError);
# schemat odrzuca tylko teksty absurdalnie długie.
RawName = Annotated[str, Field(max_length=4 * config.NICK_MAX_LENGTH)]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- dane stałe ---------------------------------------------------------------


class CharacterClassPublic(Schema):
    id: int
    name: str
    attack: int
    accuracy: int
    defense: int
    speed: int


class SkillPublic(Schema):
    id: int
    class_id: int
    name: str
    description: str
    target: str
    power: float
    duration: int
    cooldown: int
    effects: str


class ArtifactDefinitionPublic(Schema):
    id: int
    name: str
    description: str
    effects: str


class ItemDefinitionPublic(Schema):
    id: int
    name: str
    description: str
    shape: list[tuple[int, int]]
    effect: str


# --- gracz --------------------------------------------------------------------


class PlayerCreate(BaseModel):
    nick: RawName
    avatar: int = Field(ge=config.AVATAR_MIN, le=config.AVATAR_MAX)


class NickUpdate(BaseModel):
    nick: RawName


class PlayerPublic(Schema):
    id: int
    nick: str
    avatar: int
    level: int
    xp: int
    gold: int
    infirmary_capacity: int
    psychiatric_capacity: int
    tavern_level: int


class PricesPublic(BaseModel):
    """Cennik z config: leczenie za punkt i rozbudowa budynków.

    Listy kosztów rozbudowy idą po kolei od poziomu 1: element 0 to koszt
    przejścia z 1 na 2, element 1 z 2 na 3 itd.
    """

    heal_health_cost: int  # stała cena za całe leczenie zdrowia
    heal_psyche_cost: int  # stała cena za całe leczenie psychiki
    recruitment_cost: int  # werbunek postaci z karczmy
    max_building_capacity: int
    building_capacity_upgrade_costs: list[int]
    tavern_upgrade_costs: list[int]
    # liczba kandydatów w karczmie na kolejnych poziomach (element 0: poziom 1)
    tavern_limits: list[int]
    # kuźnia: broń i pancerz (element 0: z poziomu 1 na 2)
    gear_upgrade_costs: list[int]
    max_gear_level: int
    weapon_damage_bonus_per_level: float  # +15% obrażeń za poziom broni
    armor_defense_bonus_per_level: float  # +5 obrony za poziom pancerza


class PlayerStatsPublic(Schema):
    expeditions_won: int
    expeditions_lost: int
    characters_lost: int
    best_expedition_level: int
    fights_won: int
    total_gold_earned: int


class LeaderboardEntryPublic(Schema):
    player_id: int
    nick: str
    avatar: int
    level: int
    stats: PlayerStatsPublic


# --- postacie i listy -----------------------------------------------------------


class CharacterPublic(Schema):
    id: int
    name: str
    class_id: int
    level: int
    xp: int
    health: int
    psyche: int
    mana: int | None
    weapon_level: int
    armor_level: int
    artifact_id: int | None
    avatar: int  # numer awatara w klasie (1-16)


class CharacterDetailsPublic(Schema):
    character: CharacterPublic
    character_class: CharacterClassPublic
    list_type: str
    position: int
    skills: list[SkillPublic]
    artifact: ArtifactDefinitionPublic | None


class ListEntryPublic(Schema):
    character_id: int
    list_type: str
    position: int


class ArtifactPublic(Schema):
    id: int
    definition_id: int
    # pole w ekwipunku albo null, gdy artefakt nie leży w ekwipunku
    x: int | None = None
    y: int | None = None


class ArtifactInfoPublic(Schema):
    artifact: ArtifactPublic
    definition: ArtifactDefinitionPublic
    character_id: int | None


class AllListsPublic(Schema):
    active: list[CharacterPublic]
    recruitment: list[CharacterPublic]
    infirmary: list[CharacterPublic]
    psychiatric: list[CharacterPublic]
    expedition: list[CharacterPublic]
    cemetery: list[str]
    artifacts: list[ArtifactInfoPublic]
    expedition_active: bool


class MoveRequest(BaseModel):
    target_list: MoveTarget
    position: Position | None = None


class SwapRequest(BaseModel):
    character_a_id: Id
    character_b_id: Id


class GearUpgradeRequest(BaseModel):
    part: GearPart


class HealRequest(BaseModel):
    part: HealPart = "both"


class HealResultPublic(Schema):
    character: CharacterPublic
    cost: int


class EnemySkillPublic(Schema):
    id: int
    name: str
    description: str
    # enemy: jedna postać drużyny, enemies: cała drużyna, self: on sam,
    # enemies_allies: jego towarzysze (strona przeciwników)
    target: str
    power: float
    duration: int
    cooldown: int
    effects: str


class EnemyPublic(Schema):
    """Przeciwnik z danych stałych (nie z bazy, 2.18), z umiejętnościami."""

    id: int
    name: str
    level: int  # poziom katalogowy 1-5
    enemy_class: str
    is_boss: bool
    slots: int  # boss zajmuje 2 pola
    description: str
    health: int
    attack: int
    accuracy: int
    defense: int
    speed: int
    base_xp: int
    gold_min: int
    gold_max: int
    skills: list[EnemySkillPublic]


class StatsChangeRequest(BaseModel):
    health_delta: int = 0
    psyche_delta: int = 0
    mana_delta: int = 0
    artifact_guard_available: bool = True


class StatsResultPublic(Schema):
    character: CharacterPublic | None
    died: bool
    guard_triggered: bool
    name: str


class EquipRequest(BaseModel):
    artifact_id: Id


class CombatStatsPublic(BaseModel):
    attack: float
    accuracy: float
    defense: float
    speed: float
    damage_dealt_mult: float
    damage_taken_mult: float
    reflect_damage: float


# --- ekwipunek ------------------------------------------------------------------


class InventoryItemPublic(Schema):
    id: int
    definition_id: int
    x: int
    y: int
    rotation: int


class InventoryItemCreate(BaseModel):
    definition_id: Id
    x: int = Field(ge=0, lt=config.INVENTORY_WIDTH)
    y: int = Field(ge=0, lt=config.INVENTORY_HEIGHT)
    rotation: int = Field(default=0, ge=0, le=3)


class PlacementRequest(BaseModel):
    x: int = Field(ge=0, lt=config.INVENTORY_WIDTH)
    y: int = Field(ge=0, lt=config.INVENTORY_HEIGHT)
    rotation: int | None = Field(default=None, ge=0, le=3)


class ArtifactPositionRequest(BaseModel):
    """Pole ekwipunku dla artefaktu (zajmuje 1 komórkę)."""

    x: int = Field(ge=0, lt=config.INVENTORY_WIDTH)
    y: int = Field(ge=0, lt=config.INVENTORY_HEIGHT)


class PlacementCheckPublic(BaseModel):
    fits: bool


class ItemUseRequest(BaseModel):
    character_id: Id | None = None
    in_combat: bool = False


class ItemUsePublic(Schema):
    effect: dict[str, float | str]
    characters: list[CharacterPublic]


# --- wyprawa --------------------------------------------------------------------


class ExpeditionStartRequest(BaseModel):
    state: dict[str, Any] = Field(default_factory=dict)


class ExpeditionStartPublic(Schema):
    expedition_level: int
    party: list[CharacterPublic]


class ExpeditionStateUpdate(BaseModel):
    state: dict[str, Any]


class ExpeditionStatePublic(Schema):
    level: int
    state: dict[str, Any]
    rewarded_fights: list[str]
    started_at: datetime
    updated_at: datetime


class FightRewardsRequest(BaseModel):
    fight_id: str = Field(min_length=1, max_length=config.FIGHT_ID_MAX_LENGTH)
    gold: int = Field(ge=0, le=config.FIGHT_MAX_GOLD)
    xp: int = Field(ge=0, le=config.FIGHT_MAX_XP)


class RewardsPublic(Schema):
    gold: int
    xp: int
    died: list[str]


class ManaPublic(BaseModel):
    character_id: int
    mana: int


class FinishRequest(BaseModel):
    success: bool


class LevelRewardPublic(Schema):
    level: int
    gold: int
    artifacts: int


class ExpeditionEndPublic(Schema):
    character_level_ups: dict[int, int]
    player_level_ups: int
    level_rewards: list[LevelRewardPublic]
    artifacts: list[ArtifactPublic]
    chest_items: list[ItemDefinitionPublic]
    recruitment: list[CharacterPublic]


# --- kontrola i administrator ------------------------------------------------------


class AuditIssuePublic(Schema):
    code: str
    message: str
    object_id: int | None


class AuditReportPublic(Schema):
    player_id: int
    ok: bool
    issues: list[AuditIssuePublic]


class AdminResultPublic(Schema):
    message: str
    value: Any = None
    audit_issues: list[AuditIssuePublic]
    expedition_active: bool


class AdminPlayerListEntry(Schema):
    player_id: int
    user_id: uuid.UUID
    email: str
    nick: str
    level: int
    gold: int
    expedition_active: bool


class AdminPlayerPublic(PlayerPublic):
    user_id: uuid.UUID


class PlayerDumpPublic(Schema):
    player: AdminPlayerPublic
    stats: PlayerStatsPublic
    lists: dict[str, list[CharacterDetailsPublic]]
    artifacts: list[ArtifactInfoPublic]
    inventory: list[InventoryItemPublic]
    cemetery: list[str]
    expedition: ExpeditionStatePublic | None
    audit: AuditReportPublic


class ServerOverviewPublic(Schema):
    players: int
    characters_total: int
    characters_by_list: dict[str, int]
    artifacts: int
    items: int
    active_expeditions: int
    gold_in_circulation: int
    max_player_level: int
    server_time: datetime


class ActiveExpeditionPublic(Schema):
    player_id: int
    nick: str
    level: int
    started_at: datetime
    updated_at: datetime
    minutes_since_update: int


class GoldChange(BaseModel):
    amount: int = Field(
        ge=-config.ADMIN_MAX_GOLD_CHANGE, le=config.ADMIN_MAX_GOLD_CHANGE
    )


class ProgressUpdate(BaseModel):
    level: int = Field(ge=1, le=config.MAX_DB_INT)
    xp: DbInt = 0


class BuildingLevelUpdate(BaseModel):
    level: int = Field(ge=1, le=config.MAX_DB_INT)


class GrantRequest(BaseModel):
    definition_id: Id
    count: int = Field(default=1, ge=1, le=config.ADMIN_MAX_GRANT_COUNT)


class AdminCharacterCreate(BaseModel):
    list_type: ListType
    class_id: Id | None = None
    name: RawName | None = None


class AdminCharacterUpdate(BaseModel):
    level: int | None = Field(default=None, ge=1, le=config.MAX_DB_INT)
    xp: DbInt | None = None
    health: int | None = Field(default=None, ge=1, le=config.MAX_HEALTH)
    psyche: int | None = Field(default=None, ge=1, le=config.MAX_PSYCHE)
    mana: int | None = Field(default=None, ge=0, le=config.MAX_MANA)
    weapon_level: int | None = Field(default=None, ge=1, le=config.MAX_GEAR_LEVEL)
    armor_level: int | None = Field(default=None, ge=1, le=config.MAX_GEAR_LEVEL)


class AdminMoveRequest(BaseModel):
    target_list: ListType
    position: Position | None = None


class CloseExpeditionRequest(BaseModel):
    mode: Literal["failure", "discard"]


class ConfirmRequest(BaseModel):
    confirm: bool


class ResetAllRequest(BaseModel):
    confirm_phrase: str


# --- arena -------------------------------------------------------------------------

ArenaQueueStatus = Literal["idle", "waiting", "matched"]


class ArenaStatusPublic(BaseModel):
    status: ArenaQueueStatus
    match_id: int | None = None


class ArenaVersionPublic(BaseModel):
    """Lekka odpowiedź co 0,5 s: klient porównuje version ze swoją."""

    match_id: int
    version: int
    status: Literal["active", "finished"]
    turn: int
    seconds_left: float


class ArenaSkillPublic(BaseModel):
    id: int
    name: str
    description: str
    target: str
    power: float
    duration: int
    cooldown: int
    effects: str


class ArenaUnitPublic(BaseModel):
    uid: str
    owner: int
    character_id: int
    name: str
    class_id: int
    class_name: str
    avatar: int
    level: int
    health: int
    psyche: int
    mana: int | None
    armor: int
    acted: bool
    stunned: int
    taunt: int
    cooldowns: dict[str, int]
    skills: list[ArenaSkillPublic]


class ArenaHitPublic(BaseModel):
    uid: str
    damage: int | None = None
    healed: int | None = None
    lifesteal: int | None = None
    missed: bool = False
    stunned: bool = False
    knocked_out: bool = False


class ArenaLogPublic(BaseModel):
    """Jedna akcja: kto (actor) czym (skill) i komu ile zadał / wyleczył."""

    seq: int
    round: int
    type: Literal["action", "dot", "timeout"]
    player: int | None = None
    actor: str | None = None
    skill_id: int | None = None
    skill: str | None = None
    targets: list[ArenaHitPublic] = []


class ArenaPlayerPublic(BaseModel):
    player_id: int
    nick: str
    avatar: int


class ArenaMatchPublic(BaseModel):
    id: int
    version: int
    status: Literal["active", "finished"]
    winner_id: int | None
    end_reason: Literal["knockout", "timeout"] | None
    round: int
    turn: int
    seconds_left: float
    turn_seconds: int
    you: ArenaPlayerPublic
    opponent: ArenaPlayerPublic
    units: list[ArenaUnitPublic]
    log: list[ArenaLogPublic]
    rewards: dict[str, int]  # id gracza -> złoto za walkę (po końcu)


class ArenaActionRequest(BaseModel):
    unit: str = Field(min_length=1, max_length=40)  # uid bohatera
    skill_id: int = Field(ge=0)
    target: str | None = Field(default=None, max_length=40)  # uid celu


# --- powiadomienia ---------------------------------------------------------------


class NoticePublic(Schema):
    id: int
    kind: str
    title: str
    text: str
    created_at: datetime
