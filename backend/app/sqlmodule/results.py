"""Wyniki złożone funkcji sqlmodule (2.2 i 3.1).

Zwykłe dataclass: zawierają obiekty tabel, które endpointy zamieniają na
schematy odpowiedzi.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.sqlmodule.models import (
    Artifact,
    Character,
    InventoryItem,
    Player,
    PlayerStats,
)
from app.sqlmodule.static_data import (
    ArtifactDefinitionData,
    CharacterClassData,
    ItemDefinitionData,
    SkillData,
)

Effects = dict[str, float | str]


@dataclass
class StatsResult:
    """Wynik zmiany zdrowia, psychiki lub many (3.8)."""

    character: Character | None  # None po śmierci
    died: bool = False
    guard_triggered: bool = False
    name: str = ""  # imię postaci (przydatne po śmierci)


@dataclass
class RewardsResult:
    """Nagrody za walkę przyznane w apply_fight_rewards (3.12)."""

    gold: int
    xp: int
    died: list[str] = field(default_factory=list)


@dataclass
class ExpeditionStart:
    expedition_level: int
    party: list[Character]


@dataclass
class ExpeditionStateData:
    level: int
    state: dict[str, Any]
    rewarded_fights: list[str]
    started_at: datetime
    updated_at: datetime


@dataclass
class LevelReward:
    """Nagroda za wejście na poziom gracza."""

    level: int
    gold: int
    artifacts: int


@dataclass
class ExpeditionEnd:
    character_level_ups: dict[int, int]  # character_id -> nowy poziom
    player_level_ups: int
    level_rewards: list[LevelReward]
    artifacts: list[Artifact]  # wszystkie nowe artefakty (wyprawa + poziomy gracza)
    chest_items: list[ItemDefinitionData]
    recruitment: list[Character]


@dataclass
class HealResult:
    character: Character
    cost: int


@dataclass
class ItemUseResult:
    effect: Effects
    characters: list[Character]


@dataclass
class CharacterDetails:
    """Postać z klasą, listą, umiejętnościami i artefaktem (get_character)."""

    character: Character
    character_class: CharacterClassData
    list_type: str
    position: int
    skills: list[SkillData]  # w kolejności slotów 1-4
    artifact: ArtifactDefinitionData | None


@dataclass
class ArtifactInfo:
    artifact: Artifact
    definition: ArtifactDefinitionData
    character_id: int | None  # kto go nosi (None = leży na liście)


@dataclass
class AuditIssue:
    code: str
    message: str
    object_id: int | None = None


@dataclass
class AuditReport:
    player_id: int
    issues: list[AuditIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


@dataclass
class LeaderboardEntry:
    player_id: int
    nick: str
    avatar: int
    level: int
    stats: PlayerStats


# --- administrator (Część 3) --------------------------------------------------


@dataclass
class AdminResult:
    message: str
    value: Any = None
    audit_issues: list[AuditIssue] = field(default_factory=list)
    expedition_active: bool = False


@dataclass
class PlayerListEntry:
    player_id: int
    user_id: Any
    email: str
    nick: str
    level: int
    gold: int
    expedition_active: bool


@dataclass
class PlayerDump:
    player: Player
    stats: PlayerStats
    lists: dict[str, list[CharacterDetails]]
    artifacts: list[ArtifactInfo]
    inventory: list[InventoryItem]
    cemetery: list[str]
    expedition: ExpeditionStateData | None
    audit: AuditReport


@dataclass
class ServerOverview:
    players: int
    characters_total: int
    characters_by_list: dict[str, int]
    artifacts: int
    items: int
    active_expeditions: int
    gold_in_circulation: int
    max_player_level: int
    server_time: datetime


@dataclass
class ActiveExpeditionEntry:
    player_id: int
    nick: str
    level: int
    started_at: datetime
    updated_at: datetime
    minutes_since_update: int


__all__ = [
    "ActiveExpeditionEntry",
    "AdminResult",
    "ArtifactInfo",
    "AuditIssue",
    "AuditReport",
    "CharacterDetails",
    "Effects",
    "ExpeditionEnd",
    "ExpeditionStart",
    "ExpeditionStateData",
    "HealResult",
    "ItemUseResult",
    "LeaderboardEntry",
    "LevelReward",
    "PlayerDump",
    "PlayerListEntry",
    "RewardsResult",
    "ServerOverview",
    "StatsResult",
]
