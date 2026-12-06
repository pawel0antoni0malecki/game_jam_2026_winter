"""Endpointy gry dla gracza.

Gracza ustala token JWT (CurrentPlayer); player_id nigdy nie przychodzi od
klienta. Endpointy tylko wołają funkcje sqlmodule (każda to jedna transakcja),
a błędy gry zamienia na kody HTTP handler z app/api/game_errors.py.
"""

from typing import Any

from fastapi import APIRouter, Query, status

from app import sqlmodule as game
from app.api.deps import CurrentPlayer, CurrentPlayerId, CurrentUser, SessionDep
from app.api.game_schemas import (
    AllListsPublic,
    ArtifactDefinitionPublic,
    ArtifactInfoPublic,
    ArtifactPositionRequest,
    ArtifactPublic,
    Building,
    CharacterClassPublic,
    CharacterDetailsPublic,
    CharacterPublic,
    CombatStatsPublic,
    EnemyPublic,
    EnemySkillPublic,
    EquipRequest,
    GearUpgradeRequest,
    HealRequest,
    HealResultPublic,
    IdPath,
    InventoryItemCreate,
    InventoryItemPublic,
    ItemDefinitionPublic,
    ItemUsePublic,
    ItemUseRequest,
    LeaderboardEntryPublic,
    LeaderboardOrder,
    ListEntryPublic,
    ListType,
    MoveRequest,
    NickUpdate,
    NoticePublic,
    PlacementCheckPublic,
    PlacementRequest,
    PlayerCreate,
    PlayerPublic,
    PlayerStatsPublic,
    PricesPublic,
    SkillPublic,
    StatsChangeRequest,
    StatsResultPublic,
    SwapRequest,
)
from app.sqlmodule import config, static_data

router = APIRouter(prefix="/game", tags=["game"])


# --- profil gracza ------------------------------------------------------------------


@router.post(
    "/player", response_model=PlayerPublic, status_code=status.HTTP_201_CREATED
)
def create_player(
    session: SessionDep, current_user: CurrentUser, body: PlayerCreate
) -> Any:
    """Tworzy profil gry zalogowanego użytkownika (raz na konto)."""
    return game.create_player_profile(session, current_user.id, body.nick, body.avatar)


@router.get("/player", response_model=PlayerPublic)
def read_player(player: CurrentPlayer) -> Any:
    return player


@router.get("/notices", response_model=list[NoticePublic])
def read_notices(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    """Powiadomienia do pokazania (np. nowi bohaterowie po śmierci drużyny)."""
    return game.get_notices(session, player_id)


@router.delete("/notices/{notice_id}", status_code=204)
def dismiss_notice(
    session: SessionDep, player_id: CurrentPlayerId, notice_id: IdPath
) -> None:
    """Gracz zamknął powiadomienie."""
    game.dismiss_notice(session, player_id, notice_id)


@router.patch("/player/nick", response_model=PlayerPublic)
def update_nick(
    session: SessionDep, player_id: CurrentPlayerId, body: NickUpdate
) -> Any:
    return game.change_nick(session, player_id, body.nick)


@router.get("/player/stats", response_model=PlayerStatsPublic)
def read_player_stats(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    return game.get_player_stats(session, player_id)


@router.get("/leaderboard", response_model=list[LeaderboardEntryPublic])
def read_leaderboard(
    session: SessionDep,
    _: CurrentUser,
    limit: int = Query(default=config.LEADERBOARD_DEFAULT_LIMIT, ge=1, le=100),
    order_by: LeaderboardOrder = "best_expedition_level",
) -> Any:
    return game.get_leaderboard(session, limit=limit, order_by=order_by)


# --- katalog danych stałych (z pliku, nie z bazy) -------------------------------------


@router.get("/catalog/classes", response_model=list[CharacterClassPublic])
def read_classes(_: CurrentUser) -> Any:
    return static_data.get_classes()


@router.get("/catalog/skills", response_model=list[SkillPublic])
def read_skills(_: CurrentUser, class_id: int | None = None) -> Any:
    classes = (
        [class_id]
        if class_id is not None
        else [c.id for c in static_data.get_classes()]
    )
    return [s for cid in classes for s in static_data.get_skills(cid)]


@router.get("/catalog/enemies", response_model=list[EnemyPublic])
def read_enemy_catalog(_: CurrentUser) -> Any:
    """Przeciwnicy i bossowie z umiejętnościami (walka liczona przez klienta)."""
    return [
        EnemyPublic(
            **{f: getattr(e, f) for f in EnemyPublic.model_fields if f != "skills"},
            skills=[
                EnemySkillPublic.model_validate(s)
                for s in static_data.get_enemy_skills(e.id)
            ],
        )
        for level in range(1, 6)
        for e in static_data.get_enemies(level)
    ]


@router.get("/catalog/artifacts", response_model=list[ArtifactDefinitionPublic])
def read_artifact_catalog(_: CurrentUser) -> Any:
    return static_data.get_artifact_definitions()


@router.get("/catalog/items", response_model=list[ItemDefinitionPublic])
def read_item_catalog(_: CurrentUser) -> Any:
    return static_data.get_item_definitions()


@router.get("/catalog/prices", response_model=PricesPublic)
def read_prices(_: CurrentUser) -> Any:
    """Ceny leczenia i odblokowania miejsc w lecznicy, psychiatryku, karczmie."""

    def in_order(costs: dict[int, int]) -> list[int]:
        return [costs[level] for level in sorted(costs)]

    return PricesPublic(
        heal_health_cost=config.HEAL_HEALTH_COST,
        heal_psyche_cost=config.HEAL_PSYCHE_COST,
        recruitment_cost=config.RECRUITMENT_COST,
        max_building_capacity=config.MAX_BUILDING_CAPACITY,
        building_capacity_upgrade_costs=in_order(
            config.BUILDING_CAPACITY_UPGRADE_COSTS
        ),
        tavern_upgrade_costs=in_order(config.TAVERN_UPGRADE_COSTS),
        tavern_limits=in_order(config.TAVERN_LIMITS),
        gear_upgrade_costs=in_order(config.UPGRADE_COSTS),
        max_gear_level=config.MAX_GEAR_LEVEL,
        weapon_damage_bonus_per_level=config.WEAPON_DAMAGE_BONUS_PER_LEVEL,
        armor_defense_bonus_per_level=config.ARMOR_DEFENSE_BONUS_PER_LEVEL,
    )


# --- listy postaci ----------------------------------------------------------------------


@router.get("/lists", response_model=AllListsPublic)
def read_all_lists(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    return AllListsPublic.model_validate(game.get_all_lists(session, player_id))


@router.get("/lists/{list_type}", response_model=list[CharacterPublic])
def read_list(
    session: SessionDep, player_id: CurrentPlayerId, list_type: ListType
) -> Any:
    return game.get_characters(session, player_id, list_type)


@router.get("/cemetery", response_model=list[str])
def read_cemetery(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    return game.get_cemetery(session, player_id)


# --- postacie ------------------------------------------------------------------------------


@router.get("/characters/{character_id}", response_model=CharacterDetailsPublic)
def read_character(
    session: SessionDep, player_id: CurrentPlayerId, character_id: IdPath
) -> Any:
    return CharacterDetailsPublic.model_validate(
        game.get_character(session, player_id, character_id)
    )


@router.get("/characters/{character_id}/combat-stats", response_model=CombatStatsPublic)
def read_combat_stats(
    session: SessionDep, player_id: CurrentPlayerId, character_id: IdPath
) -> Any:
    return game.get_character_combat_stats(session, player_id, character_id)


@router.post("/characters/{character_id}/recruit", response_model=CharacterPublic)
def recruit(
    session: SessionDep, player_id: CurrentPlayerId, character_id: IdPath
) -> Any:
    """Rekrutacja z karczmy za złoto, na koniec listy active."""
    return game.recruit_character(session, player_id, character_id)


@router.post("/characters/{character_id}/move", response_model=ListEntryPublic)
def move(
    session: SessionDep,
    player_id: CurrentPlayerId,
    character_id: IdPath,
    body: MoveRequest,
) -> Any:
    return game.move_character(
        session, player_id, character_id, body.target_list, body.position
    )


@router.post("/characters/swap", response_model=list[ListEntryPublic])
def swap(session: SessionDep, player_id: CurrentPlayerId, body: SwapRequest) -> Any:
    return list(
        game.swap_characters(
            session, player_id, body.character_a_id, body.character_b_id
        )
    )


@router.post("/characters/{character_id}/upgrade", response_model=CharacterPublic)
def upgrade_gear(
    session: SessionDep,
    player_id: CurrentPlayerId,
    character_id: IdPath,
    body: GearUpgradeRequest,
) -> Any:
    return game.upgrade_character_gear(session, player_id, character_id, body.part)


@router.post("/characters/{character_id}/heal", response_model=HealResultPublic)
def heal(
    session: SessionDep,
    player_id: CurrentPlayerId,
    character_id: IdPath,
    body: HealRequest,
) -> Any:
    return HealResultPublic.model_validate(
        game.heal_character(session, player_id, character_id, body.part)
    )


@router.post("/characters/{character_id}/stats", response_model=StatsResultPublic)
def change_stats(
    session: SessionDep,
    player_id: CurrentPlayerId,
    character_id: IdPath,
    body: StatsChangeRequest,
) -> Any:
    """Zmiana zdrowia, psychiki i many policzona przez klienta (śmierć automatyczna)."""
    return StatsResultPublic.model_validate(
        game.change_character_stats(
            session,
            player_id,
            character_id,
            health_delta=body.health_delta,
            psyche_delta=body.psyche_delta,
            mana_delta=body.mana_delta,
            artifact_guard_available=body.artifact_guard_available,
        )
    )


@router.put("/characters/{character_id}/artifact", response_model=CharacterPublic)
def equip(
    session: SessionDep,
    player_id: CurrentPlayerId,
    character_id: IdPath,
    body: EquipRequest,
) -> Any:
    return game.equip_artifact(session, player_id, character_id, body.artifact_id)


@router.delete("/characters/{character_id}/artifact", response_model=CharacterPublic)
def unequip(
    session: SessionDep, player_id: CurrentPlayerId, character_id: IdPath
) -> Any:
    return game.unequip_artifact(session, player_id, character_id)


# --- miasto ---------------------------------------------------------------------------------


@router.post("/recruitment/reroll", response_model=list[CharacterPublic])
def reroll(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    """Płatne losowanie listy rekrutacji od nowa."""
    return game.reroll_recruitment(session, player_id)


@router.post("/buildings/{building}/upgrade", response_model=PlayerPublic)
def upgrade_building(
    session: SessionDep, player_id: CurrentPlayerId, building: Building
) -> Any:
    return game.upgrade_building(session, player_id, building)


# --- artefakty --------------------------------------------------------------------------------


@router.get("/artifacts", response_model=list[ArtifactInfoPublic])
def read_artifacts(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    return [
        ArtifactInfoPublic.model_validate(a)
        for a in game.get_artifacts(session, player_id)
    ]


@router.put("/artifacts/{artifact_id}/position", response_model=ArtifactPublic)
def place_artifact(
    session: SessionDep,
    player_id: CurrentPlayerId,
    artifact_id: IdPath,
    body: ArtifactPositionRequest,
) -> Any:
    """Kładzie albo przesuwa artefakt na pole ekwipunku (np. przeciągnięcie)."""
    return game.place_artifact(session, player_id, artifact_id, body.x, body.y)


@router.delete("/artifacts/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_artifact(
    session: SessionDep, player_id: CurrentPlayerId, artifact_id: IdPath
) -> None:
    game.delete_artifact(session, player_id, artifact_id)


# --- ekwipunek ----------------------------------------------------------------------------------


@router.get("/inventory", response_model=list[InventoryItemPublic])
def read_inventory(session: SessionDep, player_id: CurrentPlayerId) -> Any:
    return game.get_inventory(session, player_id)


@router.post(
    "/inventory",
    response_model=InventoryItemPublic,
    status_code=status.HTTP_201_CREATED,
)
def add_item(
    session: SessionDep, player_id: CurrentPlayerId, body: InventoryItemCreate
) -> Any:
    """Dodaje przedmiot (np. ze skrzyni po wyprawie) w podanym miejscu siatki."""
    return game.add_inventory_item(
        session, player_id, body.definition_id, body.x, body.y, body.rotation
    )


@router.put("/inventory/{item_id}/position", response_model=InventoryItemPublic)
def place_item(
    session: SessionDep,
    player_id: CurrentPlayerId,
    item_id: IdPath,
    body: PlacementRequest,
) -> Any:
    return game.place_inventory_item(
        session, player_id, item_id, body.x, body.y, body.rotation
    )


@router.post("/inventory/{item_id}/check", response_model=PlacementCheckPublic)
def check_item_placement(
    session: SessionDep,
    player_id: CurrentPlayerId,
    item_id: IdPath,
    body: PlacementRequest,
) -> Any:
    """Czy przedmiot zmieści się w miejscu (bez zapisu)."""
    fits = game.check_inventory_placement(
        session, player_id, item_id, body.x, body.y, body.rotation
    )
    return PlacementCheckPublic(fits=fits)


@router.post("/inventory/{item_id}/use", response_model=ItemUsePublic)
def use_item(
    session: SessionDep,
    player_id: CurrentPlayerId,
    item_id: IdPath,
    body: ItemUseRequest,
) -> Any:
    return ItemUsePublic.model_validate(
        game.use_inventory_item(
            session, player_id, item_id, body.character_id, in_combat=body.in_combat
        )
    )


@router.delete("/inventory/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard_item(
    session: SessionDep, player_id: CurrentPlayerId, item_id: IdPath
) -> None:
    """Niszczy przedmiot (wyrzucony poza siatkę), bez efektu."""
    game.discard_inventory_item(session, player_id, item_id)
